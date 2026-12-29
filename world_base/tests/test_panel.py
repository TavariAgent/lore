"""The commands, the menu, and what is put on a computer. Nothing here may touch the real Startup folder, so APPDATA is another one in every test."""

import builtins
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from launcher import __main__ as commands
from launcher import doing, installed
from launcher.keeper import kept, load
from launcher.panel import panel
from launcher.versions import WINDOWS, Home, No
from launcher.worlds import all_kept
from world_base import settings
from world_base.tests.test_keeper import go, home, running, state, until, version  # noqa: F401
from world_base.tests.test_switch import mode, ran


@pytest.fixture(autouse=True)
def elsewhere(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "user")
    monkeypatch.setattr(installed.subprocess, "run", lambda *args, **how: subprocess.CompletedProcess(args, 0))


@pytest.fixture
def do(home, monkeypatch, capsys):
    def say(*words):
        monkeypatch.setattr(sys, "argv", ["lore-server", "--home", str(home.root), *words])
        capsys.readouterr()
        try:
            commands.main()
        except SystemExit as end:
            return f"{capsys.readouterr().out}{end.code if isinstance(end.code, str) else ''}!"
        return capsys.readouterr().out
    return say


def test_commands(home, go, do):
    go()
    until(lambda: state(home) == "running")
    version(home, "b", save=2)
    assert "b is running" in do("use", "b") and home.running() == {"b"}
    assert "--old-world" in do("back") and home.running() == {"b"}
    assert "a is running" in do("back", "--old-world") and ran(home) == ["a", "a"]
    assert "There is no c" in do("use", "c")
    table = do("versions").splitlines()
    assert table[1].startswith("*  a") and "now" in table[1] and table[2].startswith("   b") and "never" not in table[2]
    assert "is in" in do("backup")
    copy = all_kept(home)[0].folder.name
    assert copy in do("backups")
    assert "a is running" in do("restart") and ran(home) == ["a", "a", "a"]
    assert "a is running" in do("restore", copy) and ran(home) == ["a", "a", "a"]  # two from then, and the one that runs now
    assert "no copy called" in do("restore", "nothing") and "it goes nowhere" in do("stay").lower()
    mode(home, "b", "breaks")
    assert do("use", "b").endswith("!") and home.running() == {"a"}
    assert "a is running" in do("forget", "a") and "b is gone" in do("forget", "b")
    assert "is stopped" in do("stop") and not running(home)


def test_a_first_one_without_a_keeper(home, monkeypatch, do, go):
    """The keeper begins nothing by itself then."""
    seen = []
    monkeypatch.setattr(doing, "begin_keeper", lambda home, still=False: (seen.append(still), go()))
    version(home, "b")
    assert "b is running" in do("use", "b") and seen == [True] and home.record()["version"] == "b"


def test_the_menu(home, go, monkeypatch, capsys):
    def play(*answers):
        left = list(answers)
        monkeypatch.setattr(builtins, "input", lambda _="": left.pop(0))
        capsys.readouterr()
        panel(home)
        assert not left
        return capsys.readouterr().out
    go()
    until(lambda: state(home) == "running")
    version(home, "b")
    said = play("", "1", "no", "", "3", "use b", "yes", "", "3", "what", "", "9", "", "3", "use nothing", "", "7", "new", "", "6", "", "0")
    assert "a is running" in said and "b is running" in said and "no nothing" in said.lower() and home.running() == {"b"}
    assert "is stopped" in play("1", "yes", "", "0") and not running(home)
    assert "Start" in play("0") and "b is running" in play("1", "", "0")

    def closed(_=""):
        raise EOFError
    monkeypatch.setattr(builtins, "input", closed)
    panel(home)
    assert kept(home) and home.running() == {"b"}


def pretend(home, name="b"):
    there = home.root.parent / f"from-{name}"
    made = version(Home(there), name)
    folder = Path(made.folder if hasattr(made, "folder") else there / "versions" / name)
    (folder / "python" / "Lib" / "site-packages").mkdir(parents=True)
    (folder / "python" / "python.exe").write_text("")
    (folder / "python" / "Lib" / "site-packages" / "large").write_text("")
    return folder


def test_setting_up_beside_an_older_server(home, monkeypatch):
    before = installed.starter("lore-server")
    before.parent.mkdir(parents=True)
    before.write_text('cd /d "D:\\lore"')
    said = installed.set_up(home, pretend(home), "", False)
    assert "b is added" in said and home.named("b") and home.record() == {"called": "lore-server"}
    assert before.read_text() == 'cd /d "D:\\lore"'  # it still begins what it did
    assert (home.root / "launcher" / "launcher" / "keeper.py").exists() and not (home.root / "launcher" / "python" / "Lib" / "site-packages").exists()
    assert installed.begin_with_computer(home) and f'"{home.root}"' in before.read_text("utf-8")
    assert (home.root / f"startup.before{before.suffix}").read_text() == 'cd /d "D:\\lore"' and not installed.begin_with_computer(home)
    fork = Home(home.root.with_name(home.root.name + "-fork"))
    installed.set_up(fork, home.kept / "b", "my-fork", False)
    assert installed.begin_with_computer(fork) and installed.ours(fork, installed.starter("my-fork")) and not installed.ours(home, installed.starter("my-fork"))
    assert "still in" in installed.remove(home) and not before.exists() and installed.starter("my-fork").exists() and home.named("b")
    with pytest.raises(No):
        installed.remove(home)


