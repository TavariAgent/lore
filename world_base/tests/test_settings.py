"""`server.properties`: what it may say, that a wrong line is found, and that nobody gets another server than they meant."""

import json
import os
import sys

import pytest

from world_base import host as hosts
from world_base import service
from world_base.settings import FILE, LIVE, USUAL, Settings, all_of, change, clash, from_flags, made_of, read, shown, take
from world_base.tests.test_open import LAND, running
from world_base.world.net import NoEntry, visit

MAIN = ["--survival", "--public", "loregame.online", "--web", "play.loregame.online", "--list", "--admin", "Joe"]  # how the main server was installed before there was a file


@pytest.fixture
def where(tmp_path):
    return tmp_path / FILE


@pytest.fixture
def saves(tmp_path, monkeypatch):
    monkeypatch.setattr(hosts, "SAVES", tmp_path)
    monkeypatch.setattr(service, "SAVES", tmp_path)
    monkeypatch.setattr(service, "KEPT", tmp_path / "service.json")
    monkeypatch.setattr(service, "_starter", lambda: tmp_path / "begin" / "it.cmd")
    return tmp_path


@pytest.fixture
def begin(saves, monkeypatch):
    """What a server would be opened with, without opening it."""
    def begun(*flags):
        seen = {}

        def open_host(**how):
            seen.update(how)
            raise InterruptedError
        monkeypatch.setattr(hosts, "open_host", open_host)
        monkeypatch.setattr(sys, "argv", ["host", *flags])
        with pytest.raises(InterruptedError):
            hosts.main()
        return seen
    return begun


def test_a_fresh_file_says_what_is_so_anyway(where):
    change(where, {})
    said, wrong = read(where)
    assert not wrong and made_of(said) == USUAL and list(said) == list(all_of(USUAL))
    assert os.listdir(where.parent) == [FILE]


def test_all_of_it_comes_back(where):
    all_ = Settings(9, ("Joe O'Neil", "\u0141ukasz"), "a = b # c", 0, True, True, False, True, "The Long Night", "\u674e \U0001f600", "play.example.com", False, True, True, 1, "::1", False, "C:\\a b\\servers.txt",
                    "run \"it\" --now=1", True)
    change(where, all_of(all_))
    assert read(where) == (all_of(all_), [])


def test_what_a_hand_may_write(where):
    where.write_bytes("\ufeff# mine\r\n\r\n  Players=64  \r\nSURVIVAL = True\r\npeaceful=off\r\nadmin = Joe ,  Ann\r\npassword =\r\nabout = one = two # three\r\nweb = https://Play.Example.com/".encode())
    assert read(where) == ({"players": 64, "survival": True, "peaceful": False, "admin": ("Joe", "Ann"), "password": "", "about": "one = two # three", "web": "play.example.com"}, [])


@pytest.mark.parametrize(("line", "says"), [
    ("players = many", "players wants a number from 1 to 100000, and not 'many'"), ("players = 0", "players wants"), ("players = 64 # friends", "players wants"), ("players = \u0666\u0664", "players wants"),
    ("players =", "and there is nothing"), ("player = 64", "Is it players?"), ("fly = yes", "no setting called fly"), ("peaceful = maybe", "peaceful wants yes or no"), ("survival", "neither"),
    ("= 5", "neither"), ("// remark", "neither"), ("admin = Joe,,Ann", "admin wants names"), ("admin = <b>", "admin wants names"), ("web = no name", "web wants a name like"), ("port = 70000", "port wants"),
    ("bind = here; rm", "bind wants"), ("about = a\x1b[2J", "about wants"), ("per-address = -1", "per-address wants"), ("survival = no", "survival is there already, in line 2")])
def test_a_wrong_line_is_found(where, line, says):
    where.write_text(f"# one\nsurvival = yes\n\n{line}\n", encoding="utf-8")
    said, wrong = read(where)
    assert len(wrong) == 1 and wrong[0].startswith("line 4: ") and says in wrong[0] and said == {"survival": True} and all(each.isprintable() for each in wrong)


