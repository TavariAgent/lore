"""Finding a server: lists of them, kept by servers.

Any server can keep a list for others (`--list`). A host who wants to be found tells it, once a minute, no more than "I am here, on this port" (`Here`). The list then goes
and looks for itself: it calls back at the address that came from, and asks what anybody may ask of any server (`Ask`). What it hears there is what it passes on. So

- nobody can put somebody else's address on a list, or say something about a server that the server would not say itself,
- what cannot be reached from outside is never shown, and its host is told so,
- and whoever moves is found again within a minute, without anyone writing anything down.

A player's game asks a list the same `Ask`, and gets the server itself first and then everyone on its list. Where the lists are stands in `servers.txt`: an address on each
line, or an https address of another such text, for lists that move (`known`).

None of it is secret, so none of it is locked. What it says is only ever shown, and `clean` sees to it that it can be.
"""

import ipaddress
import queue
import re
import socket
import threading
import time
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Final

from .store import SAVES

OURS: Final = Path(__file__).parents[2] / "servers.txt"  # comes with the game
MINE: Final = SAVES / "servers.txt"  # and what a player added
EVERY: Final = 60.0  # seconds between one "I am here" and the next, and between two looks at one server
STALE: Final = 200.0  # after so long without a word it is off the list
MOST: Final = 300  # servers on a list
PER_PLACE: Final = 8  # from one address
LARGEST: Final = 256 * 1024  # bytes of an answer
WAITS: Final = 5.0  # seconds for one
TEXT_MOST: Final = 20_000  # bytes of a servers.txt


@dataclass(frozen=True, slots=True)
class Row:
    """A server, as it speaks of itself."""

    name: str
    about: str
    address: str  # empty from a server about itself: it cannot know how one got there
    port: int
    key: str  # its public key, by which one knows it again: see safe.py
    version: str
    players: int
    most: int
    survival: bool
    pvp: bool
    locked: bool  # it asks for a password
    lists: bool  # it keeps a list


@dataclass(frozen=True, slots=True)
class Ask:
    """Who are you, and who else do you know?"""


@dataclass(frozen=True, slots=True)
class Listing:
    rows: tuple[Row, ...]  # the one that was asked, and then its list


@dataclass(frozen=True, slots=True)
class Here:
    """Put me on your list. The rest you may ask me, and this is what I would say."""

    port: int
    row: "Row | None" = None


@dataclass(frozen=True, slots=True)
class Heard:
    """What became of that."""

    state: int  # one of these:
    address: str  # and where it came from, which a host behind something does not know
    why: str = ""


LOOKING, LISTED, UNREACHED, REFUSED = range(4)


def words(what: object, most: int) -> str:
    return "".join(letter for letter in what if letter.isprintable()).strip()[:most] if isinstance(what, str) else ""


def clean(row: object, address: str = "", port: int = 0) -> Row | None:
    """The same with nothing in it that could not be shown, or nothing if it is none. Whoever looked says where that was."""
    if not isinstance(row, Row) or any(type(each) is not int or not 0 <= each < 1 << 20 for each in (row.port, row.players, row.most)):
        return None
    port, address = port or row.port, address or words(row.address, 80)
    if not 0 < port < 65536 or any(letter in address.removeprefix("wss://") for letter in " /@"):
        return None
    return Row(words(row.name, 32) or "A server without a name", words(row.about, 120), address, port, words(row.key, 64), words(row.version, 40), row.players, row.most,
               row.survival is True, row.pvp is True, row.locked is True, row.lists is True)


def talk(address: str, port: int, what: object, kind: type, waits: float = WAITS) -> tuple[Any, float]:
    """Ask one thing, get one answer, and how many seconds it took. Raises `OSError` or `ValueError` where there is none."""
    from .net import connect  # which knows how to write these things down
    began = time.monotonic()
    pipe = connect(address if "://" in address else f"{address}:{port}", waits, LARGEST)
    took = time.monotonic() - began  # one way there and one back
    try:
        pipe.send(what)
        while time.monotonic() - began < waits:
            pipe.flush()
            for each in pipe.read(frozenset((Row, Listing, Heard))):
                if isinstance(each, kind):
                    return each, took
                raise ValueError("it answers something else")
            if pipe.shut:
                break
            time.sleep(0.01)
        raise TimeoutError("no answer")
    finally:
        pipe.close()