def test_another_launcher_in_its_place(home):
    source = pretend(home)
    installed.set_up(home, source, "", False)
    (home.root / "launcher" / "from before").write_text("")
    with pytest.raises(No, match="leave"):
        installed.set_up(home, source, "", True)
    with pytest.raises(No, match="called lore-server already"):
        installed.set_up(home, source, "other", False)
    assert "kept already" in installed.set_up(home, source, "", False) and not (home.root / "launcher" / "from before").exists()


def test_only_a_home_that_was_set_up_begins_with_the_computer(home, go):
    go()
    until(lambda: state(home) == "running")
    version(home, "b")
    doing.go_to(home, "b")
    assert not installed.starter("lore-server").exists()
    home.note(called="lore-server")
    doing.go_to(home, "a")
    until(lambda: installed.starter("lore-server").exists())


def test_what_begins_it():
    home = Home(Path("D:/100% ours"))
    if WINDOWS:
        assert '"D:\\100%% ours\\launcher\\python\\pythonw.exe" -m launcher --home "D:\\100%% ours" keep' in installed.script(home, True)
    assert "KillMode=process" in installed.script(home, False)


def test_settings_by_themselves(tmp_path, capsys):
    file = tmp_path / "server.properties"
    settings.change(file, {"public": "Łódź", "web": "play.example.com", "list": True, "password": "secret", "port": 4477, "survival": True})
    settings.main([str(file), "players", "64"])
    settings.main([str(file)])
    said = capsys.readouterr().out
    assert "* players = 64" in said and "secret" not in said and "  bind = " in said
    with pytest.raises(SystemExit):
        settings.main([str(file), "players", "many"])
    settings.main([str(file), "--alone", "5000"])
    now, wrong = settings.read(file)
    assert not wrong and settings.made_of(now).said() == {"players": 64, "password": "secret", "survival": True, "port": 5000, "bind": "127.0.0.1"}


def test_the_state_says_how_it_went(home, go):
    go()
    until(lambda: state(home) == "running")
    version(home, "b")
    doing.go_to(home, "b")
    assert load(home.root / "state.json")["last"] == "It went to b" and "It went to b" in doing.status(home)
    assert json.loads((home.root / "launcher.json").read_text())["before"] == "a"


def test_one_command_for_all_of_it(home, monkeypatch, capsys):
    from world_base import service
    monkeypatch.setattr(service, "ROOT", pretend(home))
    service.with_versions(["--home", str(home.root), "--survival", "--port", "5001"])
    assert "b is added" in capsys.readouterr().out and settings.read(home.saves / "server.properties")[0]["port"] == 5001
    with pytest.raises(SystemExit, match="Nothing is set up"):
        service.with_versions(["--home", str(home.root), "--port", "many"])


def test_the_world_of_a_server_without_a_launcher(home, tmp_path, do):
    old = tmp_path / "lore" / "world_saves"
    (old / "hosted-survival").mkdir(parents=True)
    db = sqlite3.connect(old / "hosted-survival" / "world_2026_v7.db", isolation_level=None)
    db.execute("PRAGMA journal_mode = WAL")
    db.execute("CREATE TABLE ran (name)")
    db.execute("INSERT INTO ran VALUES ('people')")
    (old / "hosted-survival" / "server.key").write_text("ours")
    (old / "my own.key").write_text("not for a server")
    (old / "service.json").write_text('["--survival"]')
    (old / "hosted-survival" / "alive").write_text("{}")
    assert "Stop it first" in do("bring", str(old)) and not list(home.saves.iterdir())
    assert "rehearsal" in do("bring", str(old), "--while-it-runs")
    db.execute("INSERT INTO ran VALUES ('later')")
    (old / "hosted-survival" / "alive").unlink()
    if WINDOWS:
        assert "Stop it first" in do("bring", str(old))  # one without a heartbeat, but it has the world open
    db.close()
    before = {each: each.read_bytes() for each in old.rglob("*") if each.is_file()}
    assert "still in" in do("bring", str(old))
    with closing(sqlite3.connect(home.saves / "hosted-survival" / "world_2026_v7.db")) as here:
        assert here.execute("SELECT name FROM ran").fetchall() == [("people",), ("later",)]
    assert (home.saves / "hosted-survival" / "server.key").read_text() == "ours" and not (home.saves / "my own.key").exists()
    assert before[old / "service.json"] == (old / "service.json").read_bytes() and len(all_kept(home)) == 1
    assert "no world of a server" in do("bring", str(tmp_path))
    home.note(version="a")
    assert "Take another home" in do("bring", str(old))


def test_flags_of_before(tmp_path):
    (tmp_path / "service.json").write_text('["--survival", "--public", "loregame.online", "--admin", "Joe"]')
    settings.main([str(tmp_path / "server.properties"), "--flags", str(tmp_path / "service.json")])
    assert settings.made_of(settings.read(tmp_path / "server.properties")[0]).said() == {"survival": True, "public": "loregame.online", "admin": ("Joe",)}
