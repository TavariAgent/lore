"""The two sides, on different machines. It carries what confirm.py says and adds nothing to it.

A frame is its length, a byte that says whether it is squeezed, and one thing from wire.py. Joining goes:

    client  Hello(version, name, a fresh key)
    server  Riddle(its lasting key, nonce, taken, locked, a fresh key)
    both    from here on the line is locked: see safe.py
    client  Proof(...)                                the first time a name's key, later only proof of having it
    server  Dug, many times, and Welcome. Or Refused(why)

A name's key is made from a secret that never leaves the player's machine and from the server's lasting key, so what one
server knows opens nothing on another, and a server that borrows the name of another cannot read what it is told.

Without a Hello, anybody may ask a server who it is, and tell it that there is another one: see lists.py. The first things in `carry` keep their places for good, so
that old and new versions can at least tell each other that they are.
"""

import hmac
import selectors
import socket
import time
import traceback
import struct
import zlib
from collections import deque
from collections.abc import Callable, Generator, Sequence
from dataclasses import dataclass, field, replace
from hashlib import blake2b
from pathlib import Path
from secrets import token_bytes
from typing import Any, Final, Protocol

from . import actions, admin, charges, crafts, needs, rides, web
from ..release import called
from .body import Body
from .cells import Removal
from .combat import Calm, Gift, Keen, Key, Lesson, Reading, Threat, Turned
from .confirm import (MOST, Aside, Clock, Facing, Gone, Intro, Link, Message, News, Packet, Passer, Person, Said, Say, Server, Sight, Style, Verdict,
                      Welcome, arrive)
from .creatures import Glimpse
from .ground import Ground
from .guardians import Oath
from .lists import Ask, Directory, Heard, Here, Listing, Row, split
from .life import SPECIES, Life
from .magic import Burst
from .spirits import Deal, Harmony
from .runner import crew
from .store import Store
from .text import NAMES, fair_name, lines_of, new_name, words
from .surface import GENERATOR_VERSION
from .clouds import Mist
from .fluids import Wet
from .weather import Omen
from .runes import Sheet
from .safe import Line, Lock, Ours, Theirs, Unsafe, proof
from .works import Grant, Lot, Mark, Rest, Taken, Work
from .wire import Garbled, Known, carry, pack, prepare, unpack

PORT: Final = 4477
RULEBOOKS: Final = (actions, admin, charges, crafts, needs, rides)  # a rule exists once its file is read, so a server has to read them all
VERSION: Final = f"lore 19, land {GENERATOR_VERSION}"  # both sides need the same rules, or nothing would ever agree
FROM_PLAYERS: Final = 16 * 1024  # bytes in the largest frame a server reads
FROM_SERVERS: Final = 64 * 1024 * 1024  # and a client
_SELECTS: Final = 500  # sockets that select can wait on at once on Windows, where it stops at 512
BEHIND: Final = 8 * 1024 * 1024  # bytes one may be behind by before we let go, once they have all of the world
MANY: Final = 8  # players to be told something at once, before it pays to do that side by side
FRAMES: Final = 120  # a second, and twice that at once. More than that waits
AT_ONCE: Final = 32  # frames of one player in one step
GULP: Final = 1 << 16  # and bytes
SHARE: Final = 0.1  # of a second that one player may keep us busy in each. A busy one takes less than a hundredth
CREDIT: Final = 0.25  # seconds of it that they may use up at once
HEARS: Final = 0.03  # seconds after which we stop taking in what is said, and let the world live
HEARS_ON: Final = 1.0  # and so many at most, if we can't keep up: that grows while something is left over, or everybody would wait longer and longer for an answer
PER_PLACE: Final = 6  # connections from one address at once. With IPv6 a whole line counts as one: see `lines_of`
WIDER: Final = 4  # and the block that several lines lie in may have this many times as much
CALLS: Final = 40  # and how often in a minute it may come knocking
PAGES: Final = 300  # pages and files it may ask for in a minute
NEW_NAMES: Final = 5  # and names it may begin in a day
WAITING: Final = 24  # connections that are not players yet
CHUNK: Final = 4096  # holes in one frame
PATIENCE: Final = 10.0  # seconds to say who you are
SILENCE: Final = 30.0  # and to be heard from again
_HOME: Final = ("127.0.0.1", "::1")  # this machine


@dataclass(frozen=True, slots=True)
class Hello:
    version: str
    name: str
    share: bytes = b""  # a key made for this one time


@dataclass(frozen=True, slots=True)
class Riddle:
    server: bytes  # its lasting public key, by which it is known
    nonce: str
    taken: bool  # the name has a key, so show that it is yours
    locked: bool  # and the server has a password
    share: bytes = b""


@dataclass(frozen=True, slots=True)
class Proof:
    key: str  # only if the name is new here
    answer: str
    password: str
    species: int
    place: int = 0  # which start, for whoever is new here


