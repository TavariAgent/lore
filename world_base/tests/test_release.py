"""What whoever looks after a server may count on, whichever release runs: where its world is, that it lives, and what it is called."""

import json
import os
import sqlite3
import subprocess
import sys
import time
import tomllib
import urllib.request
from contextlib import closing
from pathlib import Path

import pytest

from world_base import host as hosts
from world_base import service
from world_base.release import RELEASE, called, page_of
from world_base.tests.test_open import LAND, running
from world_base.world import store as stores
from world_base.world.confirm import Say
from world_base.world.net import visit
from world_base.world.store import SAVE, Store, TooNew, saves_at
from world_base.world.web import Site

ROOT = Path(hosts.__file__).parents[1]
SEED = hosts.SEED


def number(where):
    with closing(sqlite3.connect(where)) as db:
        return db.execute("PRAGMA user_version").fetchone()[0]


def renumber(where, to):
    with closing(sqlite3.connect(where)) as db:
        db.execute(f"PRAGMA user_version = {to}")


def test_worlds_are_beside_the_game_or_where_one_says(tmp_path):
    assert saves_at("") == ROOT / "world_saves" and saves_at(str(tmp_path)) == tmp_path
    assert saves_at("somewhere").is_absolute()  # whoever changes folder later still finds it


def test_a_world_says_how_it_was_written(tmp_path):
    Store(SEED, tmp_path).close()
    where = stores._file(SEED, tmp_path)
    assert number(where) == SAVE
    renumber(where, 0)  # from before there were numbers
    Store(SEED, tmp_path).close()
    assert number(where) == SAVE


def test_a_world_of_a_newer_release_is_left_alone(tmp_path):
    Store(SEED, tmp_path).close()
    where = stores._file(SEED, tmp_path)
    renumber(where, SAVE + 1)
    was = where.read_bytes()
    with pytest.raises(TooNew, match="newer release"):
        Store(SEED, tmp_path)
    assert where.read_bytes() == was
    where.rename(tmp_path / "away.db")  # nobody holds it open


def test_a_host_says_so_and_ends(tmp_path, monkeypatch):
    monkeypatch.setattr(hosts, "SAVES", tmp_path)
    Store(SEED, tmp_path / "hosted").close()
    renumber(stores._file(SEED, tmp_path / "hosted"), SAVE + 1)
    monkeypatch.setattr(sys, "argv", ["host", "--port", "0"])
    with pytest.raises(SystemExit, match="newer release"):
        hosts.main()


def test_the_release_is_the_one_in_the_project():
    assert tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"] == RELEASE


@pytest.mark.parametrize(("text", "name"), [
    ('{"name": "0.4.0-mine"}', "0.4.0-mine"), ('{"name": "../../x"}', RELEASE), ('{"name": "<b>"}', RELEASE), ('{"name": 4}', RELEASE), ('{"name": ""}', RELEASE),
    ("[1]", RELEASE), ("null", RELEASE), ("no json", RELEASE), (None, RELEASE)])
def test_a_kept_copy_has_a_name_of_its_own(tmp_path, text, name):
    if text is not None:
        (tmp_path / "version.json").write_text(text, encoding="utf-8")
    assert called(tmp_path) == name


def test_the_installer_is_the_one_that_fits(tmp_path):
    assert (page_of("0.3.3"), page_of("0.4.0-mine"), page_of("next")) == ("tag/v0.3.3", "latest", "latest")
    site = Site()
    site.front("play.example.com", tmp_path, installer=page_of("0.3.3"))
    page = site.pages["/home/"].body
    assert b'"https://github.com/TavariAgent/lore/releases/tag/v0.3.3"' in page and b"{{" not in page


def test_flags_are_checked_and_nothing_is_begun(monkeypatch, capsys):
    monkeypatch.setattr(hosts, "open_host", lambda *_, **__: pytest.fail("it began"))
    monkeypatch.setattr(sys, "argv", ["host", "--survival", "--web", "play.example.com", "--players", "9", "--check"])
    hosts.main()
    assert called() in capsys.readouterr().out
    for wrong in (["--from-the-future"], ["--players", "many"], ["--web", "no name"]):
        monkeypatch.setattr(sys, "argv", ["host", *wrong, "--check"])
        with pytest.raises(SystemExit) as end:
            hosts.main()
        assert end.value.code == 2


