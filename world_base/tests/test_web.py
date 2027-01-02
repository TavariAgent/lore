"""Browsers at the same door: pages, WebSockets, and who is who behind a tunnel."""

import json
import random
import re
import socket
import threading
import time
from dataclasses import replace

import pytest

from world_base.tests.test_open import LAND, come, running, until
from world_base.world import lists, net, web
from world_base.world.actions import walk
from world_base.world.lists import LISTED, REFUSED, Directory, Here, Heard, Row, clean, look, public, talk, web_name
from world_base.world.net import NoEntry, visit
from world_base.world.text import lines_of
from world_base.world.web import Odd, Question, Site, Talk, accept, question, who


@pytest.fixture
def host(tmp_path):
    (tmp_path / "index.html").write_text("<p>hello</p>")
    (tmp_path / "secret.key").write_text("no")
    made, end = running()
    made.site = Site(tmp_path)
    made.about = replace(made.about, name="Home")
    yield made
    end()


def ask(host, text, wait=3):
    with socket.create_connection(("127.0.0.1", host.port)) as wire:
        wire.settimeout(wait)
        wire.sendall(text if isinstance(text, bytes) else text.replace("\n", "\r\n").encode())
        got = b""
        while data := wire.recv(65536):
            got += data
    return got


UP = "Upgrade: websocket\nConnection: Upgrade\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\nSec-WebSocket-Version: 13\n"


def test_the_answer_from_the_standard():
    assert accept("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


def test_pages_and_nothing_else(host):
    got = ask(host, "GET /?x=1 HTTP/1.1\nHost: localhost\n\n")
    assert got.startswith(b"HTTP/1.1 200") and got.endswith(b"<p>hello</p>") and b"Content-Security-Policy" in got
    mark = got.split(b"ETag: ")[1].split(b"\r\n")[0].decode()
    assert ask(host, f"GET / HTTP/1.1\nHost: localhost\nIf-None-Match: {mark}\n\n").startswith(b"HTTP/1.1 304")
    assert not ask(host, "HEAD / HTTP/1.1\nHost: localhost\n\n").endswith(b"hello</p>")
    for path in ("/secret.key", "/../world_base/host.py", "/%2e%2e/x", "//etc/passwd", "/world_saves/my.key", "\\..\\x"):
        assert ask(host, f"GET {path} HTTP/1.1\nHost: localhost\n\n").startswith(b"HTTP/1.1 404")
    news = json.loads(ask(host, "GET /status.json HTTP/1.1\nHost: localhost\n\n").split(b"\r\n\r\n")[1])
    assert news["name"] == "Home" and news["players"] == 0 and news["key"] == host._ours.public.hex()


def test_the_first_page_is_for_those_who_only_heard_of_it(host, tmp_path):
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / "index.html").write_text('<a href="{{play}}">go</a>')
    (tmp_path / "seen").mkdir()
    (tmp_path / "seen" / "one.jpg").write_bytes(b"a picture")
    (tmp_path / "seen" / "two.txt").write_text("no")
    host.site = Site(tmp_path)
    host.site.front("play.example.com", tmp_path / "seen")

    def at(place, path="/"):
        return ask(host, f"GET {path} HTTP/1.1\nHost: {place}\n\n").split(b"\r\n\r\n")[1]

    for place in ("example.com", "WWW.example.com"):
        assert at(place) == at(place, "/index.html") == b'<a href="https://play.example.com/">go</a>'
    for place in ("play.example.com", "localhost", "example.com.evil.net", "com"):
        assert at(place) == b"<p>hello</p>" and at(place, "/home/") == at("example.com")
    assert at("example.com", "/pictures/one.jpg") == b"a picture" and b"nothing" in at("example.com", "/pictures/two.txt")
    host.site.front("example.com", tmp_path / "seen")  # with nothing above it but com
    assert not host.site.fronts


