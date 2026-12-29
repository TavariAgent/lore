"""Versions side by side: what is kept, what is refused, and that a world is never touched by it. Most of them are tiny scripts that only pretend to be a game."""

import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import pytest

from launcher import __main__ as panel
from launcher.versions import CONTRACTS, WINDOWS, Home, No, read
from world_base import host as hosts
from world_base.release import CONTRACT, RELEASE, called
from world_base.tests.test_open import running
from world_base.world import store as stores
from world_base.world.net import VERSION
from world_base.world.store import SAVE, Store
from world_base.world.surface import GENERATOR_VERSION

ROOT = Path(hosts.__file__).parents[1]
GOOD = "import sys\nassert sys.argv[1:] == ['--check']\n"


@pytest.fixture
def home(tmp_path):
    return Home(tmp_path / "home")


@pytest.fixture
def make(tmp_path):
    def made(name="0.4.0", game=GOOD, **other):
        folder = tmp_path / f"made-{name}"
        (folder / "deep" / "er").mkdir(parents=True)
        (folder / "game.py").write_text(game, encoding="utf-8")
        (folder / "deep" / "er" / "thing").write_bytes(b"\0\1")
        about = {"name": name, "release": "0.4.0", "protocol": "lore 16, land 7", "land": 7, "save": 1, "contract": 1, "commit": "abc", "changed": False, "start": [sys.executable, "-B", "game.py"]}
        (folder / "version.json").write_text(json.dumps(about | other), encoding="utf-8")
        return folder
    return made


def everything(folder):
    return {each.relative_to(folder).as_posix(): each.read_bytes() for each in folder.rglob("*") if each.is_file()}


def names(home):
    return [each.name for each in home.all()]


def world(home, land=7, save=1, played=0.0, folder="hosted-survival"):
    where = home.saves / folder / f"world_2026_v{land}.db"
    where.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(where)) as db:
        db.execute("CREATE TABLE holes (x)")
        db.execute(f"PRAGMA user_version = {save}")
        db.commit()
    os.utime(where, (time.time() - played,) * 2)
    return where


def test_a_version_is_kept_whole(home, make):
    source = make()
    was = everything(source)
    kept = home.add(source)
    assert everything(source) == was and kept.folder == home.kept / "0.4.0" and kept.command == [sys.executable, "-B", "game.py"]
    now = everything(kept.folder)
    assert {name: what for name, what in now.items() if name != "version.json"} == {name: what for name, what in was.items() if name != "version.json"}
    assert abs(kept.added - time.time()) < 60 and os.listdir(home.kept) == ["0.4.0"]


def test_under_another_name_it_says_so_itself(home, make):
    kept = home.add(make(), "0.4.0-mine")
    assert called(kept.folder) == "0.4.0-mine" and kept.release == "0.4.0"  # this is what the server tells the web pages
    assert names(home) == ["0.4.0-mine"]


def test_they_stand_in_the_order_they_came(home, make):
    source = make()
    for name in ("b", "c", "a"):
        home.add(source, name)
    assert names(home) == ["b", "c", "a"]


def test_a_name_is_used_once(home, make):
    kept = home.add(make(), "mine")
    was = everything(kept.folder)
    with pytest.raises(No, match="already"):
        home.add(make("0.5.0"), "mine")
    if WINDOWS:  # there it would be the same folder
        with pytest.raises(No, match="already"):
            home.add(make("0.6.0"), "MINE")
    assert everything(kept.folder) == was


@pytest.mark.parametrize("name", ["../away", "..", ".new", "a/b", "a\\b", "a b", "mine.", "x" * 41, "ü", "0.4.1"])
def test_names_that_lead_elsewhere_or_mislead(home, make, name):
    with pytest.raises(No):
        home.add(make(), name)
    assert not home.root.exists()


def test_plain_numbers_are_for_what_was_committed(home, make):
    with pytest.raises(No, match="with changes"):
        home.add(make(changed=True))
    assert home.add(make("0.4.0-x", changed=True)).changed


def test_one_that_does_not_run_is_not_kept(home, make):
    with pytest.raises(No, match="no such thing as numpy"):
        home.add(make(game="raise SystemExit('no such thing as numpy')"))
    with pytest.raises(No, match="does not run here"):
        home.add(make("0.4.0-other", start=["python/not-there"]))
    assert os.listdir(home.kept) == []


