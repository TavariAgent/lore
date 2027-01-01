"""What people build. Every piece is cells, costs what it holds, and keeps to a grid of half a metre and to quarter turns.

A piece begins as an outline, which anyone may put down for nothing. It becomes real as materials are brought to it, by
whoever wants to. Until then they lie there, so they can be taken again, by whoever wants to: unless it is locked.

A lock is a row of spirits, five of the six kinds in any order. Only the server knows which. Whoever says them right has
a key from then on, and that is what the rules ask for.

A piece is never merged into the ground. It is one row, that both sides know by its number.
"""

from dataclasses import dataclass, replace
from functools import cache
from hashlib import blake2b
from threading import Lock
from typing import Final

from .changes import Changes
from .planet import apart, home
from .ring import STEPS_PER_M
from .shapes import Box
from .things import BRICK, BRONZE, CANVAS, CHARCOAL, CORD, EARTH, GLASS, ICE, IRON, LEATHER, PLANK, STEEL, STICK, STONE, VOLCANIC, WOOD, Bag, pairs

GRID: Final = STEPS_PER_M // 2
_NEAR_BITS: Final = 12  # pieces are looked up by squares of 4 m
LOCK: Final = 5  # spirits in a lock


@dataclass(frozen=True, slots=True)
class Piece:
    name: str
    about: str
    of: tuple[tuple[int, int], ...]
    boxes: tuple[Box, ...]  # in eighths of a metre, about the middle of its foot
    skin: str = "wood"
    hale: int = 40  # blows of a bare hand to break it
    station: str = ""
    holds: bool = False  # things can be kept in it
    opens: bool = False
    glow: int = 0  # light, in tenths
    panes: tuple[Box, ...] = ()  # what of it is glass
    wild: bool = False  # nobody builds it: it comes about
    rolls: int = 0  # 1 on wheels, 2 on wheels that push, 3 through the air: see wagons.py
    slots: int = 0  # how many different things go into one of those
    bears: int = 0  # how many kilograms
    drags: int = 0  # and percent that whoever pulls it is slower by when it is full
    says: tuple[str, ...] = ()  # what is written on it, line by line, on both sides: see view/homes.py
    stoked: bool = False  # it is cold until somebody lays fuel in it

    @property
    def metal(self) -> bool:
        return self.skin == "metal" or self.skin.endswith("plate")

    @property
    def burns(self) -> bool:
        return bool(self.boxes) and self.skin in ("wood", "grain", "thatch") and not self.wild and not self.rolls


def _pair(name: str, about: str, much: int, boxes: tuple[Box, ...], skin: str = "wood") -> tuple[Piece, Piece]:
    return (Piece(name, about, ((PLANK, much),), boxes, skin),
            Piece(f"stone {name}", about, ((BRICK, much),), boxes, "brick", 160))


