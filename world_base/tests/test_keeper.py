"""Exactly one server, whatever breaks. The game here is a small script that keeps the contract, and does what is written in a file: come up, break, hang, or not listen."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from launcher import __main__ as panel
from launcher import keeper as keepers
from launcher.keeper import Keeper, Patience, ask, keep, kept, load
from launcher.process import Lock, born, kill, lives
from launcher.versions import Home, No

ROOT = Path(keepers.__file__).parents[1]
SOON = Patience(starts=1.5, hangs=1.0, ends=1.0, rest=0.1, most=0.4, steady=600)
GAME = '''
import json, os, sqlite3, sys, time
from pathlib import Path
about = json.loads(Path("version.json").read_text())
name = about["name"]
settings = Path(os.environ["LORE_SAVES"]) / "server.properties"
strange = [line for line in (settings.read_text().split() if settings.exists() else []) if line not in about["knows"]]
if strange: sys.exit(f"nobody knows {strange[0]}")
if "--check" in sys.argv: sys.exit()
saves = Path(os.environ["LORE_SAVES"]); here = saves / "hosted"; here.mkdir(parents=True, exist_ok=True)
with (saves / "begun").open("a") as begun: begun.write(f"{os.getpid()}:{time.time()}\\n")
mode = next((each.read_text() for each in (saves.parent / f"mode-{name}", saves / "mode") if each.exists()), "")
db = sqlite3.connect(here / f"world_2026_v{about['land']}.db", isolation_level=None)
db.execute("PRAGMA journal_mode = WAL"); db.execute("CREATE TABLE IF NOT EXISTS ran (name)"); db.execute("INSERT INTO ran VALUES (?)", (name,)); db.execute(f"PRAGMA user_version = {about['save']}")
print("pretending", mode, flush=True)
if mode == "breaks": sys.exit("no world today")
if mode == "never": time.sleep(60)
if mode == "slow": time.sleep(0.6)
since, moves = time.time(), True
end = since + 60  # whatever goes wrong with a test, it does not stay
while time.time() < end:
    if moves:
        (here / "alive.new").write_text(json.dumps({"release": "somebody else" if mode == "liar" else name, "pid": os.getpid(), "port": 1, "since": round(since), "players": 0, "most": 4}))
        try: (here / "alive.new").replace(here / "alive")
        except OSError: pass
    try:
        (here / "orders.txt").replace(here / "orders.taken"); orders = (here / "orders.taken").read_text().split("\\n")
    except OSError: orders = []
    for order in orders:
        if order: print("heard", order, flush=True)
        if order == "stop" and mode != "deaf":
            for _ in range(100):  # as `gone` in host.py: the keeper may be reading it
                try: (here / "alive").unlink(missing_ok=True); break
                except OSError: time.sleep(0.02)
            sys.exit()
        if order == "crash": os._exit(3)
        if order == "hang": moves = False
    time.sleep(0.03)
'''


@pytest.fixture
def home(tmp_path):
    made = Home(tmp_path / "home")
    version(made, "a")
    made.saves.mkdir()
    yield made
    (made.root / "over").touch()
    for _ in range(3):  # the keepers are gone by now, or go with their servers
        darken(made)
        time.sleep(0.02)


def version(home, name, land=7, save=1, knows=()):
    folder = home.kept / name
    folder.mkdir(parents=True)
    (folder / "game.py").write_text(GAME, encoding="utf-8")
    (folder / "version.json").write_text(json.dumps({"name": name, "release": "0.4.0", "protocol": "x", "land": land, "save": save, "knows": list(knows), "contract": 1, "commit": "", "changed": False,
                                                     "start": [getattr(sys, "_base_executable", sys.executable), "-B", "-S", "game.py"]}), encoding="utf-8")


def _all(home):
    where = home.saves / "begun"
    return [(int(pid), float(at)) for pid, at in (line.split(":") for line in where.read_text().split())] if where.exists() else []


def begun(home):
    return [pid for pid, _ in _all(home)]


def running(home):
    """Numbers are used again within seconds while many tests run. What began after ours had said that it runs is somebody else."""
    return [pid for pid, at in _all(home) if (since := born(pid)) and since <= at + 0.1]


def darken(home):
    for pid in running(home):
        kill(pid, born(pid) or 0)


def until(what, seconds=8.0):
    end = time.monotonic() + seconds
    while not (got := what()) and time.monotonic() < end:
        time.sleep(0.02)
    assert got
    return got


def state(home):
    return load(home.root / "state.json").get("state")


@pytest.fixture
def go(home):
    """A keeper in a thread."""
    all_ = []

    def begin():
        there = threading.Thread(target=keep, args=(home, SOON, 0.02), daemon=True)
        there.start()
        all_.append(there)
        until(lambda: kept(home))
        return there
    yield begin
    if kept(home):
        ask(home, "leave")
    for each in all_:
        each.join(5)
        assert not each.is_alive()


def test_it_begins_and_ends(home, go):
    go()
    until(lambda: state(home) == "running")
    assert len(running(home)) == 1 and home.running() == {"a"}
    assert "stops" in ask(home, "stop")
    until(lambda: state(home) == "stopped")
    time.sleep(0.4)
    assert not running(home) and len(begun(home)) == 1  # and it stays so
    ask(home, "start")
    until(lambda: state(home) == "running")
    assert len(begun(home)) == 2 and "already" in ask(home, "start") and len(running(home)) == 1


def test_a_server_that_is_killed_is_begun_again(home, go):
    go()
    until(lambda: state(home) == "running")
    first = running(home)[0]
    kill(first, born(first))
    until(lambda: len(begun(home)) == 2 and state(home) == "running")
    assert len(running(home)) == 1 and running(home) != [first]
    ask(home, "order", "crash")
    until(lambda: len(begun(home)) == 3 and state(home) == "running")
    assert len(running(home)) == 1 and "it broke, with 3" in (home.root / "launcher.log").read_text(encoding="utf-8")


def test_a_keeper_that_is_gone_leaves_the_server_and_the_next_takes_it_over(home, go):
    go()
    until(lambda: state(home) == "running")
    one = running(home)
    ask(home, "leave")
    until(lambda: not kept(home))
    assert running(home) == one
    go()
    until(lambda: "taken over" in load(home.root / "state.json")["why"])
    assert running(home) == one and begun(home) == one
    ask(home, "order", "crash")  # and it looks after it as if it were its own
    until(lambda: len(begun(home)) == 2 and state(home) == "running")
    ask(home, "leave")
    until(lambda: not kept(home))
    go()
    until(lambda: state(home) == "running")
    ask(home, "stop")
    until(lambda: state(home) == "stopped")
    assert not running(home) and len(begun(home)) == 2


def test_one_that_was_only_just_begun_is_taken_over_too(home, go):
    """It has said nothing yet, so only the last keeper knew of it."""
    (home.saves / "mode").write_text("slow")
    go()
    until(lambda: state(home) == "starting")
    ask(home, "leave")
    until(lambda: not kept(home))
    go()
    until(lambda: state(home) == "running")
    assert len(begun(home)) == 1 == len(running(home))


def test_there_is_one_keeper(home, go):
    go()
    until(lambda: state(home) == "running")
    assert keep(home, SOON) is False and len(begun(home)) == 1


def test_one_that_breaks_at_once_is_tried_ever_more_slowly(home, go):
    (home.saves / "mode").write_text("breaks")
    go()
    until(lambda: len(begun(home)) >= 3)
    until(lambda: state(home) == "waiting")
    assert "no world today" in load(home.root / "state.json")["why"]
    ask(home, "stop")
    until(lambda: state(home) == "stopped")
    many = len(begun(home))
    time.sleep(0.6)
    assert len(begun(home)) == many
    (home.saves / "mode").write_text("")
    ask(home, "start")
    until(lambda: state(home) == "running")


@pytest.mark.parametrize(("mode", "why"), [("never", "did not come up"), ("", "stood still")])
def test_one_that_does_nothing_is_ended_and_begun_again(home, go, mode, why):
    (home.saves / "mode").write_text(mode)
    go()
    if not mode:
        until(lambda: state(home) == "running")
        ask(home, "order", "hang")
    until(lambda: why in (home.root / "launcher.log").read_text(encoding="utf-8"))
    (home.saves / "mode").write_text("")
    until(lambda: len(begun(home)) >= 2 and state(home) == "running")
    assert len(running(home)) == 1


def test_one_that_does_not_listen_is_ended(home, go):
    (home.saves / "mode").write_text("deaf")
    go()
    until(lambda: state(home) == "running")
    ask(home, "stop")
    until(lambda: state(home) == "stopped")
    assert not running(home)


def test_begin_again(home, go):
    go()
    until(lambda: state(home) == "running")
    first = running(home)
    ask(home, "restart")
    until(lambda: len(begun(home)) == 2 and state(home) == "running")
    assert len(running(home)) == 1 and running(home) != first
    ask(home, "restart")
    ask(home, "stop")  # whoever comes last is right
    until(lambda: state(home) == "stopped")
    time.sleep(0.4)
    assert not running(home)


def test_a_stop_that_was_said_in_the_server_holds(home, go):
    go()
    until(lambda: state(home) == "running")
    (home.saves / "hosted" / "orders.txt").write_text("stop\n")
    until(lambda: state(home) == "stopped")
    time.sleep(0.4)
    assert len(begun(home)) == 1


def test_a_server_can_end_while_its_file_is_being_read(tmp_path):
    from world_base.host import gone
    file = tmp_path / "alive"
    file.write_text("{}")
    reads = file.open()
    threading.Timer(0.2, reads.close).start()
    gone(file)
    assert not file.exists()
    gone(file)  # and once more is no trouble
    file.write_text("{}")
    with file.open():
        gone(file, 0.1)  # nor is one that never lets go


def test_wishes_from_yesterday_are_not_heard(home, go):
    (home.root / "asks").mkdir()
    (home.root / "asks" / "0-a.json").write_text('{"do": "stop"}')
    (home.saves / "hosted").mkdir()
    (home.saves / "hosted" / "orders.txt").write_text("stop\n")
    go()
    until(lambda: state(home) == "running")
    time.sleep(0.3)
    assert state(home) == "running" and len(begun(home)) == 1


def test_a_wish_that_is_none(home, go):
    go()
    until(lambda: state(home) == "running")
    for text in ("", "[1]", '{"do": 5}', '{"do": "fly\\n"}'):
        (home.root / "asks" / "1.json").write_text(text)
        until(lambda: not list((home.root / "asks").glob("*.json")))
    assert ask(home, "order", "say hi\nstop") == "It is told"  # one line is one order
    until(lambda: "heard say hi stop" in (home.root / "server.log").read_text(encoding="utf-8"))
    assert state(home) == "running"


def test_which_version(home, go):
    version(home, "b")
    go()
    until(lambda: "Nobody has said which one: a, b" in load(home.root / "state.json").get("why", ""))
    (home.root / "launcher.json").write_text('{"version": "b"}', encoding="utf-8")
    until(lambda: state(home) == "running")
    assert load(home.root / "state.json")["version"] == "b"
    ask(home, "stop")
    until(lambda: state(home) == "stopped")
    with pytest.raises(No, match="to run"):
        home.forget("b")
    home.forget("a")


def test_a_number_that_somebody_else_has_now(home):
    """The computer was switched off, and another program got the number of the server."""
    (home.saves / "hosted").mkdir()
    told = {"release": "a", "pid": os.getpid(), "port": 1, "since": round(born(os.getpid()) - 3600), "players": 0, "most": 4}
    (home.saves / "hosted" / "alive").write_text(json.dumps(told))
    assert Keeper(home, SOON).find() is None
    (home.saves / "hosted" / "alive").write_text(json.dumps(told | {"since": time.time()}))
    assert Keeper(home, SOON).find().pid == os.getpid()


def test_the_computer_slept(home):
    """Hours pass at once, and nothing stood still for hours."""
    now = [0.0]
    each = Keeper(home, Patience(hangs=100), clock=lambda: now[0])
    each.begin()
    try:
        until(lambda: (each.step(), each.state == "running")[1])
        ran = begun(home)
        each._look = lambda _: False
        now[0] += 9 * 3600
        each.step()
        assert each.state == "running"
        for _ in range(110):
            now[0] += 1
            each.step()
            if each.state != "running":
                break
        assert each.state == "waiting" and begun(home) == ran
        until(lambda: not running(home))
    finally:
        if each.server:
            each._end(each.server)


def test_processes():
    child = subprocess.Popen([sys.executable, "-S", "-c", "input()"], stdin=subprocess.PIPE)
    at = born(child.pid)
    assert abs(at - time.time()) < 5 and lives(child.pid, at) and not lives(child.pid, at - 60)
    kill(child.pid, at - 60)  # somebody else with that number
    assert child.poll() is None
    kill(child.pid, at)
    child.wait(5)
    assert born(child.pid) is None and born(0) is None and born(-5) is None


def test_the_lock(tmp_path):
    one, other = Lock(tmp_path / "a" / "lock"), Lock(tmp_path / "a" / "lock")
    assert not one.held() and one.take() and not other.take() and other.held()
    one.drop()
    assert not one.held() and other.take()
    other.drop()


def test_both_killed_as_commands(home, monkeypatch, capsys):
    """All in processes of their own, as it runs for real."""
    def say(*words):
        monkeypatch.setattr(sys, "argv", ["launcher", "--home", str(home.root), *words])
        panel.main()
        return capsys.readouterr().out

    def kill_keeper():
        pid = load(home.root / "state.json")["keeper"]
        kill(pid, born(pid))
        until(lambda: not kept(home))

    assert "Nothing runs here" in say("status")
    with pytest.raises(SystemExit, match="Nothing runs here"):
        say("stop")
    assert "a is running since" in say("start") and "0 of 4 playing" in say("status")
    one = running(home)
    try:
        kill_keeper()
        assert running(home) == one and "start takes it over" in say("status")
        assert "taken over" in say("start") and running(home) == one
        kill_keeper()
        kill(one[0], born(one[0]))
        until(lambda: not running(home))
        assert "a is running" in say("start") and len(running(home)) == 1 and len(begun(home)) == 2
        assert "heard say hello" in say("order", "say", "hello") and "heard say hello" in say("log")
        assert "running" in say("restart") and len(running(home)) == 1 and len(begun(home)) == 3
        assert "stopped" in say("stop") and running(home) == []
    finally:
        if kept(home):
            say("leave")
            until(lambda: not kept(home))


def test_what_a_command_begins_is_ended_with_it(home, go):
    """It says nothing yet, so nobody knows of the real one. It must not come up later beside another."""
    told = home.kept / "a" / "version.json"
    what = json.loads(told.read_text())
    (home.kept / "a" / "begin.py").write_text("import subprocess, sys\nif '--check' not in sys.argv: subprocess.run([sys.executable, '-B', '-S', 'game.py'])\n")
    told.write_text(json.dumps(what | {"start": [*what["start"][:-1], "begin.py"]}))
    (home.saves / "mode").write_text("never")
    go()
    until(lambda: len(begun(home)) >= 2)  # the first has been given up
    assert len(running(home)) <= 1
    ask(home, "stop")
    until(lambda: state(home) == "stopped" and not running(home))


def test_what_is_being_replaced_is_still_there(tmp_path):
    """Nobody may take a server for gone because it wrote its `alive` just then."""
    where, over = tmp_path / "alive", threading.Event()
    where.write_text('{"n": 0}')

    def write():
        while not over.is_set():
            (tmp_path / "new").write_text('{"n": 1}')
            try:
                (tmp_path / "new").replace(where)
            except OSError:
                pass
            time.sleep(0.001)
    writer = threading.Thread(target=write)
    writer.start()
    try:
        assert all(load(where) for _ in range(1500))
    finally:
        over.set()
        writer.join()
    where.write_text("half {")
    assert load(where) == {} and load(tmp_path / "none") == {}