def look(address: str, port: int) -> tuple[list[Row], float]:
    """Everything a server says when it is asked: itself, its list, and how far away it is."""
    said: Listing
    said, took = talk(address, port, Ask(), Listing)
    if type(said.rows) is not tuple:
        raise ValueError("that is no list")
    itself = clean(said.rows[0], address, port) if said.rows else None
    if itself is None:
        raise ValueError("it does not say who it is")
    at_home = inside(address)  # a list out there has no business sending us round our own home
    return [itself, *(row for each in said.rows[1 : MOST + 1] if (row := clean(each)) is not None and row.address and (at_home or not inside(row.address)))], took


def web_name(address: str) -> bool:
    """Does it stand behind the web, by a name of its own? Then browsers can play there too."""
    return re.fullmatch(r"wss://(?=.{4,80}$)([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]", address) is not None


def leads_out(address: str) -> bool:
    """Does that name stand for somewhere out there, and not for something in our own home?"""
    try:
        found = socket.getaddrinfo(address.removeprefix("wss://"), 443, type=socket.SOCK_STREAM)
    except OSError:
        return False
    return bool(found) and all(public(str(each[4][0])) for each in found)


def public(address: str) -> bool:
    """Can anyone out there get to this address?"""
    if web_name(address):
        return True
    try:
        return ipaddress.ip_address(address).is_global
    except ValueError:
        return False


def inside(address: str) -> bool:
    """Is it one that only means something in this home, or this VPN?"""
    try:
        return not ipaddress.ip_address(address).is_global
    except ValueError:
        return address.lower() == "localhost"


@dataclass(slots=True)
class _Known:
    heard: float
    place: str  # they said it from
    looked: float = 0.0
    state: int = LOOKING
    row: Row | None = None