_ROOF: Final = tuple((-12, -12 + 4 * i, 3 * i, 12, -8 + 4 * i, 3 * i + 4) for i in range(6))
PIECES: Final = (
    *_pair("floor", "3 m square", 6, ((-12, -12, -2, 12, 12, 0),)),
    *_pair("wall", "3 m long and high", 8, ((-12, -1, 0, 12, 1, 24),)),
    *_pair("window", "A wall to look out of", 7, ((-12, -1, 0, 12, 1, 8), (-12, -1, 17, 12, 1, 24), (-12, -1, 8, -4, 1, 17), (4, -1, 8, 12, 1, 17))),
    *_pair("doorway", "A wall to go through", 6, ((-12, -1, 0, -5, 1, 24), (5, -1, 0, 12, 1, 24), (-5, -1, 18, 5, 1, 24))),
    *_pair("half wall", "3 m long, 1 m high", 3, ((-12, -1, 0, 12, 1, 8),)),
    *_pair("post", "Half a metre thick, 3 m high", 2, ((-2, -2, 0, 2, 2, 24),), "grain"),
    *_pair("beam", "The same, lying down", 2, ((-12, -2, 0, 12, 2, 4),), "grain"),
    *_pair("stairs", "3 m along, 2 m up", 8, tuple((-6, -12 + 3 * i, 0, 6, -9 + 3 * i, 2 * i + 2) for i in range(8))),
    *_pair("block", "Half a metre each way", 1, ((-2, -2, 0, 2, 2, 4),)),
    *_pair("cube", "A metre each way", 6, ((-4, -4, 0, 4, 4, 8),)),
    Piece("roof", "Climbs 2 m over 3", ((PLANK, 5), (STICK, 4)), _ROOF, "thatch", 30),
    Piece("door", "Opens for whoever may open it", ((PLANK, 4), (CORD, 1)), ((-5, -1, 0, 5, 1, 18),), "grain", opens=True),
    Piece("gate", "Iron on oak", ((PLANK, 4), (IRON, 3)), ((-5, -1, 0, 5, 1, 18),), "metal", 260, opens=True),
    Piece("bench", "For work too fine to do on your knees", ((PLANK, 4), (STONE, 2)),
          ((-8, -4, 6, 8, 4, 8), (-7, -3, 0, -5, 3, 6), (5, -3, 0, 7, 3, 6), (2, -2, 8, 5, 1, 10)), station="bench"),
    Piece("furnace", "Turns ore into metal", ((STONE, 14),), ((-6, -6, 0, 6, 6, 10), (-4, -4, 10, 4, 4, 14), (-2, -2, 14, 2, 2, 20)), "brick", 120,
          "furnace", glow=9, stoked=True),
    Piece("anvil", "Where metal is told what to be", ((STONE, 6), (CHARCOAL, 2), (WOOD, 2)),
          ((-3, -3, 0, 3, 3, 3), (-2, -2, 3, 2, 2, 5), (-6, -2, 5, 5, 2, 8)), "metal", 200, "anvil"),
    Piece("chest", "Keeps things", ((PLANK, 6), (CORD, 1)), ((-5, -3, 0, 5, 3, 5), (-5, -3, 5, 5, 3, 7)), holds=True),
    Piece("bed", "Where you wake up if you fall", ((PLANK, 4), (LEATHER, 2)), ((-4, -8, 0, 4, 8, 3), (-4, 5, 3, 4, 8, 5)), "thatch"),
    Piece("torch", "Light", ((STICK, 1), (CHARCOAL, 1)), ((-1, -1, 0, 0, 0, 8), (-1, -1, 8, 1, 1, 10)), "grain", hale=4, glow=7),
    # New ones go last: a save knows a piece by its number.
    Piece("volcanic rock", "What magma leaves. Half a metre each way", ((VOLCANIC, 1),), ((-2, -2, 0, 2, 2, 4),), "basalt", 120),
    Piece("volcanic crust", "Magma that ran thin", ((VOLCANIC, 1),), ((-2, -2, 0, 2, 2, 1),), "basalt", 30, wild=True),
    Piece("volcanic wall", "Nothing burns it", ((VOLCANIC, 8),), ((-12, -1, 0, 12, 1, 24),), "basalt", 220),
    Piece("volcanic floor", "3 m square", ((VOLCANIC, 6),), ((-12, -12, -2, 12, 12, 0),), "basalt", 220),
    Piece("glass wall", "3 m long and high", ((GLASS, 6),), (), hale=8, panes=((-12, -1, 0, 12, 1, 24),)),
    Piece("glass window", "A wall with a pane in it", ((PLANK, 7), (GLASS, 2)),
          ((-12, -1, 0, 12, 1, 8), (-12, -1, 17, 12, 1, 24), (-12, -1, 8, -4, 1, 17), (4, -1, 8, 12, 1, 17)), panes=((-4, -1, 8, 4, 1, 17),)),
    Piece("glass floor", "To stand on, if you dare", ((GLASS, 5),), (), hale=8, panes=((-12, -12, -2, 12, 12, 0),)),
    Piece("glass block", "Half a metre each way", ((GLASS, 1),), (), hale=6, panes=((-2, -2, 0, 2, 2, 4),)),
    Piece("glass cube", "A metre each way", ((GLASS, 5),), (), hale=8, panes=((-4, -4, 0, 4, 4, 8),)),
    Piece("ice", "Water that froze. Half a metre each way", ((ICE, 1),), (), "ice", 8, panes=((-2, -2, 0, 2, 2, 4),)),
    Piece("ice wall", "It stands as long as the air is cold", ((ICE, 8),), (), "ice", 40, panes=((-12, -1, 0, 12, 1, 24),)),
    Piece("campfire", "To cook on, and to sit by", ((STONE, 5), (WOOD, 3), (STICK, 2)),
          ((-4, -4, 0, -2, 4, 1), (2, -4, 0, 4, 4, 1), (-2, -4, 0, 2, -2, 1), (-2, 2, 0, 2, 4, 1), (-3, -1, 1, 3, 1, 2), (-1, -3, 2, 1, 3, 3)), "grain", hale=10, station="campfire", glow=8),
    Piece("pile", "What somebody dropped. It is whoever's who picks it up", (), ((-3, -2, 0, 3, 2, 2), (-2, -2, 2, 2, 1, 3), (-1, -1, 3, 1, 1, 4)), "thatch", holds=True, wild=True),
    Piece("ghost step", "There for a minute, and only as firm as whoever raised it believes", (), (), "ice", 2, panes=((-6, -3, 0, 6, 3, 1),), wild=True),
    Piece("ghost slab", "Somebody jumped off this in the air. For a moment anybody can", (), (), "ice", 2, panes=((-7, -7, 0, 7, 7, 1),), wild=True),
    Piece("iron wall", "3 m long and high. Minutes of work for a good axe", ((IRON, 10), (STONE, 4)), ((-12, -1, 0, 12, 1, 24),), "iron plate", 3000),
    Piece("iron floor", "3 m square", ((IRON, 10),), ((-12, -12, -2, 12, 12, 0),), "iron plate", 3000),
    Piece("iron door", "Shut it, lock it, and sleep", ((IRON, 6),), ((-5, -1, 0, 5, 1, 18),), "iron plate", 2200, opens=True),
    Piece("steel wall", "Whoever wants in had better know the row", ((STEEL, 10), (STONE, 4)), ((-12, -1, 0, 12, 1, 24),), "steel plate", 9000),
    Piece("steel door", "The same, and it opens", ((STEEL, 6),), ((-5, -1, 0, 5, 1, 18),), "steel plate", 6500, opens=True),
    Piece("earth block", "What you dug out, half a metre each way", ((EARTH, 1),), ((-2, -2, 0, 2, 2, 4),), "earth", 30),
    Piece("earth cube", "A metre each way", ((EARTH, 5),), ((-4, -4, 0, 4, 4, 8),), "earth", 80),
    Piece("earth wall", "Low, thick, and it does not burn", ((EARTH, 12),), ((-12, -3, 0, 12, 3, 12),), "earth", 160),
    Piece("rubble block", "Stone as it came out of the ground. Half a metre each way", ((STONE, 2),), ((-2, -2, 0, 2, 2, 4),), "stone", 110),
    Piece("rubble wall", "3 m long, half as high, and no bench needed", ((STONE, 14),), ((-12, -2, 0, 12, 2, 12),), "stone", 260),
    Piece("wall torch", "Its back goes to a wall", ((STICK, 1), (CHARCOAL, 1), (CORD, 1)), ((-1, 1, 0, 0, 2, 3), (-1, -1, 2, 0, 1, 3), (-1, -2, 1, 0, -1, 7), (-1, -2, 7, 1, 0, 9)), "grain", hale=4, glow=7),
    Piece("brazier", "Light and warmth for a hall", ((IRON, 2), (CHARCOAL, 4)), ((-1, -1, 0, 1, 1, 5), (-3, -3, 5, 3, 3, 7), (-2, -2, 7, 2, 2, 9)), "metal", 120, station="campfire", glow=11),
    Piece("hand cart", "Pull it: 12 slots, 600 kg", ((PLANK, 8), (STICK, 4), (CORD, 2)), ((-5, -8, 3, 5, 8, 7),), holds=True, rolls=1, slots=12, bears=600, drags=45),
    Piece("spring cart", "Wound up like a clock, it pushes as you pull: 30 slots, 3,000 kg", ((PLANK, 18), (BRONZE, 6), (CORD, 6)), ((-7, -12, 3, 7, 12, 9),), hale=80, holds=True, rolls=2,
          slots=30, bears=3000, drags=30),
    Piece("air screw", "A sail wound round a mast. It hangs in the air and follows you: 10 slots, 400 kg", ((CANVAS, 10), (PLANK, 12), (CORD, 8), (BRONZE, 3)), ((-6, -6, 0, 6, 6, 5),), hale=50,
          holds=True, rolls=3, slots=10, bears=400, drags=20),
    Piece("cauldron", "For whoever bottles what others run from", ((IRON, 8), (STONE, 4), (CHARCOAL, 4)), ((-4, -4, 2, 4, 4, 8), (-5, -5, 8, 5, 5, 9), (-3, -3, 0, -2, -2, 2), (2, -3, 0, 3, -2, 2),
          (-3, 2, 0, -2, 3, 2), (2, 2, 0, 3, 3, 2)), "metal", 160, station="cauldron", glow=5),
    Piece("ward totem", "It takes a fifth off every blow near it", (), ((-2, -2, 0, 2, 2, 1), (-1, -1, 1, 1, 1, 5), (-2, -1, 5, 2, 1, 6), (-3, -1, 6, 3, 1, 12), (-2, -1, 12, 2, 1, 13)), "stone", 30, wild=True),
    Piece("hearth totem", "Health and stamina come back near it, slowly", (), ((-2, -2, 0, 2, 2, 1), (-1, -1, 1, 1, 1, 10), (-2, -2, 10, 2, 2, 13)), "brick", 30, glow=5, wild=True),
    Piece("watch totem", "It gives light, and what hunts does not notice whoever is near", (), ((-2, -2, 0, 2, 2, 1), (-1, -1, 1, 1, 1, 15), (-2, -1, 13, 2, 1, 17)), "metal", 30, glow=9, wild=True),
    Piece("tanning rack", "Where hides are stretched, and become leather", ((STICK, 8), (CORD, 3)),
          ((-6, -1, 0, -5, 1, 12), (5, -1, 0, 6, 1, 12), (-7, -1, 11, 7, 1, 12), (-5, -1, 2, 5, 1, 3), (-4, 0, 3, 4, 1, 10), (-6, 1, 0, -5, 4, 1), (5, 1, 0, 6, 4, 1), (-6, -4, 0, -5, -1, 1), (5, -4, 0, 6, -1, 1)),
          hale=20, station="tanning rack"),
    Piece("loom", "It makes cloth of cotton, wool or fibre, and canvas", ((PLANK, 6), (STICK, 4), (CORD, 4)),
          ((-6, -4, 0, -5, 4, 7), (5, -4, 0, 6, 4, 7), (-6, 2, 7, -5, 4, 13), (5, 2, 7, 6, 4, 13), (-6, 2, 12, 6, 4, 13), (-5, -4, 5, 5, -2, 7), (-4, -2, 6, 4, 3, 7), (-4, 3, 7, 4, 4, 12), (-5, -1, 1, 5, 1, 2)),
          station="loom"),
    *_pair("gable", "Closes the end of a house under one side of its roof", 5, ((-12, -1, 0, -8, 1, 1), *((-12 + 4 * i, -1, 0, -8 + 4 * i, 1, 3 * i) for i in range(1, 6)))),
    Piece("fence", "Posts and two rails, 3 m long", ((WOOD, 1), (STICK, 4)),
          ((-12, -1, -4, -11, 1, 10), (-1, -1, -4, 1, 1, 10), (11, -1, -4, 12, 1, 10), *((x, -1, z, x + 10, 0, z + 2) for x in (-11, 1) for z in (3, 7))), "grain", 20),
    Piece("farm sign", "What is to come here", (), ((-16, -1, -4, -14, 1, 23), (14, -1, -4, 16, 1, 23), (-14, -1, 8, 14, 1, 22)), "grain", wild=True, says=("Farms", "Coming Soon!", "(0.5.0)")),
)
BY_NAME: Final = {piece.name: i for i, piece in enumerate(PIECES)}
GHOST: Final = BY_NAME["ghost step"]
SLAB: Final = BY_NAME["ghost slab"]
PASSING: Final = (GHOST, SLAB, *(BY_NAME[name] for name in ("ward totem", "hearth totem", "watch totem")))  # these do not stay


