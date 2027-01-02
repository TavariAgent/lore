"""The same door for browsers: HTTP and WebSocket, on the port that players use.

A frame of ours begins with its length, and never with the letters `GET `. So one look at the first bytes says who is there. A browser that asks for a page gets
it, from a short list of files that were read when the server began (`Site`). One that asks for a WebSocket gets that, and from then on it is a player like any other:
WebSocket carries our bytes, and `net.py` never notices.

It also lets a server stand behind something that only passes on web traffic, Cloudflare Tunnel for one. Everybody then comes from this very machine, and who
they are stands in a header. That is believed only if it comes from here (`who`).
"""

import base64
import hmac
import io
import json
import socket
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha1
from pathlib import Path
from secrets import token_bytes
from typing import Any, Final

from .text import ip_of

_MAGIC: Final = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"  # from RFC 6455: it says "yes, I do know what a WebSocket is"
HEAD_MOST: Final = 16 * 1024  # bytes of a question
HERE: Final = ("127.0.0.1", "::1")
HOSTS: Final = ("localhost", "127.0.0.1", "[::1]")
SITE: Final = Path(__file__).parents[2] / "site"
TIDY: Final = "engine_tools/type_sis/cleanup.py"  # without the package round it, which begins threads
PICTURES: Final = Path(__file__).parents[2] / "documents" / "pictures"
_KINDS: Final = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".zip": "application/zip",
                 ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".json": "application/json", ".txt": "text/plain; charset=utf-8",
                 ".whl": "application/octet-stream", ".wasm": "application/wasm", ".ico": "image/x-icon", ".woff2": "font/woff2"}
_CDN: Final = "https://cdn.jsdelivr.net"  # where Python for browsers comes from
_ALWAYS: Final = "".join(f"{name}: {what}\r\n" for name, what in (
    ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"), ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Content-Security-Policy", f"default-src 'self'; script-src 'self' 'wasm-unsafe-eval' 'unsafe-eval' {_CDN}; connect-src 'self' ws: wss: {_CDN}; "
                                "img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")))


class Odd(ValueError):
    """That is no HTTP, or no WebSocket."""


@dataclass(frozen=True, slots=True)
class Question:
    verb: str
    path: str
    heads: dict[str, str]  # by their names in small letters

    @property
    def upgrades(self) -> bool:
        return self.heads.get("upgrade", "").lower() == "websocket"


def begins(data: bytes | bytearray) -> bool:
    return data[:4] == b"GET " or data[:5] == b"HEAD "


def question(data: bytearray) -> Question | None:
    """The first whole question in there, which is taken out. Nothing while there is more to come."""
    end = data.find(b"\r\n\r\n")
    if end < 0:
        if len(data) > HEAD_MOST:
            raise Odd("a question without an end")
        return None
    if end > HEAD_MOST:
        raise Odd("a question too long")
    first, *rest = bytes(data[:end]).decode("latin-1").split("\r\n")
    del data[: end + 4]
    parts = first.split(" ")
    if len(parts) != 3 or not parts[2].startswith("HTTP/1."):
        raise Odd("not HTTP")
    heads: dict[str, str] = {}
    for line in rest:
        name, colon, what = line.partition(":")
        if not colon or name.lower() in heads and name.lower() in ("host", "origin", "cf-connecting-ip", "sec-websocket-key"):
            raise Odd("a head that is none")  # or one of those that must not be there twice
        heads[name.lower()] = what.strip()
    return Question(parts[0], parts[1].partition("?")[0], heads)


def who(asked: Question, place: str) -> str:
    """Whose question it is. Someone who came through a tunnel must never pass for somebody at this machine: that one may do more than others."""
    if place not in HERE:
        return place
    behind = asked.heads.get("cf-connecting-ip") or asked.heads.get("x-forwarded-for", "").rpartition(",")[2].strip()
    if behind:
        behind = ip_of(behind)  # in the one usual way, so that nobody at home can be written differently
        return "through " + behind if behind in HERE else behind or "a tunnel"  # one that says nonsense says nothing
    host = asked.heads.get("host", "").lower()
    return place if (host if host.endswith("]") else host.rpartition(":")[0] or host) in HOSTS else "a tunnel"


def answer(status: str, body: bytes = b"", kind: str = "text/plain; charset=utf-8", *more: str, bare: bool = False) -> bytes:
    heads = "".join(f"{line}\r\n" for line in more)
    return f"HTTP/1.1 {status}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n{heads}{_ALWAYS}\r\n".encode() + (b"" if bare else body)


def accept(key: str) -> str:
    return base64.b64encode(sha1(key.encode() + _MAGIC).digest()).decode()


def welcome(asked: Question) -> bytes:
    """Yes to a WebSocket. Raises `Odd` if it should not be one."""
    key, origin = asked.heads.get("sec-websocket-key", ""), asked.heads.get("origin")
    if len(key) != 24 or asked.heads.get("sec-websocket-version") != "13":
        raise Odd("not a WebSocket we know")
    if origin is not None and origin.partition("://")[2].lower() != asked.heads.get("host", "").lower():
        raise Odd("a page of somebody else")  # which some browser here has open, and which has no business with us
    return f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {accept(key)}\r\n\r\n".encode()