def test_what_the_first_page_asks_for_is_there():
    site = Site()
    site.front("play.example.com")
    page = site.pages["/home/"].body.decode()
    wanted = set(re.findall(r'(?:src|href|url)[=(]"(/[^"]*)"', page))
    assert len(wanted) > 8 and wanted <= set(site.pages) and "{{" not in page
    lands = re.findall(r'<img [^>]*data-land="([^"]+)"[^>]*alt="[^"]{20,}"', page)
    assert len(lands) == len(set(lands)) == len([each for each in wanted if each.startswith("/pictures/train-")]) == 5  # the train, land by land
    script = site.pages["/home/home.js"].body.decode()
    names = set(re.findall(r'getElementById\("([^"]+)"\)', script))
    assert "players online" in script and {"count", "now", "so-far", "stops"} <= names <= set(re.findall(r'id="([^"]+)"', page))


def test_a_question_that_comes_while_we_look(host):
    """It arrives after the server has looked once, and before it would look again."""
    class Late:
        def __init__(self, *said):
            self.said, self.sent = list(said), b""

        def recv(self, most):
            if not self.said or (data := self.said.pop(0)) is None:
                raise BlockingIOError
            return data

        def send(self, data):
            self.sent += data
            return len(data)

        def close(self):
            pass

    for said in ((None, b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n"), (b"GE", None, b"T / HTTP/1.1\r\nHost: loc", None, b"alhost\r\n\r\n"), (b"HEAD", None, b" / HTTP/1.1\r\nHost: localhost\r\n\r\n")):
        wire, now = Late(*said), time.monotonic()
        each = net.Visitor(net.Pipe(wire, 1 << 16), "127.0.0.1", now, now)
        for _ in range(5):
            host._hear(each, now)
        each.pipe.flush()
        assert wire.sent.startswith(b"HTTP/1.1 200")


def test_one_plays_from_the_web_and_one_from_a_desktop(host):
    """The same world, the same rules, and neither can tell."""
    me, link = come(host, "Anna")
    you, other = visit(f"ws://127.0.0.1:{host.port}", "Bob", b"b" * 32, LAND.twin())
    assert other._post.pipe.web and not link._post.pipe.web

    def on():
        for who, line in ((me, link), (you, other)):
            walk(who, 40, 0, 0, False, False, False, False)
            line.listen()

    assert until(lambda: (on(), link.known and other.known and link.confirmed > 20 and other.confirmed > 20)[1])
    assert [each.name for each in link.known.values()] == ["Bob"] and [each.name for each in other.known.values()] == ["Anna"]
    other.tell(net.Say("from the web"))
    assert until(lambda: (on(), link.said)[1]) and link.said[-1].text == "from the web"
    assert link.refused == other.refused == 0


def test_who_comes_through_a_tunnel_is_not_the_one_at_home():
    def asked(**heads):
        return Question("GET", "/play", {name.replace("_", "-"): what for name, what in heads.items()})

    assert who(asked(host="localhost:4477"), "127.0.0.1") == "127.0.0.1"
    assert who(asked(host="[::1]:4477"), "::1") == "::1"
    assert who(asked(host="play.example.com", cf_connecting_ip="9.9.9.9"), "127.0.0.1") == "9.9.9.9"
    assert who(asked(host="localhost", x_forwarded_for="1.1.1.1, 8.8.8.8"), "127.0.0.1") == "8.8.8.8"  # the last one is what the tunnel itself wrote
    assert who(asked(host="play.example.com"), "127.0.0.1") not in web.HERE  # a tunnel that says nothing
    assert who(asked(host="localhost", cf_connecting_ip="1.1.1.1\n[lore] Joe\x1b[2J"), "127.0.0.1") == "a tunnel"  # or nonsense
    assert who(asked(host="localhost", cf_connecting_ip="0:0:0:0:0:0:0:1"), "127.0.0.1") not in web.HERE
    assert who(asked(host="localhost", cf_connecting_ip="127.0.0.1"), "127.0.0.1") not in web.HERE
    assert who(asked(cf_connecting_ip="1.1.1.1"), "9.9.9.9") == "9.9.9.9"  # whoever comes straight here may write what they like


def through(host, name, address):
    """Join like somebody whom a tunnel brings."""
    door = socket.create_server(("127.0.0.1", 0))

    def pass_on(one, other):
        try:
            while data := one.recv(65536):
                other.sendall(data)
        except OSError:
            pass
        try:
            other.shutdown(socket.SHUT_WR)  # as real ones do. To close it at once would throw away what is still on its way, and with it why somebody was refused
        except OSError:
            pass

    def tunnel():
        one, _ = door.accept()
        other = socket.create_connection(("127.0.0.1", host.port))
        head = b""
        while b"\r\n\r\n" not in head:
            head += one.recv(4096)
        other.sendall(head.replace(b"\r\n", f"\r\nCF-Connecting-IP: {address}\r\n".encode(), 1).replace(b"Host: 127.0.0.1", b"Host: play.example.com"))
        for pair in ((one, other), (other, one)):
            threading.Thread(target=pass_on, args=pair, daemon=True).start()

    threading.Thread(target=tunnel, daemon=True).start()
    return visit(f"ws://127.0.0.1:{door.getsockname()[1]}", name, name.encode().ljust(32), LAND.twin())


def test_limits_and_bans_hold_behind_a_tunnel(host):
    with pytest.raises(NoEntry, match="kept for whoever runs"):
        through(host, "Joe", "9.9.9.9")  # an admin's name, and they are not at this machine
    through(host, "Anna", "9.9.9.9")
    assert until(lambda: any(each.place == "9.9.9.9" for each in host.visitors))
    assert host.kick("Anna", ban=True) and "9.9.9.9" in host.banned and "127.0.0.1" not in host.banned
    with pytest.raises(NoEntry):
        through(host, "Bob", "9.9.9.9")
    through(host, "Bob", "9.9.9.8")


def test_one_ipv6_line_is_one_address(host, monkeypatch):
    """Whoever has one has more addresses than anybody could count, so limits and bans hold for all of them together."""
    monkeypatch.setattr(net, "NEW_NAMES", 2)
    names = iter(f"Guest{n}" for n in range(99))

    def comes(address):
        link = through(host, next(names), address)
        assert until(lambda: any(each.place == address for each in host.visitors))  # the whole of it is what the log and the lists are told
        here.append(link)

    here = []  # whoever is not held on to has left as soon as Python tidies up
    comes("2600:1700:aa:1::1")
    comes("2600:1700:aa:1::2")
    with pytest.raises(NoEntry, match="new names"):
        comes("2600:1700:aa:1:9:9:9:9")
    comes("2600:1700:aa:2::1")  # next door
    host.per_place = 3
    assert not host._crowded(lines_of("2600:1700:aa:1::7"))
    host.per_place = 2
    assert host._crowded(lines_of("2600:1700:aa:1::7")) and not host._crowded(lines_of("2600:1700:aa:2::7"))
    host.per_place = 6
    last = next(each.name for each in host.visitors if each.place == "2600:1700:aa:1::2")
    assert host.kick(last, ban=True) and "2600:1700:aa:1::/64" in host.banned
    with pytest.raises(NoEntry):
        through(host, "Bob", "2600:1700:aa:1:5::5")
    comes("2600:1700:aa:2::3")
    assert host.unban("2600:1700:aa:1::77") and "2600:1700:aa:1::/64" not in host.banned


def test_many_lines_of_one_owner_are_not_without_end(host, monkeypatch):
    """Some get thousands of such lines at once. Together those may do as much as a few."""
    monkeypatch.setattr(net, "NEW_NAMES", 1)
    tries = [host._all_too_often(host._began, lines_of("2600:1700:aa:0::1"), net.NEW_NAMES, 86400.0) for _ in range(50)]
    assert tries == [False] + [True] * 49  # one alone does not use up what its neighbours may do
    for n in range(1, net.WIDER):
        assert not host._all_too_often(host._began, lines_of(f"2600:1700:aa:{n:x}::1"), net.NEW_NAMES, 86400.0)
    assert host._all_too_often(host._began, lines_of("2600:1700:aa:ff::1"), net.NEW_NAMES, 86400.0)
    assert not host._all_too_often(host._began, lines_of("2600:1700:bb:1::1"), net.NEW_NAMES, 86400.0)


def test_a_page_of_somebody_else_cannot_play_here(host):
    """Some page in a browser on this machine tries to come in as somebody at home."""
    assert ask(host, f"GET /play HTTP/1.1\nHost: localhost:{host.port}\nOrigin: https://evil.example\n{UP}\n") == b""
    with socket.create_connection(("127.0.0.1", host.port)) as wire:
        wire.sendall(f"GET /play HTTP/1.1\nHost: localhost:{host.port}\nOrigin: http://localhost:{host.port}\n{UP}\n".replace("\n", "\r\n").encode())
        assert wire.recv(100).startswith(b"HTTP/1.1 101")


def test_frames_come_through_in_any_pieces():
    dice = random.Random(3)
    one, other = Talk(True, 1 << 20), Talk(False, 1 << 20)
    said = [dice.randbytes(size) for size in (0, 1, 125, 126, 127, 65535, 65536, 70001)]
    for frm, to in ((one, other), (other, one)):
        line, got = b"".join(frm.wrap(each) for each in said), b""
        while line:
            cut = dice.randrange(1, 9000)
            got += to.take(line[:cut])
            line = line[cut:]
        assert got == b"".join(said)
    assert other.take(one.wrap(b"are you there", 9)) == b"" and one.take(bytes(other.reply)) == b""  # and is answered
    other.reply.clear()
    other.take(one.wrap(b"\x03\xe8", 8))
    assert other.over and other.reply


@pytest.mark.parametrize("bad", [b"\x82\x01x", b"\xf2\x80abcd", b"\x83\x80abcd", b"\x82\xff" + b"\x7f" * 8, b"\x89\xfe\x01\x00", b"\x09\x80abcd"])
def test_frames_that_are_none(bad):
    with pytest.raises(Odd):
        Talk(False, 1 << 16).take(bad)


def test_questions_that_are_none():
    assert question(bytearray(b"GET / HTTP/1.1\r\nHost: a")) is None
    for bad in (b"GET /\r\n\r\n", b"GET / HTTP/2\r\n\r\n", b"GET / HTTP/1.1\r\nno colon\r\n\r\n", b"GET / HTTP/1.1\r\nHost: a\r\nhost: b\r\n\r\n", b"GET " + b"x" * 20000):
        with pytest.raises(Odd):
            question(bytearray(bad))


def test_noise_on_the_web_does_no_harm(host):
    dice = random.Random(9)
    _, link = come(host)
    good = f"GET /play HTTP/1.1\r\nHost: localhost\r\n{UP}\r\n".replace("\r", "").replace("\n", "\r\n").encode()
    for _ in range(120):
        with socket.create_connection(("127.0.0.1", host.port)) as wire:
            wire.sendall(good[: dice.randrange(4, len(good) + 1)] + dice.randbytes(dice.randrange(300)))
    assert until(lambda: len(host.visitors) == 1)
    assert not any("Error" in each for each in host.said), host.said
    assert not link._post.pipe.shut


def test_names_on_the_web():
    assert all(map(web_name, ("wss://play.example.com", "wss://a-b.example.co")))
    assert not any(map(web_name, ("wss://localhost", "wss://play.example.com/x", "wss://1.2.3.4", "wss://a..b", "wss://-a.example.com", "ws://play.example.com", "wss://x@y.com", "wss://play.example.com:99")))
    assert public("wss://play.example.com") and lists.split("wss://play.example.com/") == ("wss://play.example.com", 443)
    row = Row("x", "", "", 1, "", "", 0, 1, True, True, False, True)
    assert clean(row, "wss://play.example.com", 443).address == "wss://play.example.com"


def test_a_list_that_must_not_show_where_it_is(host):
    """It opens no connection to anybody: it passes on what they say of themselves, and the address they called from."""
    host.list = Directory(unseen=True, anywhere=True, finder=lambda *_: pytest.fail("it went to look"))
    mine = Row("Far\x1b", "", "", 1, "ab", "v", 3, 9, True, True, False, True)
    assert talk("127.0.0.1", host.port, Here(5555), Heard)[0].state == REFUSED
    assert talk("127.0.0.1", host.port, Here(5555, mine), Heard)[0].state == LISTED
    assert talk("127.0.0.1", host.port, Here(80, replace(mine, name="Web", address="wss://far.example.com")), Heard)[0].state == LISTED
    rows = look("127.0.0.1", host.port)[0]
    assert {(row.name, row.address, row.port) for row in rows[1:]} == {("Far", "127.0.0.1", 5555), ("Web", "wss://far.example.com", 443)}
    assert not host.list._threads
    assert host.list.hear(80, "9.9.9.9", replace(mine, address="wss://far.example.com")).state == REFUSED  # that name is taken
    assert host.list.hear(80, "9.9.9.9", replace(mine, address="wss://evil/../x")).state == LISTED and host.list.rows()[0].address != "wss://evil/../x"


def test_what_browsers_are_given_is_ours():
    """Nothing bought, nothing secret, and the same game that runs here."""
    import io
    import zipfile
    from pathlib import Path

    root, site = Path(web.__file__).parents[2], Site()
    site.pack(root)
    with zipfile.ZipFile(io.BytesIO(site.pages["/lore.zip"].body)) as packed:
        names = packed.namelist()
        assert packed.read("world_base/world/net.py") == (root / "world_base/world/net.py").read_bytes()
    assert "world_base/view/shaders.py" in names and {"world_assets/world_textures/sheets/outdoors.jpg", "world_assets/world_textures/sheets/outdoors_height.png"} <= set(names)
    assert [each for each in names if each.startswith("engine_tools")] == [web.TIDY]
    assert not any("hoakit" in each or "saves" in each or each.endswith((".key", ".db", ".bin")) or "/tests/" in each for each in names)
    assert {"/", "/index.html", "/boot.js", "/worker.js", "/vendor/moderngl.whl"} <= site.pages.keys()


def test_a_browser_can_clean_up_without_threads(tmp_path):
    """What is sent of Type Sister works alone: the package round it would begin threads, and a page has none."""
    import subprocess
    import sys
    import zipfile
    from pathlib import Path

    site = Site()
    site.pack(Path(web.__file__).parents[2])
    (tmp_path / "lore.zip").write_bytes(site.pages["/lore.zip"].body)
    with zipfile.ZipFile(tmp_path / "lore.zip") as packed:
        packed.extractall(tmp_path / "page")
    code = """
import gc, sys, threading
def never(self): raise RuntimeError("can't start new thread")
threading.Thread.start = never
sys.path.insert(0, "page")
from engine_tools.type_sis.cleanup import cleanup
class Thing: pass
tidy, thing, gone = cleanup(), Thing(), []
tidy.watch(thing, lambda: gone.append(1), pool="T")
tidy.turn("T"); assert not gone
del thing
for _ in range(3): tidy._sweep_at = 0.0; tidy.turn("T")
assert gone == [1]
tidy.settle(); assert not gc.isenabled()
tidy.made_cap = 0; tidy._sweep_at = 0.0; tidy.turn("I"); tidy.turn("T"); assert tidy.tally.collections == 1  # as in a frame
tidy.unsettle(); assert gc.isenabled() and "engine_tools.type_sis.pools" not in sys.modules
print("clean")
"""
    done = subprocess.run([sys.executable, "-I", "-c", code.replace('"page"', repr(str(tmp_path / "page")))], capture_output=True, check=False, cwd=tmp_path)
    assert done.stdout.strip() == b"clean", done.stderr.decode()[-900:]


def test_the_page_knows_a_card_from_a_processor():
    """As browsers name them. What the page looks for reads the same in Python."""
    import re
    from pathlib import Path

    page = (Path(web.__file__).parents[2] / "site" / "boot.js").read_text(encoding="utf-8")
    soft, card = (re.compile(re.search(rf"^const {name} = /(.+)/i?;", page, re.MULTILINE)[1], flags) for name, flags in (("SOFT", re.IGNORECASE), ("CARD", 0)))
    for slow in ("ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)", "llvmpipe, or similar", "llvmpipe (LLVM 20.1.2, 256 bits)",
                 "ANGLE (Mesa, llvmpipe (LLVM 17.0.6, 256 bits), OpenGL 4.5)", "ANGLE (Microsoft, Microsoft Basic Render Driver (0x0000008C) Direct3D11 vs_5_0 ps_5_0, D3D11)", "Apple Software Renderer"):
        assert soft.search(slow), slow
    for whole, name in (("ANGLE (NVIDIA, NVIDIA GeForce RTX 4070 SUPER (0x00002783) Direct3D11 vs_5_0 ps_5_0, D3D11)", "NVIDIA GeForce RTX 4070 SUPER"),
                        ("ANGLE (NVIDIA Corporation, NVIDIA GeForce GTX 1060 6GB/PCIe/SSE2, OpenGL 4.5.0)", "NVIDIA GeForce GTX 1060 6GB"),
                        ("ANGLE (AMD, AMD Ryzen 5 7600 6-Core Processor (radeonsi, raphael_mendocino, LLVM 20.1.2), OpenGL 4.6)", "AMD Ryzen 5 7600 6-Core Processor"),
                        ("ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0, D3D11)", "Intel(R) UHD Graphics 630"),
                        ("ANGLE (Apple, ANGLE Metal Renderer: Apple M2, Unspecified Version)", "Apple M2"), ("NVIDIA GeForce GTX 980, or similar", "NVIDIA GeForce GTX 980"), ("Apple GPU", "Apple GPU")):
        assert not soft.search(whole) and card.match(whole)[1] == name


def test_a_service_says_how_it_begins(tmp_path, monkeypatch, capsys):
    from world_base import service

    assert "start \"\" /b" in service.script("pythonw.exe", windows=True) and "ExecStart=python3" in service.script("python3", windows=False)
    monkeypatch.setattr(service, "KEPT", tmp_path / "service.json")
    monkeypatch.setattr(service, "SAVES", tmp_path)
    monkeypatch.setattr(service, "_starter", lambda: tmp_path / "begin" / "it.cmd")
    monkeypatch.setattr(service.subprocess, "run", lambda *_, **__: None)
    service.install(["--survival", "--public", "The Long Night"])
    assert (tmp_path / "begin" / "it.cmd").exists() and service._flags() == [] and "public = The Long Night" in (tmp_path / "server.properties").read_text(encoding="utf-8")
    with pytest.raises(SystemExit):
        service.order("who")  # it does not run
    service.remove()
    assert not (tmp_path / "begin" / "it.cmd").exists()


def test_jobs_can_be_sent_to_a_worker():
    """It has a Python of its own, and nothing there that draws."""
    import pickle
    import subprocess
    import sys

    from world_base.tests.test_confirm import HOME, LAND
    from world_base.world import caves, field, fog, plots, stream
    from world_base.world.surface import I64

    assert I64 is not None
    wide = caves.LATTICE * caves.PATCH << caves.QUAD_BITS
    adit = LAND.field.caves.nearest_mine(*HOME)
    mine = adit[0] // wide, adit[1] // wide
    jobs = [(fog.standing, (2026, 5, 6)), (stream._made, (2026, stream.np.array([[0, HOME[0] >> 17, HOME[1] >> 17]]), None)),
            (field._build, (1, 2026, LAND.field.caves, (HOME[0] >> 14, HOME[1] >> 14), {}, {}, frozenset())), (caves._find, (LAND.field.caves, mine)),
            *((plots.find, (LAND, (below, adit[0] >> 17, adit[1] >> 17))) for below in (False, True))]
    code = """
import pickle, sys
for each in ("moderngl", "glfw", "PIL", "miniaudio", "cryptography"):
    sys.modules[each] = None
jobs = pickle.loads(sys.stdin.buffer.read())
made = [pickle.dumps(job(*given)) for job, given in jobs]
for each in made[-3:]:
    print(each.hex())
print(len(made))
"""
    done = subprocess.run([sys.executable, "-c", code], input=pickle.dumps(jobs), capture_output=True, check=False)
    lines = done.stdout.split()
    assert lines and lines[-1] == b"6", done.stderr.decode()[-900:]
    (at, patch), *grown = (pickle.loads(bytes.fromhex(line.decode())) for line in lines[-4:-1])
    ours = LAND.field.caves.patch(*mine)
    assert at == mine and patch.adit == ours.adit is not None and patch.props == ours.props and patch.lodes == ours.lodes
    assert all((getattr(patch, name) == getattr(ours, name)).all() for name in ("x", "y", "z", "radius", "mouths"))
    for (what, theirs), (_, given) in zip(grown, jobs[-2:], strict=True):
        same = plots.find(*given)[1]
        assert what == given[1] and theirs.plants == same.plants and (theirs.rows == same.rows).all() and len(same.rows) and theirs.rows.flags.writeable


def test_the_page_sends_jobs_and_takes_back_what_nobody_wants(monkeypatch):
    """The part of it that is Python. `Lore` does what site/boot.js does with them."""
    import importlib
    import pickle
    import sys
    from functools import partial
    from types import ModuleType, SimpleNamespace

    class There:  # as Pyodide hands over what belongs to the page
        def __init__(self, what):
            self.what = what

        def to_py(self):
            return self.what

    class Lore:
        hands, ready = 3, True

        def __init__(self):
            self.waiting, self.made = [], []

        def give(self, who, number, job):
            self.waiting.append((who, number, job))

        def waive(self, number):
            self.waiting = [each for each in self.waiting if each[1] != number]

        def spare(self, who):
            at = None if self.ready else next((each for each in self.waiting if each[0] == who), None)
            if at is None:
                return None
            self.waiting.remove(at)
            return There([*at[1:]])

        def done(self, who):
            mine, self.made = [each[1:] for each in self.made if each[0] == who], [each for each in self.made if each[0] != who]
            return There([[number, memoryview(data)] for number, data in mine])

    lore, js, ffi = Lore(), ModuleType("js"), ModuleType("pyodide.ffi")
    js.lore, ffi.to_js = lore, bytes
    for name, module in (("js", js), ("pyodide", ModuleType("pyodide")), ("pyodide.ffi", ffi)):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.delitem(sys.modules, "world_base.browser.elsewhere", raising=False)
    elsewhere = importlib.import_module("world_base.browser.elsewhere")
    monkeypatch.delitem(sys.modules, "world_base.browser.elsewhere")
    trees, land, here = elsewhere.Elsewhere("grow"), elsewhere.Elsewhere("generate"), elsewhere.Elsewhere("path")
    wanted = SimpleNamespace(first=True, second=True)
    trees.submit(partial(divmod, 7, 2), lambda: wanted.first)
    trees.submit(partial(divmod, 8, 3), lambda: wanted.second)
    land.submit(partial(divmod, 9, 4))
    here.submit(partial(divmod, 5, 5))
    assert [each[1] for each in lore.waiting] == [1, 2, 3] and here.drain() == [(1, 0)] and trees.drain() == []
    who, number, job = lore.waiting.pop(0)  # a worker begins the first, and then nobody wants either
    wanted.first = wanted.second = False
    assert trees.drain() == [] and [each[1] for each in lore.waiting] == [3]
    lore.made.append((who, number, elsewhere.work(job)))
    assert trees.drain() == [(3, 1)] and land.drain() == [] and not trees._doubtful  # what was begun still comes, and whoever asked knows what to do with it
    lore.ready = False
    assert land.drain() == [(2, 1)] and not lore.waiting  # there is no worker: we do it
    assert pickle.loads(elsewhere.work(pickle.dumps(partial(divmod, 1, 0))))[0] is False