@dataclass(frozen=True, slots=True)
class Work:
    """One piece, somewhere."""

    number: int
    kind: int
    x: int
    y: int
    z: int
    turn: int
    owner: int  # a mark made of the builder's name: see `mark`
    bag: Bag = ()  # what was brought so far, and once it stands, what is kept in it
    stands: bool = False
    locked: bool = False
    open: bool = False
    hurt: int = 0
    poured: bool = False  # nobody paid for it, so nobody is paid back
    look: int = 0  # of a body: whose it is, 1 + the species of a person, or 100 + the kind of a creature. See wards.py
    size: int = 0  # and how large, if it is not a person's
    fell: int = 0  # and how old the world was then, in beats
    ward: int = 0  # who guards it, if a spirit does: see `sworn` in wards.py
    aboard: bool = False  # of a wagon: it is in a boat or a blimp somewhere, and not here
    fire: int = 0  # seconds that what was laid in it still burns. The server counts them down

    @property
    def piece(self) -> Piece:
        return PIECES[self.kind]

    @property
    def glow(self) -> int:
        """Light and warmth it gives now, in tenths. An outline gives none, nor does a furnace that is out."""
        return self.piece.glow if self.stands and (self.fire > 0 or not self.piece.stoked) else 0

    @property
    def moves(self) -> bool:
        """Does somebody pull it about now and then? A body does, and a wagon."""
        return bool(self.look or self.stands and self.piece.rolls)

    def lacks(self) -> tuple[tuple[int, int], ...]:
        """What is still to be brought."""
        brought = dict(pairs(self.bag))
        return () if self.stands else tuple((thing, many - brought.get(thing, 0)) for thing, many in self.piece.of if many > brought.get(thing, 0))


