"""From one version to another and back: whatever breaks, and wherever the plug is pulled, one server runs and nobody's world is lost. The games only pretend, as in test_keeper."""

import json
import shutil
import sqlite3
import subprocess
import time
from contextlib import closing
from pathlib import Path

import pytest

from launcher import keeper as keepers
from launcher.keeper import Keeper, Patience, ask, load
from launcher.versions import No
from launcher.worlds import LEFT, UNDONE, all_kept, bring_back, keep_world, thin_out
from world_base.tests.test_keeper import begun, darken, go, home, running, state, until, version  # noqa: F401

SOON = Patience(starts=1.5, hangs=5.0, ends=1.0, rest=0.05, most=0.2, switch=1.0)


def ran(home, land=7):
    """Who has written in the world, in turn."""
    where = home.saves / "hosted" / f"world_2026_v{land}.db"
    with closing(sqlite3.connect(where)) as db:
        return [name for name, in db.execute("SELECT name FROM ran")]


def mode(home, name, what):
    (home.root / f"mode-{name}").write_text(what)


def use(home, words):
    said = ask(home, "use", words)
    if not said.startswith("No"):
        until(lambda: (now := load(home.root / "state.json")).get("last") and "switch" not in now)
    return said


@pytest.fixture
def two(home, go):
    """a runs, and b is there."""
    go()
    until(lambda: state(home) == "running")
    version(home, "b")
    return home


def test_there_and_back(two):
    assert two.record()["version"] == "a" and use(two, "b") == "It goes to b"
    until(lambda: state(two) == "running")
    assert two.running() == {"b"} and len(running(two)) == 1 and ran(two) == ["a", "b"] and two.record() == {"version": "b", "before": "a"}
    assert [(each.version, each.why) for each in all_kept(two)] == [("a", LEFT)]
    use(two, "a")
    until(lambda: state(two) == "running")
    assert ran(two) == ["a", "b", "a"] and two.record() == {"version": "a", "before": "b"} and len(running(two)) == 1


@pytest.mark.parametrize(("how", "why"), [("breaks", "no world today"), ("never", "did not come up"), ("liar", "calls itself somebody else")])
def test_one_that_does_not_come_up_changes_nothing(two, how, why):
    mode(two, "b", how)
    (two.saves / "server.key").write_text("ours")
    use(two, "b")
    assert why in load(two.root / "state.json")["last"]
    until(lambda: state(two) == "running")
    assert two.running() == {"a"} and len(running(two)) == 1 and ran(two) == ["a", "a"]  # what b wrote is not in it
    assert two.record() == {"version": "a"} and (two.saves / "server.key").read_text() == "ours"
    undone = next(each for each in all_kept(two) if each.why == UNDONE)
    with closing(sqlite3.connect(undone.saves / "hosted" / "world_2026_v7.db")) as db:
        assert ("b",) in db.execute("SELECT name FROM ran").fetchall()  # but it is not gone either


def test_asked_while_the_old_one_comes_up(two):
    """It is the old one that starts, and not a new one that calls itself wrong."""
    (two.saves / "mode").write_text("slow")
    ask(two, "restart")
    until(lambda: state(two) == "starting")
    use(two, "b")
    until(lambda: state(two) == "running")
    assert load(two.root / "state.json")["last"] == "It went to b" and two.running() == {"b"} and len(running(two)) == 1


def test_what_is_refused_before_anything_is_touched(two):
    version(two, "c", save=0)
    version(two, "d", knows=("strange",))
    first = running(two)
    assert use(two, "a") == "No: a is what runs" and "There is no e" in use(two, "e") and "can't read it" in use(two, "c") and "from when b was left" in use(two, "b 0 old")
    (two.saves / "server.properties").write_text("strange")
    assert "nobody knows strange" in use(two, "b")
    assert running(two) == first and all_kept(two) == [] and "switch" not in two.record()
    assert use(two, "d") == "It goes to d"


def test_a_stopped_one_stays_stopped_if_it_goes_wrong(two):
    ask(two, "stop")
    until(lambda: state(two) == "stopped")
    mode(two, "b", "breaks")
    use(two, "b")
    time.sleep(0.4)
    assert state(two) == "stopped" and not running(two) and ran(two) == ["a"]
    mode(two, "b", "")
    use(two, "b")
    until(lambda: state(two) == "running")
    assert two.running() == {"b"}