@dataclass(slots=True)
class Talk:
    """The frames of a WebSocket, off and on. Ours have their own lengths inside, so where one of these ends says nothing."""

    masks: bool  # players have to, servers must not
    most: int
    reply: bytearray = field(default_factory=bytearray)  # what has to go back by itself
    over: bool = False
    _in: bytearray = field(default_factory=bytearray)

    def wrap(self, data: bytes, kind: int = 2) -> bytes:
        size, mask = len(data), 0x80 if self.masks else 0
        head = bytes((0x80 | kind, mask | size)) if size < 126 else bytes((0x80 | kind, mask | 126)) + size.to_bytes(2, "big") if size < 65536 else (
            bytes((0x80 | kind, mask | 127)) + size.to_bytes(8, "big"))
        if not self.masks:
            return head + data
        key = token_bytes(4)
        return head + key + _masked(data, key)

    def take(self, data: bytes) -> bytes:
        """What was in there."""
        self._in += data
        out = bytearray()
        while len(self._in) >= 2 and not self.over:
            first, second = self._in[0], self._in[1]
            size, at = second & 127, 2
            if size > 125:
                wide = 2 if size == 126 else 8
                if len(self._in) < 2 + wide:
                    break
                size, at = int.from_bytes(self._in[2 : 2 + wide], "big"), 2 + wide
            kind, masked = first & 15, bool(second & 128)
            if first & 0x70 or masked == self.masks or size > self.most or kind not in (0, 2, 8, 9, 10) or kind > 7 and (size > 125 or not first & 128):
                raise Odd("a frame that is none")
            if len(self._in) < at + 4 * masked + size:
                break
            key = bytes(self._in[at : at + 4]) if masked else b""
            at += len(key)
            body = bytes(self._in[at : at + size])
            del self._in[: at + size]
            body = _masked(body, key) if masked else body
            if kind < 3:
                out += body
            elif kind == 9:
                self.reply += self.wrap(body, 10)
            elif kind == 8:
                self.over = True
                self.reply += self.wrap(body[:2], 8)
        return bytes(out)