def test_a_beat_is_whole_and_waits_for_nobody(tmp_path):
    made, end = running()
    try:
        hosts.beat(tmp_path, made, 5.0)
        told = json.loads((tmp_path / "alive").read_text(encoding="utf-8"))
        assert (told["release"], told["pid"], told["port"], told["since"], told["players"], told["most"]) == (called(), os.getpid(), made.port, 5, 0, 4)
        with (tmp_path / "alive").open("rb"):  # on Windows nobody can put another in its place now
            hosts.beat(tmp_path, made, 6.0)
        hosts.beat(tmp_path, made, 7.0)
        assert json.loads((tmp_path / "alive").read_text(encoding="utf-8"))["since"] == 7
        hosts.beat(tmp_path / "nowhere", made, 8.0)
    finally:
        end()


def test_a_service_begins_with_the_same_world_again(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "SAVES", tmp_path)
    monkeypatch.delenv("LORE_SAVES", raising=False)
    assert not any("LORE_SAVES" in service.script("python", windows) for windows in (True, False))
    monkeypatch.setenv("LORE_SAVES", str(tmp_path))
    lines = service.script("pythonw.exe", windows=True).split("\r\n")
    assert lines[1].startswith("cd /d") and lines[2] == f'set "LORE_SAVES={tmp_path}"' and lines[3].startswith("start")  # the uninstaller reads the second
    assert f'Environment="LORE_SAVES={tmp_path}"\n' in service.script("python3", windows=False)


def test_a_server_without_a_window(tmp_path):
    """All of it in a process of its own, as it runs for real: its world elsewhere, its log in a file, and people from anywhere."""
    beside, log = tmp_path / "hosted-survival", tmp_path / "server.log"
    env = {name: what for name, what in os.environ.items() if name not in ("PYTHONUTF8", "PYTHONIOENCODING")} | {"LORE_SAVES": str(tmp_path)}

    def alive():
        try:
            return json.loads((beside / "alive").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def wait(what, most=60.0):
        end = time.monotonic() + most
        while not (got := what()) and time.monotonic() < end and runs.poll() is None:
            time.sleep(0.05)
        assert got, log.read_text(encoding="utf-8")[-900:]
        return got

    with log.open("wb") as said:
        runs = subprocess.Popen([sys.executable, "-u", "-m", "world_base.host", "--by-file", "--survival", "--bind", "127.0.0.1", "--port", "0"], cwd=ROOT, env=env,
                                stdin=subprocess.DEVNULL, stdout=said, stderr=said)
        try:
            told = wait(alive)
            assert told["release"] == called() and told["pid"] > 0 and told["players"] == 0  # not always the one we began: in a venv on Windows that only begins another
            with urllib.request.urlopen(f"http://127.0.0.1:{told['port']}/status.json", timeout=10) as answer:
                assert json.loads(answer.read())["release"] == called()
            _, link = visit(f"127.0.0.1:{told['port']}", "\u0141ukasz", b"k" * 32, LAND.twin())
            link.tell(Say("hello \U0001f600"))

            def heard():
                link.send()
                assert link.listen()
                return "hello \U0001f600" in log.read_text(encoding="utf-8") and (alive() or {}).get("players") == 1

            wait(heard)
            (beside / "orders.txt").write_bytes("stop\r\n".encode("utf-16"))  # as an older PowerShell writes it. It is not understood, and must not make it deaf
            wait(lambda: not (beside / "orders.txt").exists())
            (beside / "orders.txt").write_text("stop\n", encoding="utf-8")
            assert runs.wait(30) == 0
        finally:
            runs.kill()
            runs.wait()
    assert "\u0141ukasz came in" in log.read_text(encoding="utf-8") and not (beside / "alive").exists()
    assert stores._file(SEED, beside).exists() and number(stores._file(SEED, beside)) == SAVE