def test_what_is_no_version(home, make, tmp_path):
    with pytest.raises(No, match="--folder"):
        home.add(tmp_path)
    with pytest.raises(No, match="another launcher"):
        home.add(make("a", contract=99))
    for number, wrong in enumerate(({"start": []}, {"start": [4]}, {"land": "7"}, {"release": None})):
        with pytest.raises(No, match="not complete"):
            home.add(make(f"w{number}", **wrong))
    broken = make("b")
    for text in ("[1]", "{", ""):
        (broken / "version.json").write_text(text, encoding="utf-8")
        with pytest.raises(No):
            home.add(broken)


def test_a_broken_one_is_told_of_and_the_others_stay(home, make):
    home.add(make(), "good")
    (home.kept / "bad").mkdir()
    assert names(home) == ["good"] and "bad" in home.broken()[0] and "bad" in panel.table(home)


def test_one_that_was_broken_off_is_not_there(home, make):
    half = home.kept / ".0.4.0.new"
    half.mkdir(parents=True)
    (half / "leftover").touch()
    assert names(home) == [] and home.broken() == []
    kept = home.add(make())
    assert not (kept.folder / "leftover").exists() and not half.exists()


def test_no_world_comes_along(home, make):
    source = make()
    (source / "world_saves").mkdir()
    (source / "world_saves" / "server.key").write_bytes(b"secret")
    (source / "deep" / "world_saves").mkdir()
    (source / "deep" / "world_saves" / "code.py").touch()
    kept = home.add(source)
    assert not (kept.folder / "world_saves").exists() and (kept.folder / "deep" / "world_saves" / "code.py").exists()
    assert (source / "world_saves" / "server.key").exists()


def test_a_home_inside_of_what_is_copied(make):
    source = make()
    with pytest.raises(No, match="inside"):
        Home(source / "home").add(source)


def test_forgetting_leaves_the_world(home, make):
    where = world(home)
    was = where.read_bytes()
    home.add(make(), "a")
    home.add(make("0.5.0"), "b")
    home.forget("a")
    assert os.listdir(home.kept) == ["b"] and where.read_bytes() == was
    for name in ("a", "../world_saves", "..", ".b.new", ""):
        with pytest.raises(No):
            home.forget(name)
    assert os.listdir(home.kept) == ["b"] and where.read_bytes() == was


def test_the_one_that_runs_is_not_forgotten(home, make):
    kept = home.add(make(), "Mine")
    beat = home.saves / "hosted" / "alive"
    beat.parent.mkdir(parents=True)
    beat.write_text('{"release": "Mine"}', encoding="utf-8")
    was = everything(kept.folder)
    with pytest.raises(No, match="running"):
        home.forget("Mine")
    assert everything(kept.folder) == was and "* runs now" in panel.table(home)
    os.utime(beat, (time.time() - 60,) * 2)  # it is long gone
    home.forget("Mine")
    assert names(home) == []


def test_an_old_alive_says_nothing(home):
    beat = home.saves / "hosted" / "alive"
    beat.parent.mkdir(parents=True)
    for text in ("", "[1]", "{"):
        beat.write_text(text, encoding="utf-8")
        assert home.running() == set()