@dataclass(frozen=True, slots=True)
class Dug:
    """Some of the holes there are, packed once for everyone who comes."""

    rows: bytes


@dataclass(frozen=True, slots=True)
class Refused:
    why: str


@dataclass(frozen=True, slots=True)
class Pulse:
    """Still here."""


carry(Hello, Refused, Ask, Listing, Row, Here, Heard)  # these keep their places
carry(Riddle, Proof, Pulse, Dug, Packet, Facing, Say, Style, Verdict, News, Sight, Welcome, Intro, Gone, Said, Passer, Removal, Body,
      Life, Glimpse, Threat, Lesson, Calm, Harmony, Oath, Deal, Burst, Key, Work, Mark, Taken, Wet, Gift, Mist, Turned, Reading, Clock, Omen, Sheet, Keen, Rest, Lot, Grant)
PLAYERS_SAY: Final = frozenset((Hello, Proof, Pulse, Packet, Facing, Say, Style, Ask, Here, Row))
_HOLE: Final = struct.Struct("<qqii")


class NoEntry(RuntimeError):
    """A server that would not have us, or that is not there."""


def _body(what: object, known: Known | None = None) -> bytes:
    data = pack(what, known)
    squeezed = zlib.compress(data, 1) if len(data) > 400 else data
    return b"\x01" + squeezed if len(squeezed) < len(data) else b"\x00" + data


def _frame(body: bytes) -> bytes:
    return len(body).to_bytes(4, "big") + body


def dug(holes: list[Removal]) -> bytes:
    """A row of holes as one frame's worth, ready to be locked and sent."""
    return _body(Dug(b"".join(_HOLE.pack(hole.x, hole.y, hole.z, hole.radius) for hole in holes)))


def undug(rows: object) -> list[Removal]:
    if type(rows) is not bytes or len(rows) % _HOLE.size:
        raise Garbled("no holes")
    return [Removal(*row) for row in _HOLE.iter_unpack(rows)]


class Wire(Protocol):
    """What a pipe needs of a socket. In a browser it is something else: see view/browser.py."""

    def send(self, data: bytes, /) -> int:
        ...

    def recv(self, most: int, /) -> bytes:
        ...

    def close(self) -> None:
        ...


_LATER: Final = (BlockingIOError, InterruptedError)


class Pipe:
    """One end of a connection. Never waits."""

    def __init__(self, wire: Wire, most: int) -> None:
        if isinstance(wire, socket.socket):
            wire.setblocking(False)
            wire.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.wire, self._most = wire, most
        self.web: web.Talk | None = None  # if all this goes over a WebSocket
        self._in, self.out = bytearray(), bytearray()
        self.shut = False
        self._closes: Lock | None = None  # what goes out, once both sides have shaken hands
        self._opens: Lock | None = None

    def guard(self, line: Line, player: bool) -> None:
        """From here on nobody else can read this."""
        self._closes, self._opens = (line.up, line.down) if player else (line.down, line.up)

    def send(self, what: object, known: Known | None = None) -> None:
        self.send_body(_body(what, known))

    def send_body(self, body: bytes) -> None:
        frame = _frame(self._closes.shut(body) if self._closes else body)
        self.out += self.web.wrap(frame) if self.web else frame

    def flush(self) -> None:
        while self.out and not self.shut:
            try:
                sent = self.wire.send(bytes(self.out[: 1 << 18]))
            except _LATER:
                return
            except OSError:
                self.shut = True
                return
            del self.out[:sent]

    def fill(self, at_once: int = 1 << 20) -> bytearray:
        """Take in what has come. What it gives back is still ours: whoever takes from it, takes it out."""
        came = 0  # not only what was in it counts: a frame around nothing, over and over, would keep us here for good
        while came < at_once and len(self._in) < max(at_once, self._lacks()) and not self.shut:
            try:
                data = self.wire.recv(1 << 16)
            except _LATER:
                break
            except OSError:
                data = b""
            if not data:
                self.shut = True
            came += len(data)
            self._took(data)
        return self._in

    def _lacks(self) -> int:
        """How long the frame is that is coming in, if we would take one like it. The welcome to an old world is larger than all that we read at once."""
        size = int.from_bytes(self._in[:4], "big") if len(self._in) >= 4 else 0
        return size + 4 if size <= self._most + 17 else 0

    def _took(self, data: bytes) -> None:
        if self.web is None:
            self._in += data
            return
        try:
            self._in += self.web.take(data)
        except web.Odd as why:
            raise Garbled(str(why)) from why
        self.out += self.web.reply
        self.web.reply.clear()
        self.shut = self.shut or self.web.over

    def talk(self, talk: web.Talk, already: bytes = b"") -> None:
        """From here on this is a WebSocket."""
        early = bytes(self._in) + already
        self._in.clear()
        self.web = talk
        self._took(early)

    def read(self, allowed: frozenset[type] | None = None, at_once: int = 1 << 20, one: bool = False, most: int = 1 << 30) -> list[Any]:
        """Every whole frame that has come, or only so many, or only the next `one`: while hands are being shaken, how to read the second depends on the first. Raises `Garbled` for anything that is not one."""
        self.fill(at_once)
        found: list[Any] = []
        while len(self._in) >= 4 and len(found) < most:
            size = int.from_bytes(self._in[:4], "big")
            if not 0 < size <= self._most + 17:
                raise Garbled("a frame too large" if size else "an empty frame")
            if len(self._in) < size + 4:
                break
            body = bytes(self._in[4 : size + 4])
            del self._in[: size + 4]
            opened = self._opens.open(body) if self._opens else body
            if not opened:
                raise Garbled("something on the way has changed it")
            data, squeezed = opened[1:], opened[0]
            if squeezed:
                reader = zlib.decompressobj()
                try:
                    data = reader.decompress(data, self._most)
                except zlib.error as why:
                    raise Garbled("badly squeezed") from why
                if reader.unconsumed_tail:
                    raise Garbled("a frame too large")
            found.append(unpack(data, allowed))
            if one:
                break
        return found

    def close(self) -> None:
        self.shut = True
        self.wire.close()