@dataclass(frozen=True, slots=True)
class Mark:
    """A piece became this, from that. Nothing on either side means it was not there."""

    number: int
    now: Work | None
    was: Work | None


@dataclass(frozen=True, slots=True)
class Taken:
    """Something that grew was taken, or has grown back."""

    x: int
    y: int
    place: int
    back: bool = False


@dataclass(frozen=True, slots=True)
class Rest:
    """Somebody left the game at rest, and what they built round here is tougher for it, by so many percent. 0 once they are back."""

    owner: int  # their mark
    x: int
    y: int
    percent: int


@dataclass(frozen=True, slots=True)
class Lot:
    """A piece of land that is somebody's: see lots.py."""

    start: int  # which of them it is near
    across: int  # and which square there
    along: int
    owner: int  # a mark: see `mark`
    name: str
    x: int  # the middle of the yard
    y: int
    z: int
    friends: tuple[int, ...] = ()  # marks of whoever may do there what the owner may

    @property
    def key(self) -> tuple[int, int, int]:
        return self.start, self.across, self.along

    def lets(self, mark: int) -> bool:
        return mark == self.owner or mark in self.friends


@dataclass(frozen=True, slots=True)
class Grant:
    """A lot became this, from that. Nothing on either side means it was nobody's."""

    now: Lot | None
    was: Lot | None