@dataclass(slots=True)
class Directory:
    """A list, as the server that keeps it has it. Looking takes long, so a thread does that."""

    shunned: set[str] = field(default_factory=set[str])  # addresses that are never on it
    unseen: bool = False  # nobody may learn where we are, so we go and look at nothing, and pass on what we are told
    anywhere: bool = False  # addresses inside a home or a VPN are welcome too
    finder: Callable[[str, int], tuple[list[Row], float]] = look
    _known: dict[tuple[str, int], _Known] = field(default_factory=lambda: dict[tuple[str, int], _Known]())
    _todo: "queue.Queue[tuple[str, int] | None]" = field(default_factory=lambda: queue.Queue[tuple[str, int] | None](64))
    _done: "queue.Queue[tuple[tuple[str, int], Row | None]]" = field(default_factory=lambda: queue.Queue[tuple[tuple[str, int], Row | None]]())
    _threads: list[threading.Thread] = field(default_factory=list[threading.Thread])

    def hear(self, port: object, place: str, said: Row | None = None) -> Heard:
        """Somebody says they are here."""
        now = time.monotonic()
        if type(port) is not int or not 0 < port < 65536:
            return Heard(REFUSED, place, "that is no port")
        if place in self.shunned:
            return Heard(REFUSED, place, "whoever keeps this list has taken you off it")
        if not (self.anywhere or public(place)):
            return Heard(REFUSED, place, "nobody outside could reach that address")
        named = isinstance(said, Row) and isinstance(said.address, str) and web_name(said.address)  # pyright: ignore[reportUnnecessaryIsInstance]  # off the wire
        where = (said.address, 443) if named and said else (place, port)
        if where[0] in self.shunned:
            return Heard(REFUSED, place, "whoever keeps this list has taken you off it")
        row = clean(said, *where) if self.unseen else None
        if self.unseen and row is None:
            return Heard(REFUSED, place, "that does not say who you are")
        known = self._known.get(where)
        if known is None:
            if len(self._known) >= MOST and (dead := next((each for each, one in self._known.items() if one.state == UNREACHED), None)):
                del self._known[dead]  # whoever can be reached goes before whoever cannot
            if len(self._known) >= MOST or sum(each.place == place for each in self._known.values()) >= PER_PLACE:
                return Heard(REFUSED, place, "there is no more room")
            known = self._known[where] = _Known(now, place)
        elif known.place != place and known.state == LISTED and self.unseen:
            return Heard(REFUSED, place, "somebody else is on the list by that name")
        known.heard = now
        if row:
            known.state, known.row = LISTED, replace(row, lists=False)
        return Heard(known.state, place)

    def step(self) -> None:
        """Take in what the threads found, forget who went, and have the others looked at. Never waits."""
        now = time.monotonic()
        while not self._done.empty():
            where, row = self._done.get()
            known = self._known.get(where)
            if known is not None:
                known.state, known.row = (LISTED, replace(row, lists=False)) if row else (UNREACHED, None)
        for where, known in list(self._known.items()):
            if now - known.heard > STALE or where[0] in self.shunned:
                del self._known[where]
            elif not self.unseen and (now - known.looked > EVERY or not known.looked):
                try:
                    self._todo.put_nowait(where)
                except queue.Full:
                    break
                known.looked = now
        if self._known and not self._threads and not self.unseen:
            self._threads = [threading.Thread(target=self._look, daemon=True, name="list") for _ in range(16)]  # some wait long for nothing
            for each in self._threads:
                each.start()

    def _look(self) -> None:
        while (where := self._todo.get()) is not None:
            try:
                if where[0].startswith("wss://") and not (self.anywhere or leads_out(where[0])):
                    raise ValueError("that leads nowhere")
                rows, _ = self.finder(*where)
                self._done.put((where, rows[0]))
            except (OSError, ValueError):
                self._done.put((where, None))

    def rows(self) -> tuple[Row, ...]:
        return tuple(sorted((known.row for known in self._known.values() if known.row), key=lambda row: (-row.players, row.name)))

    def shun(self, address: str, off: bool = True) -> None:
        (self.shunned.add if off else self.shunned.discard)(address)

    def close(self) -> None:
        for _ in self._threads:
            try:
                self._todo.put_nowait(None)
            except queue.Full:
                break


# Where the lists are.


def lines(text: str) -> list[str]:
    return [line for each in text.splitlines() if (line := each.partition("#")[0].strip())]


def split(address: str) -> tuple[str, int]:
    """`place` or `place:port`. What is behind the web keeps its whole name."""
    from .net import PORT
    if address.startswith("wss://"):
        return address.rstrip("/"), 443
    place, colon, port = address.rpartition(":") if address.count(":") == 1 else (address, "", "")
    if colon and not (port.isdecimal() and 0 < int(port) < 65536):
        raise ValueError(f"{port or 'nothing'} is no port")
    return place.strip("[]"), int(port) if colon else PORT