def sane(what: Facing | Say | Style) -> bool:
    """Is every part of it what it should be? Nobody's game sends anything else."""
    parts: tuple[object, ...]
    match what:
        case Facing():
            return type(what.heading) is int and type(what.pitch) is int
        case Say():
            parts = (what.text,)
        case Style():
            parts = (what.title, what.icon)
            if type(what.colours) is not tuple:
                return False
    return all(type(part) is str for part in parts)


def sound(packet: Packet) -> bool:
    """Is every part of it what it should be? What it claims is for `Server.confirm` to judge."""
    return (all(type(part) is int for part in (packet.who, packet.after, packet.seen, packet.seal)) and type(packet.calls) is tuple
            and len(packet.calls) <= MOST and all(
                type(call) is tuple and len(call) == 2 and type(call[0]) is str and type(call[1]) is tuple and len(call[1]) <= 256
                and all(type(part) in (int, bool) for part in call[1]) for call in packet.calls))


@dataclass(slots=True)
class Visitor:
    pipe: Pipe
    place: str  # the address they come from
    since: float
    heard: float
    left: float = 2.0 * FRAMES  # frames of theirs that we would still take in now
    counted: float = 0.0  # and when we last worked that out
    name: str = ""
    nonce: str = ""
    line: Line | None = None
    number: int = 0  # as a player, once they are one
    settled: bool = False  # they have had the whole world once
    over: bool = False  # they have had their answer, and go as soon as it is out
    lines: tuple[str, ...] = ()  # and whose line that is on
    spent: float = 0.0  # seconds of our time that they still owe
    paid: float = 0.0  # and when we last counted that

    def __post_init__(self) -> None:
        self.lines = lines_of(self.place)


