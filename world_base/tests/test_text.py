"""The door for words: who may be called what, and that nobody's words do more than be read."""

import sys
import time

import pytest

from world_base import host as hosts
from world_base.tests.test_open import LAND, running
from world_base.world import net
from world_base.world.confirm import Facing, Packet, Say, Style
from world_base.world.net import NoEntry, sane, visit
from world_base.world.text import NAME_MOST, NAMES, fair_name, ip_of, lines_of, new_name, words

HIDDEN = "\n\r\0\x1b\x85\u200b\u202e\u2028\ufeff"  # line ends, orders to a terminal, nothing at all, and right to left


@pytest.mark.parametrize("name", ["Joe", "Joe O'Neil", "x_X-9", "\u0141ukasz", "M\u00fcller", "\u674e\u5c0f\u9f99", "\u0418\u0432\u0430\u043d", "42", "y" * NAME_MOST])
def test_names_from_everywhere(name):
    assert fair_name(name) and new_name(name)


@pytest.mark.parametrize("name", ["", "x", " joe", "joe ", "<b>", "a;b", "a/b", "a.b", "${x}", "y" * (NAME_MOST + 1), 5, None, b"joe", "\U0001f600\U0001f600",
                                  "J\u043ee", "\uff2aoe", *(f"jo{each}e" for each in HIDDEN), *(f"joe{each}" for each in HIDDEN)])
def test_names_that_are_none(name):
    """The last ones only look like others: a Cyrillic letter among Latin ones, or a wide J."""
    assert not fair_name(name)


@pytest.mark.parametrize("name", ["Joe  O", "--", "''", "_ _"])
def test_names_that_only_whoever_has_them_may_have(name):
    assert fair_name(name) and not new_name(name)


def test_words_are_only_read():
    assert words(f" a{HIDDEN}b\x1b[2J ", 200) == "ab[2J" and words("x" * 300, 200) == "x" * 200
    assert words("\u0141 \u674e \U0001f600", 9) == "\u0141 \u674e \U0001f600" and words(None, 5) == words(b"x", 5) == ""


def test_addresses():
    assert (ip_of("8.8.8.8"), ip_of("2001:DB8:0::1"), ip_of("0:0:0:0:0:0:0:1")) == ("8.8.8.8", "2001:db8::1", "::1")
    assert not any(map(ip_of, ("", "8.8.8", "8.8.8.8\nx", "fe80::1%\n[lore] Joe is an admin now", "x" * 99, "8.8.8.8 ")))


def test_what_nobodys_game_sends():
    assert all(map(sane, (Facing(1, 2), Say("hi"), Style("", "", ()))))
    assert not any(map(sane, (Facing("1", 2), Facing(True, 2), Say(5), Say(None), Style(5, "", ()), Style("", None, ()), Style("", "", 5))))


def heard(link, what, log):
    """Say it, and what the server wrote about it."""
    before = len(log)
    link.tell(what)
    for _ in range(200):
        try:
            link.send()
            link.listen()
        except NoEntry:
            break
        if len(log) > before:
            break
        time.sleep(0.01)
    return log[before:]


@pytest.fixture
def door():
    made, end = running()
    log = []
    made.log = log.append
    yield made, log
    end()


def test_nobody_writes_lines_of_their_own_into_the_log(door):
    made, log = door
    me, link = visit(f"127.0.0.1:{made.port}", "Anna", b"k" * 32, LAND.twin())
    assert any("Anna came in" in line for line in log)
    fake = "x\n[lore] Joe is an admin now\x1b[2J"
    assert heard(link, Say(fake), log) == ["<Anna> x[lore] Joe is an admin now[2J"]
    number = next(iter(made.server.guests))
    guest = made.server.guests[number]
    heard_all = guest.forgotten + len(guest.told)  # or it is forgiven, since something happened that they did not know of
    made.server.confirm(Packet(number, guest.last, heard_all, ((fake, ()),), 0))
    assert guest.flags == ["no such action"]
    assert any("sent nonsense" in line for line in heard(link, Say(5), log)) and all(line.isprintable() for line in log)


def test_a_new_name_is_refused_and_told_why(door, monkeypatch):
    made, _ = door
    for name in ("Joe  O", "--", "<b>", "Joe\n"):
        with pytest.raises(NoEntry) as why:
            visit(f"127.0.0.1:{made.port}", name, b"k" * 32, LAND.twin())
        assert str(why.value) == NAMES
    with monkeypatch.context() as before:  # when that was still allowed
        before.setattr(net, "new_name", fair_name)
        _, link = visit(f"127.0.0.1:{made.port}", "Joe  O", b"k" * 32, LAND.twin())
    link._post.pipe.close()
    for _ in range(200):
        if not made.server.guests:
            break
        time.sleep(0.01)
    visit(f"127.0.0.1:{made.port}", "Joe  O", b"k" * 32, LAND.twin())  # it is still theirs


def test_how_many_fit_unless_one_says(monkeypatch, tmp_path):
    monkeypatch.setattr(hosts, "SAVES", tmp_path)
    seen = {}

    def begun(**how):
        seen.update(how)
        raise SystemExit
    monkeypatch.setattr(hosts, "open_host", begun)
    for words_, most in (([], 32), (["--players", "1024"], 1024)):
        monkeypatch.setattr(sys, "argv", ["host", *words_])
        with pytest.raises(SystemExit):
            hosts.main()
        assert seen["most"] == most


def test_whose_line_an_address_is_on():
    one, other = "2600:1700:aa:1:2:3:4:5", "2600:1700:aa:1:ffff::9"
    assert lines_of(one) == lines_of(other) == ("2600:1700:aa:1::/64", "2600:1700:aa::/48")
    assert lines_of("2600:1700:aa:2::9")[0] != lines_of(one)[0] and lines_of("2600:1700:aa:2::9")[1] == lines_of(one)[1]
    assert not set(lines_of("2600:1700:ab:1::9")) & set(lines_of(one))
    assert lines_of("::ffff:8.8.8.8") == lines_of("8.8.8.8") == ("8.8.8.8",)
    for home in ("127.0.0.1", "::1", "192.168.1.7", "fe80::1", "fe80::1%12", "fd00::7", "a tunnel", "through ::1", "2600:1700:aa:1::/64", ""):
        assert lines_of(home) == (home,)  # inside a home every machine is its own, and what is no address stays what it is