def test_back_to_the_world_as_it_was(home, go):
    """b writes what a can no longer read."""
    go()
    until(lambda: state(home) == "running")
    version(home, "b", save=2, knows=("new",))
    use(home, "b")
    until(lambda: state(home) == "running")
    (home.saves / "server.properties").write_text("new")
    assert "can't read it" in use(home, "a")
    assert use(home, "a 0 old") == "It goes to a"
    until(lambda: state(home) == "running")
    assert ran(home) == ["a", "a"] and home.running() == {"a"}
    assert any(each.version == "b" and each.why == LEFT for each in all_kept(home))  # and what came after is not away
    use(home, "b 0 old")
    until(lambda: state(home) == "running")
    assert ran(home) == ["a", "b", "b"] and (home.saves / "server.properties").read_text() == "new"


def test_the_settings_it_ran_with_come_back(home, go):
    go()
    (home.saves / "server.properties").write_text("")
    until(lambda: state(home) == "running")
    version(home, "b", knows=("new",))
    use(home, "b")
    (home.saves / "server.properties").write_text("new")
    assert use(home, "a") == "It goes to a"
    until(lambda: state(home) == "running")
    assert home.running() == {"a"} and (home.saves / "server.properties").read_text() == ""


def test_another_land_is_another_file(home, go):
    go()
    until(lambda: state(home) == "running")
    version(home, "b", land=8, save=2)
    use(home, "b")
    use(home, "a")
    until(lambda: state(home) == "running")
    assert ran(home) == ["a", "a"] and ran(home, 8) == ["b"]


def test_people_are_told_and_it_can_be_called_off(home, monkeypatch):
    now = [0.0]
    each = Keeper(home, Patience(), clock=lambda: now[0])
    each.begin()

    def step(until_=None):
        for _ in range(300):
            now[0] += 0.02
            each.step()
            if until_ and until_():
                return
            time.sleep(0.01)
    try:
        step(lambda: each.state == "running")
        version(home, "b")
        monkeypatch.setattr(each, "_look", lambda server: server.told.update(players=2) or True)
        each._look(each.server)
        assert each.hear("use", "b 60") == "It goes to b" and "going to b already" in each.hear("use", "b")
        said = []
        monkeypatch.setattr(each, "order", lambda words: said.append(words) or True)
        now[0] += 45
        each.step()
        assert not said and each.state == "running"
        now[0] += 6
        each.step()
        assert said == ["say Now it goes. It is back in a moment"]
        assert each.hear("stay", "") == "It stays" and "switch" not in home.record()
        now[0] += 60
        each.step()
        assert each.state == "running" and "stop" not in said
        each.hear("use", "b 60")
        now[0] += 61
        each.step()
        assert each.state == "stopping" and said[-1] == "stop"
        assert each.hear("stop", "") == "It stops" and "switch" not in home.record()
    finally:
        each._end(each.server)


class Plug(BaseException):
    """The power goes. Nothing in there may catch this and go on."""