class Host:
    """Opens a `Server` to the network. One thread, and `step` is all it does."""

    def __init__(self, server: Server, store: Store, place: str = "", port: int = PORT, password: str = "", most: int = 32,
                 start: Callable[[int], Body] = lambda place: Body(0, 0, 0), log: Callable[[str], None] = print) -> None:
        self.server, self._store, self._password, self._most = server, store, password, most
        self._start, self.log = start, log
        if not store.known_as():  # what names are kept with hangs on the key, so with a new one they are all to be had again
            store.forget_keys()
        self._ours = Ours(store.identity())
        self.about = Row("", "", "", port, self._ours.public.hex(), VERSION, 0, most, False, True, bool(password), False)  # what is told to anyone who asks
        self.release = called()
        self.list: Directory | None = None  # of other servers, if we keep one
        self.per_place = PER_PLACE
        self._called: dict[str, deque[float]] = {}  # when each address came knocking
        self._read: dict[str, deque[float]] = {}  # asked for a page
        self._looked = -9.0  # when we last had the rivers found round everybody
        self.site: web.Site | None = None  # what browsers are shown
        self._began: dict[str, deque[float]] = {}  # and when it began a new name
        self._told: set[str] = set()  # addresses we have complained about
        self._tidied = 0.0  # when we last forgot who has not been heard of for long
        self._dug: list[bytes] = []  # the holes there are, by the `CHUNK`, ready to send
        self.banned: set[str] = set(filter(None, store.fact("banned", "").split("\n")))
        self._place, self._watch = place, selectors.DefaultSelector()
        self._doors = [self._open(port)]
        self.port: int = self._doors[0].getsockname()[1]
        self.about = replace(self.about, port=self.port)
        self.visitors: list[Visitor] = []
        self._claims: list[tuple[Visitor, Packet]] = []  # what they say has happened, and nobody has judged yet
        self._pieces: Known = {}  # everything that is built, as it is written to whoever comes
        self._next = 0.0  # when the next may come in: each keeps everybody waiting for a moment
        self._hears = HEARS  # seconds that we listen in this step
        self._put_off = False  # does anybody have to wait, who has said something?
        self._broke: dict[str, float] = {}  # what went wrong with the world itself, and when we last said so

        self._write_down_holes(server.news)  # now, and not when the first one comes and all others wait
        prepare(server.built(), self._pieces)

    def _open(self, port: int) -> socket.socket:
        door = socket.create_server((self._place, port), reuse_port=False)
        door.setblocking(False)
        self._watch.register(door, selectors.EVENT_READ)
        return door

    def also(self, port: int) -> bool:
        """Listen on this port as well, and no longer on the last such one. 0 for none. The first door always stays open."""
        for door in self._doors[1:]:
            self._watch.unregister(door)
            door.close()
        del self._doors[1:]
        if port and port != self.port:
            try:
                self._doors.append(self._open(port))
            except OSError as why:
                self.log(f"[lore] Port {port} is taken: {why}")
                return False
        return True

    def step(self, wait: float = 0.004) -> None:
        """Take in what has come, let the world live, and send what there is to say."""
        if isinstance(self._watch, selectors.SelectSelector) and len(self._watch.get_map()) > _SELECTS or self._put_off:
            time.sleep(wait)  # too many to wait on, or somebody whom we don't want to hear yet. All of them are still heard below
        else:
            self._watch.select(0 if self._claims else wait)
        self._let_in()
        now, until, self._put_off = time.monotonic(), time.perf_counter() + self._hears, False
        waiting = {id(each) for each, _ in self._claims}
        for each in self.visitors:
            each.spent, each.paid = max(each.spent - (now - each.paid) * SHARE, 0.0), now
        for each in sorted(self.visitors, key=lambda each: each.spent):  # whoever has taken the least of our time comes first, so nobody takes it from the others
            if time.perf_counter() > until:
                break
            if id(each) in waiting:
                continue
            if each.spent > CREDIT:
                self._put_off, each.heard = True, now
                continue
            began = time.perf_counter()
            try:
                self._hear(each, now)
            except Garbled as why:
                self._drop(each, f"sent nonsense: {why}")
            except Exception as why:  # one player's packet must not stop everyone's world
                self.log(f"[lore] {each.name or each.place}: {type(why).__name__}: {words(str(why), 200)}")
                self._drop(each, "broke something")
            each.spent += time.perf_counter() - began
        self._judge_claims(lambda: time.perf_counter() > until)
        self._hears = min(self._hears * 1.5, HEARS_ON) if time.perf_counter() > until else max(self._hears * 0.9, HEARS)
        try:
            self.server.live()
        except Exception as why:  # one thing in it that goes wrong must not end the world for everybody
            self._complain("the world", why)
        if now - self._looked > 1:  # where they are going, before they get there
            self._looked = now
            self.server.look_ahead()
        if self.list:
            self.list.step()
        known: Known = {}  # what several of them are told is packed once
        busy = [each for each in self.visitors if (guest := self.server.guests.get(each.number)) and guest.post]
        if len(busy) >= MANY:  # everybody has a line of their own, so nobody minds who else is being told something
            crew().each(lambda each: self._say_to(each, known), busy)
        for each in list(self.visitors):
            self._say_to(each, known)
            each.settled = each.settled or bool(each.number) and not each.pipe.out
            if len(each.pipe.out) > (BEHIND if each.settled else FROM_SERVERS):
                self._drop(each, "fell too far behind")
            elif each.pipe.shut or each.over and not each.pipe.out:
                self._drop(each, "" if each.over else "left")

    def _say_to(self, each: Visitor, known: Known) -> None:
        """All that there is to say to one of them."""
        guest = self.server.guests.get(each.number)
        if guest:
            for message in guest.post:
                try:
                    each.pipe.send(message, known)
                except Exception as why:
                    self._complain(type(message).__name__, why)
            guest.post.clear()
        each.pipe.flush()

    def _complain(self, about: str, why: Exception) -> None:
        """Say what went wrong and where, but the same thing only once a minute."""
        now, last = time.monotonic(), traceback.extract_tb(why.__traceback__)[-1:]
        said = f"{about}: {type(why).__name__} at {' '.join(f'{Path(at.filename).name}:{at.lineno}' for at in last)}: {words(str(why), 200)}"
        if len(self._broke) < 1000 and now - self._broke.get(said, -99.0) > 60:
            self._broke[said] = now
            self.log(f"[lore] Something is wrong with {said}")

    def _judge_claims(self, enough: Callable[[], bool] = lambda: False) -> None:
        """All of them, or as many as can be until it is `enough`. The rest comes first in the next step."""
        claims, self._claims = self._claims, []
        flags = {each.number: len(guest.flags) for each, _ in claims if (guest := self.server.guests.get(each.number)) is not None}
        for (each, packet), answer in zip(claims, self.server.confirm_all([packet for _, packet in claims], enough), strict=True):
            if answer is None:
                self._claims.append((each, packet))
            elif isinstance(answer, Exception) and each in self.visitors:
                self.log(f"[lore] {each.name or each.place}: {type(answer).__name__}: {words(str(answer), 200)}")
                self._drop(each, "broke something")
        for each in {id(each): each for each, _ in claims}.values():
            if (guest := self.server.guests.get(each.number)) is not None:
                each.spent, guest.cost = each.spent + guest.cost, 0.0
        for number, before in flags.items():
            guest = self.server.guests.get(number)
            for at in range(before, len(guest.flags) if guest else 0):
                if guest and guest.flags[at] not in guest.flags[:at]:  # each kind once
                    self.log(f"[lore] {guest.name} flagged: {guest.flags[at]}")

    def _let_in(self) -> None:
        for door in self._doors:
            self._let_in_by(door)

    def _too_often(self, book: dict[str, deque[float]], place: str, most: int, within: float) -> bool:
        """Has this address done that too often lately? Counts this time, too."""
        now = time.monotonic()
        if len(book) > 4096 and now - self._tidied > 1:  # nobody makes us remember for ever, nor go through it all for every call
            self._tidied = now
            for each in [each for each, times in book.items() if now - times[-1] > within]:
                del book[each]
        times = book.setdefault(place, deque(maxlen=most + 1))
        times.append(now)
        return len(times) > most and now - times[0] < within

    def _all_too_often(self, book: dict[str, deque[float]], lines: tuple[str, ...], most: int, within: float) -> bool:
        """The same for the line, and then for what is round it. What a line is refused does not count there, or one alone could shut out its neighbours."""
        return any(self._too_often(book, line, most * WIDER ** wide, within) for wide, line in enumerate(lines))

    def _crowded(self, lines: tuple[str, ...]) -> bool:
        """Are as many here from that line as may be?"""
        return any(sum(line in each.lines for each in self.visitors) >= self.per_place * WIDER ** wide for wide, line in enumerate(lines))

    def _is_banned(self, place: str) -> bool:
        return not self.banned.isdisjoint((place, *lines_of(place)))

    def _let_in_by(self, door: socket.socket) -> None:
        for _ in range(16):
            try:
                wire, where = door.accept()
            except OSError:
                return
            place, now = str(where[0]).removeprefix("::ffff:"), time.monotonic()
            if self._is_banned(place):
                wire.close()
                continue
            lines = lines_of(place)
            if self.per_place and place not in _HOME and (self._all_too_often(self._called, lines, CALLS, 60.0) or self._crowded(lines)):
                if lines[0] not in self._told:
                    self._told.add(lines[0])
                    self.log(f"[lore] Too many at once from {place}. If a VPN or router shows everyone by that address, start with --per-address 0")
                wire.close()
                continue
            waiting = [each for each in self.visitors if not each.number and not each.over]
            if len(waiting) >= WAITING:  # whoever has stood in the door the longest makes room
                self._drop(waiting[0], "")
            each = Visitor(Pipe(wire, FROM_PLAYERS), place, now, now)
            self._watch.register(wire, selectors.EVENT_READ, each)
            self.visitors.append(each)

    def _hear(self, each: Visitor, now: float) -> None:
        if each.over:
            if now - each.since > PATIENCE:
                self._drop(each, "")
            return
        if now - each.heard > SILENCE or (not each.number and now - each.since > PATIENCE):
            self._drop(each, "went quiet")
            return
        if not each.number and not each.nonce and each.pipe.web is None:
            first = each.pipe.fill()
            if web.begins(first):
                self._browse(each, now)
                return
            if len(first) < 5:  # nothing to tell them by yet. To read on would take in what comes this very moment, and a browser's question would pass for a broken frame
                return
        if each.nonce and not each.number and now < self._next:  # those who come in take turns, and nobody is sent away for having to wait
            self._put_off, each.since, each.heard = True, now, now
            return
        each.left, each.counted = min(each.left + (now - each.counted) * FRAMES, 2.0 * FRAMES), now
        if each.left < 1:  # it stays on their side of the line until we want it. After we stood still for a while, that can happen to anybody
            self._put_off = True
            return
        said = each.pipe.read(PLAYERS_SAY, GULP, one=not each.number, most=min(int(each.left), AT_ONCE if each.spent < CREDIT / 5 else 2))  # those who cost much a little at a time
        each.left -= len(said)
        if said:
            each.heard = now
        for what in said:
            if each.number:
                match what:
                    case Packet():
                        if not sound(what) or what.who != each.number:
                            raise Garbled("a packet that is none")
                        self._claims.append((each, what))  # they are judged together, once everybody has been heard
                    case Facing() | Say() | Style():
                        if not sane(what):
                            raise Garbled("words that are none")
                        spoke = self.server.guests[each.number].spoke
                        self.server.aside(each.number, what)
                        if isinstance(what, Say) and self.server.guests[each.number].spoke != spoke:
                            self.log(f"<{each.name}> {words(what.text, 200)}")
                    case _:
                        pass
            elif isinstance(what, Hello) and not each.nonce:
                self._greet(each, what)
            elif isinstance(what, Ask) and not each.nonce:
                self._answer(each, Listing((self.row(), *(self.list.rows() if self.list else ()))))
            elif isinstance(what, Here) and not each.nonce:
                self._answer(each, self.list.hear(what.port, each.place, what.row) if self.list else Heard(3, each.place, "this server keeps no list"))
            elif isinstance(what, Proof) and each.nonce:
                self._judge(each, what)

    def _browse(self, each: Visitor, now: float) -> None:
        """Somebody asks the way browsers do: for a page, or for a WebSocket to play over."""
        try:
            asked = web.question(each.pipe.fill())
            if asked is None:
                return
            place = web.who(asked, each.place)
            if place != each.place:  # they came through something that stands on this machine, so nobody has looked at them yet
                lines = lines_of(place)
                if self._is_banned(place) or self.per_place and (
                        self._all_too_often(self._called if asked.upgrades else self._read, lines, CALLS if asked.upgrades else PAGES, 60.0) or asked.upgrades and self._crowded(lines)):
                    each.pipe.out += web.answer("429 Too Many Requests", b"Not so fast. Come back in a minute.")
                    each.over = True
                    return
                each.place, each.lines = place, lines
            if asked.upgrades:
                each.pipe.out += web.welcome(asked)
                each.pipe.talk(web.Talk(False, 1 << 18))
                each.heard = now
                return
        except web.Odd as why:
            raise Garbled(str(why)) from why
        row = self.row()
        news = {"name": row.name, "about": row.about, "players": row.players, "most": row.most, "survival": row.survival, "pvp": row.pvp, "locked": row.locked, "version": row.version,
                "key": row.key, "release": self.release, "world": self.server.sums()}
        plays = any(other.number in self.server.guests and other.place == each.place for other in self.visitors)
        each.pipe.out += self.site.tell(asked, news, plays) if self.site else web.answer("404 Not Found", b"A server of lore. It has no pages.")
        each.over, each.since = True, now + 5 * PATIENCE  # some lines are slow

    def row(self) -> Row:
        """This server, as it is now."""
        return replace(self.about, players=len(self.server.guests), lists=self.list is not None)

    def _answer(self, each: Visitor, what: object) -> None:
        """One word to somebody who does not come to play, and they are gone."""
        each.pipe.send(what)
        each.over = True

    def _greet(self, each: Visitor, hello: Hello) -> None:
        if hello.version != VERSION:
            return self._refuse(each, f"This server runs {VERSION}. Yours is {str(hello.version)[:40]}")
        if not fair_name(hello.name):
            return self._refuse(each, NAMES)
        if hello.name.lower() in self.banned:
            return self._refuse(each, "You are banned here")
        each.name, each.nonce = hello.name, token_bytes(16).hex()
        fresh, share = self._ours.fresh()
        riddle = Riddle(self._ours.public, each.nonce, self._store.key(each.name) is not None, bool(self._password), share)
        try:
            each.line = self._ours.line(fresh, hello.share, pack(hello) + pack(riddle))
        except Unsafe as why:
            raise Garbled(str(why)) from why
        each.pipe.send(riddle)
        each.pipe.guard(each.line, player=False)
        return None

    def _judge(self, each: Visitor, claim: Proof) -> None:
        parts = (claim.key, claim.answer, claim.password)
        if not all(isinstance(part, str) and len(part) < 200 for part in parts) or type(claim.species) is not int or type(claim.place) is not int:  # pyright: ignore[reportUnnecessaryIsInstance]  # off the wire
            raise Garbled("no proof at all")
        assert each.line is not None
        said = each.nonce.encode(), each.line.binding
        if self._password and not hmac.compare_digest(claim.password.encode(), proof(self._password.encode(), *said).encode()):
            return self._refuse(each, "That is not the password")
        key = self._store.key(each.name)
        if new := key is None:
            if self.server.is_admin(each.name) and each.place not in _HOME:
                return self._refuse(each, "That name is kept for whoever runs this server")
            if not new_name(each.name):
                return self._refuse(each, NAMES)
            try:
                key = bytes.fromhex(claim.key)
            except ValueError as why:
                raise Garbled("no key") from why
            if len(key) != 32:
                raise Garbled("no key")
        assert key is not None
        if not hmac.compare_digest(claim.answer.encode(), proof(key, *said).encode()):
            return self._refuse(each, f"{each.name} belongs to someone else here")
        if self.server.is_here(each.name):
            return self._refuse(each, f"{each.name} is already playing")
        if len(self.server.guests) >= self._most:
            return self._refuse(each, "The server is full")
        if new and self.per_place and each.place not in _HOME and self._all_too_often(self._began, each.lines, NEW_NAMES, 86400.0):
            return self._refuse(each, "Too many new names from where you are. Come back with one you have, or tomorrow")
        self._store.lock(each.name, key)
        began = time.perf_counter()
        welcome = self.server.join(each.name, self._start(claim.place), claim.species if 0 <= claim.species < len(SPECIES) else 0)
        each.number = welcome.number
        self._tell_of_holes(each, welcome)
        self._next = time.monotonic() + 2 * (time.perf_counter() - began)
        self.log(f"[lore] {each.name} came in from {each.place}")
        return None

    def _tell_of_holes(self, each: Visitor, welcome: Welcome) -> None:
        """All that was ever dug is a great deal after some weeks, and the same for everyone. So it is written down once, and only what is new since then each time."""
        self._write_down_holes(welcome.holes)
        for body in self._dug:
            each.pipe.send_body(body)
        each.pipe.send(replace(welcome, holes=welcome.holes[len(self._dug) * CHUNK :]), self._pieces)
        if len(self._pieces) > len(welcome.works) + 1000:  # some of it has been torn down since, and it also keeps what else was in there
            standing = {id(work) for work in welcome.works}
            self._pieces = {at: kept for at, kept in self._pieces.items() if at in standing}

    def _write_down_holes(self, holes: Sequence[Removal]) -> None:
        while len(holes) >= (len(self._dug) + 1) * CHUNK:
            self._dug.append(dug(list(holes[len(self._dug) * CHUNK : (len(self._dug) + 1) * CHUNK])))

    def _refuse(self, each: Visitor, why: str) -> None:
        each.pipe.send(Refused(why))
        each.pipe.flush()
        self._drop(each, why)

    def _drop(self, each: Visitor, why: str) -> None:
        if any(who is each for who, _ in self._claims):  # what they did before still counts
            self._judge_claims()
        if each in self.visitors:
            self.visitors.remove(each)
            if isinstance(each.pipe.wire, socket.socket):
                self._watch.unregister(each.pipe.wire)
            each.pipe.close()
            if each.number:
                self.server.leave(each.number)
            if each.name and why:
                self.log(f"[lore] {each.name}: {why}")

    def settle(self, most: int, password: str, per_place: int, about: str) -> None:
        """Change what can change while people play. Nobody is sent away for it: it holds for whoever comes next."""
        self._most, self._password, self.per_place = most, password, per_place
        self.about = replace(self.about, most=most, locked=bool(password), about=about)

    @property
    def shunned(self) -> set[str]:
        """Addresses that whoever keeps this server does not want on its list."""
        return set(filter(None, self._store.fact("shunned", "").split("\n")))

    def shun(self, address: str, off: bool) -> None:
        now = self.shunned | {address} if off else self.shunned - {address}
        self._store.settle("shunned", "\n".join(sorted(now)))
        if self.list:
            self.list.shun(address, off)

    def kick(self, name: str, ban: bool = False) -> bool:
        """Send someone away. Banned, neither the name nor anybody on that line comes back."""
        found = next((each for each in self.visitors if each.name.lower() == name.lower()), None)
        if ban:
            self.banned |= {name.lower()} | ({found.lines[0]} if found and self.per_place and found.place not in _HOME else set())  # not the one that everyone comes from
            self._store.settle("banned", "\n".join(sorted(self.banned)))
        if found:
            self._refuse(found, "You are banned here" if ban else "You were sent away")
        return found is not None

    def unban(self, what: str) -> bool:
        """A name or an address may come back."""
        meant = {what.lower(), lines_of(what.lower())[0]}
        there = not self.banned.isdisjoint(meant)
        self.banned -= meant
        self._store.settle("banned", "\n".join(sorted(self.banned)))
        return there

    def close(self) -> None:
        for each in list(self.visitors):
            self._refuse(each, "The server is closing")
        for door in self._doors:
            door.close()
        if self.list:
            self.list.close()
        self._watch.close()