def test_all_that_is_wrong_is_said_at_once(where):
    where.write_text("players = many\nport = 1\nfly = yes\n", encoding="utf-8")
    assert [each[:7] for each in read(where)[1]] == ["line 1:", "line 3:"]
    where.write_bytes("players = 5".encode("utf-16"))
    assert "UTF-8" in read(where)[1][0]
    where.write_text("password = a\x07b", encoding="utf-8")
    assert "a" + repr("\x07")[1:-1] not in read(where)[1][0]  # a password is not told to anybody


def test_what_does_not_go_together(where):
    assert not clash(USUAL) and clash(Settings(pia=True, bind="::1")) and clash(Settings(pia=True, web="play.example.com"))
    where.write_text("pia = yes\nweb = play.example.com", encoding="utf-8")
    assert len(read(where)[1]) == 1


@pytest.mark.parametrize("end", ["\n", "\r\n"])
def test_a_change_leaves_the_rest_alone(where, end):
    where.write_bytes(end.join(["# mine", "players = 5", "  # and this", "players = 6", "about = hi", ""]).encode())
    change(where, {"players": 64})
    assert where.read_bytes() == end.join(["# mine", "players = 64", "  # and this", "about = hi", ""]).encode()
    change(where, {"port": 5})
    assert where.read_bytes().startswith(end.join(["# mine", "players = 64", "  # and this", "about = hi", ""]).encode()) and read(where)[0]["port"] == 5


def test_what_can_not_stand_in_a_file(where):
    change(where, {})
    was = where.read_bytes()
    for said in ({"password": " x"}, {"about": "a\nplayers = 1"}, {"fly": "yes"}):
        with pytest.raises(ValueError):
            change(where, said)
        assert where.read_bytes() == was


@pytest.mark.skipif(sys.platform == "win32", reason="there it is up to the folder")
def test_nobody_else_reads_the_password(where):
    change(where, {"password": "moss"})
    assert where.stat().st_mode & 0o077 == 0


def test_flags_say_the_same_as_the_file():
    assert from_flags(MAIN) == {"survival": True, "public": "loregame.online", "web": "play.loregame.online", "list": True, "admin": ("Joe",)}
    assert from_flags(["--no-site", "--no-list", "--players=9", "--admin", "Joe", "--admin", "Ann"]) == {"site": False, "list": False, "players": 9, "admin": ("Joe", "Ann")}
    for wrong in (["--throwaway"], ["--players", "many"], ["--fly"], ["word"]):
        with pytest.raises(ValueError):
            from_flags(wrong)
    for name, value in all_of(USUAL).items():
        assert take(name, shown(value)) == value


def test_without_flags_the_file_counts(saves, begin):
    change(saves / FILE, {"players": 64, "survival": True, "web": "play.example.com"})
    seen = begin()
    assert seen["most"] == 64 and seen["survival"] and seen["bind"] == "127.0.0.1" and seen["keep"]
    assert begin("--by-file")["most"] == 64
    seen = begin("--by-file", "--players", "5", "--no-survival")  # a flag counts for more
    assert seen["most"] == 5 and not seen["survival"]
    seen = begin("--settings", "--port", "4499")
    assert seen["most"] == 64 and seen["port"] == 4499


@pytest.mark.parametrize("flags", [["--port", "4499"], ["--throwaway"], ["--admin", "Joe", "--survival"], ["--no-site"]])
def test_somebodys_test_is_not_the_main_server(saves, begin, flags):
    """The game itself starts one with flags too, for friends. Neither may come up with the name, the tunnel or the list of the main one."""
    change(saves / FILE, from_flags(MAIN) | {"players": 64, "password": "moss"})
    seen = begin(*flags)
    assert (seen["most"], seen["password"], seen["bind"]) == (32, "", "")


def test_a_wrong_file_starts_nothing(saves, monkeypatch, capsys):
    monkeypatch.setattr(hosts, "open_host", lambda **_: pytest.fail("it began"))
    (saves / FILE).write_text("players = many\nsurvive = yes\n", encoding="utf-8")
    for flags in ([], ["--check"], ["--by-file"], ["--by-file", "--check"]):
        monkeypatch.setattr(sys, "argv", ["host", *flags])
        with pytest.raises(SystemExit) as end:
            hosts.main()
        said = capsys.readouterr().err
        assert end.value.code == 2 and "line 1: " in said and "line 2: " in said and FILE in said