class _Stay(urllib.request.HTTPRedirectHandler):
    """Only ever from one https address to another."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        return super().redirect_request(req, fp, code, msg, headers, newurl) if newurl.startswith("https://") else None


def fetch(url: str) -> str:
    with urllib.request.build_opener(_Stay()).open(urllib.request.Request(url, headers={"User-Agent": "lore"}), timeout=WAITS) as page:
        return bytes(page.read(TEXT_MOST)).decode("utf-8", "replace")


def known(files: Iterable[Path] = (OURS, MINE), get: Callable[[str], str] = fetch) -> list[tuple[str, int]]:
    """The address of every list there is, those from the network first: they are newer than what came with the game."""
    said = [line for each in files if each.exists() for line in lines(each.read_text(encoding="utf-8-sig")[:TEXT_MOST])]
    fetched: list[str] = []
    for url in [line for line in said if line.startswith("https://")][:8]:
        try:
            fetched += [line for line in lines(get(url)) if not line.startswith("http")]  # one text does not send us to the next
        except (OSError, ValueError):
            continue
    found: dict[tuple[str, int], None] = {}
    for line in (*fetched, *(line for line in said if not line.startswith("http"))):
        try:
            found[split(line)] = None
        except ValueError:
            continue
    return list(found)[:16]


def add(address: str, where: Path = MINE) -> bool:
    """Remember a list or a server."""
    split(address)
    old = where.read_text(encoding="utf-8-sig") if where.exists() else ""
    if address in lines(old):
        return False
    where.parent.mkdir(parents=True, exist_ok=True)
    where.write_text(old + ("" if not old or old.endswith("\n") else "\n") + address + "\n", encoding="utf-8")
    return True


# Telling them.


@dataclass(slots=True)
class Teller:
    """Says "I am here" to every list, in a thread of its own. `port` is the one the world sees, or 0 while there is none."""

    port: int
    lists: Callable[[], list[tuple[str, int]]] = known
    log: Callable[[str], None] = print
    every: float = EVERY
    keeps: bool = False  # a list of our own, so it is no harm if there is no other
    itself: tuple[str, int] = ("", 0)  # where we are, if we know: we do not put ourselves on our own list
    row: Callable[[], Row | None] = lambda: None  # what we say of ourselves
    sure: Callable[[], bool] = lambda: True  # asked at the last moment: are we still behind what hides us?
    _woken: threading.Event = field(default_factory=threading.Event)
    _over: bool = False
    _said: dict[tuple[str, int], str] = field(default_factory=lambda: dict[tuple[str, int], str]())

    def start(self) -> "Teller":
        threading.Thread(target=self._run, daemon=True, name="teller").start()
        return self

    def moved(self, address: str, port: int) -> None:
        self.port, self.itself = port, (address, port)
        self._woken.set()

    def stop(self) -> None:
        self._over = True
        self._woken.set()

    def _run(self) -> None:
        where, asked = list[tuple[str, int]](), -1e9
        while not self._over:
            self._woken.clear()
            if self.port and self.sure():
                if not where or time.monotonic() - asked > 900:
                    where, asked = self.lists(), time.monotonic()
                    if not where and not self.keeps:
                        self._say(("", 0), "There is no list to be on. Put one into servers.txt")
                soon = [self.tell(*each) for each in where if each != self.itself and self.sure()]
                if LOOKING in soon or UNREACHED in soon:  # it will know in a moment, or somebody is only just starting
                    self._woken.wait(min(8.0 if LOOKING in soon else 20.0, self.every))
                    continue
            self._woken.wait(self.every)

    def tell(self, address: str, port: int) -> int:
        try:
            heard, _ = talk(address, port, Here(self.port, self.row()), Heard)
        except (OSError, ValueError) as why:
            self._say((address, port), f"The list at {address}:{port} does not answer: {words(str(why), 80)}")
            return UNREACHED
        from_ = words(heard.address, 60)
        if self.itself[0] and not web_name(self.itself[0]) and from_ != self.itself[0]:  # it saw us where we did not mean to be seen
            self._say((address, port), f"The list at {address}:{port} saw us come from {from_}, and not from the VPN ({self.itself[0]}). Does PIA's split tunnel leave Python out? Not telling anyone again")
            self._over = True
            return REFUSED
        match heard.state:
            case 0:
                return LOOKING
            case 1:
                self._say((address, port), f"On the list at {address}:{port}, as {self.itself[0] if web_name(self.itself[0]) else f'{from_}:{self.port}'}")
            case 2:
                self._say((address, port), f"The list at {address}:{port} cannot reach {from_}:{self.port}, so nobody else can. Is that port let through to this machine?")
            case _:
                self._say((address, port), f"The list at {address}:{port} says no: {words(heard.why, 100)}")
        return heard.state if heard.state in (LISTED, UNREACHED) else REFUSED

    def _say(self, where: tuple[str, int], text: str) -> None:
        """Only when it is news."""
        if self._said.get(where) != text:
            self._said[where] = text
            self.log(f"[lore] {text}")