@dataclass(slots=True)
class RemotePost:
    """A server on another machine, as `Link` sees it."""

    pipe: Pipe
    _held: deque[Message] = field(default_factory=deque[Message])
    _beat: float = 0.0

    def send(self, packet: Packet) -> None:
        self.pipe.send(packet)
        self.pipe.flush()

    def tell(self, what: Aside) -> None:
        self.pipe.send(what)

    def collect(self) -> list[Message]:
        now = time.monotonic()
        if now - self._beat > 5:
            self._beat = now
            self.pipe.send(Pulse())
        self.pipe.flush()
        said = [*self._held, *self.pipe.read()]
        self._held.clear()
        for what in said:
            if isinstance(what, Refused):
                raise NoEntry(what.why)
        if self.pipe.shut:
            raise NoEntry("The server is gone")
        return said


def own_key(folder: Path) -> bytes:
    """The secret that all of a player's names hang on. Made once, and kept on their own machine."""
    where = folder / "my.key"
    if not where.exists():
        folder.mkdir(parents=True, exist_ok=True)
        where.write_bytes(token_bytes(32))
    return where.read_bytes()


def connect(address: str, waits: float = PATIENCE, most: int = FROM_SERVERS) -> Pipe:
    """To a server by its address: `1.2.3.4`, `1.2.3.4:5555`, `wss://play.example.com`, or only `play.example.com`, which may be either kind."""
    named = "://" not in address and ":" not in address and "." in address and not address.rpartition(".")[2].isdecimal()
    if "://" in address or named:
        try:
            wire, early, safe = web.reach(address if not named else "wss://" + address, waits)
        except OSError:
            if not named:
                raise
        else:
            pipe = Pipe(web.Safe(wire) if safe else wire, most)
            pipe.talk(web.Talk(True, most), early)
            return pipe
    return Pipe(socket.create_connection(split(address), waits), most)