def _masked(data: bytes, key: bytes) -> bytes:
    long = len(data)
    return (int.from_bytes(data, "little") ^ int.from_bytes((key * (long // 4 + 1))[:long], "little")).to_bytes(long, "little")


# The pages.


@dataclass(frozen=True, slots=True)
class Page:
    body: bytes
    kind: str
    mark: str  # changes with it


class Site:
    """The files that are shown, and no others. They are read once, so no question can lead anywhere else."""

    def __init__(self, folder: Path = SITE) -> None:
        self.pages: dict[str, Page] = {}
        self.rivers: Callable[[str, bool], bytes | None] = lambda _file, _plays: None  # a country of them by the name of its file (waters.py)
        self.fronts: frozenset[str] = frozenset()  # names that lead to the first page, and not to the game
        for each in sorted(folder.rglob("*")) if folder.is_dir() else ():
            if each.is_file() and each.suffix in _KINDS and not each.is_symlink():
                self.put("/" + each.relative_to(folder).as_posix(), each.read_bytes(), each.suffix)
        if "/index.html" in self.pages:
            self.pages["/"] = self.pages["/index.html"]

    def front(self, name: str = "", pictures: Path = PICTURES, installer: str = "latest") -> None:
        """The page that says what this is, for people who have only heard of it. It is at `/home/`. If the game is at play.example.com, then example.com and
        www.example.com show it too, once the tunnel brings those here. `installer` is the page of the release that runs here: with another one, nobody could join."""
        for each in sorted(pictures.glob("*.jpg")):
            if not each.is_symlink():
                self.put("/pictures/" + each.name, each.read_bytes(), ".jpg")
        if page := self.pages.get("/home/index.html"):
            self.put("/home/index.html", page.body.replace(b"{{play}}", f"https://{name}/".encode() if name else b"/").replace(b"{{installer}}", installer.encode()), ".html")
            self.pages["/home"] = self.pages["/home/"] = self.pages["/home/index.html"]
            above = name.lower().partition(".")[2]
            self.fronts = frozenset((above, "www." + above)) if "." in above else frozenset()

    def pack(self, root: Path) -> None:
        """The game itself, as this server has it: so a browser is never a release behind. Nothing goes in but our own rules, our own pictures and the map.
        Of Type Sister only what needs no threads goes along."""
        whole = io.BytesIO()
        with zipfile.ZipFile(whole, "w", zipfile.ZIP_DEFLATED) as packed:
            for folder, kinds in (("world_base", (".py",)), ("world_assets/world_textures", (".png", ".jpg")), ("world_assets/world_maps", (".png", ".json"))):
                for each in sorted((root / folder).rglob("*")):
                    name = each.relative_to(root).as_posix()
                    if each.suffix in kinds and not each.is_symlink() and "/tests/" not in name:
                        packed.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), each.read_bytes(), zipfile.ZIP_DEFLATED)  # the same game is the same file
            packed.writestr(zipfile.ZipInfo(TIDY, (1980, 1, 1, 0, 0, 0)), (root / TIDY).read_bytes(), zipfile.ZIP_DEFLATED)
        self.put("/lore.zip", whole.getvalue(), ".zip")

    def put(self, path: str, body: bytes, suffix: str) -> None:
        self.pages[path] = Page(body, _KINDS[suffix], '"' + sha1(body).hexdigest()[:20] + '"')

    def tell(self, asked: Question, news: dict[str, Any], plays: bool = False) -> bytes:
        """`plays`: whoever asks is in the game as well."""
        bare = asked.verb == "HEAD"
        if asked.path == "/status.json":
            return answer("200 OK", json.dumps(news).encode(), _KINDS[".json"], "Cache-Control: no-store", bare=bare)
        if asked.path.startswith("/rivers/") and (held := self.rivers(asked.path.removeprefix("/rivers/"), plays)) is not None:
            if not held:
                return answer("202 Accepted", b"", _KINDS[".json"], "Cache-Control: no-store", bare=bare)  # ask again soon
            return answer("200 OK", held, _KINDS[".whl"], "Cache-Control: max-age=31536000, immutable", bare=bare)  # its name says which release it is of
        first = asked.path in ("/", "/index.html") and asked.heads.get("host", "").lower() in self.fronts
        page = self.pages.get("/home/" if first else asked.path)
        if page is None:
            return answer("404 Not Found", b"There is nothing here.", bare=bare)
        fresh = "Cache-Control: no-cache", f"ETag: {page.mark}"  # keep it, but ask whether it is still the same
        if hmac.compare_digest(asked.heads.get("if-none-match", "").removeprefix("W/").encode(), page.mark.encode()):
            return f"HTTP/1.1 304 Not Modified\r\nConnection: close\r\n{fresh[0]}\r\n{fresh[1]}\r\n\r\n".encode()
        return answer("200 OK", page.body, page.kind, *fresh, bare=bare)


# And from the other side: a player on a desktop, to a server that is behind the web.


class Safe:
    """A line under TLS, that says it has nothing yet in the same words as any other."""

    def __init__(self, wire: socket.socket) -> None:
        wire.setblocking(False)
        wire.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._wire = wire

    def send(self, data: bytes, /) -> int:
        import ssl
        try:
            return self._wire.send(data)
        except (ssl.SSLWantReadError, ssl.SSLWantWriteError) as why:
            raise BlockingIOError from why

    def recv(self, most: int, /) -> bytes:
        import ssl
        try:
            return self._wire.recv(most)
        except (ssl.SSLWantReadError, ssl.SSLWantWriteError) as why:
            raise BlockingIOError from why

    def close(self) -> None:
        self._wire.close()


def _dial(host: str, port: int, waits: float) -> socket.socket:
    """By the older kind of address first: that is the one by which others can reach a home, if it goes on a list."""
    last: OSError = ConnectionError("no such place")
    for family, kind, proto, _, where in sorted(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM), key=lambda each: each[0] != socket.AF_INET)[:4]:
        wire = socket.socket(family, kind, proto)
        wire.settimeout(waits)
        try:
            wire.connect(where)
            return wire
        except OSError as why:
            wire.close()
            last = why
    raise last


def reach(address: str, waits: float) -> tuple[socket.socket, bytes, bool]:
    """Open a WebSocket to `wss://place` or `ws://place:port`. Gives the line, what has come after the greeting, and whether it is TLS."""
    kind, _, place = address.partition("://")
    host, colon, port = place.rstrip("/").partition(":")
    safe = kind == "wss"
    wire = _dial(host, int(port) if colon else 443 if safe else 80, waits)
    try:
        if safe:
            import ssl  # not there in a browser, which does this itself
            wire = ssl.create_default_context().wrap_socket(wire, server_hostname=host)
        key = base64.b64encode(token_bytes(16)).decode()
        wire.sendall(f"GET /play HTTP/1.1\r\nHost: {place.rstrip('/')}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                     "Sec-WebSocket-Version: 13\r\nUser-Agent: lore\r\n\r\n".encode())
        got = bytearray()
        while b"\r\n\r\n" not in got:
            data = wire.recv(4096)
            if not data or len(got) > HEAD_MOST:
                raise ConnectionError("it is no server of this game")
            got += data
        head, _, rest = bytes(got).partition(b"\r\n\r\n")
        first, *lines = head.decode("latin-1").split("\r\n")
        heads = {name.lower(): what.strip() for name, _, what in (line.partition(":") for line in lines)}
        if first.split(" ")[1:2] != ["101"] or heads.get("sec-websocket-accept") != accept(key):
            raise ConnectionError(f"it answers {first[9:60]}")
    except BaseException:
        wire.close()
        raise
    return wire, rest, safe
