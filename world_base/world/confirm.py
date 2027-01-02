"""confirm: is this true? One question, asked about everything a player does.

An action is one plain function that works it out from the player's request and says
whether it happened:

    @confirm
    def dig(who: Person, east: int, north: int, up: int) -> bool:
        ...

Calling it is all there is to do. The player's own machine runs it at once, so nothing
waits. The call is then packed with the next few, sealed with a hash of what came of
them, and sent. The server runs the same function on its own copy of the world, and
`Server.confirm(packet)` says True or False:

    True    it is now part of the world, and everyone near hears of it
    False   it never happened: that player, and nobody else, goes back to the last truth

A request never says what came of it, only what was tried. So there is no outcome to lie
about: the seal shows whether both sides saw the same thing, and the server's own answer
is the one that stands.

What an action must keep to:
- Its arguments are whole numbers, and so is everything it works with.
- It reads and changes only `who`: their body, their life, their ground, their time.
- False means nothing was changed.
"""

import math
import time
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import astuple, dataclass, field, fields, replace
from functools import partial, wraps
from operator import attrgetter
from hashlib import blake2b
from random import Random
from secrets import randbelow, randbits
from typing import Any, Concatenate, Final, NamedTuple, Protocol

from .body import TICKS, Body
from .blade import angles
from .cells import Removal
from .combat import MELEE, WARNING, Blow, Calm, Coming, Felt, Gift, Keen, Key, Lesson, Reading, Rite, Threat, Turned, struck
from .creatures import BEAT, BEATS, KEEP, KINDS, Glimpse, Mood, Wild, heft, Mark as Seen
from .elites import ELITE, name_of, prize as prize_of
from .energy import BLAST, COLD, FORCE, HEAT, SHOCK, harm
from .ground import HAVEN, Ground
from .heavens import MORNING, until
from .guardians import LEGEND, TOP, Oath, answer, legend, low, settle
from .guardians import guardians as guardians_of
from .life import KEPT, Life, POINT, born
from .lots import RINGS
from .magic import Burst, Cast
from .nearby import Nearby
from .planet import apart, home
from .plants import GROWN
from .pools import PoolSeen
from .ring import FACE_STEPS, STEPS_PER_M
from .runner import crew
from .spirits import NEAR, Deal, Harmony, next_rate
from .store import Store
from . import blows, duelists, fiends, gems, guardians, herds, lots, mods, points, runes, tallies, things, totems, wards, waters
from .runes import Sheet
from .text import words
from .things import BURNS, in_arms
from .fluids import Fluids, Wet
from .clouds import BALM, DAMP, GASES, STEAM, Mist
from .damp import MEETS, SPARK, Damp, Flash
from .flow import FULL, MAGMA, WATER, Stepper, step
from .weather import Omen
from .works import GHOST, PASSING, Deed, Grant, Lot, Mark, Rest, Taken, Work, mark

BUNDLE: Final = 8  # calls under one seal: an eighth of a second of walking
STANDS: Final = 60.0  # seconds a ghost step does
LEAST_SLAB: Final = 2.0  # and a slab at least
MOST: Final = 64  # calls a server will look at in one packet
BANK: Final = 4 * TICKS  # time a player may be behind by and still catch up
NOTED: Final = 5.0  # seconds between writing down where a player stands
DOES: Final = frozenset(("dig", "outline", "unplan", "bring", "batter", "use", "gather", "mow"))  # these change the world. Whatever else does is found out by `Person.still`
_SQUARE: Final = STEPS_PER_M.bit_length() + 5  # 64 m: two in squares that don't touch know nothing of what the other does with their hands
REMEMBERS: Final = 2048  # news we know to have told somebody
OFTEN: Final = 1 / 16  # seconds between two times that everybody hears how one piece rolls or is filled
NEARBY: Final = 128 * STEPS_PER_M  # a change this close can honestly upset a player's guess

type Call = tuple[str, tuple[int, ...]]
type State = tuple[Any, ...]  # whole numbers, and rows of them
_TICK: Final = 6  # where the tick stands in a state
_LIFE: Final = attrgetter(*(each.name for each in fields(Life)))  # all of a life in a row. `astuple` says the same, but goes looking for more inside of every number
_BALL: Final = attrgetter(*(each.name for each in fields(Removal)))

RULES: Final[dict[str, Callable[..., bool]]] = {}
LYING: Final = ("walk", "order")  # what somebody who is down can still do


class Loud(Exception):
    """Somebody who was to change nothing but themselves was about to change the world."""


@dataclass(slots=True)
class Person:
    """One player, as one side knows them."""

    body: Body
    ground: Ground
    tick: int = 0  # how much time they have used
    ready: int = 0  # the tick their hands are free again
    admin: bool = False  # as the server has it: see admin.py
    pvp: bool = True  # may players hurt each other here?
    mark: int = 0  # their name, as a number: see works.py
    made: list[Removal] = field(default_factory=list[Removal])  # holes no seal covers yet
    deeds: list[Deed] = field(default_factory=list[Deed])  # and what else they changed
    life: Life = field(default_factory=Life)
    blows: list[Blow] = field(default_factory=list[Blow])  # and blows
    threats: dict[int, Threat] = field(default_factory=dict[int, Threat])  # attacks on their way, by news number
    lessons: dict[int, Lesson] = field(default_factory=dict[int, Lesson])  # and what is about to be learned
    calms: dict[int, Calm] = field(default_factory=dict[int, Calm])  # attackers that are no more
    harmonies: dict[int, Harmony] = field(default_factory=dict[int, Harmony])
    oaths: dict[int, Oath] = field(default_factory=dict[int, Oath])  # guardians on their way
    deals: dict[int, Deal] = field(default_factory=dict[int, Deal])  # rounds of the spirits' game
    gifts: dict[int, Gift] = field(default_factory=dict[int, Gift])  # what is on its way to their bag
    keys: dict[int, Key] = field(default_factory=dict[int, Key])  # what locks have answered
    turnings: dict[int, Turned] = field(default_factory=dict[int, Turned])  # gear that is about to become something else
    readings: dict[int, Reading] = field(default_factory=dict[int, Reading])  # of the air
    sheets: dict[int, Sheet] = field(default_factory=dict[int, Sheet])  # of metal, on an anvil
    rites: list[Rite] = field(default_factory=list[Rite])
    casts: list[Cast] = field(default_factory=list[Cast])  # flames no seal covers yet
    lit: list[Cast] = field(default_factory=list[Cast])  # the same, for whoever draws them
    sights: dict[int, tuple[Glimpse, ...]] = field(default_factory=dict[int, tuple[Glimpse, ...]])  # by beat
    crowds: "dict[int, tuple[Passer, ...]]" = field(default_factory=lambda: dict[int, tuple[Passer, ...]]())  # other players, by beat
    felt: list[Felt] = field(default_factory=list[Felt])  # what just happened, for the screen to show
    link: "Link | None" = None  # where their calls go; the server's copy has none
    number: int = 0  # by which the others see them
    still: bool = False  # others are judged at this moment who may be near, so nothing but this person may change: see `Server.confirm_all`
    asleep: bool = False  # they are not playing: see sleepers.py. Only ever so on the server, and no rule both sides run may ask

    def carve(self, hole: Removal) -> None:
        if self.still:
            raise Loud
        self.ground.field.remove(hole)
        self.made.append(hole)

    def do(self, deed: Deed) -> None:
        """Change something in the world other than the ground."""
        if self.still:
            raise Loud
        self.ground.apply(deed)
        self.deeds.append(deed)

    def state(self) -> State:
        """Everything about them that a seal covers."""
        b = self.body
        return b.x, b.y, b.z, b.rise, int(b.grounded), b.turn, self.tick, self.ready, *_LIFE(self.life)

    def restore(self, state: State, holes: Sequence[Removal], deeds: Sequence[Deed]) -> None:
        """Put them back, fill in what they dug since, and undo the rest."""
        for deed in reversed(deeds):
            self.ground.undo(deed)
        self.deeds.clear()
        x, y, z, rise, grounded, self.body.turn, self.tick, self.ready, *life = state
        self.body.x, self.body.y, self.body.z = x, y, z
        self.body.rise, self.body.grounded = rise, bool(grounded)
        for hole in holes:
            self.ground.field.restore(hole)
        self.made.clear()
        self.blows.clear()
        self.casts.clear()
        self.rites.clear()
        self.life = Life(*life)

    def warn(self, number: int, coming: Coming) -> None:
        match coming:
            case Threat():
                self.threats[number] = coming
            case Lesson():
                self.lessons[number] = coming
            case Calm():
                self.calms[number] = coming
            case Harmony():
                self.harmonies[number] = coming
            case Oath():
                self.oaths[number] = coming
            case Deal():
                self.deals[number] = coming
            case Key():
                self.keys[number] = coming
            case Gift():
                self.gifts[number] = coming
            case Turned():
                self.turnings[number] = coming
            case Reading():
                self.readings[number] = coming
            case Sheet():
                self.sheets[number] = coming

    def see(self, beat: int, glimpses: tuple[Glimpse, ...], people: "tuple[Passer, ...]" = ()) -> None:
        self.sights[beat], self.crowds[beat] = glimpses, people
        for old in [each for each in self.sights if each <= beat - KEEP]:  # not every beat has a picture
            del self.sights[old], self.crowds[old]

    def forget(self, tick: int) -> None:
        """Attacks and lessons that both sides agree are over."""
        self.threats = {number: threat for number, threat in self.threats.items() if threat.at > tick}
        self.lessons = {number: lesson for number, lesson in self.lessons.items() if lesson.at > tick}
        self.harmonies = {number: each for number, each in self.harmonies.items() if each.at > tick}
        self.oaths = {number: each for number, each in self.oaths.items() if each.at > tick}
        self.deals = {number: each for number, each in self.deals.items() if each.at > tick}
        self.gifts = {number: each for number, each in self.gifts.items() if each.at > tick}
        self.keys = {number: each for number, each in self.keys.items() if each.at > tick}
        self.turnings = {number: each for number, each in self.turnings.items() if each.at > tick}
        self.sheets = {number: each for number, each in self.sheets.items() if each.at > tick}
        self.readings = {number: each for number, each in self.readings.items() if each.at > tick}
        attackers = {threat.creature for threat in self.threats.values()}
        self.calms = {number: calm for number, calm in self.calms.items() if calm.at > tick or calm.creature in attackers}


def confirm[**P](rule: Callable[Concatenate[Person, P], bool]) -> Callable[Concatenate[Person, P], bool]:
    """Make a function an action. Its name is what goes in the packet."""
    name = rule.__name__
    if name in RULES:
        raise ValueError(f"there is already an action called {name}")

    really: Callable[..., bool] = rule

    def able(who: Person, /, *args: Any) -> bool:
        """Whoever lies where they fell can only wait."""
        return (not who.life.down or name in LYING) and really(who, *args)

    RULES[name] = able

    @wraps(rule)
    def act(who: Person, /, *args: P.args, **kwargs: P.kwargs) -> bool:
        if kwargs:
            raise TypeError(f"{name}: give arguments in order, that is how they are sent")
        if not all(isinstance(a, int) for a in args):
            raise TypeError(f"{name}: whole numbers only, or the two sides could round differently")
        happened = able(who, *args)
        if happened and who.link is not None:
            who.link.note((name, tuple(int(a) for a in args if isinstance(a, int))))
        return happened

    return act


def _agreed(deed: Deed) -> Deed:
    """A deed as both sides can know it. How long a fire still burns only the server counts, and news of that is always a moment late."""
    if not isinstance(deed, Mark) or not any(work is not None and work.fire for work in (deed.now, deed.was)):
        return deed
    return replace(deed, now=deed.now and replace(deed.now, fire=0), was=deed.was and replace(deed.was, fire=0))


def seal(after: int, calls: tuple[Call, ...], who: Person) -> int:
    """What was tried, and what came of it, in one number. It takes in the seal before it,
    so agreeing on this one is agreeing on everything since the player arrived."""
    story = (after, calls, who.state(), [_BALL(hole) for hole in who.made], who.blows, who.casts, who.rites, [_agreed(deed) for deed in who.deeds])
    return int.from_bytes(blake2b(repr(story).encode(), digest_size=8).digest())


@dataclass(frozen=True, slots=True)
class Packet:
    who: int
    after: int  # the seal this one follows
    seen: int  # how much of the news the player had when it began
    calls: tuple[Call, ...]
    seal: int


@dataclass(frozen=True, slots=True)
class Verdict:
    """The server's answer to one packet."""

    true: bool
    seal: int  # the last one that holds
    state: State  # where the player stands by it


@dataclass(frozen=True, slots=True)
class News:
    """Something that happened to a player's world and that they did not do themselves.
    Numbered for each player, so their packets can say how much of it they had heard."""

    number: int
    what: Removal | Coming | Burst | Keen | Deed


@dataclass(frozen=True, slots=True)
class Sight:
    """The creatures near a player, as they are at one beat of the server's clock."""

    beat: int
    creatures: tuple[Glimpse, ...]
    flames: tuple[tuple[int, int, int, int, int, int], ...] = ()  # who threw it, where it is, how strong, what kind
    pools: tuple[PoolSeen, ...] = ()
    people: "tuple[Passer, ...]" = ()
    fires: tuple[tuple[int, int, int, int], ...] = ()  # what is burning near, and how tall