def visit(address: str, name: str, secret: bytes, ground: Ground, password: str = "", species: int = 0,
          place: int = 0, expected: str = "") -> tuple[Person, Link]:
    """Join a server somewhere else. Waits until it has answered. `expected` is the key it had on a list, if it was found on one."""
    try:
        pipe = connect(address)
    except (OSError, ValueError) as why:
        raise NoEntry(f"No server at {address}: {why}") from why
    steps = entering(pipe, name, secret, ground, password, species, place, expected)
    while True:
        try:
            next(steps)
        except StopIteration as done:
            found: tuple[Person, Link] = done.value
            return found
        time.sleep(0.01)


def entering(pipe: Pipe, name: str, secret: bytes, ground: Ground, password: str = "", species: int = 0,
             place: int = 0, expected: str = "") -> Generator[None, None, tuple[Person, Link]]:
    """The same a little at a time, for whoever has a picture to draw meanwhile."""
    try:
        hands = Theirs()
    except Unsafe as why:
        pipe.close()
        raise NoEntry(str(why)) from why
    until = time.monotonic() + 3 * PATIENCE
    held: deque[Any] = deque()
    holes: list[Removal] = []

    def answer(kind: type) -> Generator[None, None, Any]:
        while time.monotonic() < until:
            pipe.flush()
            held.extend(pipe.read(one=True))
            if held:
                what = held.popleft()
                if isinstance(what, Refused):
                    raise NoEntry(words(what.why, 200))
                if isinstance(what, Dug):
                    holes.extend(undug(what.rows))
                    continue
                if isinstance(what, kind):
                    return what
            elif pipe.shut:
                break
            yield
        raise NoEntry("The server does not answer")

    try:
        hello = Hello(VERSION, name, hands.public)
        pipe.send(hello)
        riddle = yield from answer(Riddle)
        line = hands.line(riddle.server, riddle.share, pack(hello) + pack(riddle))
        if expected and riddle.server.hex() != expected:
            raise NoEntry("This is not the server that was on the list. Look again in a minute")
        pipe.guard(line, player=True)
        key = blake2b(riddle.server + b" " + name.lower().encode(), key=secret, digest_size=32).digest()
        said = str(riddle.nonce).encode(), line.binding
        pipe.send(Proof("" if riddle.taken else key.hex(), proof(key, *said), proof(password.encode(), *said) if riddle.locked else "", species, place))
        until += 6 * PATIENCE  # a world that many have dug in is a while on its way
        welcome = yield from answer(Welcome)
        welcome = replace(welcome, holes=(*holes, *welcome.holes))
    except (Garbled, Unsafe) as why:
        pipe.close()
        raise NoEntry(f"The server says something odd: {why}") from why
    except NoEntry:
        pipe.close()
        raise
    try:
        person = arrive(welcome, ground)
    except Exception as why:  # whoever wrote that server meant something else by it
        pipe.close()
        raise NoEntry(f"The server describes a world that makes no sense: {type(why).__name__}") from why
    return person, Link(welcome.number, person, RemotePost(pipe, held), welcome.seal, welcome.clock)