@pytest.mark.skipif(not WINDOWS, reason="elsewhere a folder can go while somebody is in it")
def test_one_in_use_stays_whole(home, make):
    kept = home.add(make())
    was = everything(kept.folder)
    inside = subprocess.Popen([sys.executable, "-c", "print(flush=True); input()"], cwd=kept.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        assert inside.stdout and inside.stdout.readline()
        with pytest.raises(No, match="in use"):
            home.forget("0.4.0")
        assert everything(kept.folder) == was and names(home) == ["0.4.0"]
    finally:
        inside.communicate(b"\n", timeout=30)
    home.forget("0.4.0")
    assert names(home) == []


def test_a_world_somebody_left_in_there(home, make):
    kept = home.add(make())
    (kept.folder / "world_saves").mkdir()
    with pytest.raises(No, match="by hand"):
        home.forget("0.4.0")
    assert names(home) == ["0.4.0"]


def test_what_each_would_do_with_the_world(home, make):
    seven, eight = read(make()), read(make("0.5.0", land=8, save=2))
    assert home.meets(seven) == "there is no world yet"
    world(home, played=500)
    assert home.meets(seven) == "reads it" and home.meets(eight).startswith("begins a new one")
    world(home, land=8, save=2, played=100)
    assert home.meets(eight) == "reads it" and home.meets(seven).startswith("goes on with its own")
    where = world(home, save=2, folder="hosted")  # another one, played after that
    assert home.meets(seven).startswith("refuses it")
    where.write_bytes(b"not a world")
    assert home.meets(seven) == "nobody can read it"


def test_the_world_as_the_game_writes_it(home, make):
    """Our idea of a save against the game's own, while it is open and after."""
    me = read(make(land=GENERATOR_VERSION, save=SAVE))
    folder = home.saves / "hosted-survival"
    store = Store(2026, folder)
    try:
        assert home.world().where == stores._file(2026, folder) and home.meets(me) == "reads it"
        store._db.execute(f"PRAGMA user_version = {SAVE + 1}")
        store._db.commit()
        assert home.meets(me).startswith("refuses it")
    finally:
        store.close()
    was = sorted(os.listdir(folder))
    assert home.meets(me).startswith("refuses it") and sorted(os.listdir(folder)) == was


def test_a_game_says_it_lives(home):
    made, end = running()
    try:
        (home.saves / "hosted").mkdir(parents=True)
        hosts.beat(home.saves / "hosted", made, 0.0)
        assert home.running() == {called()}
    finally:
        end()


def test_as_commands(home, make, monkeypatch, capsys):
    def say(*words):
        monkeypatch.setattr(sys, "argv", ["launcher", "--home", str(home.root), *words])
        panel.main()
        return capsys.readouterr().out

    assert "no versions" in say("versions") and not home.root.exists()
    assert "0.4.0-x" in say("add", str(make()), "--as", "0.4.0-x")
    assert "0.4.0-x" in say("versions") and "gone" in say("forget", "0.4.0-x")
    with pytest.raises(SystemExit, match="There is no 0.4.0-x"):
        say("forget", "0.4.0-x")


def test_the_launcher_knows_nothing_of_the_game():
    """It has to outlive every one of them, so it runs with a bare Python."""
    asks = "import sys, launcher.__main__; print([each for each in sys.modules if each.split('.')[0] in ('world_base', 'engine_tools', 'numpy')])"
    assert subprocess.run([sys.executable, "-S", "-c", asks], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip() == "[]"


@pytest.fixture
def build(monkeypatch):
    about = importlib.util.spec_from_file_location("build", ROOT / "installer" / "build.py")
    made = importlib.util.module_from_spec(about)
    about.loader.exec_module(made)
    return made


def test_what_a_folder_is_called(build):
    assert build.named("", False) == RELEASE and build.named("0.4.0-mine", True) == "0.4.0-mine"
    for asked, changed in (("", True), (RELEASE, True), ("9.9.9", False), ("../x", False), ("x.", False)):
        with pytest.raises(SystemExit):
            build.named(asked, changed)


def test_a_folder_is_made_and_kept(build, home, monkeypatch, tmp_path):
    """All of it but the Python and the packages, which would have to be fetched: ours stands in for them."""
    monkeypatch.setattr(build, "OUT", tmp_path / "build")
    ours = tmp_path / "ours"
    real = subprocess.run

    def run(command, **how):
        return real([sys.executable if str(command[0]).startswith(str(tmp_path)) else command[0], *command[1:]], **how) if "compileall" not in command else None

    for each in ("put_python", "put_packages", "put_venv"):
        monkeypatch.setattr(build, each, lambda _: None)
    monkeypatch.setattr(build.subprocess, "run", run)
    build.make_folder("0.4.0-mine")
    monkeypatch.undo()
    folder = tmp_path / "build" / "lore-0.4.0-mine"
    shutil.copytree(folder, ours)
    told = json.loads((ours / "version.json").read_text(encoding="utf-8"))
    assert (told["release"], told["protocol"], told["land"], told["save"], told["contract"]) == (RELEASE, VERSION, GENERATOR_VERSION, SAVE, CONTRACT) and CONTRACT in CONTRACTS
    assert (ours / "world_base" / "release.py").exists() and not (ours / "world_base" / "tests").exists() and not list(ours.rglob("*.key"))
    (ours / "version.json").write_text(json.dumps(told | {"start": [sys.executable, *told["start"][1:]]}), encoding="utf-8")
    kept = home.add(ours)
    assert kept.name == called(kept.folder) == "0.4.0-mine" and not (kept.folder / "world_saves").exists() and not home.saves.exists()
    (folder / "world_saves").mkdir()
    monkeypatch.setattr(build, "OUT", tmp_path / "build")
    with pytest.raises(SystemExit, match="world_saves"):
        build.make_folder("0.4.0-mine")