@dataclass(frozen=True, slots=True)
class Passer:
    """Another player, as they are at one beat."""

    number: int
    x: int
    y: int
    z: int
    heading: int  # clockwise from the grain's north, a full turn is 65536
    pitch: int
    held: int
    doing: int  # a bit each for: shield up, sitting, gliding, in the air, countering, in a boat, on an engine, and so on: see `GUARDS`
    health: int  # of 256
    tier: int = 2  # how good what they hold is
    shield: int = -1  # and their shield, or none
    worn: tuple[int, ...] = ()  # armour
    host: int = 0  # whose ride they are in, if it is somebody else's
    seat: int = 0
    way: int = 0  # which way their ride points, as `heading`
    beasts: tuple[int, ...] = ()  # the guardians that watch over them while they sleep, 1 + kind * 4 + rank
    held_at: tuple[int, ...] = ()  # which way a weapon is held back, as `blade.angles`, while one is
    stroke: tuple[int, ...] = ()  # and their last swing, for a moment: its tick, from where, to where, and how hard
    light: int = 0  # what they carry that burns: see lights.py


@dataclass(frozen=True, slots=True)
class Intro:
    """Who somebody is and what they look like. Told once, and again when it changes."""

    number: int
    name: str
    title: str
    icon: str
    species: int
    colours: tuple[int, ...]
    worn: tuple[int, ...]
    asleep: bool = False  # they are not playing, and lie where they were


@dataclass(frozen=True, slots=True)
class Gone:
    number: int


@dataclass(frozen=True, slots=True)
class Said:
    """Words from someone, or from the server itself."""

    number: int
    name: str
    text: str


@dataclass(frozen=True, slots=True)
class Facing:
    """Which way a player looks, for the others to see. Nothing depends on it, so nobody seals it."""

    heading: int
    pitch: int


@dataclass(frozen=True, slots=True)
class Say:
    text: str


@dataclass(frozen=True, slots=True)
class Style:
    """What a player calls themselves, and the colours they wear. No rule ever reads it."""

    title: str
    icon: str
    colours: tuple[int, ...] = ()


GUARDS, SITS, GLIDES, FLOATS, COUNTERS_NOW, SAILS, DRIVES, HANGS, WINGS, SLEEPS, PULLS = (1 << i for i in range(11))
SHOWN: Final = 32  # ticks for which a swing is told: a few beats, so that it is in at least one
SEEN_FAR: Final = 400 * STEPS_PER_M  # how far off other players are seen
MAGMA_BURNS: Final = 12 * POINT  # a second
PVP_WINDUP, PVP_LEAP = 26, 10  # ticks between a swing and its landing, and how many of those are too late to step aside
CHAT_MOST: Final = 200
ICONS: Final = ("sword", "wand", "beads", "bow", "daggers", "staff", "greatsword", "shield", "hammer", "leaf", "flame", "drop", "moon", "sun", "skull", "star")

type Message = Verdict | News | Sight | Intro | Gone | Said | Wet | Mist | Clock
type Aside = Facing | Say | Style  # what a player says that is no action


@dataclass(frozen=True, slots=True)
class Clock:
    """How old the world was when this server's count of beats began, and what weather was ordered. See heavens.py and weather.py."""

    since: int
    omen: Omen | None = None


@dataclass(frozen=True, slots=True)
class Welcome:
    """What a player is told on arrival."""

    number: int
    seal: int  # the one their first packet follows
    body: Body
    life: Life
    holes: tuple[Removal, ...]  # everything dug before they came
    admin: bool
    pvp: bool
    mark: int
    works: tuple[Work, ...]
    taken: tuple[tuple[int, int, int], ...]  # what grew once and is not there now
    clock: Clock = Clock(0)
    commons: tuple[tuple[int, int], ...] = ()  # places that are everyone's: see Ground.shared
    resting: tuple[Rest, ...] = ()  # whose walls are tougher just now
    homes: tuple[tuple[int, int], ...] = ()  # the starts round which everybody has land: see lots.py
    lots: tuple[Lot, ...] = ()
    razed: tuple[int, ...] = ()  # what those began with and is not there now. `works` has none of what still is as it was
    rings: int = RINGS  # how far out from a start homes go
    cleared: tuple[tuple[int, int], ...] = ()  # starts round which no tree grows


class Post(Protocol):
    """Carries packets to the server and messages back, in order. A network goes here."""

    def send(self, packet: Packet) -> None:
        ...

    def tell(self, what: Aside) -> None:
        ...

    def collect(self) -> list[Message]:
        """What has arrived. Must not block."""
        ...


class Link:
    """A player's end. Calls go in by themselves; `listen` once a frame does the rest."""

    def __init__(self, number: int, who: Person, post: Post, last: int, clock: Clock = Clock(0)) -> None:
        self.number = number
        self.confirmed = 0  # packets
        self.refused = 0
        self._who = who
        self._post = post
        self._last = last  # the seal the next packet follows
        self._seen = self._seen_first = 0
        self.beat = 0  # the latest sight
        self.clock = clock
        self.flames: tuple[tuple[int, int, int, int, int, int], ...] = ()  # in the air, thrown by anyone
        self.pools: tuple[PoolSeen, ...] = ()
        self.fires: tuple[tuple[int, int, int, int], ...] = ()
        self.wet: dict[int, Wet] = {}  # what stands in every basin we know of
        self.mist: dict[int, Mist] = {}  # and what hangs over them
        self.poured: set[int] = set()  # and which of them changed
        self.keen: list[Keen] = []  # critical hits, likewise
        self.bursts: list[Burst] = []  # for the screen to show, and then clear
        self.battered: list[Work] = []  # what somebody else is breaking, for the ear
        self.known: dict[int, Intro] = {}  # other players
        self.said: list[Said] = []  # for the screen, too
        self._calls: list[Call] = []
        self._waiting: list[Callable[[], None]] = []
        # Sent and not yet answered: the seal, the holes it covers, who waits on it.
        self._sent: deque[tuple[int, list[Removal], list[Callable[[], None]], list[Deed]]] = deque()
        who.link = self

    @property
    def age(self) -> int:
        """Of the world, in beats: what time it is, and what the weather does, follow from it."""
        return self.clock.since + self.beat

    def note(self, call: Call) -> None:
        if not self._calls:
            self._seen_first = self._seen
        self._calls.append(call)
        if len(self._calls) >= BUNDLE:
            self.send()

    def tell(self, what: Aside) -> None:
        self._post.tell(what)

    def when_true(self, then: Callable[[], None]) -> None:
        """Run this once everything done so far is confirmed. If it is refused, never."""
        if self._calls:
            self._waiting.append(then)
        elif self._sent:
            self._sent[-1][2].append(then)
        else:
            then()

    def send(self) -> None:
        """Seal what is waiting and send it."""
        if not self._calls:
            return
        calls = tuple(self._calls)
        sealed = seal(self._last, calls, self._who)
        self._sent.append((sealed, list(self._who.made), self._waiting, list(self._who.deeds)))
        self._post.send(Packet(self.number, self._last, self._seen_first, calls, sealed))
        self._last, self._waiting = sealed, []
        self._calls.clear()
        self._who.made.clear()
        self._who.deeds.clear()
        self._who.blows.clear()
        self._who.casts.clear()
        self._who.rites.clear()

    def _settled(self, news: Deed) -> None:
        """The server has spoken about something we may have changed too. If ours is refused, that is not to be undone any more. But a fire that burnt down a bit
        changes nothing about what we did with it: only, if that is undone, it goes back to what is left now."""
        for deeds in (*(deeds for *_, deeds in self._sent), self._who.deeds):
            if isinstance(news, Mark) and news.now is not None and news.now.piece.stoked:
                deeds[:] = [replace(deed, was=news.now) if isinstance(deed, Mark) and deed.was is not None and replace(deed.was, fire=news.now.fire) == news.now else deed
                            for deed in deeds]
                if all(not isinstance(deed, Mark) or deed.number != news.number or deed.was == news.now for deed in deeds):
                    continue
            deeds[:] = [deed for deed in deeds if not (
                deed.number == news.number if isinstance(deed, Mark) and isinstance(news, Mark) else deed == news)]

    def listen(self) -> bool:
        """Take in what the server said. False if the player was put back."""
        held = True
        self._who.ground.furnish_near(self._who.body.x, self._who.body.y)
        for message in self._post.collect():
            if isinstance(message, Sight):
                self._who.see(message.beat, message.creatures, message.people)
                self.beat, self.flames, self.pools, self.fires = message.beat, message.flames, message.pools, message.fires
            elif isinstance(message, News):
                match message.what:
                    case Removal():
                        self._who.ground.field.remove(message.what)
                    case Mark() | Taken() | Rest() | Grant():
                        self._who.ground.apply(message.what)
                        self._settled(message.what)
                        if isinstance(message.what, Mark) and message.what.was and message.what.now and message.what.now.hurt > message.what.was.hurt:
                            self.battered.append(message.what.now)
                    case Keen():
                        self.keen.append(message.what)
                    case Burst():
                        self.bursts.append(message.what)
                    case _:
                        self._who.warn(message.number, message.what)
                self._seen = message.number
            elif isinstance(message, Wet):
                self.wet[message.number] = message
                self.poured.add(message.number)
            elif isinstance(message, Mist):
                self.mist[message.number] = message
            elif isinstance(message, Clock):
                self.clock = message
            elif isinstance(message, Intro):
                self.known[message.number] = message
            elif isinstance(message, Gone):
                self.known.pop(message.number, None)
            elif isinstance(message, Said):
                self.said.append(message)
            elif message.true:
                sealed, _, waiting, _ = self._sent.popleft()
                if sealed != message.seal:
                    raise RuntimeError("the server answered a packet that was not next")
                self.confirmed += 1
                self._who.forget(message.state[_TICK])
                for then in waiting:
                    then()
            else:
                # What came after it stood on it, so that goes too.
                undone = [hole for _, holes, _, _ in self._sent for hole in holes] + self._who.made
                self._who.restore(message.state, undone, [deed for *_, deeds in self._sent for deed in deeds] + self._who.deeds)
                self._sent.clear()
                self._calls.clear()
                self._waiting = []
                self._last = message.seal
                self.refused += 1
                held = False
        return held