type Deed = Mark | Taken | Rest | Grant


def mark(name: str) -> int:
    """A player's name, as a number."""
    return int.from_bytes(blake2b(name.lower().encode(), digest_size=6).digest())


def numbered(kind: int, x: int, y: int, z: int, turn: int) -> int:
    """The same piece in the same place always has the same number, so there cannot be two."""
    return int.from_bytes(blake2b(repr((kind, x, y, z, turn)).encode(), digest_size=7).digest())


def spun(box: Box, turn: int) -> Box:
    x0, y0, z0, x1, y1, z1 = box
    for _ in range(turn):
        x0, y0, x1, y1 = -y1, x0, -y0, x1
    return x0, y0, z0, x1, y1, z1


@cache
def solid_boxes(kind: int, turn: int, open_: bool) -> tuple[Box, ...]:
    """What one can bump into, in steps from its foot."""
    piece = PIECES[kind]
    if open_:
        return ()
    size = STEPS_PER_M // 8
    return tuple((a * size, b * size, c * size, d * size, e * size, f * size) for a, b, c, d, e, f in (spun(box, turn) for box in (*piece.boxes, *piece.panes)))


type Part = tuple[Work, int, int, int, int, int, int]  # a box of a piece, where it stands: from and to, east, north and up


class Works:
    """Every piece of one world, and what they do to whoever walks there."""

    def __init__(self) -> None:
        self.all: dict[int, Work] = {}
        self._writing = Lock()  # one change at a time. Whoever only looks never waits
        self._near: dict[tuple[int, int], set[int]] = {}
        self.version = 0  # goes up with every change, for whoever draws them
        self.log = Changes()  # and where that was
        self.rolling: dict[int, Work] = {}  # wagons, wherever they are
        self._parts: dict[tuple[int, int, int, int], tuple[Part, ...]] = {}  # what stands in some squares, until anything changes

    def put(self, number: int, work: Work | None) -> None:
        with self._writing:
            self._put(number, work)

    def _put(self, number: int, work: Work | None) -> None:
        old = self.all.pop(number, None)
        if old is not None:
            for square in self._squares(old):
                self._near.get(square, set()).discard(number)
        if work is not None:
            self.all[number] = work
            for square in self._squares(work):
                self._near.setdefault(square, set()).add(number)
        self._parts = {}
        if old is None or work is None or not looks_the_same(old, work):
            self.version += 1
            self.log.note(*((each.x, each.y) for each in (old, work) if each is not None))
        self.rolling.pop(number, None)
        if work is not None and work.piece.rolls:
            self.rolling[number] = work

    def _squares(self, work: Work) -> set[tuple[int, int]]:
        found: set[tuple[int, int]] = set()
        for x0, y0, _, x1, y1, _ in solid_boxes(work.kind, work.turn, False):
            for x in range(work.x + x0 >> _NEAR_BITS, (work.x + x1 >> _NEAR_BITS) + 1):
                found |= {(x, y) for y in range(work.y + y0 >> _NEAR_BITS, (work.y + y1 >> _NEAR_BITS) + 1)}
        return found

    def near(self, x: int, y: int, reach: int = 0) -> list[Work]:
        """Pieces in the squares within reach, outlines too."""
        if not self.all:
            return []
        if not reach:
            return [self.all[number] for number in sorted(self._near.get((x >> _NEAR_BITS, y >> _NEAR_BITS), ()))]
        found = {number for i in range(x - reach >> _NEAR_BITS, (x + reach >> _NEAR_BITS) + 1)
                 for j in range(y - reach >> _NEAR_BITS, (y + reach >> _NEAR_BITS) + 1) for number in self._near.get((i, j), ())}
        return [self.all[number] for number in sorted(found)]

    def in_sight(self, x: int, y: int, reach: int) -> list[Work]:
        """Pieces with their foot within reach, for whoever draws them. Better than `near` for looking far."""
        return [work for work in self.all.values() if max(map(abs, apart(x, y, work.x, work.y))) <= reach]

    def _boxes(self, x: int, y: int, girth: int) -> list[tuple[Work, int, int]]:
        """Standing pieces over or under a body here: which, and the bottom and top of that part of it."""
        squares = x - girth >> _NEAR_BITS, x + girth >> _NEAR_BITS, y - girth >> _NEAR_BITS, y + girth >> _NEAR_BITS
        parts = self._parts
        here = parts.get(squares)
        if here is None:
            here = parts[squares] = tuple((work, work.x + x0, work.x + x1, work.y + y0, work.y + y1, work.z + z0, work.z + z1)
                                          for work in self.near(x, y, girth) if work.stands and not work.aboard
                                          for x0, y0, z0, x1, y1, z1 in solid_boxes(work.kind, work.turn, work.open))
        return [(work, low, top) for work, west, east, south, north, low, top in here if west - girth < x < east + girth and south - girth < y < north + girth]

    def floor(self, x: int, y: int, z: int, step: int, girth: int) -> int | None:
        """The highest part a body at z could stand on here."""
        return max((top for _, _, top in self._boxes(x, y, girth) if top <= z + step), default=None)

    def bars(self, x: int, y: int, z: int, step: int, tall: int, girth: int) -> Work | None:
        """What a body at z would be inside of here."""
        return next((work for work, low, top in self._boxes(x, y, girth) if top > z + step and low < z + tall), None)

    def at(self, x: int, y: int, z: int, solid: bool = False) -> Work | None:
        """What holds this very spot, outlines too, unless only what is `solid` counts."""
        for work in self.near(x, y, 1):
            if work.aboard or solid and (not work.stands or work.open):
                continue
            for x0, y0, z0, x1, y1, z1 in solid_boxes(work.kind, work.turn, False):
                if x0 <= x - work.x <= x1 and y0 <= y - work.y <= y1 and z0 <= z - work.z <= z1:
                    return work
        return None


def settled(x: int, y: int, z: int) -> tuple[int, int, int]:
    """The nearest place on the grid."""
    x, y, _ = home(x, y)
    return (x + GRID // 2) // GRID * GRID, (y + GRID // 2) // GRID * GRID, (z + GRID // 4) // (GRID // 2) * (GRID // 2)


def looks_the_same(was: Work, now: Work) -> bool:
    """Is there nothing to draw anew? What rolls or is dragged about is drawn by itself, nobody sees into a chest, and a fire only counts when it goes on or out."""
    return was.moves and now.moves or was == replace(now, bag=was.bag, fire=was.fire) and was.glow == now.glow


def opened(work: Work) -> Work:
    return replace(work, open=not work.open)