def test_to_check_makes_no_file(saves, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["host", "--by-file", "--check"])
    hosts.main()
    assert os.listdir(saves) == []


def test_reload(saves):
    made, end = running()
    try:
        where = saves / FILE
        change(where, {"port": made.port})
        now, _ = hosts.gather(where, {})
        now, said = hosts.again(made, where, {}, now)
        assert said == ["[lore] It is all as before"] and made.row().most == 32
        change(where, {"players": 1, "about": "hello", "password": "moss", "per-address": 9, "survival": True})
        now, said = hosts.again(made, where, {}, now)
        assert (made.row().most, made.row().about, made.row().locked, made.per_place) == (1, "hello", True, 9)
        assert "moss" not in "".join(said) and said[-1] == "[lore] From the next start: survival" and not now.survival
        with pytest.raises(NoEntry, match="password"):
            visit(f"127.0.0.1:{made.port}", "Anna", b"k" * 32, LAND.twin())
        visit(f"127.0.0.1:{made.port}", "Anna", b"k" * 32, LAND.twin(), password="moss")
        with pytest.raises(NoEntry, match="full"):
            visit(f"127.0.0.1:{made.port}", "Bob", b"q" * 32, LAND.twin(), password="moss")
        where.write_text("players = many", encoding="utf-8")
        same, said = hosts.again(made, where, {}, now)
        assert same == now and "Nothing is changed" in said[-1] and made.row().most == 1
        change(where, {"players": 7})
        hosts.again(made, where, {"players": 3}, now)
        assert made.row().most == 3  # what was a flag stays
        assert hosts.again(made, None, {}, now)[0] == now
    finally:
        end()


def test_what_was_installed_before_goes_into_the_file(saves, capsys):
    """The main server, as it is installed today."""
    (saves / "service.json").write_text(json.dumps(MAIN), encoding="utf-8")
    assert service._flags() == [] and read(saves / FILE) == (all_of(made_of(from_flags(MAIN))), [])
    assert json.loads((saves / "service.json.old").read_text(encoding="utf-8")) == MAIN and not (saves / "service.json").exists()
    assert service._flags() == [] and service.folder([]) == saves / "hosted-survival"


def test_what_can_not_go_in_stays_as_it_was(saves, capsys):
    (saves / "service.json").write_text('["--survival", "--throwaway"]', encoding="utf-8")
    assert service._flags() == ["--survival", "--throwaway"] and os.listdir(saves) == ["service.json"]
    assert "stay in" in capsys.readouterr().out


def test_nothing_is_installed(saves):
    for does in (service._flags, service.start, service.run):
        with pytest.raises(SystemExit, match="Nothing is installed"):
            does()


def test_install_and_set(saves, monkeypatch, capsys):
    monkeypatch.setattr(service.subprocess, "run", lambda *_, **__: None)

    def say(*what):
        monkeypatch.setattr(sys, "argv", ["service", *what])
        service.main()
        return capsys.readouterr().out

    said = say("install", *MAIN, "--password", "moss")
    assert "public = loregame.online" in said and "moss" not in said and (saves / "begin" / "it.cmd").exists()
    assert "at once with" in say("set", "players", "1024") and read(saves / FILE)[0]["players"] == 1024
    assert "moss" not in say("set", "password", "moss2") and "next start" in say("set", "public", "The", "Long", "Night")
    assert "about is nothing" in say("set", "about")
    was = (saves / FILE).read_bytes()
    for wrong in (("set", "players", "many"), ("set", "fly", "yes"), ("set",), ("install", "--throwaway"), ("install", "--players", "0")):
        with pytest.raises(SystemExit):
            say(*wrong)
        assert (saves / FILE).read_bytes() == was
    assert "players = 1024" in say("install")  # again, and it is all still there
    assert "can't start" in say("set", "pia", "yes")


def test_orders_go_to_the_one_that_runs(saves):
    """Whatever the file means by now."""
    change(saves / FILE, {"survival": True})
    assert service.running() is None
    (saves / "hosted").mkdir()
    (saves / "hosted" / "alive").touch()
    assert service.running() == saves / "hosted"


def test_what_can_change_at_once():
    assert LIVE == ("players", "password", "per-address", "about")