@pytest.mark.parametrize("how", ["", "breaks"])
@pytest.mark.parametrize("after", [False, True])
def test_the_plug_is_pulled_at_every_step(home, monkeypatch, how, after):
    """Before each thing that is written, moved or begun, and right after it."""
    version(home, "b")
    home.note(version="a")
    folder = home.saves / "hosted"
    folder.mkdir()
    with closing(sqlite3.connect(folder / "world_2026_v7.db")) as db:
        db.execute("CREATE TABLE ran (name)")
        db.execute("INSERT INTO ran VALUES ('people')")
        db.commit()
    (home.saves / "server.key").write_text("ours")
    clean = home.root.with_name("clean")
    shutil.copytree(home.root, clean)
    mode(clean_home := type(home)(clean), "b", how)
    assert clean_home.saves.exists()
    count, at, ends = [0], [0], set()

    def step(real, what):
        def stands(*args, **how_):
            if at[0] and "state.json" not in str(args[-1]) and "launcher.log" not in str(args[0]):
                count[0] += 1
                if count[0] == at[0]:
                    if after:
                        made = real(*args, **how_)
                        if hasattr(made, "wait"):  # without power that one is gone too
                            made.kill()
                            made.wait()
                    raise Plug(what)
            return real(*args, **how_)
        return stands

    for number in range(1, 80):
        shutil.rmtree(home.root)
        shutil.copytree(clean, home.root)
        one = Keeper(home, SOON)
        one.wanted = False
        one.home.note(switch={"to": "b", "from": "a", "step": "asked", "ran": True, "old": None})
        one.switch = one.home.record()["switch"]
        count[0], at[0] = 0, number
        with monkeypatch.context() as patched:
            patched.setattr(Path, "replace", step(Path.replace, "replace"))
            patched.setattr(Path, "rename", step(Path.rename, "rename"))
            patched.setattr(shutil, "copy2", step(shutil.copy2, "copy2"))
            patched.setattr(subprocess, "Popen", step(subprocess.Popen, "Popen"))
            try:
                until(lambda: (one.step(), time.sleep(0.01), one.switch is None and one.state == "running")[2])
                pulled = False
            except Plug:
                pulled = True
        darken(home)
        if one.server and one.server.child:
            one.server.child.kill()
            one.server.child.wait()
        until(lambda: not running(home))
        two = Keeper(home, SOON)
        two.begin()
        until(lambda: (two.step(), time.sleep(0.01), two.state == "running")[2])
        assert len(running(home)) == 1, number
        wrote = ran(home)
        assert wrote[0] == "people" and home.running() == {home.record()["version"]} == {wrote[-1]} and "switch" not in home.record(), number
        assert (home.saves / "server.key").read_text() == "ours", number
        if wrote[-1] == "a":
            assert "b" not in wrote, number
        ends.add(wrote[-1])
        two._end(two.server)
        two.server.child.wait()
        until(lambda: not running(home))
        if not pulled:
            break
    assert number > 6 and not pulled and ends == ({"a", "b"} if not how else {"a"})


def test_if_the_world_can_not_be_brought_back_nothing_runs(two, monkeypatch):
    """Rather no server than one on half a world. And start tries once more."""
    mode(two, "b", "breaks")
    real = keepers.bring_back

    def fails(*_):
        raise OSError("the disk is full")
    monkeypatch.setattr(keepers, "bring_back", fails)
    ask(two, "use", "b")
    until(lambda: state(two) == "stopped" and "the disk is full" in load(two.root / "state.json")["last"])
    time.sleep(0.3)
    assert not running(two) and two.record()["switch"]["step"] == "ready"
    monkeypatch.setattr(keepers, "bring_back", real)
    ask(two, "start")
    until(lambda: state(two) == "running")
    assert ran(two) == ["a", "a"] and two.record() == {"version": "a"}


def test_copies(home):
    where = home.saves / "hosted"
    where.mkdir()
    db = sqlite3.connect(where / "world_2026_v7.db", isolation_level=None)
    db.execute("PRAGMA journal_mode = WAL")
    db.execute("CREATE TABLE ran (name)")
    db.execute("INSERT INTO ran VALUES ('newest')")  # it is only in what lies beside the file yet
    (where / "alive").write_text("{}")
    (where / "server.log").write_text("long")
    kept = keep_world(home, "a", LEFT)
    db.close()
    assert sorted(each.name for each in (kept.saves / "hosted").iterdir()) == ["world_2026_v7.db"]
    with closing(sqlite3.connect(kept.saves / "hosted" / "world_2026_v7.db")) as copy:
        assert copy.execute("SELECT name FROM ran").fetchall() == [("newest",)]
    (where / "world_2026_v7.db").write_bytes(b"SQLite format 3\0" + b"broken" * 400)
    many = len(all_kept(home))
    with pytest.raises(No):
        keep_world(home, "a", LEFT)
    assert len(all_kept(home)) == many
    bring_back(home, kept)
    assert ran(home) == ["newest"]


def test_the_last_twenty_and_what_one_can_go_back_to(home):
    version(home, "old")
    for number in range(25):
        folder = home.backups / f"{number:03}"
        (folder / "world_saves").mkdir(parents=True)
        (folder / "about.json").write_text(json.dumps({"version": "old" if number < 2 else "gone", "at": number, "why": LEFT}))
    thin_out(home)
    assert [each.at for each in all_kept(home)] == [*range(24, 4, -1), 1]