@dataclass(slots=True)
class Guest:
    """A player, and what the server remembers about trusting them."""

    name: str
    person: Person
    last: int  # the last seal that holds
    time: float  # ticks they may still use
    heard: float
    noted: float  # when their place was last written down
    post: list[Message] = field(default_factory=list[Message])
    told: list[News] = field(default_factory=list[News])  # lately
    forgotten: int = 0  # and how many before those
    later: dict[int, Mark] = field(default_factory=dict[int, Mark])  # what moved or was filled too far off to matter at once, by the piece
    cost: float = 0.0  # seconds of our time that what they said has taken, until somebody takes them off
    refused: int = 0
    wet: dict[int, int] = field(default_factory=dict[int, int])  # what they know of each basin
    mist: dict[int, int] = field(default_factory=dict[int, int])  # and of each cloud
    air: Reading = Reading(0, 72, 100, ())  # what they last heard about it
    aired: int = -99  # and the beat they did
    scalded: int = -99  # the beat magma last had them
    blown: int = -99  # and a blast
    dozing: tuple[int, ...] = ()  # who sleeps near them
    fates: list[int] = field(default_factory=list[int])  # where each legend waits, of a million. Nobody is told
    dealt: tuple[float, int] = (0.0, 0)  # when the last round was, by our clock and by theirs
    facing: Facing = Facing(0, 0)
    style: Style = Style("", "")
    spoke: float = -9.0
    met_point: int = -1  # the last blade they held back that somebody ran onto, by the tick it was
    flags: list[str] = field(default_factory=list[str])  # things no honest player can send

    def hear(self, what: Removal | Coming | Burst | Keen | Deed) -> None:
        self.told.append(News(self.next, what))
        self.post.append(self.told[-1])
        if len(self.told) > REMEMBERS:  # they have long heard of the older half, or their line is so far behind that it makes no difference
            self.forgotten += REMEMBERS // 2
            del self.told[: REMEMBERS // 2]

    @property
    def next(self) -> int:
        """The number of the next news for them."""
        return self.forgotten + len(self.told) + 1


def _filled(deed: Mark) -> bool:
    """Did somebody only put something in, or take it out, or has it burnt down a bit?"""
    return deed.now is not None and deed.was is not None and deed.now == replace(deed.was, bag=deed.now.bag, fire=deed.now.fire)


def _slight(deed: Mark) -> bool:
    """Is it something that can happen many times a second, and of which only the last counts?"""
    return deed.now is not None and deed.was is not None and (deed.now.moves and deed.was.moves or _filled(deed))


class Claim(NamedTuple):
    """A packet that is being judged, and how things stood before."""

    guest: Guest
    packet: Packet
    before: State
    started: int  # their tick
    stood: tuple[int, int, int]
    had: tuple[int, int, int]  # falls, creatures felled, and what they rode
    now: float


class Server:
    """The world as it really is. Everything a player does is only a claim until it is here."""

    def __init__(self, ground: Ground, clock: Callable[[], float] = time.perf_counter,
                 store: Store | None = None, wild: Wild | None = None, dev: bool = False,
                 admins: Sequence[str] = (), survival: bool = False, pvp: bool = True,
                 stepper: Stepper = step, homes: tuple[tuple[int, int], ...] = (), rings: int = RINGS) -> None:
        """With `dev`, everyone who joins is an admin: see admin.py. Otherwise only those named are. Round `homes` everybody gets land of their own: see lots.py."""
        self.wild, self._dev, self._admins = wild, dev, {name.lower() for name in admins}
        self._survival, self.pvp = survival, pvp
        self.fluids = Fluids(ground, stepper)
        self.fluids.spares = self._spared
        self.damp = Damp(ground, self.fluids)
        self.charges = charges.Charges(ground)
        self._flashes: deque[tuple[int, Flash]] = deque()  # to be shown at a beat
        self._codes = store.codes() if store else {}  # what each lock wants to hear. Nobody is told
        self._tries: dict[tuple[str, int], tuple[int, float]] = {}  # and who has been guessing
        self.arrived = 0  # everyone who ever came in since we began
        self.beat = 0
        self._quiet_since = 0
        self.since = int(store.fact("age", "0")) if store else 0  # how old the world was then
        self.omen: Omen | None = None
        self.dice = Random()  # what it rolls is nobody's to know
        self._began = clock()
        self.guests: dict[int, Guest] = {}
        self.asleep = sleepers.Sleepers()  # everyone else who ever was here
        self._ground = ground
        self._clock = clock
        self._store = store
        old = store.holes() if store else []
        ground.field.load(old)
        self.news = old  # every hole there is
        for work in store.works() if store else ():
            ground.works.put(work.number, work)
        if homes:
            ground.lots.starts, ground.lots.rings, ground.lots.gone = homes, rings, store.razed() if store else set()
            for lot in store.lots() if store else ():
                if lot.start < len(homes):
                    ground.lots.put(lot, None)
                    ground.furnish(lot)
        self._taken = store.taken() if store else {}  # and when that was
        ground.taken |= set(self._taken)
        self.tallies = tallies.Tallies(store.tallies() if store else None)
        self._minute = clock()
        self._stood: dict[int, tuple[int, int]] = {}  # where those who fence were a beat ago
        self._basins: dict[int, int] = {}  # which version of each is written down
        for number, corner, owner, still, cells in store.basins() if store else ():
            self.fluids.restore(number, corner, owner, still, cells)
            self._basins[number] = self.fluids.basins[number].version
        self._grown = clock()
        self._ghosts: dict[int, float] = {}  # and when each ghost step goes
        self._moved: set[int] = set()  # wagons and bodies whose place is not written down yet
        self._filled: set[int] = set()  # and chests, with what is in them
        self._held: dict[int, tuple[int, Mark]] = {}  # what changed again before everybody was to hear of it, and who did that
        self._shown: dict[int, float] = {}  # when they last did
        self._undated: set[int] = {number for number, work in ground.works.all.items() if work.kind == wards.PILE and not work.fell}
        self._burning: set[int] = {number for number, work in ground.works.all.items() if work.fire}  # furnaces
        self._burnt = clock()
        self._swept = clock()
        self._changes = 0
        self.haven: tuple[tuple[int, int], ...] = ()  # round these places nobody can be hurt by another player
        if wild and store:
            wild.pools = {pool.cell: pool for pool in store.pools()}
            wild.elites = {one.number: one for one in store.elites()}
            wild.hosts = store.hosts()
            turn, *quiet = store.fact("quiet", "0").split()
            wild.quiet, self._quiet_since = set(map(int, quiet)), int(turn)
        if store:
            self._put_to_bed(store)

    def _put_to_bed(self, store: Store) -> None:
        """Everyone the save knows has a body in the world, where they left it."""
        rows = store.everyone()
        for name, body, life, _ in rows:
            if 0 < store.gone_since(name) < time.time() - sleepers.FADES:
                continue  # they are still known, but no longer to be seen: see `_fade`
            self.arrived += 1
            person = Person(body, self._ground, life=life, pvp=self.pvp, mark=mark(name), number=self.arrived, asleep=True)
            title, icon, colours = store.style(name)
            if not store.gone_since(name):  # from before that was written down
                store.was_here(name)
            self.asleep.all[self.arrived] = sleepers.Sleeper(name, person, title, icon, colours, since=store.gone_since(name) or time.time())
            self._rest(person)
        hosts = {name: host for name, _, _, host in rows}
        for each in self.asleep.all.values():
            life, host = each.person.life, hosts[each.name]
            if life.riding == rides.ABOARD:  # they sat in somebody's ride, who has another number today
                life.host = self.asleep.of(host) if host else 0
        for name in store.broken:
            print(f"[lore] the profile of {name} does not fit its seal: somebody has changed it outside the game")

    def join(self, name: str, body: Body, species: int = 0) -> Welcome:
        """Let a player in: where and who they last were, or here and new."""
        number, had_land = self.asleep.of(name), self._ground.lots.of(mark(name)) is not None
        was = self.asleep.all.pop(number, None)
        known = True
        if was is not None:
            body, life = was.person.body, Life(**{each: getattr(was.person.life, each) for each in KEPT})
            lot = self._land_for(name, body)
        else:
            old = self._store.find(name) if self._store else None
            lot = self._land_for(name, body)
            body, found = old or (Body(*lots.doorstep(self._ground, lot)) if lot else body, None)
            life, known = found or born(species, (body.x, body.y, body.z), self._survival), found is not None
            if life.riding == rides.ABOARD:  # numbers of another day
                life.riding = life.host = life.seat = 0
            self.arrived += 1
            number = self.arrived
        if lot and known and not had_land and life.lived < lots.VISIT:  # they only looked in, and their home has gone to somebody else since: they begin at the new one
            body, known = Body(*lots.doorstep(self._ground, lot)), False
            life.riding = life.host = life.seat = 0
        if lot and not known:
            bed = lots.bed(self._ground.lots.put_up[lot.key])
            life.bed_x, life.bed_y, life.bed_z = bed.x, bed.y, bed.z + STEPS_PER_M // 2
        life.survival, life.camped, life.shield = int(self._survival), 0, 0
        if life.riding == rides.ABOARD and self._person(life.host) is None:
            life.riding = life.host = life.seat = 0
        settle(life)
        if not self.since:  # the first who ever comes to a world finds it morning
            self._turn_to(until(self.beat, body.x, body.y, MORNING) + 1)
        admin = self._dev or name.lower() in self._admins
        person = Person(Body(*astuple(body)), self._ground, life=Life(*astuple(life)), admin=admin, pvp=self.pvp, mark=mark(name), number=number)
        self._rest(person)
        first, now = seal(number, (), person), self._clock()
        self.guests[number] = Guest(name, person, first, BANK, now, now)
        if self.wild:
            self.wild.busy.pop(number, None)  # their ticks begin again, and by the old ones nothing would come for them for as long as they had been here
        self.guests[number].fates = self._store.fates(name) if self._store else [randbelow(TOP) for _ in range(6)]
        self.guests[number].style = Style(*self._store.style(name)) if self._store else Style("", "")
        for other in (*self.guests, *self.asleep.all):
            if other != number:
                self.guests[number].post.append(self._intro(other))
        if not had_land and self._ground.lots.of(person.mark):
            self.guests[number].post.append(Said(0, "", "You have a home here: a square kilometre of land, with a house on it, that nobody else can change. The map shows it"))
        if was is not None and was.tale:
            self.guests[number].post += [Said(0, "", line) for line in ("While you slept:", *was.tale[-6:])]
        self._everyone(self._intro(number), but=number)
        begun = self._begun()
        return Welcome(number, first, Body(*astuple(body)), life, tuple(self.news), admin, self.pvp, mark(name), self.built(begun), tuple(self._ground.taken), Clock(self.since, self.omen), self._ground.commons, tuple(self._ground.resting.values()),
                       self._ground.lots.starts, tuple(self._ground.lots.all.values()), tuple(number for number in begun if number not in self._ground.works.all), self._ground.lots.rings, self._ground.lots.cleared)

    def _land_for(self, name: str, body: Body) -> Lot | None:
        """The home of somebody who comes in: the one they have, or else the nearest that is free. Nothing where there are none, or no more."""
        ground, who = self._ground, mark(name)
        if (had := ground.lots.of(who)) is not None or not ground.lots.starts:
            return had
        self._take_back()
        tried = 0
        for square in lots.free(ground, body.x, body.y):
            at = lots.spot(ground, *square)
            tried += square not in ground.lots.barren  # by the sea there are many of those, and each is asked about only once
            if at is not None:
                lot = Lot(*square, who, name, *at, ground.height(*at))
                made = Grant(lot, None)
                ground.apply(made)
                ground.furnish(lot)
                self._pass_on(0, [made])
                return lot
            if tried == 60:
                break
        return None

    def _take_back(self) -> None:
        """A home goes to somebody else once its owner has been away for long, if they never changed a thing on it. Sooner if they only ever looked in."""
        ground = self._ground
        here = {mark(guest.name) for guest in self.guests.values()}
        dozing = {each.name.lower(): each.person.life for each in self.asleep.all.values()}
        for lot in list(ground.lots.all.values()):
            gone = self._store.gone_since(lot.name) if self._store else 0
            if lot.owner in here or lot.friends or not 0 < gone < time.time() - lots.AFTER_VISIT:
                continue
            if gone >= time.time() - lots.AWAY and not self._looked_in(lot.name, dozing.get(lot.name.lower())):
                continue
            pieces = ground.lots.put_up[lot.key]
            if any((now := ground.works.all.get(number)) is None or replace(now, open=False) != work for number, work in pieces.items()):
                continue
            if any(number not in pieces and ground.lots.at(work.x, work.y) == lot for number, work in ground.works.all.items()) or any(ground.lots.at(hole.x, hole.y) == lot for hole in self.news):
                continue
            made = Grant(None, lot)
            ground.apply(made)
            self._pass_on(0, [made])

    def _looked_in(self, name: str, life: Life | None) -> bool:
        """Has this player, who is not here, hardly played at all? `life` is theirs if they lie asleep in the world."""
        if life is None and self._store and (old := self._store.find(name)):
            life = old[1]
        return life is not None and life.lived < lots.VISIT

    @property
    def age(self) -> int:
        """Of the world, in beats."""
        return self.since + self.beat

    def _turn_to(self, since: int, omen: Omen | None = None) -> None:
        self.since, self.omen, self.fluids.since = since, omen, since
        self._everyone(Clock(since, omen))

    def is_admin(self, name: str) -> bool:
        return name.lower() in self._admins

    def make_admin(self, name: str) -> bool:
        """Somebody who is here may give orders, from the next time they come: both sides have to know it from the first step."""
        guest = next((guest for guest in self.guests.values() if guest.name.lower() == name.lower()), None)
        if guest is None:
            return False
        self._admins |= {name.lower()}
        guest.post.append(Said(0, "", "You are an admin here now. Leave and come back, and / gives orders"))
        return True

    def is_here(self, name: str) -> bool:
        return any(guest.name.lower() == name.lower() for guest in self.guests.values())

    def _begun(self) -> dict[int, Work]:
        """What every home began with. Whoever comes knows that already."""
        return {number: work for pieces in self._ground.lots.put_up.values() for number, work in pieces.items()}

    def built(self, begun: dict[int, Work] | None = None) -> tuple[Work, ...]:
        """All that stands and is not as a home begins."""
        begun = self._begun() if begun is None else begun
        return tuple(work for number, work in self._ground.works.all.items() if begun.get(number) != work)

    def leave(self, number: int) -> None:
        """A player goes. Where they stand is written down."""
        guest = self.guests.pop(number, None)
        if guest is None:
            return
        person, life = guest.person, guest.person.life
        self._lay_down(guest)
        for each in self.guests.values():
            each.dozing = ()
        life.sitting = life.guarding = life.wings = life.gliding = life.dragging = 0
        life.cocked = -1
        if life.sheet:
            runes.let_go(life)
        person.link, person.asleep = None, True
        self.asleep.all[number] = sleepers.Sleeper(guest.name, person, guest.style.title, guest.style.icon, guest.style.colours, guest.facing.heading, since=time.time())
        if self._store:
            self._store.was_here(guest.name)
        self._everyone(self._intro(number))
        self._rest(person)

    def _lay_down(self, guest: Guest) -> None:
        """Write down where somebody stops, and whether they do so at rest: see sleepers.py."""
        life = guest.person.life
        life.camped = sleepers.rests(guest.person)
        life.shield = sleepers.shield(guest.person) if life.camped else 0
        self._note(guest.name, guest.person)

    def _rest(self, person: Person) -> None:
        """What somebody built is tougher while they are away and at rest beside it, and no longer when that is over."""
        body, had = person.body, self._ground.resting.get(person.mark)
        tougher = sleepers.toughness(person.life) if person.asleep and person.life.camped else 0
        if tougher or had:
            now = Rest(person.mark, body.x, body.y, tougher)
            self._ground.apply(now)
            self._pass_on(0, [now])

    def _person(self, number: int) -> Person | None:
        """Whoever has this number, awake or asleep."""
        guest, asleep = self.guests.get(number), self.asleep.all.get(number)
        return guest.person if guest else asleep.person if asleep else None

    def _note(self, name: str, person: Person) -> None:
        """Write down where somebody is, and who."""
        if self._store:
            if self._filled:  # or what they took out of a chest could be written down twice, or nowhere
                self._settle_down()
            life = person.life
            host = self.guests.get(life.host) or self.asleep.all.get(life.host) if life.riding == rides.ABOARD else None
            self._store.leave(name, person.body, life, host.name if host else "")

    def _everyone(self, what: Message, but: int = 0) -> None:
        for number, guest in self.guests.items():
            if number != but:
                guest.post.append(what)

    def _intro(self, number: int) -> Intro:
        guest = self.guests.get(number)
        if guest is None:
            each = self.asleep.all[number]
            return Intro(number, each.name, each.title, each.icon, each.person.life.species, each.colours, each.person.life.worn, True)
        return Intro(number, guest.name, guest.style.title, guest.style.icon, guest.person.life.species, guest.style.colours, guest.person.life.worn)

    def say(self, text: str) -> None:
        """Words from the server itself."""
        self._everyone(Said(0, "", text[:CHAT_MOST]))

    def aside(self, number: int, what: Aside) -> None:
        """Something a player says that is no action. None of it is believed, only passed on."""
        guest = self.guests.get(number)
        if guest is None:
            return
        match what:
            case Facing():
                if type(what.heading) is int and type(what.pitch) is int:
                    guest.facing = Facing(what.heading % 65536, max(-16384, min(what.pitch, 16384)))
            case Say():
                now = self._clock()
                text = words(what.text, CHAT_MOST)
                if text and now - guest.spoke > 0.4:
                    guest.spoke = now
                    self._everyone(Said(number, guest.name, text))
            case Style():
                colours = what.colours if isinstance(what.colours, tuple) else ()  # pyright: ignore[reportUnnecessaryIsInstance]  # off the wire
                if len(colours) <= 8 and all(type(c) is int and 0 <= c < 1 << 24 for c in colours):
                    guest.style = Style(words(what.title, 24), what.icon if what.icon in ICONS else "", colours)
                    if self._store:
                        self._store.dress(guest.name, guest.style.title, guest.style.icon, colours)
                    self._everyone(self._intro(number), but=number)

    def _mapped(self) -> Nearby[Passer]:
        """Everybody who plays, as the others see them, by where they are."""
        return Nearby(SEEN_FAR, ((guest.person.body.x, guest.person.body.y, self._passer(number, guest)) for number, guest in self.guests.items()))

    def _crowd(self, number: int, among: Nearby[Passer] | None = None, made: dict[int, Passer] | None = None) -> tuple[Passer, ...]:
        """The other players near this one. Whoever asks for many at once hands in the map, and the sleepers `made` already: everybody sees the same of them."""
        mine = self.guests[number].person.body
        seen = [each for _, _, each in (among or self._mapped()).to(mine.x, mine.y) if each.number != number]
        made = {} if made is None else made
        for other in self.guests[number].dozing:
            sleeper = self.asleep.all.get(other)
            if sleeper is None or max(map(abs, apart(mine.x, mine.y, sleeper.person.body.x, sleeper.person.body.y))) > SEEN_FAR:
                continue
            if other not in made:
                made[other] = self._dozer(other, sleeper)
            seen.append(made[other])
        return tuple(seen)

    def _passer(self, number: int, guest: Guest) -> Passer:
        """What everybody near sees of a player."""
        person, body, life = guest.person, guest.person.body, guest.person.life
        doing = (GUARDS * life.guarding | SITS * bool(life.sitting) | GLIDES * (bool(life.wings) or person.tick < life.gliding) | FLOATS * (not body.grounded)
                 | COUNTERS_NOW * (person.tick - life.raised < 20) | SAILS * (life.riding == 1) | DRIVES * (life.riding == 2) | HANGS * (life.riding == 3)
                 | WINGS * life.wings | PULLS * bool(life.dragging))
        return Passer(number, body.x, body.y, body.z, guest.facing.heading, guest.facing.pitch, life.held, doing,
                      max(life.vigour, 0) * 256 // max(life.most_vigour, 1), *in_arms(life), life.worn, life.host if life.riding == 4 else 0,
                      life.seat, round(math.atan2(life.way_x, life.way_y) / math.tau * 65536) % 65536, (), *self._wields(person), life.light)

    @staticmethod
    def _dozer(number: int, each: sleepers.Sleeper) -> Passer:
        """And of one who is not here."""
        life, body = each.person.life, each.person.body
        doing = SLEEPS | SITS * (life.camped == sleepers.IN_MEDITATION) | SAILS * (life.riding == 1) | DRIVES * (life.riding == 2) | HANGS * (life.riding == 3)
        return Passer(number, body.x, body.y, body.z, each.heading, 0, 9, doing, max(life.vigour, 0) * 256 // max(life.most_vigour, 1), 0, -1, life.worn,
                      life.host if life.riding == 4 else 0, life.seat, round(math.atan2(life.way_x, life.way_y) / math.tau * 65536) % 65536,
                      tuple(1 + beast.kind * 4 + beast.rank for beast in guardians_of(life)))

    @staticmethod
    def _wields(person: Person) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """What others see of somebody's weapon: where it is held, and the swing they have just thrown."""
        life = person.life
        held = angles((life.cock_x, life.cock_y, life.cock_z)) if life.cocked >= 0 else ()
        if not 0 <= person.tick - life.swung < SHOWN or life.held not in MELEE:
            return held, ()
        return held, (life.swung, *angles((life.from_x, life.from_y, life.from_z)), *angles((life.to_x, life.to_y, life.to_z)), life.force)

    def _strike_back(self, number: int, each: sleepers.Sleeper, by: int) -> None:
        """Guardians go for a player who strikes the one they watch over, if they are near enough. It is told ahead, like any blow."""
        attacker, body = self.guests.get(by), each.person.body
        fangs = mods.mighty(each.person.life, guardians.fangs(each.person.life))
        if attacker is None or not self.pvp or not fangs or self.beat - each.bit < guardians.REST // BEAT:
            return
        there = attacker.person.body
        if max(map(abs, (*apart(body.x, body.y, there.x, there.y), there.z - body.z))) > sleepers.WATCHES or self._at_peace(there) or self._at_peace(body):
            return
        each.bit = self.beat
        blow = Threat(-number, attacker.person.tick + PVP_WINDUP, body.x, body.y, body.z, fangs, 0, PVP_LEAP, PVP_WINDUP, 3 * STEPS_PER_M // 2)
        attacker.person.warn(attacker.next, blow)
        attacker.hear(blow)
        each.tale.append(f"Your guardians went for {attacker.name}")

    def _run_sleepers(self) -> None:
        """Those who are not here fly on, if they had somewhere to go, and are there to be seen."""
        asleep = self.asleep
        if not asleep.all:
            return
        everyone = {number: each.person for number, each in asleep.all.items()} | {number: guest.person for number, guest in self.guests.items()}
        asleep.fly(self.beat, ((guest.person.body.x, guest.person.body.y) for guest in self.guests.values()), BEAT, everyone)
        for number, guest in self.guests.items():
            if (self.beat + number) % 16 == 0:
                guest.dozing = tuple(asleep.near(guest.person.body.x, guest.person.body.y, SEEN_FAR + 300 * STEPS_PER_M))
        if self.wild:
            self._guard_beds(self.wild)
        if self.beat % (60 * 16) == 0:
            for each in asleep.all.values():
                if each.person.life.course == orbs.GOING or each.person.life.riding == rides.ABOARD:
                    self._note(each.name, each.person)

    def _guard_beds(self, wild: Wild) -> None:
        """What hunts comes to those who sleep, and their guardians are up. Near somebody awake it is all there to be seen. Elsewhere it is asked now and then: see sleepers.py."""
        for hit in wild.mauled:
            if hit.number in self.asleep.all:
                self._hit_asleep(hit.number, hit.damage, 0, hit.energy, KINDS[wild.creatures[hit.creature].kind].name if hit.creature in wild.creatures else "")
        wild.mauled.clear()
        for number, person in wild.abed.items():
            if (self.beat + number) % 32 == 0 and (fangs := mods.mighty(person.life, guardians.fangs(person.life))):
                near = [c for c in wild.creatures.values() if herds.hostile(c) and max(map(abs, (*apart(person.body.x, person.body.y, c.x, c.y), c.z - person.body.z))) < sleepers.WATCHES]
                if near:
                    wild.hurt(min(near, key=lambda c: max(map(abs, apart(person.body.x, person.body.y, c.x, c.y)))).number, fangs)
        for number, each in list(self.asleep.all.items()):
            if (self.beat + number) % (10 * 16) == 0:
                guardians.mend(each.person.life, sleepers.HEALS)
            if number in wild.abed:
                continue
            kind = sleepers.visitor(wild, each, self.beat, number, self.dice)
            if not kind:
                continue
            strikes, harm_, beaten = sleepers.fight(wild, each, kind, self.dice)
            falls, name = each.person.life.falls, KINDS[kind].name
            for _ in range(strikes):
                if each.person.life.falls == falls:
                    self._hit_asleep(number, harm_, 0, KINDS[kind].energy, name)
            if each.person.life.falls == falls:
                each.tale.append(f"{things.an(name)} came in the night, and your guardians made an end of it" if beaten else f"{things.an(name)} found you, and lost interest")

    def _fade(self) -> None:
        """Nobody lies about for ever. Whoever has been away for two weeks is written down and no longer there, until they are back."""
        for number, each in list(self.asleep.all.items()):
            if time.time() - each.since > sleepers.FADES:
                self._note(each.name, each.person)
                del self.asleep.all[number]
                each.person.life.camped = 0
                self._rest(each.person)
                self._everyone(Gone(number))

    def _hit_asleep(self, number: int, damage: int, by: int, energy: int, what: str = "", magic: bool = False) -> None:
        """Somebody hurts whoever sleeps, or something does. They cannot meet it. What becomes of them they find out when they wake."""
        each = self.asleep.all[number]
        person, life = each.person, each.person.life
        if self._in_haven(person.body.x, person.body.y) or by in self.guests and (self._at_peace(person.body) or self._at_peace(self.guests[by].person.body)):
            return
        falls, cargo, at = life.falls, life.hitched, Body(*astuple(person.body))
        beasts = {beast.axis: beast.name for beast in guardians_of(life)}
        if by in self.guests:
            self.tallies.blow(self.guests[by].person.mark, person.mark, self._clock())
            self.tallies.deed(self.guests[by].name, "struck asleep", person.mark)
        self._strike_back(number, each, by)
        if life.shield:
            kept = min(damage, life.shield)
            life.shield, damage = life.shield - kept, damage - kept
            if not life.shield:
                each.tale.append("The shield round you broke")
            if not damage:
                return
        struck(person, damage, energy, magic)
        still = {beast.axis for beast in guardians_of(life)}
        each.tale += [f"Your {beast} fell for you" for axis, beast in beasts.items() if axis not in still]
        if life.falls > falls:
            work = self._ground.works.all.get(cargo)
            if work is not None and work.aboard:  # what they had aboard stays where they fell
                life.hitched = 0
                person.do(Mark(cargo, replace(work, x=at.x, y=at.y, z=self._ground.top(at.x, at.y), aboard=False), work))
            self.tallies.add(each.name, "knocked out")
            life.down = life.camped = life.shield = 0
            self._rest(person)
            attacker = self.guests.get(by)
            whom = f" by {attacker.name}" if attacker else f" by {things.an(what).lower()}" if what else ""
            each.tale.append(f"You were knocked out in your sleep{whom}. What you had lies where you slept")
            self._everyone(Said(0, "", f"{each.name} was knocked out in their sleep{whom}"))
        self._pass_on(by if by in self.guests else 0, [])
        self._pass_on(0, list(person.deeds))
        person.deeds.clear()
        person.made.clear()
        person.felt.clear()
        person.blows.clear()
        person.rites.clear()
        self._note(each.name, person)

    def close(self) -> None:
        """Write down where everyone stands, and shut the book."""
        if self._store:
            self._settle_down()
            self._keep_count()
            if self.wild:
                for pool in self.wild.pools.values():
                    self.wild.rest(pool)
                self._store.keep(list(self.wild.pools.values()))
            for guest in self.guests.values():
                self._lay_down(guest)
            for each in self.asleep.all.values():
                if each.person.life.riding or each.person.life.camped:
                    self._note(each.name, each.person)
            self._store.settle("age", str(self.age))
            self._store.close()

    def confirm(self, packet: Packet) -> bool:
        """Did this happen? If so it now has. If not, nothing has changed."""
        claim = self._claim(packet)
        if claim is None:
            return False
        return self._settle_claim(claim, self._wrong(claim.guest, packet, claim.started))

    def confirm_all(self, packets: Sequence[Packet], enough: Callable[[], bool] = lambda: False) -> list[bool | Exception | None]:
        """The same for many, and what broke for those that broke something. Whoever sent several has them judged in that order.

        Most of the work is to live through what each says. `crew` does that for many at once, for those who can't be in each other's way: see `_apart`.
        After them come the others, one by one, and whoever was refused or broke something, once more: nobody shall lose anything because two threads met.
        Once it is `enough`, whatever still waits is left: there it says None. Everybody has had one packet judged by then.
        What comes of it all is done here, in that order too. So it is always as if the packets had come one after another, only not quite as they stand here.
        """
        answers: list[bool | Exception | None] = [False] * len(packets)
        waiting = list(enumerate(packets))
        while waiting:
            if len(waiting) < len(packets) and enough():
                for at, _ in waiting:
                    answers[at] = None
                break
            first: dict[int, tuple[int, Packet]] = {}
            waiting = [each for each in waiting if first.setdefault(each[1].who, each) is not each]
            claims = [(at, claim) for at, packet in first.values() if (claim := self._claim(packet)) is not None]
            in_turn: list[tuple[int, Claim]] = []
            while claims:
                together, claims = self._apart(claims)
                if len(together) < 2:  # nobody is won by it
                    in_turn += together + claims
                    break
                for (at, claim), good in zip(together, crew().each(self._try, [claim for _, claim in together]), strict=True):
                    if not good:
                        in_turn.append((at, claim))
                        continue
                    began = time.perf_counter()
                    try:
                        answers[at] = self._settle_claim(claim, None)
                    except Exception as why:  # one player's packet must not stop everyone's world
                        answers[at] = why
                    claim.guest.cost += time.perf_counter() - began
            for at, claim in in_turn:
                claim.guest.person.still, began = False, time.perf_counter()
                try:
                    answers[at] = self._settle_claim(claim, self._wrong(claim.guest, claim.packet, claim.started))
                except Exception as why:
                    answers[at] = why
                claim.guest.cost += time.perf_counter() - began
        return answers

    def _apart(self, claims: "list[tuple[int, Claim]]") -> "tuple[list[tuple[int, Claim]], list[tuple[int, Claim]]]":
        """Which of these can be judged at once, and which have to wait for that: at first all who change nothing but themselves, and with them whoever digs or
        builds with nobody near. Once only such are left, as many of them as are far enough from one another."""
        together: list[tuple[int, Claim]] = []
        others: list[tuple[int, Claim]] = []
        filled: set[tuple[int, int]] = set()  # where somebody is
        for each in claims:
            person = each[1].guest.person
            does = person.life.dragging or person.life.hitched or any(name in DOES for name, _ in each[1].packet.calls)  # what they pull along moves too
            person.still = not does
            if does:
                others.append(each)
            else:
                together.append(each)
                filled.add((person.body.x >> _SQUARE, person.body.y >> _SQUARE))
        later: list[tuple[int, Claim]] = []
        for each in others:
            person = each[1].guest.person
            body, across, along = person.body, person.body.x >> _SQUARE, person.body.y >> _SQUARE
            # Squares do not fit over the edge of a face, and an admin's arm is long.
            edge = min(body.x % (2 * FACE_STEPS), FACE_STEPS - body.x % (2 * FACE_STEPS), body.y, FACE_STEPS - body.y) < 3 << _SQUARE
            if edge or person.admin or any((across + i, along + j) in filled for i in (-1, 0, 1) for j in (-1, 0, 1)):
                later.append(each)
            else:
                together.append(each)
                filled.add((across, along))
        return together, later

    def _try(self, claim: "Claim") -> bool:
        """Runs beside others like it, on another thread. If it is not so, they are as they were."""
        person, began = claim.guest.person, time.perf_counter()
        try:
            if self._wrong(claim.guest, claim.packet, claim.started) is None:
                return True
        except Exception:  # it is looked at again, and then this comes out if it was not for the others
            pass
        finally:
            person.still = False
            claim.guest.cost += time.perf_counter() - began
        person.restore(claim.before, person.made, list(person.deeds))
        person.felt.clear()
        person.lit.clear()
        return False

    def _claim(self, packet: Packet) -> "Claim | None":
        """Somebody says that this happened. Nothing if that is not worth a look."""
        guest = self.guests.get(packet.who)
        # A packet that follows a refused one was sent before the player could know. It
        # never stood on anything, so there is nothing to answer.
        if guest is None or packet.after != guest.last:
            return None
        person = guest.person
        now = self._clock()
        # One part in a hundred extra, or two honest clocks would drift apart.
        guest.time = min(guest.time + (now - guest.heard) * TICKS * 1.01, BANK)
        guest.heard = now
        return Claim(guest, packet, person.state(), person.tick, (person.body.x, person.body.y, person.body.z), (person.life.falls, person.life.felled, person.life.riding), now)

    def _settle_claim(self, claim: "Claim", wrong: str | None) -> bool:
        """They lived through it. Now the world hears what came of that, or else they are put back."""
        guest, packet, before, started, stood, had, now = claim
        person, falls = guest.person, had[0]
        if wrong is None:
            guest.last = packet.seal
            guest.time -= person.tick - started
            self._count(guest, stood, had, person.tick - started)
            self.tallies.add(guest.name, "made", sum(name == "craft" for name, _ in packet.calls))
            self._tell(packet.who, person.made)
            self._pass_on(packet.who, person.deeds)
            if self._store:
                if person.made:
                    self._store.dig(guest.name, person.made)
                if now - guest.noted > NOTED:
                    self._note(guest.name, person)
                    self._store.settle("age", str(self.age))
                    guest.noted = now
            person.made.clear()
            person.deeds.clear()
            if person.life.falls > falls and len(self.guests) > 1:
                self._everyone(Said(0, "", f"{guest.name} was knocked out"))
            for blow in person.blows:
                worse = self._ruin(person)
                damage, fire, cold, shock = (part * worse // 100 for part in (blow.damage, blow.fire, blow.cold, blow.shock))
                if blow.creature < 0:
                    self._fight(packet.who, -blow.creature, damage, (person.body.x, person.body.y, person.body.z), brings=blows.Marks(blow.push, blow.gouges, blow.breaks))
                elif self.wild:
                    hunter = self.wild.creatures.get(blow.creature)
                    if hunter and -hunter.prey in self.asleep.all:
                        self.tallies.deed(guest.name, "defended", self.asleep.all[-hunter.prey].person.mark)
                    self.wild.hurt(blow.creature, damage, packet.who, bool(blow.sword), (blow.east, blow.north), parts=(fire, cold, shock), keen=worse > 100, breaks=blow.breaks)
                    self.wild.mark(blow.creature, damage, fire > 0, cold > 0, shock > 0)
                    self.wild.shake(blow.creature, damage, (blow.east, blow.north), blow.push, blow.gouges, blow.breaks)
            if self.wild:
                for cast in person.casts:
                    worse = self._ruin(person)
                    self.wild.launch(cast._replace(hurt=cast.hurt * worse // 100), packet.who, worse > 100)
            for rite in person.rites:
                self._carry_out(packet.who, rite)
            person.blows.clear()
            person.casts.clear()
            person.rites.clear()
            person.forget(person.tick)
        else:
            # The ground may have changed under them and the news not reached them yet.
            # That is nobody's fault. Without it, their machine must have known better.
            if not self._upset(packet, person.body):
                guest.flags.append(wrong)
            person.restore(before, person.made, list(person.deeds))
            guest.refused += 1
        person.felt.clear()  # a server feels nothing
        person.lit.clear()
        guest.post.append(Verdict(wrong is None, guest.last, person.state()))
        return wrong is None

    def _ruin(self, person: Person) -> int:
        """Percent of its usual harm that a blow of theirs does: 100, or more if it is a critical one. Nobody can know before it is struck."""
        found = mods.critical(person.life)
        return found.harm if self.dice.randrange(100_000) < found.chance else 100

    def _carry_out(self, by: int, rite: Rite) -> None:
        mine = self.guests[by]
        body = mine.person.body
        if rite.what == "lure":
            rank = LEGEND if legend(mine.person, rite.kind, mine.fates[rite.kind]) else answer(
                mine.person, rite.kind, rite.amount, self.dice)
            if rank is not None:
                oath = Oath(mine.person.tick + WARNING, rite.kind, rank)
                mine.person.warn(mine.next, oath)
                mine.hear(oath)
            return
        if rite.what == "deal":
            self._deal(mine)
            return
        if rite.what == "pour":
            x, y, z = rite.at
            if not (rite.kind == MAGMA and self._in_haven(x, y)):
                self.fluids.pour(x, y, z, rite.kind, rite.amount, mine.person.mark, by)
            return
        if rite.what == "hurl":
            east, north, up = rite.row
            self.charges.throw(rite.kind, by, rite.at, (east, north, up))
            return
        if rite.what == "shear":
            if self.wild and (many := herds.shear(self.wild, rite.at[0], body)):
                self._hand(mine, Gift(mine.person.tick + WARNING, things.WOOL, many))
            return
        if rite.what == "scoop":
            x, y, z = rite.at
            lava = any(self._ground.molten(x + dx, y + dy) for dx, dy in ((0, 0), (STEPS_PER_M, 0), (-STEPS_PER_M, 0), (0, STEPS_PER_M), (0, -STEPS_PER_M)))
            gift = Gift(mine.person.tick + WARNING, rite.kind, int(lava and abs(z - self._ground.water(x, y)) < 2 * STEPS_PER_M or self.fluids.scoop(*rite.at)))
            mine.person.warn(mine.next, gift)
            mine.hear(gift)
            return
        if rite.what == "balm":
            self.fluids.release(*rite.at, BALM, rite.amount, rite.kind)
            for near in self.guests.values():
                there, life = near.person.body, near.person.life
                if near is not mine and life.vigour < life.most_vigour and max(map(abs, (*apart(rite.at[0], rite.at[1], there.x, there.y), there.z - rite.at[2]))) < 3 * STEPS_PER_M:
                    if not self.tallies.hurt_by_somebody(near.person.mark, self._clock()):
                        self.tallies.deed(mine.name, "healed", near.person.mark)
            return
        if rite.what == "hour":
            later, omen = until(self.age, body.x, body.y, rite.kind / 256), self.omen
            self._turn_to(self.since + later, omen and replace(omen, begins=omen.begins + later, ends=omen.ends + later))
            return
        if rite.what == "omen":
            self._turn_to(self.since, Omen(rite.kind, body.x, body.y, 6000 * STEPS_PER_M, self.age, self.age + 16 * rite.amount) if rite.amount else None)
            return
        if rite.what in ("forge", "inlay"):
            was = rite.at[0]
            if rite.what == "forge":
                now = gems.forged(was, rite.amount, self.dice, rite.kind)
            else:
                piece = things.like(mine.person.life, was)
                now = gems.inlaid(piece, rite.amount, self.dice) if piece and gems.free(piece) else was
            if things.unworn(now) != things.unworn(was):
                turned = Turned(mine.person.tick + WARNING, was, now)
                mine.person.warn(mine.next, turned)
                mine.hear(turned)
            return
        if rite.what == "infuse":
            was = things.like(mine.person.life, rite.at[0])
            if was:
                self._hand(mine, Turned(mine.person.tick + WARNING, rite.at[0], things.unworn(mods.infused(was, rite.row, rite.amount, self.dice))))
            return
        if rite.what == "sheet":
            self._hand(mine, Sheet(mine.person.tick + WARNING, randbits(62) | 1))
            return
        if rite.what == "rune":
            self._hand(mine, Gift(mine.person.tick + WARNING, runes.made(rite.size, rite.kind, rite.amount, rite.at[0], self.dice), 1))
            return
        if rite.what in ("lock", "unlock"):
            self._at_a_lock(mine, rite)
            return
        if rite.what == "ignite":
            self.damp.light(*rite.at, by, rite.amount)
            return
        if rite.what == "elite":
            if self.wild:
                fiends.order_elite(self.wild, body, rite.kind, rite.amount, bool(rite.size))
            return
        if rite.what == "duel":
            if self.wild and (wrong := fiends.order_duel(self.wild, body, rite.kind, rite.amount)):
                mine.post.append(Said(0, "", wrong))
            return
        if rite.what in ("spawn", "pool", "clear"):
            if self.wild:
                self.wild.ordered(body, rite.what, rite.amount, rite.kind, rite.size)
            return
        if rite.what != "touch":
            if self.wild:
                self.wild.at_a_pool(body, rite.what, rite.amount, by)
            return
        kind = mine.person.life.leaning - 1
        if self._store and kind >= 0 and low(mine.person.life, kind) >= TOP:
            self._store.review(mine.name, kind, mine.person.life)
        for number, guest in self.guests.items():  # everyone sitting near is drawn in
            other = guest.person
            if number != by and other.life.sitting and max(
                    map(abs, (*apart(body.x, body.y, other.body.x, other.body.y), body.z - other.body.z))) < NEAR * STEPS_PER_M:
                harmony = Harmony(other.tick + WARNING, rite.amount)
                other.warn(guest.next, harmony)
                guest.hear(harmony)

    def _hand(self, guest: Guest, coming: Coming) -> None:
        """Tell somebody of something that is on its way to them."""
        guest.person.warn(guest.next, coming)
        guest.hear(coming)

    def look_ahead(self) -> None:
        """Have the rivers found where somebody may be going."""
        for guest in self.guests.values():
            waters.ahead(self._ground.seed, guest.person.body.x, guest.person.body.y)

    def _in_haven(self, x: int, y: int) -> bool:
        return any(max(map(abs, apart(*each, x, y))) < HAVEN for each in self.haven)

    def _at_peace(self, body: Body) -> bool:
        """Is this somewhere no player can hurt another, nor strike from? Near a start it is so, and on anybody's land."""
        return self._in_haven(body.x, body.y) or self._ground.lots.at(body.x, body.y, body.z) is not None

    def _spared(self, x: int, y: int, owner: int, by: int) -> bool:
        """Nothing burns near home, and where players leave each other in peace, nobody's work but one's own."""
        return self._in_haven(x, y) or (not self.pvp and owner not in (0, by)) or bool(by) and self._ground.lots.bars(by, x, y) is not None

    def _run_fluids(self) -> None:
        """Let everything wet move a beat, do what it does to whoever stands in it, and tell those near."""
        fluids = self.fluids
        if not (fluids.basins or fluids.gone or fluids.clouds or fluids.cleared):
            return
        fluids.run(self.beat)
        for work in fluids.made:
            if work.number not in self._ground.works.all:
                made = Mark(work.number, work, None)
                self._ground.apply(made)
                self._pass_on(0, [made])
        fluids.made.clear()
        for deed in fluids.burnt:
            if not isinstance(deed, Mark) or self._ground.works.all.get(deed.number) == deed.was:
                self._ground.apply(deed)
                self._pass_on(0, [deed])
        fluids.burnt.clear()
        if self.wild and self.beat % 4 == 0:
            for creature in list(self.wild.creatures.values()):
                kind, _, by = fluids.at(creature.x, creature.y, creature.z)
                if kind == WATER:
                    creature.burning = 0
                elif kind == MAGMA:
                    self.wild.hurt(creature.number, MAGMA_BURNS // 2, by, fire=True)
        for number, guest in self.guests.items():
            body = guest.person.body
            kind, _, by = fluids.at(body.x, body.y, body.z)
            if kind == MAGMA and self.beat - guest.scalded >= 8:
                guest.scalded = self.beat
                burn = Threat(-(by or number), guest.person.tick + PVP_WINDUP, body.x, body.y, body.z, MAGMA_BURNS, 0, PVP_LEAP, PVP_WINDUP, STEPS_PER_M,
                              energy=HEAT)
                guest.person.warn(guest.next, burn)
                guest.hear(burn)
            for basin in fluids.basins.values():
                if guest.wet.get(basin.number) != basin.version and self.beat % 2 == 0:
                    x, y, _ = basin.spot(32, 32, 0)
                    if max(map(abs, apart(body.x, body.y, x, y))) < SEEN_FAR:
                        guest.wet[basin.number] = basin.version
                        guest.post.append(basin.sent())
            for gone in fluids.gone:
                if guest.wet.pop(gone, None):
                    guest.post.append(Wet(gone, 0, 0, 0, b""))
        fluids.gone.clear()
        self._run_clouds()

    def _run_charges(self, bursts: list[Burst]) -> None:
        """Whatever somebody threw, and what lava does to those in it."""
        if self.wild:
            for x, y, z, kin in self.wild.fumes:
                self.fluids.release(x, y, z, DAMP if kin == 3 else STEAM, 60_000 if kin == 3 else 30_000, 9 if kin == 3 else 0 if kin == 4 else 120)
            self.wild.fumes.clear()
        for each in self.charges.step():
            home_ground = self._in_haven(each.x, each.y)
            what = charges.CHARGES[each.thing]
            bursts.append(Burst(each.x, each.y, each.z, 5 * STEPS_PER_M, 256, each.by, {COLD: 41, SHOCK: 43}.get(what.kind, 1), joules=0 if what.kind == COLD else what.joules // 100))
            if self.wild:
                self.wild.noises.append((each.x, each.y))
            if home_ground or self._ground.lots.bars(self._mark_of(each.by), each.x, each.y, each.z):
                continue  # a bang, and no more
            self.damp.blasts.append(charges.burst(each))
            made = charges.hole(self._ground, each)
            if made is not None:
                self.damp.holes.append(made)
            charges.after(self.fluids, each)
            if what.melts:
                self._melt(each, what.melts)
        if self.beat % 8 == 0:
            for number, guest in self.guests.items():
                body = guest.person.body
                if self._ground.molten(body.x, body.y) and body.z < self._ground.water(body.x, body.y) + STEPS_PER_M // 4:
                    burn = Threat(-number, guest.person.tick + PVP_WINDUP, body.x, body.y, body.z, MAGMA_BURNS, 0, PVP_LEAP, PVP_WINDUP, 3 * STEPS_PER_M, energy=HEAT)
                    self._hand(guest, burn)

    def _melt(self, each: "charges.Thrown", much: int) -> None:
        """Thermite goes through whatever it lies against, metal first."""
        near = [work for work in self._ground.works.near(each.x, each.y, 3 * STEPS_PER_M) if work.stands and abs(work.z - each.z) < 4 * STEPS_PER_M and work.piece.boxes]
        if near:
            work = min(near, key=lambda work: (not work.piece.metal, sum(map(abs, apart(each.x, each.y, work.x, work.y)))))
            self._dent(work, much if work.piece.metal else much // 2, each.by)
        self.fluids.pour(each.x, each.y, each.z + STEPS_PER_M // 4, MAGMA, 2 * FULL, 0, each.by)

    def _mark_of(self, number: int) -> int:
        """Of whoever has this number, also once they have left."""
        person = self._person(number)
        return person.mark if person else 0

    def _dent(self, work: Work, much: int, by: int) -> None:
        """Harm to something somebody built. What gives way is gone, and what was kept in it lies there."""
        if self._spared(work.x, work.y, work.owner, self._mark_of(by)) or work.piece.wild and work.kind not in PASSING or work.aboard:
            return
        hurt = work.hurt + self._ground.withstood(work, much)
        if by in self.guests and work.stands and not work.piece.wild and work.owner not in (0, self.guests[by].person.mark):
            self.tallies.deed(self.guests[by].name, "battered", work.owner)
        if hurt < work.piece.hale * 10:
            self._become(work, replace(work, hurt=hurt))
            return
        self._become(work, None)
        if work.bag:
            spilled = wards.heap(work.bag, work.x, work.y, work.z, self.beat, 0)
            self._ground.apply(spilled)
            self._pass_on(0, [spilled])

    def _run_damp(self, bursts: list[Burst]) -> None:
        """Gas in the mines, and the fire that finds it."""
        damp, ground = self.damp, self._ground
        if self.beat % 8 == 0:
            damp.look((body.x, body.y, body.z) for body in (guest.person.body for guest in self.guests.values()) if body.z < ground.height(body.x, body.y) - 2 * STEPS_PER_M)
        gases = [cloud for cloud in self.fluids.clouds.values() if GASES[cloud.gas].burns]
        if gases or damp.blasts:
            if (now := ground.changes + len(self.news)) != self._changes:
                self._changes = now
                damp.changed()
        if gases:
            for burst in bursts:
                if burst.joules:
                    damp.light(burst.x, burst.y, burst.z, burst.by, burst.joules)
            for by, x, y, z in self.wild.alight() if self.wild else ():
                damp.light(x, y, z, by)
        if gases and self.beat % 8 == 0:
            for x, y, z, _ in self.fluids.fires:
                damp.light(x, y, z, 0, 10 * SPARK)
            for cloud in gases:
                x, y, z = cloud.x + 16 * STEPS_PER_M, cloud.y + 16 * STEPS_PER_M, cloud.z + 11 * STEPS_PER_M
                glows = [work for work in ground.works.near(x, y, 24 * STEPS_PER_M) if work.glow]
                if any(damp.light(work.x, work.y, work.z + STEPS_PER_M // 2, 0) for work in glows):
                    break
                if self.fluids.shines(x, y, z) and damp.light(x, y, z, 0, 10 * SPARK):
                    break
        while self._flashes and self._flashes[0][0] <= self.beat:
            at = self._flashes.popleft()[1]
            force = min(harm(at.kind, at.joules // MEETS) // POINT, 400)
            bursts.append(Burst(at.x, at.y, at.z, STEPS_PER_M * 3 // 2 + min(force, 120) * STEPS_PER_M // 50, 40 + min(force, 215), 0, {COLD: 41, SHOCK: 43}.get(at.kind, 1)))
            if self.wild:
                self.wild.noises.append((at.x, at.y))
        if not damp.blasts:
            return
        damp.step(self._scorch)
        self._flashes.extend((self.beat + 6, flash) for flash in damp.flashes)  # just as it can be felt
        for by, vein in damp.blown:
            gone = Taken(*vein.name)
            if vein.name not in ground.taken and not self._spared(vein.x, vein.y, 0, self._mark_of(by)):
                ground.apply(gone)
                self._pass_on(0, [gone])
        damp.blown.clear()
        for hole in damp.holes:
            ground.field.remove(hole)
        for by, met in damp.struck:
            for number, much in met.items():
                found = ground.works.all.get(number)
                if found is not None and much // charges.DENTS:
                    self._dent(found, much // charges.DENTS, by)
        damp.struck.clear()
        self._tell(0, damp.holes)
        if self._store and damp.holes:
            self._store.dig("the world", damp.holes)
        damp.holes.clear()

    def _scorch(self, by: int, kind: int, joules: dict[tuple[int, int, int], int]) -> None:
        """The front of a blast is in these cells: tell whoever stands there how much of it goes into them."""
        def felt(x: int, y: int, z: int, tall: int) -> int:
            return harm(kind, max(joules.get((x // STEPS_PER_M, y // STEPS_PER_M, z // STEPS_PER_M + up), 0) for up in range(tall)))
        for number, guest in self.guests.items():
            body = guest.person.body
            hurt = felt(body.x, body.y, body.z, 2)
            if hurt >= POINT and self.beat - guest.blown > 24:
                guest.blown = self.beat
                # Away from where more of it is. That is from next to them, or a wall behind them would stand in between.
                away = [felt(body.x + dx, body.y + dy, body.z, 2) - felt(body.x - dx, body.y - dy, body.z, 2) for dx, dy in ((STEPS_PER_M, 0), (0, STEPS_PER_M))]
                x, y = (at + (part > 0) * STEPS_PER_M // 8 - (part < 0) * STEPS_PER_M // 8 for at, part in zip((body.x, body.y), away, strict=True))
                brings = blows.marks(blows.BLOWN, hurt, kind)
                blow = Threat(-(by or number), guest.person.tick + PVP_WINDUP, x, y, body.z, hurt, 0, PVP_LEAP, PVP_WINDUP, 8 * STEPS_PER_M, energy=kind,
                              stuns=80 if kind == SHOCK else 0, **brings._asdict())
                guest.person.warn(guest.next, blow)
                guest.hear(blow)
        for number in dict.fromkeys(n for guest in self.guests.values() for n in guest.dozing) if self.pvp else ():
            person = self._person(number)
            if person is not None and number in self.asleep.all and (hurt := felt(person.body.x, person.body.y, person.body.z, 2)) >= POINT:
                self._hit_asleep(number, hurt, by, kind)
        if self.wild:
            for creature in list(self.wild.creatures.values()):
                hurt = felt(creature.x, creature.y, creature.z, 1)
                if hurt:
                    self.wild.hurt(creature.number, hurt, by, fire=kind == BLAST, energy=kind)
                    self.wild.mark(creature.number, hurt, False, kind == COLD, kind == SHOCK)

    def _run_clouds(self) -> None:
        """Tell those near what hangs in the air."""
        clouds = self.fluids.clouds
        for guest in self.guests.values():
            body = guest.person.body
            for cloud in clouds.values():
                if self.beat % 4 == 0 and guest.mist.get(cloud.number) != cloud.version and max(map(abs, apart(
                        body.x, body.y, cloud.x, cloud.y))) < SEEN_FAR:
                    guest.mist[cloud.number] = cloud.version
                    guest.post.append(cloud.sent())
            for gone in self.fluids.cleared:
                if guest.mist.pop(gone, None):
                    guest.post.append(Mist(gone, 0, 0, 0, 0, b""))
        self.fluids.cleared.clear()

    def _read_air(self) -> None:
        """Tell everyone what the air is like where they are, when it has changed enough to feel. See needs.py."""
        for number, guest in self.guests.items():
            if (self.beat + number) % 4 or self.beat - guest.aired < 6:
                continue
            now = Reading(guest.person.tick + WARNING * 3 // 4, *needs.read(self._ground, self.fluids, guest.person, self.age, self.omen))
            if needs.differs(guest.air, now):
                guest.air, guest.aired = now, self.beat
                guest.person.warn(guest.next, now)
                guest.hear(now)

    def _fight(self, by: int, at: int, damage: int, where: tuple[int, int, int], energy: int = FORCE, brings: blows.Marks = blows.Marks()) -> None:
        """One player's blow on its way to another. It is told ahead like any other, so it can be met, blocked or stepped out of."""
        attacker, victim = self.guests.get(by), self.guests.get(at)
        if self.pvp and at in self.asleep.all and damage > 0:
            self._hit_asleep(at, damage, by, energy, magic=energy != FORCE)
            return
        if not self.pvp or attacker is None or victim is None or by == at or damage <= 0:
            return
        body = victim.person.body
        if self._at_peace(body) or self._at_peace(attacker.person.body):
            return
        if self.tallies.blow(attacker.person.mark, victim.person.mark, self._clock()):
            self.tallies.deed(attacker.name, "struck first", victim.person.mark)
        threat = Threat(-by, victim.person.tick + PVP_WINDUP, *where, damage, attacker.person.life.able("defending"), PVP_LEAP, PVP_WINDUP,
                        3 * STEPS_PER_M // 2, energy=energy, magic=energy != FORCE, **brings._asdict())  # an arrow is all force, and nothing else that flies is
        victim.person.warn(victim.next, threat)
        victim.hear(threat)

    def _run_points(self, wild: Wild) -> None:
        """Who is about to run onto a blade that is held out? See points.py. They are told ahead, like of any blow, and can still stop. For karma it is nobody's first strike."""
        fencers = {number: c for number, c in wild.creatures.items() if c.fights and c.mood != Mood.DOWN}
        stood, self._stood = self._stood, {number: (c.x, c.y) for number, c in fencers.items()}
        paces: dict[int, tuple[int, int]] = {}
        for number, c in fencers.items():
            east, north = apart(*stood.get(number, (c.x, c.y)), c.x, c.y)
            paces[number] = east * TICKS // BEAT, north * TICKS // BEAT
        for number, guest in self.guests.items():
            me, life = guest.person, guest.person.life
            if points.out(life, me.tick) and guest.met_point != life.cocked:
                look, far, mine = (life.cock_x, life.cock_y, life.cock_z), points.reach(life.held), (points.weight(me), points.ran(me))
                for other, each in self.guests.items() if self.pvp else ():
                    you = each.person.body
                    at = (*apart(me.body.x, me.body.y, you.x, you.y), you.z - me.body.z)
                    if other == number or each.person.life.down or self._at_peace(you) or self._at_peace(me.body) or not (
                            hurt := points.meets(at, look, far, PVP_WINDUP, mine, (points.weight(each.person), points.ran(each.person)))):
                        continue
                    self._spit(each, -number, (me.body.x, me.body.y, me.body.z), mine[1], far, points.sharpened(life, hurt), points.brings(life, points.sharpened(life, hurt)))
                    guest.met_point = life.cocked
                    break
                for other, c in fencers.items():
                    at = (*apart(me.body.x, me.body.y, c.x, c.y), c.z - me.body.z)
                    if guest.met_point != life.cocked and (hurt := points.meets(at, look, far, 0, mine, (heft(c), paces[other]))):
                        guest.met_point, hurt = life.cocked, points.sharpened(life, hurt)
                        wild.hurt(other, hurt, number, True, at[:2])
                        wild.shake(other, hurt, at[:2], *points.brings(life, hurt))
            for other, c in fencers.items():
                f, at = c.fights, (*apart(c.x, c.y, me.body.x, me.body.y), me.body.z - c.z)
                if f and f.point and not life.down and (hurt := points.meets(
                        at, (round(math.sin(c.heading) * 1024), round(math.cos(c.heading) * 1024), 0), duelists.reach(c), PVP_WINDUP, (heft(c), paces[other]), (points.weight(me), points.ran(me)))):
                    hurt = points.sharpened(f.life, hurt)
                    self._spit(guest, other, (c.x, c.y, c.z), paces[other], duelists.reach(c), hurt, points.brings(f.life, hurt))
                    f.point, f.rest = 0, min(f.rest, BEATS // 4)

    def _spit(self, victim: Guest, by: int, at: tuple[int, int, int], goes: tuple[int, int], reach: int, hurt: int, brings: blows.Marks) -> None:
        """Tell somebody what they are running onto. It is where they will be if they run on, so whoever stops or turns is out of it."""
        x, y, _ = home(at[0] + goes[0] * PVP_WINDUP // TICKS, at[1] + goes[1] * PVP_WINDUP // TICKS)
        threat = Threat(by, victim.person.tick + PVP_WINDUP, x, y, at[2], hurt, 0, PVP_LEAP, PVP_WINDUP, 3 * STEPS_PER_M // 2, fiend=by > 0, share=100, arm=reach, **brings._asdict())
        victim.person.warn(victim.next, threat)
        victim.hear(threat)

    def _shot(self, by: int, at: int, damage: int, where: tuple[int, int, int], energy: int, brings: blows.Marks) -> None:
        """What a creature let fly has reached a player."""
        victim, archer = self.guests.get(at), self.wild.creatures.get(by) if self.wild else None
        if at in self.asleep.all and damage > 0:
            self._hit_asleep(at, damage, 0, energy, KINDS[archer.kind].name if archer else "", energy != FORCE)
        elif victim is not None and damage > 0:
            # It has hit already, so there is nothing left to aim: that comes late, or it would be over before the news of it is there.
            threat = Threat(by, victim.person.tick + PVP_WINDUP, *where, damage, 0, 2, PVP_WINDUP, 3 * STEPS_PER_M // 2, fiend=True, energy=energy, magic=energy != FORCE, **brings._asdict())
            victim.person.warn(victim.next, threat)
            victim.hear(threat)
            if archer is not None:
                duelists.hit(archer, at, victim.person, threat.at)

    def _at_a_lock(self, guest: Guest, rite: Rite) -> None:
        """Set a lock, or hear someone try one. Five wrong rows, and it is deaf to them for a while."""
        number, code = rite.amount, rite.kind
        if rite.what == "lock":
            self._codes[number] = code
            if self._store:
                self._store.remember(number, code)
            return
        now = self._clock()
        wrong, since = self._tries.get((guest.name, number), (0, 0.0))
        if now - since > 300:
            wrong = 0
        right = wrong < 5 and self._codes.get(number) == code
        self._tries[guest.name, number] = (0 if right else wrong + 1), now
        said = Key(guest.person.tick + WARNING, number, right)
        guest.person.warn(guest.next, said)
        guest.hear(said)

    def _pass_on(self, by: int, deeds: Sequence[Deed]) -> None:
        """Tell the others what somebody changed, and write it down."""
        for deed in deeds:
            self._spread(by, deed)
            match deed:
                case Taken():
                    name = deed.x, deed.y, deed.place
                    if deed.back:
                        self._taken.pop(name, None)
                    else:
                        self._taken[name] = time.time()
                    if self._store:
                        self._store.take(name, None if deed.back else self._taken[name])
                case Mark():
                    if deed.now and deed.now.fire:
                        self._burning.add(deed.number)
                    if deed.now and deed.was and deed.now.moves and deed.now == replace(deed.was, x=deed.now.x, y=deed.now.y, z=deed.now.z, turn=deed.now.turn):
                        self._moved.add(deed.number)  # it only went somewhere, and does so ten times a second: see `_settle_down`
                    elif _filled(deed):
                        self._filled.add(deed.number)
                    elif self._store:
                        self._store.build(deed.number, deed.now)
                        if deed.now is None and any(deed.number in pieces for pieces in self._ground.lots.put_up.values()):
                            self._store.raze(deed.number)
                    if deed.now is None:
                        self._codes.pop(deed.number, None)
                        self._ghosts.pop(deed.number, None)
                    elif deed.now.kind in totems.TOTEMS:
                        self._ghosts[deed.number] = self._clock() + totems.STANDS
                    elif deed.now.kind in PASSING:
                        most = mods.unique(self.guests[by].person.life, "ghost slab") if by in self.guests else 0
                        self._ghosts[deed.number] = self._clock() + (STANDS if deed.now.kind == GHOST else self.dice.uniform(LEAST_SLAB, max(most, LEAST_SLAB)))
                    elif deed.now.kind == wards.PILE and not deed.now.fell:
                        self._undated.add(deed.number)
                case Grant():
                    if self._store:
                        self._store.grant(deed.now, deed.was)
                case Rest():
                    pass  # it is in the save as part of whoever rests

    def _spread(self, by: int, deed: Deed) -> None:
        """Tell everybody but who did it. What rolls, and a chest that somebody fills, can change many times a second. Of that they only hear how it is now, now and then."""
        if isinstance(deed, Mark):
            if _slight(deed):
                self._held[deed.number] = by, deed
                self._catch_up(deed.number)
                return
            self._held.pop(deed.number, None)
            for guest in self.guests.values():
                guest.later.pop(deed.number, None)
        for number, guest in self.guests.items():
            if number != by:
                guest.hear(deed)

    def _catch_up(self, number: int) -> None:
        """Tell of a piece that rolls or is filled, if it is time to. Whoever is far off hears of it once a second."""
        now = self._clock()
        if now - self._shown.get(number, -9.0) < OFTEN:
            return
        self._shown[number] = now
        by, deed = self._held.pop(number)
        if deed.now is None:
            return
        said = replace(deed, was=None)  # everybody knows how it was, and half as much is to be sent
        for each, guest in self.guests.items():
            if each == by and not deed.now.piece.stoked:  # of a fire they only know how it was before it burnt down
                guest.later.pop(number, None)
            elif max(map(abs, apart(guest.person.body.x, guest.person.body.y, deed.now.x, deed.now.y))) > SEEN_FAR:
                guest.later[number] = said
            else:
                guest.later.pop(number, None)
                guest.hear(said)

    def _tell_the_rest(self) -> None:
        now = self._clock()
        self._shown = {number: at for number, at in self._shown.items() if now - at < 1}
        for guest in self.guests.values():
            for deed in guest.later.values():
                guest.hear(deed)
            guest.later.clear()

    def _regrow(self) -> None:
        """What was taken long enough ago is there again, unless somebody built or stands there."""
        now = time.time()
        for name in [name for name, when in self._taken.items() if now - when > GROWN][:200]:
            plant = self._ground.plant(*name)
            if plant and (self._ground.works.near(plant.x, plant.y, 2 * STEPS_PER_M) or any(
                    max(map(abs, apart(guest.person.body.x, guest.person.body.y, plant.x, plant.y))) < 12 * STEPS_PER_M
                    for guest in self.guests.values())):
                continue
            back = Taken(*name, back=True)
            self._ground.apply(back)
            self._pass_on(0, [back])

    def _tidy(self) -> None:
        """Let go of whatever has lain about for long enough."""
        for work in list(self._ground.works.all.values()):
            if work.kind == wards.PILE and work.fell:
                left = wards.decayed(work, self.age)
                if left != work:
                    self._become(work, left)
            elif work.kind in PASSING and work.number not in self._ghosts:  # from before we were last shut
                if self._watched(work):
                    self._ghosts[work.number] = self._clock() + totems.STANDS
                else:
                    self._become(work, None)

    def _watched(self, work: Work) -> bool:
        """Is it the ward of somebody who left at rest beside it, less than a day ago?"""
        return work.kind == totems.WARD and any(each.person.life.totem == work.number and each.person.life.camped and time.time() - each.since < totems.KEPT
                                                for each in self.asleep.all.values())

    def _date(self) -> None:
        """Take ghost steps and slabs away in time, and write on bodies when they fell: whoever fell knows only their own clock."""
        now, works = self._clock(), self._ground.works.all
        for number in [number for number, until_ in self._ghosts.items() if until_ < now]:
            work = works.get(number)
            self._ghosts.pop(number)
            if work is not None and self._watched(work):
                self._ghosts[number] = now + totems.STANDS
            elif work is not None:
                self._become(work, None)
        for number in self._undated:
            work = works.get(number)
            if work is not None and not work.fell:
                self._become(work, replace(work, fell=max(self.age, 1)))
        self._undated.clear()

    def _burn_down(self) -> None:
        """Fire goes by, in every furnace that has any."""
        for number in tuple(self._burning):
            work = self._ground.works.all.get(number)
            if work is None or not work.fire:
                self._burning.discard(number)
            else:
                self._become(work, replace(work, fire=max(work.fire - BURNS, 0)))

    def _keep_count(self) -> None:
        """Write down what was poured, where that changed, and what was counted."""
        if not self._store:
            return
        wet = {number: basin for number, basin in self.fluids.basins.items() if self._basins.get(number) != basin.version}
        dry = [number for number in self._basins if number not in self.fluids.basins]
        if wet or dry:
            self._store.wet([(number, basin.corner, basin.owner, basin.still, basin.kept()) for number, basin in wet.items()], dry)
            self._basins = {number: basin.version for number, basin in self.fluids.basins.items()}
        if self.tallies.fresh:
            self._store.tally([(name, self.tallies.of(name)) for name in sorted(self.tallies.fresh)])
            self.tallies.fresh.clear()

    def sums(self) -> dict[str, int]:
        """What everybody together has done, for the web page. Nobody's name is in it."""
        every = self.tallies.of()
        return {"asleep": len(self.asleep.all), **{what.replace(" ", "_"): every[what] for what in ("knocked out", "felled", "built", "made")},
                "km_on_foot": every["on foot"] // STEPS_PER_M // 1000}

    def _who_is_out(self) -> None:
        """Once a minute: who is under the open sky, or behind no walls, at night?"""
        for guest in self.guests.values():
            body = guest.person.body
            if self.wild and fiends.dark(self.wild, body.x, body.y) and not sleepers.sheltered(self._ground, body.x, body.y, body.z):
                self.tallies.add(guest.name, "minutes out at night")

    def _count(self, guest: Guest, was: tuple[int, int, int], life: tuple[int, int, int], ticks: int) -> None:
        """What a packet that was right adds to what is counted. `was` is where they were, and `life` how often they had fallen, felled and what carried them."""
        body, now, add = guest.person.body, guest.person.life, partial(self.tallies.add, guest.name)
        falls, felled, riding = life
        add("knocked out", now.falls - falls)
        add("felled", now.felled - felled)
        far = round(math.hypot(*apart(was[0], was[1], body.x, body.y)))
        if now.falls == falls and riding == now.riding and far < (ticks + 8) * (300 if riding else 40) * STEPS_PER_M // TICKS:  # not set down somewhere else
            swims = not body.grounded and body.z < self._ground.water(body.x, body.y)
            add("ridden" if riding else "flown" if now.wings or guest.person.tick < now.gliding else "swum" if swims else "on foot", far)
            if body.grounded and not riding:
                add("climbed", body.z - was[2])
        for deed in guest.person.deeds:
            if not isinstance(deed, Mark):
                continue
            old, new, mine = deed.was, deed.now, guest.person.mark
            if new and new.stands and not (old and old.stands) and not new.poured and not new.piece.wild:
                add("built")
            if old and old.owner not in (0, mine):
                if old.stands and not old.piece.wild and (new is None or new.hurt > old.hurt):
                    self.tallies.deed(guest.name, "battered", old.owner)
                fresh = old.kind == wards.PILE and wards.stage(old, self.age) < wards.BONES or not old.stands and not old.piece.wild
                if fresh and sum(old.bag[1::2]) > sum(new.bag[1::2] if new else ()):
                    self.tallies.deed(guest.name, "robbed", old.owner)

    def _settle_down(self) -> None:
        """Write down where wagons and bodies have got to."""
        for number in self._moved | self._filled if self._store else ():
            work = self._ground.works.all.get(number)
            if work is not None and self._store:
                self._store.build(number, work)
        self._moved.clear()
        self._filled.clear()

    def _become(self, was: Work, now: Work | None) -> None:
        """The world itself changes a piece."""
        made = Mark(was.number, now, was)
        self._ground.apply(made)
        self._pass_on(0, [made])

    def _deal(self, guest: Guest) -> None:
        """Another round of spirits, as fast as the last one showed it can be. It is our seed, so nobody knows
        a ring before its round, and our clock, so nobody gains by letting their own run slow."""
        now, tick = self._clock(), guest.person.tick
        real, theirs = (now - guest.dealt[0]) * TICKS, tick - guest.dealt[1]
        slow = min(real / max(theirs, 1), 4.0) if guest.person.life.rings else 1.0
        guest.dealt = now, tick
        deal = Deal(tick + WARNING, randbits(62), next_rate(guest.person.life), round(256 * slow) if slow > 1.15 else 256)
        guest.person.warn(guest.next, deal)
        guest.hear(deal)

    def _wrong(self, guest: Guest, packet: Packet, started: int) -> str | None:
        """Live through the packet. Nothing if all of it is so, else what is not."""
        if not 0 < len(packet.calls) <= MOST:
            return "a packet of the wrong size"
        for name, args in packet.calls:
            rule = RULES.get(name)
            if rule is None:
                return "no such action"  # not which: that is their own words, and this is logged
            if not all(type(a) is int and abs(a) < 1 << 256 for a in args):
                return f"{name}: makes no sense"
            try:
                happened = rule(guest.person, *args)
            except (TypeError, ValueError, ArithmeticError):  # nonsense must not stop a server
                return f"{name}: makes no sense"
            if not happened:
                return f"{name}: not possible"
            if guest.person.tick - started > guest.time:
                return "faster than time"
        if seal(guest.last, packet.calls, guest.person) != packet.seal:
            return "a different outcome"
        return None

    def _upset(self, packet: Packet, body: Body) -> bool:
        """Did something happen to them, or to the ground near them, that they had not heard of?"""
        guest = self.guests[packet.who]
        if guest.later or self._held or packet.seen < guest.forgotten:
            return True
        return any(isinstance(news.what, (Threat, Lesson, Calm, Harmony, Oath, Deal, Key, Gift, Turned, Reading, Sheet, Mark, Taken, Rest)) or isinstance(news.what, Removal)
                   and max(map(abs, apart(body.x, body.y, news.what.x, news.what.y))) < NEARBY + news.what.radius
                   for news in guest.told[packet.seen - guest.forgotten:])

    def live(self) -> None:
        """Let the creatures live up to now. Call often; it keeps its own time."""
        if self._clock() - self._grown > 20:
            self._grown = self._clock()
            self._regrow()
            self._tidy()
            self._fade()
            self._keep_count()
        if self._clock() - self._minute > 60:
            self._minute = self._clock()
            self._who_is_out()
        if self._clock() - self._burnt > BURNS:
            self._burnt = self._clock()
            self._burn_down()
        if self._clock() - self._swept > 1:
            self._swept = self._clock()
            self._date()
            self._settle_down()
            self._tell_the_rest()
        for number in list(self._held):
            self._catch_up(number)
        if not self.wild:
            return
        due = int((self._clock() - self._began) * TICKS) // BEAT
        for self.beat in range(max(self.beat, due - 16) + 1, due + 1):  # after a long stop, skip ahead
            people = {number: guest.person for number, guest in self.guests.items()}
            self.wild.age, self.wild.haven = self.age, self.haven
            self.wild.dozing = [Seen(number, body.x, body.y, body.z) for number in dict.fromkeys(n for guest in self.guests.values() for n in guest.dozing)
                                if (person := self._person(number)) is not None for body in (person.body,)] if self.pvp else []
            self.wild.abed = {number: bed.person for number in dict.fromkeys(n for guest in self.guests.values() for n in guest.dozing) if (bed := self.asleep.all.get(number)) is not None
                              and not (bed.person.life.safe or bed.person.life.riding or bed.person.life.down or self._in_haven(bed.person.body.x, bed.person.body.y))}
            if self.beat % 8 == 0:
                self.wild.hidden = frozenset(number for number, person in (*people.items(), *self.wild.abed.items())
                                             if person.life.camped or totems.near(self._ground, person.body, totems.WATCH))
                self.wild.faint = {number: much for number, person in people.items() if (much := mods.unseen(person.life))}
            for number, coming in self.wild.step(self.beat, people):
                guest = self.guests[number]
                guest.person.warn(guest.next, coming)
                guest.hear(coming)
            self._run_points(self.wild)
            self._run_fluids()
            self._run_sleepers()
            self._read_air()
            for by, at, hurt, where, kind in self.wild.stung:  # what flies: an arrow is all force, and nothing else is
                brings = blows.marks(blows.SHOT if kind == FORCE else blows.BOLT, hurt, kind)
                if by < 0:
                    self._shot(-by, at, hurt, where, kind, brings)
                else:
                    self._fight(by, at, hurt, where, kind, brings)
            self.wild.stung.clear()
            self._settle_scores(self.wild)
            self._change_the_world(self.wild)
            bursts = self.wild.burst_now()
            self._run_charges(bursts)
            self._run_damp(bursts)
            told: list[Burst | Keen] = [*bursts, *self.wild.keen]
            for each in told:
                for guest in self.guests.values():
                    body = guest.person.body
                    if max(map(abs, apart(body.x, body.y, each.x, each.y))) < 3 * NEARBY:
                        guest.hear(each)
            self.wild.keen.clear()
            if self.beat < due:
                continue  # we are late, and who is shown the past is no wiser. To make a picture of every beat we missed would make us later still
            players, creatures = self._mapped(), self.wild.mapped()
            asleep: dict[int, Passer] = {}
            glimpses: dict[int, Glimpse] = {}
            for number, guest in self.guests.items():
                seen, crowd = self.wild.near(guest.person.body, creatures, glimpses), self._crowd(number, players, asleep)
                guest.person.see(self.beat, seen, crowd)
                guest.post.append(Sight(self.beat, seen, (*self.wild.flames_near(guest.person.body), *self.charges.seen()),
                                        self.wild.pools_near(guest.person.body), crowd,
                                        tuple(each for each in self.fluids.fires
                                              if max(map(abs, apart(guest.person.body.x, guest.person.body.y, each[0], each[1]))) < SEEN_FAR)))

    def _settle_scores(self, wild: Wild) -> None:
        """What those with a name did, and what they left behind when somebody was better."""
        for number, one in wild.slain:
            if number in self.guests:
                self._everyone(Said(0, "", f"{name_of(KINDS[one.kind].name, one.named)} has felled {self.guests[number].name}, and is level {one.level} now"))
        for number in wild.freed:  # whoever beat its guardian has the body to themselves
            body = self._ground.works.all.get(number)
            if body is not None and body.ward:
                self._become(body, replace(body, ward=0))
        wild.freed.clear()
        for prize in wild.left:
            one, names = prize.elite, [self.guests[by].name for by in sorted(prize.by) if by in self.guests]
            made = wards.heap(prize_of(one.level, one.rank, self.dice, one.kin), prize.x, prize.y, prize.z, self.beat, 0, 0 if KINDS[one.kind].stuns else 100 + one.kind, one.size)
            self._ground.apply(made)
            self._pass_on(0, [made])
            if one.number in wild.quiet and one.rank == ELITE:
                continue  # there is one on every patch of ice, so that is news only to whoever did it
            self._everyone(Said(0, "", f"{name_of(KINDS[one.kind].name, one.named)}, level {one.level}, fell to {' and '.join(names) or 'nobody in particular'}"))
        if (turn := wild.age // fiends.MOVES_IN) != self._quiet_since:  # others live there now
            wild.quiet.clear()
            self._quiet_since, wild.hushed = turn, True
        if self._store and wild.hushed:
            self._store.settle("quiet", " ".join(map(str, (turn, *sorted(wild.quiet)))))
        wild.hushed = False
        if self._store and wild.marked:
            self._store.write_elites(wild.marked, wild.elites)
        wild.slain.clear()
        wild.left.clear()
        wild.marked.clear()

    def _change_the_world(self, wild: Wild) -> None:
        """Dig what the world digs for itself, and write down what became of its pools."""
        holes = wild.dug_now()
        for hole in holes:
            self._ground.field.remove(hole)
        self._tell(0, holes)
        if self._store:
            if holes:
                self._store.dig("the world", holes)
            if wild.changed:
                self._store.keep([wild.pools[cell] for cell in wild.changed])
            if wild.counted:
                self._store.count([wild.hosts[square] for square in wild.counted])
        wild.changed.clear()
        wild.counted.clear()
        for number, words in wild.words:
            if number in self.guests:
                self.guests[number].post.append(Said(0, "", words))
        wild.words.clear()

    def _tell(self, by: int, holes: list[Removal]) -> None:
        for hole in holes:
            self.fluids.dug(hole.x, hole.y, hole.radius)
        for hole in holes:
            self.news.append(hole)
            for number, guest in self.guests.items():
                if number != by:
                    guest.hear(hole)


from . import charges, needs, orbs, rides, sleepers  # their rules need `confirm`, which is up there


class LocalPost:
    """A server in the same process, as far away as you like. `lag` is seconds each way."""

    def __init__(self, server: Server, number: int, lag: float = 0.0,
                 clock: Callable[[], float] = time.perf_counter) -> None:
        self._server, self._number, self._lag, self._clock = server, number, lag, clock
        self._out: deque[tuple[float, Packet]] = deque()
        self._back: deque[tuple[float, Message]] = deque()

    def send(self, packet: Packet) -> None:
        self._out.append((self._clock() + self._lag, packet))

    def tell(self, what: Aside) -> None:
        self._server.aside(self._number, what)

    def collect(self) -> list[Message]:
        now = self._clock()
        while self._out and self._out[0][0] <= now:
            self._server.confirm(self._out.popleft()[1])
        self._server.live()
        post = self._server.guests[self._number].post
        self._back.extend((now + self._lag, message) for message in post)
        post.clear()
        due: list[Message] = []
        while self._back and self._back[0][0] <= now:
            due.append(self._back.popleft()[1])
        return due


def arrive(welcome: Welcome, ground: Ground) -> Person:
    """Someone in a world, from what they were told when they came."""
    ground.field.load(welcome.holes)
    for work in welcome.works:
        ground.works.put(work.number, work)
    ground.taken |= set(welcome.taken)
    ground.commons = tuple(welcome.commons)
    ground.lots.starts, ground.lots.rings, ground.lots.gone = tuple(welcome.homes), welcome.rings, set(welcome.razed)
    ground.lots.cleared = tuple(welcome.cleared)
    for lot in welcome.lots:
        ground.lots.put(lot, None)
    for rest in welcome.resting:
        ground.apply(rest)
    ground.furnish_near(welcome.body.x, welcome.body.y)
    return Person(welcome.body, ground, life=welcome.life, admin=welcome.admin, pvp=welcome.pvp, mark=welcome.mark, number=welcome.number)


def enter(server: Server, body: Body, ground: Ground, lag: float = 0.0,
          clock: Callable[[], float] = time.perf_counter, name: str = "player",
          species: int = 0) -> tuple[Person, Link]:
    """Join a server in this process. What the person does from here on is confirmed.

    `body` is where to stand for someone the server has never met.
    """
    welcome = server.join(name, body, species)
    person = arrive(welcome, ground)
    post = LocalPost(server, welcome.number, lag, clock)
    return person, Link(welcome.number, person, post, welcome.seal, welcome.clock)
