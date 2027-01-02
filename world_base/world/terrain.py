"""The shape of the land, in the order it is laid down.

    surface    sine and Perlin over everything, bent sideways, with points pushed up
    humidity   read from the noise the surface already made, and from its altitude
    features   each biome's own small noise, where humidity says that biome lives
    bumps      points again, close together: bulges and pits, more of them the wetter it is
    mountains  sharp simplex ridges, where plates meet and the ground is already lifted
    giants     a few lone mountains up to ten times as high as any on Earth
    oceans     the surface run again and inverted, exponentially deep, where it sinks
    ravines    the carve, grown outward through its own humidity zone
    poles      two white ends of the world, each with a wide sea all round it: see `_poles`
    volcano    one cone on the ice of the north, with magma standing in it: see `_volcano`
    lakes      water that stands above the sea, in hollows and in ravines: see lakes.py

Every step reads `Fields`, the noise made before it, and hashes something new only
when it needs a shape nobody has made yet. Caves will come after ravines.

Sea level is exactly 0. Heights are in steps, other values 16.16 fixed point.
Everything is a function of the quad corner alone.

Each face of the planet has land of its own, and it does not stop at the edge. Along an
edge the two lands overlap and one fades into the other, so both sides give the same
answer there to the step. At the eight corners, where three faces meet, the land sinks
into an ocean with a level floor: the fold in the world is under it.
"""

import math
from dataclasses import dataclass, fields, replace
from functools import lru_cache, partial
from math import isqrt
from typing import Final

import numpy as np

from . import kernels, lakes
from .lakes import Lake
from .noise import ONE, clamp01, exp2, lattice, perlin, perlins, ramp, scatter, simplex, sine, times
from .planet import FACES, beyond
from .ring import FACE_QUADS, I64, QUAD_BITS, QUAD_M, STEPS_PER_M

M: Final = STEPS_PER_M
WHOLE: Final = 1  # what `wet` may be besides False: with all its water
CUT: Final = 2  # or with rivers and no lakes. That is enough for whoever asks where the ground lies, and costs far less
SEA_LEVEL: Final = 0
HIGHEST_M: Final = 90_000  # nothing on the planet stands above this
ORDINARY_M: Final = 7500  # and nothing but a giant above this
DEEPEST_M: Final = 12000

# Cells are in quads (4 m). Heights are in metres.
REALM: Final = 1525200  # 6,100 km: whole oceans and whole continents
PLATE: Final = 223696  # 895 km
FAULT: Final = 136400  # 546 km
CONTINENT: Final = 49200  # 197 km
HIGHLAND: Final = 12400  # 50 km
WEATHER: Final = (81_344, 17_891)  # 325 and 72 km: how far it is from wet land to dry
CALM: Final = 6200  # 25 km
HILLS: Final = 2640  # 10.5 km
SHORT: Final = 1200  # 4.8 km
TORS: Final = 496  # 2 km

_FACE_SALT: Final = 0x9E3779B97F4A7C15
SEAM: Final = 8192  # 33 km either side of an edge, where two faces share their land
BASIN: Final = (750_000, 1_000_000)  # 3,000 km of level ocean floor at a corner, natural by 4,000
BASIN_FLOOR: Final = -3500 * STEPS_PER_M

# The middles of faces 4 and 5 are the poles. In quads from there: ice lies out to `ICE`, and the sea it ends in goes on to `POLE_SEA`, with no land in it.
NORTH, SOUTH = 4, 5
ICE: Final = 1_250_000  # 5,000 km
POLE_SEA: Final = (1_265_000, 1_625_000)  # 1,440 km of open water, whichever way one comes
SHELVES: Final = 62_500  # 250 km: over so much the land goes under, and comes up again
FRAYED: Final = 12_000  # and the edge of the ice wanders by so much, 48 km
COLDEST: Final = 31  # what `cold` is where nothing ever thaws
FROZEN: Final = 16  # and from where on it counts as a pole

# One volcano, on the ice of the north. All in quads from its middle, heights in metres.
FOOT: Final = 5000  # 20 km: over so much its slopes run out, and the snow does not lie
RIM: Final = 220  # 880 m
_PLINTH: Final = 60  # it stands on land, whatever was there before
CONE: Final = 3400
BOWL: Final = 260  # how deep the crater is
LAVA: Final = 180  # and how far under the rim the magma in it stands
_FLUTES: Final = ((1800, 420), (600, 170), (190, 60), (60, 22), (18, 7))

LAND_BIAS: Final = ONE // 14  # tips the balance toward land
BEND: Final = 480  # metres the later layers are dragged sideways

PEAKS: Final = ((3720, 2300), (1240, 950), (440, 300), (120, 75), (40, 18))
EDGE: Final = ONE // 20

GIANTS: Final = 116_000  # 464 km: room for one giant, if there is one
GIANT_M: Final = (14_000, 78_000)  # how tall they may be, over the land they stand on
RIBBED: Final = 13_000  # the ribs at its foot are as if it were so tall
# Its ridges, from the ribs one can see from another country down to what one climbs over.
RIBS: Final = ((14_000, 9000), (4600, 3600), (1500, 1300), (500, 430), (160, 130), (52, 40), (18, 12))

# Where two giants of squares beside each other stand close, a wall of mountain goes from one to the other, lower than they are.
CLOSE: Final = 125_000  # 500 km
LOWER, SAGS = 78 * ONE // 100, 16 * ONE // 100  # how high its crest is, as a part of the line from peak to peak, and how much of that is missing in the middle
WALLS: Final = 32  # no square has more of them. Most have none, and 14 is the most anybody has seen
BROAD: Final = 110  # percent of how wide the giants are
BOWS: Final = 14_000  # 56 km: no wall is farther than this from the straight line, but for how ragged it is
SWINGS: Final = 7, 19, 13  # how soon it swings back: two waves of 600 and 220 km to and fro, and one of 320 km for how wide it is

# Bulges and pits: how far apart in quads, and how tall in metres where it is arid and where it is wet.
BUMPS: Final = ((26, 2, 15), (9, 0, 6))
CUTS: Final = ((240, 170), (80, 54), (34, 20), (16, 8), (4, 2))
WINDS: Final = ((110, 64), (32, 13))  # how the lines of the ravines are bent: over how many quads, and by how many at most
VARIES: Final = 150  # quads over which a ravine gets wider or narrower, deeper or shallower
FOOT_OF_WALL: Final = 10 * M  # over so much its walls run out into the lowest floor there may be

# Humidity bands, dry to wet. Biomes blend across them.
ARID: Final = 28 * ONE // 100
DRY: Final = 42 * ONE // 100
MILD: Final = 58 * ONE // 100
WET: Final = 72 * ONE // 100


@dataclass(slots=True)
class Fields:
    """The noise of the surface, kept for every later step to read."""

    x: I64  # where the bend has dragged this corner, in steps
    y: I64
    land: I64  # below 0 the plate is sinking, above it is lifted
    highland: I64
    hills: I64
    calm: I64
    crest: I64  # 0 in a basin, ONE on a crest of the waves
    bite: I64  # the hungry half of the scattered points
    belt: I64  # 0 to ONE, how hard the plates press here: where mountains will stand
    height: I64  # steps


_FIELDS: Final = tuple(each.name for each in fields(Fields))


@dataclass(frozen=True, slots=True)
class Land:
    """What stands at each corner."""

    height: I64  # steps above sea level
    humidity: I64  # 0 to ONE
    mountain: I64  # 0 to ONE, how much of a mountain this is
    ravine: I64  # 0 to ONE
    water: I64  # how high water stands here, in steps. It shows where the ground is lower
    cold: I64  # 0 to COLDEST: how much of a pole this is


def _lifted(seed: int, x: I64, y: I64) -> I64:
    """Where the continents are: below 0 the plate is sinking, above it is lifted."""
    realm = perlin(seed, 19, x, y, REALM)
    plate = perlin(seed, 20, x, y, PLATE)
    continent = perlin(seed, 1, x, y, CONTINENT)
    return realm + plate * 5 // 8 + continent * 3 // 8 + LAND_BIAS


def _surface(seed: int, x: I64, y: I64) -> Fields:
    land = _lifted(seed, x, y)
    highland = perlin(seed, 2, x, y, HIGHLAND)
    hills = perlin(seed, 3, x, y, HILLS)
    calm = perlin(seed, 12, x, y, CALM)

    # Perlin shoves the phase by whole turns, so the waves curl instead of marching in
    # rows, and a slower Perlin decides where there are waves at all.
    rise = clamp01(ONE // 2 + 2 * calm)
    long_size, short_size = HILLS << QUAD_BITS, SHORT << QUAD_BITS
    long_phase = ((x + y) % long_size << 16) // long_size
    long_wave = times(sine((long_phase + 6 * highland + 2 * hills) & 0xFFFF), rise)
    short_phase = ((x - 2 * y) % short_size << 16) // short_size
    short_wave = times(sine((short_phase + 5 * hills + 4 * calm) & 0xFFFF), ONE - rise // 2)

    # Relief lies low along coasts, so shores are broad instead of all islands.
    relief = times(highland, 330 * M) + times(hills, 120 * M)
    relief += times(long_wave, 80 * M) + times(short_wave, 28 * M)
    height = times(land, 1150 * M) + times(relief, ONE // 5 + 4 * ramp(np.abs(land), 0, ONE // 3) // 5)

    drift = perlin(seed, 13, x, y, SHORT)
    x = x + times(long_wave + drift, BEND * M)
    y = y + times(short_wave // 2 - drift + hills, BEND * M)

    # Points, up and out. They stand tallest on the crests, and few of them reach the
    # surface at sea.
    footing = ONE // 4 + 3 * ramp(land, -ONE // 8, ONE // 8) // 4
    crest = clamp01((long_wave + hills + ONE) >> 1)
    lift, bite = scatter(seed, 6, x, y, HILLS)
    height += times(times(times(times(lift, lift), ONE // 4 + 3 * crest // 4), footing), 340 * M)
    lift, small_bite = scatter(seed, 7, x, y, TORS)
    height += times(times(times(lift, lift), footing), 45 * M)

    # Plates meet along faults, and lift whatever land they carry. No biome is asked.
    fault = np.abs(perlin(seed, 25, x, y, FAULT) + highland // 6)
    belt = times(ramp(fault, ONE * 24 // 100, ONE * 4 // 100), ramp(land, ONE // 40, ONE // 4))
    return Fields(x, y, land, highland, hills, calm, crest, bite + small_bite // 2, belt, height)


def _humidity(seed: int, f: Fields) -> I64:
    """Weather first, then the ground's say: coasts and basins hold water, heights shed it."""
    weather = perlin(seed, 21, f.x, f.y, WEATHER[0]) + perlin(seed, 22, f.x, f.y, WEATHER[1]) * 3 // 4
    coast = ramp(f.land, ONE // 3, 0)
    aloft = ramp(f.height, 300 * M, 1800 * M)
    return clamp01(ONE * 46 // 100 + weather * 3 // 4 + coast // 9 - aloft // 6
                   - f.highland // 10 - (f.crest - ONE // 2) // 12 + f.calm // 14)


def _features(seed: int, f: Fields, humidity: I64, stride: int) -> None:
    """Small noise that belongs to a biome. Weights blend, so borders never step."""

    def shows(size: int) -> bool:
        return stride == 1 or size >= 3 * stride

    dry = f.height > SEA_LEVEL
    if shows(240):  # everywhere: knolls
        f.height += times(perlin(seed, 4, f.x, f.y, 240), 15 * M)
    if shows(48):
        f.height += times(perlin(seed, 5, f.x, f.y, 48), 3 * M // 2)

        # Desert: dunes, a sine marching downwind and wandering with the hills. Sand does
        # not climb, so they stop where the plates press.
        at = np.flatnonzero(dry & (humidity < DRY) & (f.belt < ONE // 4))
        if len(at):
            size = 60 << QUAD_BITS
            phase = ((f.x[at] * 2 + f.y[at]) % size << 16) // size
            sway = perlin(seed, 23, f.x[at], f.y[at], 240)
            dune = (sine((phase + 2 * sway) & 0xFFFF) + ONE) >> 1
            tall = times(ramp(humidity[at], DRY, ARID), ramp(f.height[at], 0, 30 * M))
            tall = times(tall, ramp(f.belt[at], ONE // 4, 0))
            f.height[at] += times(times(times(dune, dune), tall), 11 * M)

        # Forest and jungle: lumpy ground, lumpier the wetter it gets.
        at = np.flatnonzero(dry & (humidity > MILD))
        if len(at):
            lump = np.abs(perlin(seed, 24, f.x[at], f.y[at], 48))
            tall = times(ramp(humidity[at], MILD, WET + ONE // 8), ramp(f.height[at], 0, 30 * M))
            f.height[at] += times(times(lump, tall), 20 * M)

        # Everywhere on land: bulges and pits, scattered points with nothing smoothed between them.
        at = np.flatnonzero(dry)
        if len(at):
            wet = ramp(humidity[at], DRY, WET)
            shore = ramp(f.height[at], 0, 30 * M)  # a pit on the beach would be a hole in the sea
            for layer, (size, least, most) in enumerate(BUMPS):
                bulge, pit = scatter(seed, 50 + layer, f.x[at], f.y[at], size)
                tall = least * M + M // 3 + wet * (most - least) * M // ONE
                f.height[at] += times(times(bulge - pit, shore), tall)


def _mountains(seed: int, f: Fields, stride: int) -> I64:
    """Ridges in belts along the faults between plates, wherever the ground is lifted.

    The belt knows nothing of humidity: any biome can have mountains.
    """
    mountain = np.zeros_like(f.belt)
    at = np.flatnonzero(f.belt > 0)
    if len(at):
        x, y, strength = f.x[at], f.y[at], f.belt[at]
        tall, gate = np.zeros_like(strength), strength
        for octave, (size, height) in enumerate(PEAKS):
            if stride > 1 and size < 3 * stride:
                break
            # Folded and squared: sharp edges on top, broad valleys below. The very edge
            # is rounded a little, or a mesh of any size would saw it into teeth.
            fold = np.abs(simplex(seed, 30 + octave, x, y, size))
            fold = np.where(fold < EDGE, (fold * fold // EDGE + EDGE) // 2, fold)
            ridge = clamp01(ONE - fold * 5 // 4)
            ridge = times(ridge, ridge)
            tall += times(times(ridge, gate), height * M)
            gate = times(gate, ONE // 5 + 4 * ridge // 5)  # small ridges grow on big ones
        f.height[at] += tall
        mountain[at] = ramp(tall, 60 * M, 500 * M)
    return mountain


@dataclass(frozen=True, slots=True)
class Giant:
    """One lone mountain, in quads from the corner of its face."""

    x: int
    y: int
    wide: int  # from its middle to its foot
    tall: int  # metres


def seed_of(seed: int, face: int) -> int:
    """Each face has land of its own."""
    return seed ^ face * _FACE_SALT


def giant_of(seed: int, face: int, across: int, along: int) -> Giant | None:
    """The giant of one of the 464 km squares of a face, in quads from the corner of that face."""
    return _giant(seed_of(seed, face), across, along)


_BLOCK: Final = 4  # bits: so many squares a side are asked for giants together. One by one, a look over the planet took six times as long


@lru_cache(maxsize=4096)
def _block(seed: int, across: int, along: int) -> dict[tuple[int, int], Giant]:
    """The giants of 16 x 16 squares of a face, by square. `seed` is the face's own."""
    side = np.arange(1 << _BLOCK, dtype=np.int64)
    squares = [axis.ravel() for axis in np.meshgrid((across << _BLOCK) + side, (along << _BLOCK) + side, indexing="ij")]
    found: list[tuple[tuple[int, int], Giant]] = []
    for i, j, luck in zip(*(each.tolist() for each in (*squares, lattice(seed, 60, *squares))), strict=True):
        if luck & 3 == 0:
            continue
        least, most = GIANT_M
        rare = luck >> 2 & 0xFFFF
        tall = least + (most - least) * (rare * rare >> 16) // 0x10000  # small ones are common, great ones are not
        wide = (20_000 + tall * 8 // 5) // QUAD_M
        room = GIANTS - 2 * wide
        x = i * GIANTS + wide + (luck >> 18 & 0xFFFFF) * room // 0x100000
        y = j * GIANTS + wide + (luck >> 38 & 0xFFFFF) * room // 0x100000
        if _clear(x, y, wide):
            found.append(((i, j), Giant(x, y, wide, tall)))
    if not found:
        return {}
    at = (np.array([getattr(each, axis) for _, each in found], dtype=np.int64) << QUAD_BITS for axis in ("x", "y"))
    return {square: each for (square, each), land in zip(found, _lifted(seed, *at).tolist(), strict=True) if land > ONE // 8}


def _giant(seed: int, across: int, along: int) -> Giant | None:
    """The one giant of this 464 km square of a face, if it has one. `seed` is the face's own."""
    return _block(seed, across >> _BLOCK, along >> _BLOCK).get((across, along))


@dataclass(frozen=True, slots=True)
class Wall:
    """What joins two giants."""

    one: Giant
    other: Giant
    long: int  # quads from peak to peak
    east: int  # the way from one to the other, 2 ** 14 long
    north: int

    @property
    def reach(self) -> int:
        """Nothing of it is farther from the straight line than this, in quads."""
        most = max(self.one.wide, self.other.wide) * BROAD // 100
        return most * 3 // 2 + BOWS + most

    def away(self, x: int, y: int) -> float:
        """How far a place is from the straight line between the two."""
        dx, dy = x - self.one.x, y - self.one.y
        along = min(max((dx * self.east + dy * self.north) / (self.long << 14), 0.0), 1.0)
        return math.hypot(dx - along * (self.other.x - self.one.x), dy - along * (self.other.y - self.one.y))


@lru_cache(maxsize=32768)
def _from(seed: int, across: int, along: int) -> tuple[Wall, ...]:
    """The walls that begin at the giant of this square."""
    one = _giant(seed, across, along)
    found: list[Wall] = []
    for i, j in ((1, 0), (0, 1), (1, 1), (1, -1)) if one else ():
        other = _giant(seed, across + i, along + j)
        if one is None or other is None:
            continue
        dx, dy = other.x - one.x, other.y - one.y
        long = 2 * isqrt((dx >> 1) ** 2 + (dy >> 1) ** 2)  # halved, for a graphics card has 32 bits
        if long <= CLOSE:
            wall = Wall(one, other, long, (dx << 14) // long, (dy << 14) // long)
            if all(_clear(each.x, each.y, wall.reach) for each in (one, other)):
                found.append(wall)
    return tuple(found)


@lru_cache(maxsize=32768)
def walls_of(seed: int, across: int, along: int) -> tuple[Wall, ...]:
    """Every wall that may reach into this square of a face, and some that only come near it. `seed` is the face's own."""
    x, y, corner = across * GIANTS + GIANTS // 2, along * GIANTS + GIANTS // 2, GIANTS * 71 // 100
    near = (wall for i in range(across - 2, across + 3) for j in range(along - 2, along + 3) for wall in _from(seed, i, j)
            if wall.away(x, y) < wall.reach + corner)
    return tuple(near)[:WALLS]


def _clear(x: int, y: int, wide: int) -> bool:
    """Is all of it on one face, clear of the seams and of the level sea at the corners?"""
    aside, below = (min(at, FACE_QUADS - at) - wide - SEAM for at in (x, y))
    return min(aside, below) >= 0 and aside * aside + below * below >= BASIN[1] ** 2


def giants(seed: int, x: int, y: int, reach_m: int) -> list[Giant]:
    """Every giant with its middle this near a place, both in quads, named by the face of that place."""
    size = FACE_QUADS
    face = (x + size // 2) // (2 * size)
    own, reach = seed ^ face * _FACE_SALT, reach_m // QUAD_M
    left = x - 2 * size * face
    found: list[Giant] = []
    for across in range((left - reach) // GIANTS, (left + reach) // GIANTS + 1):
        for along in range((y - reach) // GIANTS, (y + reach) // GIANTS + 1):
            each = _giant(own, across, along)
            if each and (each.x - left) ** 2 + (each.y - y) ** 2 <= reach * reach:
                found.append(Giant(each.x + 2 * size * face, each.y, each.wide, each.tall))
    return found


def under_a_giant(seed: int, x: int, y: int) -> bool:
    """Is this place, in quads, part of one of the great mountains?"""
    return lid(seed, x, y) == HIGHEST_M


def lid(seed: int, x: int, y: int) -> int:
    """Metres above the sea that nothing at this place, in quads, stands higher than."""
    face = (x + FACE_QUADS // 2) // (2 * FACE_QUADS)
    left = x - 2 * FACE_QUADS * face
    each = _giant(seed ^ face * _FACE_SALT, left // GIANTS, y // GIANTS)
    under = each is not None and (each.x - left) ** 2 + (each.y - y) ** 2 < each.wide ** 2
    under = under or any(wall.away(left, y) < wall.reach for wall in walls_of(seed ^ face * _FACE_SALT, left // GIANTS, y // GIANTS))
    return HIGHEST_M if under else ORDINARY_M


def _wave(phase: I64) -> I64:
    """To and fro, 2 ** 24 each way, once in every 2 ** 24. Made of parabolas: `sine` and `perlin` are too coarse for what is hundreds of kilometres long."""
    half = phase & (1 << 23) - 1
    there: I64 = half * ((1 << 23) - half) >> 20
    return np.where(phase >> 23 & 1, -there, there)


def _walled(wall: Wall, f: Fields, x: I64, y: I64) -> tuple[I64, I64, I64]:
    """Which of these places a wall stands on, how far up its side each is, and how high it is there, in steps."""
    dx, dy = x - wall.one.x, y - wall.one.y
    # In sixteenths of a quad. In whole ones, a steep side would be stairs.
    along, across, long = (dx * wall.east + dy * wall.north) >> 10, (dx * wall.north - dy * wall.east) >> 10, wall.long << 4
    past = np.maximum(np.maximum(-along, along - long), 0)
    at = np.flatnonzero((np.abs(across) < wall.reach << 4) & (past < wall.reach << 4))
    if not len(at):
        return at, at, at
    along, across, past = along[at], across[at], past[at]
    t = (np.clip(along, 0, long) << 24) // long
    arch = 4 * (t * ((1 << 24) - t) >> 24)  # 0 at both giants, and 2 ** 24 in the middle
    along = np.clip(along, 0, long)
    one, two, swell = (_wave(along * swing + ((where & 0xFFFF) << 8)) * arch >> 24 for swing, where in zip(SWINGS, (wall.one.x, wall.one.y, wall.other.x), strict=True))
    wide = ((wall.one.wide << 4) + (t * (wall.other.wide - wall.one.wide << 4) >> 24)) * BROAD // 100
    ragged = np.clip((f.calm[at] * 3 + f.hills[at]) >> 2, -ONE, ONE)
    across += ((one * 3 + two >> 2) * (BOWS << 4) >> 24) + times(ragged, wide)
    wide += swell * wide >> 25
    inside = np.flatnonzero((np.abs(across) < wide) & (past < wide))
    at, across, past, wide, t, arch = (each[inside] for each in (at, across, past, wide, t, arch))
    far = np.sqrt((across * across + past * past).astype(np.float64)).astype(np.int64)  # the same on every machine, and so is its floor
    up = clamp01(ONE - (np.minimum(far, wide) << 16) // wide)
    side = times(times(up, up), 3 * ONE - 2 * up)
    crest = times((wall.one.tall << 6) + (t * (wall.other.tall - wall.one.tall << 6) >> 24), LOWER - times(arch >> 8, SAGS))  # in 64ths of a metre
    return at, up, side * crest >> 12


def _giants(seed: int, f: Fields, mountain: I64, x: I64, y: I64, stride: int) -> None:
    """Raise the giants, and the walls between them. A giant is a cone that steepens toward the top. All of it is ribbed by the same sharp folds as any mountain."""
    across, along = x // GIANTS, y // GIANTS
    for i, j in lakes.squares_of(x, y, GIANTS):
        each, walls = _giant(seed, i, j), walls_of(seed, i, j)
        if each is None and not walls:
            continue
        here = np.flatnonzero((across == i) & (along == j))
        px, py = x[here], y[here]
        up, tall = np.zeros_like(px), np.zeros_like(px)  # how far up its side a place is, and how high that is, in steps
        if each is not None:
            dx, dy = px - each.x, py - each.y
            square = dx * dx + dy * dy
            at = np.flatnonzero(square < each.wide * each.wide)
            # The root of a whole number is the same on every machine, and so is its floor.
            far = np.sqrt((square[at] << 8).astype(np.float64)).astype(np.int64)  # in sixteenths of a quad
            up[at] = clamp01(ONE - (far << 16) // (each.wide << 4))
            steep = times(times(up[at], up[at]), up[at])
            tall[at] = ((up[at] * 9 + steep * 23) >> 5) * each.tall >> 6
        g = Fields(*(getattr(f, name)[here] for name in _FIELDS)) if walls else f
        for wall in walls:
            at, side, high = _walled(wall, g, px, py)
            up[at], tall[at] = np.maximum(up[at], side), np.maximum(tall[at], high)
        on = np.flatnonzero(up)
        at, up, tall = here[on], up[on], tall[on]
        if not len(at):
            continue
        fx, fy = f.x[at], f.y[at]
        ribs, gate = np.zeros_like(up), ramp(up, 0, ONE // 3)
        for octave, (size, height) in enumerate(RIBS):
            if stride > 1 and size < 3 * stride:
                break
            fold = np.abs(simplex(seed, 61 + octave, fx, fy, size))
            fold = np.where(fold < EDGE, (fold * fold // EDGE + EDGE) // 2, fold)
            ridge = clamp01(ONE - fold * 5 // 4)
            ridge = times(ridge, ridge)
            ribs += times(gate, ridge - ONE // 4) * height
            gate = times(gate, ONE // 3 + 2 * ridge // 3)
        # The lower it is, the smaller are its ribs, so that all of it has about the same steepness.
        share = np.minimum((tall >> 10) * 3 // 2 + RIBBED, GIANT_M[1])
        tall += ribs * share // GIANT_M[1] >> 6
        # What the land was already doing goes on at its feet, and is lost higher up.
        f.height[at] += tall
        mountain[at] = np.maximum(mountain[at], ramp(tall >> 10, 60, 500))


def _oceans(seed: int, f: Fields) -> None:
    """Below sea level the ground falls away exponentially, over an inverted surface."""
    at = np.flatnonzero(f.height < SEA_LEVEL)
    if not len(at):
        return
    x, y, sunk = f.x[at], f.y[at], -f.height[at]
    # 200 m * (2^(sunk / 160 m) - 1): it leaves the beach at nearly the slope it had.
    power = np.minimum((sunk << 16) // (160 * M), 5 * ONE)
    depth = times(exp2(power) - ONE, 200 * M)
    # The surface again under a new hash, upside down: its crests become trenches.
    swell = perlin(seed, 26, x, y, HIGHLAND)
    phase = ((x + y) % (HILLS << QUAD_BITS) << 16) // (HILLS << QUAD_BITS)
    trench = (sine((phase + 5 * swell + 2 * f.hills[at]) & 0xFFFF) + ONE) >> 1
    depth += times(depth, times(trench, trench) // 2 + swell // 5)
    f.height[at] = -depth


def _ravines(seed: int, f: Fields, humidity: I64, mountain: I64, stride: int) -> I64:
    """The carve, from the scattered points' hashes. Down and out, and only above the sea.

    In its own humidity zone, dry but not desert, it grows outward from the ravines the
    ground already has: hungrier, wider, deeper.
    """
    zone = times(ramp(humidity, ARID - ONE // 12, ARID + ONE // 20), ramp(humidity, MILD, DRY))
    hunger = clamp01(2 * f.bite - ONE // 2)
    hunger = times(hunger, ONE // 5 + 4 * (ONE - f.crest) // 5)
    hunger = clamp01(times(hunger, ONE // 2 + times(zone, 5 * ONE // 4)))
    hunger = times(times(hunger, ONE - mountain), ramp(f.height, 9 * M, 60 * M))
    ravine = np.zeros_like(hunger)
    at = np.flatnonzero(hunger > ONE // 64)
    if len(at):
        fx, fy, gate, wide = f.x[at], f.y[at], hunger[at] - ONE // 64, zone[at]
        x, y = fx, fy
        dug, shape = np.zeros_like(gate), np.zeros_like(gate)
        for turn, (size, far) in enumerate(WINDS):
            if stride == 1 or size >= 3 * stride:
                east, north = perlins(seed, 14 + turn, x, y, size)
                x, y = x + times(east, far << QUAD_BITS), y + times(north, far << QUAD_BITS)
        broad, deep = perlins(seed, 16, fx, fy, VARIES)
        for octave, (size, depth) in enumerate(CUTS):
            if stride > 1 and size < 3 * stride:
                break
            # Deepest along the lines where the grain changes sign. The zone widens them.
            # Only the great lines are bent: what is small would be squeezed in a bend, and break the ground.
            grain = np.abs(perlin(seed, 8 + octave, x, y, size) if octave < 2 else perlin(seed, 8 + octave, fx, fy, size))
            grain = np.where(grain < EDGE, (grain * grain // EDGE + EDGE) // 2, grain)  # and none ends in a knife's edge
            cut = clamp01(6 * ONE // 5 + 2 * wide // 5 - 6 * grain + (broad if octave == 0 else 0))
            cut = times(times(cut, cut), 5 * ONE - 2 * cut) // 3  # steepest just over the foot of the wall
            if octave == 0:
                shape = times(cut, gate)
                dug = times(times(shape, ONE + deep), depth * M)
            else:
                dug += times(times(cut, gate), depth * M)
            gate = times(gate, 2 * ONE // 5 + 3 * cut // 5)
        # A ravine may cut down to just above the sea, never through it.
        most = np.maximum(f.height[at] - 9 * M, 0)
        near = np.maximum(FOOT_OF_WALL - np.abs(dug - most), 0)
        dug = np.maximum(np.minimum(dug, most) - near * near // (4 * FOOT_OF_WALL), 0)
        f.height[at] -= dug
        ravine[at] = ramp(shape, ONE // 24, ONE // 5)
    return ravine


def from_the_pole(x: int, y: int) -> int | None:
    """How far a place is from the pole of its face, all in quads, or nothing on a face that has none."""
    face = (x + FACE_QUADS // 2) // (2 * FACE_QUADS)
    return isqrt((x - 2 * FACE_QUADS * face - FACE_QUADS // 2) ** 2 + (y - FACE_QUADS // 2) ** 2) if face in (NORTH, SOUTH) else None


@dataclass(frozen=True, slots=True)
class Volcano:
    """In quads, named by its face."""

    x: int
    y: int
    lava: int  # how high the magma stands, in steps


@lru_cache(maxsize=8)
def volcano(seed: int) -> Volcano:
    """The one volcano: somewhere on the northern ice, two thirds of the way out from the pole, with no giant in its way."""
    own = seed ^ NORTH * _FACE_SALT
    middle = FACE_QUADS // 2
    x, y = middle, middle  # named before the search, which always finds somewhere better
    for n in range(200):
        luck = int(lattice(own, 97, np.array([n]), np.array([0]))[0])
        far = 750_000 + (luck & 0xFFFF) * 150_000 // 0x10000  # 3,000 to 3,600 km
        dx, dy = ((luck >> shift & 0xFFFF) - 0x8000 for shift in (16, 32))
        long = isqrt(dx * dx + dy * dy)
        if long < 0x2000:
            continue
        x, y = middle + dx * far // long, middle + dy * far // long
        near = [_giant(own, x // GIANTS + i, y // GIANTS + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
        if all(each is None or (each.x - x) ** 2 + (each.y - y) ** 2 > (each.wide + 2 * FOOT) ** 2 for each in near):
            break
    return Volcano(x + 2 * FACE_QUADS * NORTH, y, (_PLINTH + CONE - LAVA) * M)


def from_the_volcano(seed: int, x: int, y: int) -> int:
    """How far a place is from the middle of the volcano, both in quads. Very far for whoever is on another face."""
    if (x + FACE_QUADS // 2) // (2 * FACE_QUADS) != NORTH:
        return 1 << 40
    each = volcano(seed)
    return isqrt((x - each.x) ** 2 + (y - each.y) ** 2)


def _volcano(seed: int, x: I64, y: I64, height: I64, mountain: I64, ravine: I64, stride: int) -> None:
    """Raise it: a cone that steepens toward the top, fluted by old lava, with a bowl in it. `seed` is the face's own."""
    each = volcano(seed ^ NORTH * _FACE_SALT)
    dx, dy = x - (each.x - 2 * FACE_QUADS * NORTH), y - each.y
    square = dx * dx + dy * dy
    at = np.flatnonzero(square < (2 * FOOT) ** 2)
    if not len(at):
        return
    far = np.sqrt(square[at].astype(np.float64)).astype(np.int64)
    k = ramp(far, 2 * FOOT, FOOT)  # the land round it is lifted, or levelled, to where it stands
    up = clamp01(ONE - (np.maximum(far - RIM, 0) << 16) // (FOOT - RIM))
    steep = times(times(up, up), up)
    body = (up * 9 + steep * 23) >> 5
    flutes = np.zeros_like(up)
    for octave, (size, tall) in enumerate(_FLUTES):
        if stride > 1 and size < 3 * stride:
            break
        flutes += perlin(seed, 90 + octave, x[at] << QUAD_BITS, y[at] << QUAD_BITS, size) * tall
    flutes = times(times(flutes, 2 * up), ramp(far, RIM, 4 * RIM))  # none at the foot, none on the rim
    dug = np.minimum((far << 16) // RIM, ONE)
    bowl = times(ONE - times(dug, dug), np.full_like(dug, BOWL << 8)) << 2  # in 1024ths of a metre, which is steps
    height[at] = ((height[at] * (ONE - k) + _PLINTH * M * k) >> 16) + (body * CONE * M + flutes * M >> 16) - bowl
    mountain[at] = np.maximum(times(mountain[at], ONE - k), times(ramp(up, ONE // 16, ONE // 5), ramp(far, 2 * RIM, 5 * RIM)))
    ravine[at] = times(ravine[at], ONE - k)


def _poles(seed: int, x: I64, y: I64, height: I64, humidity: I64, mountain: I64, ravine: I64) -> I64:
    """Sink a ring of land round the pole into the sea, and say how cold it is everywhere. Changes what it is given.

    Whoever wants to get there has to cross that water. Inside, land and sea are as they would have been, only that both lie under snow and ice.
    """
    dx, dy = x - FACE_QUADS // 2, y - FACE_QUADS // 2
    square = dx * dx + dy * dy
    cold = np.zeros_like(height)
    at = np.flatnonzero(square < (POLE_SEA[1] + SHELVES) ** 2)
    if not len(at):
        return cold
    far = np.sqrt(square[at].astype(np.float64)).astype(np.int64)  # the same on every machine, as is its floor
    sunk = np.minimum(ramp(far, POLE_SEA[0] - SHELVES, POLE_SEA[0]), ramp(far, POLE_SEA[1] + SHELVES, POLE_SEA[1]))
    height[at] = (height[at] * (ONE - sunk) + np.minimum(height[at], BASIN_FLOOR) * sunk) >> 16
    for part in (mountain, ravine):  # neither belongs under water
        part[at] = times(part[at], ramp(height[at], 0, 9 * M))
    wander = perlin(seed, 27, x[at] << QUAD_BITS, y[at] << QUAD_BITS, CONTINENT) + perlin(seed, 28, x[at] << QUAD_BITS, y[at] << QUAD_BITS, CALM) // 4
    edge = far + times(wander, FRAYED)
    cold[at] = COLDEST * ramp(edge, ICE + 1500, ICE - 1500) >> 16
    # It neither rains nor bakes there. Ice deserts are the driest there are, but nothing in here is to be taken for sand.
    white = np.minimum(cold[at] * ONE // COLDEST, ONE)
    humidity[at] = (humidity[at] * (ONE - white) + (DRY + MILD) // 2 * white) >> 16
    return cold


def _dry(seed: int, face: int, x: I64, y: I64, stride: int) -> Land:
    """The land without its lakes. `seed` is the face's own."""
    if kernels.on[0] and len(x):
        from .shaping import shape  # which reads this file
        height, humidity, mountain, ravine = shape(seed, x, y, stride)
    else:
        f = _surface(seed, x << QUAD_BITS, y << QUAD_BITS)
        humidity = _humidity(seed, f)
        _features(seed, f, humidity, stride)
        mountain = _mountains(seed, f, stride)
        _giants(seed, f, mountain, x, y, stride)
        _oceans(seed, f)
        ravine = _ravines(seed, f, humidity, mountain, stride)
        height = f.height
    cold = _poles(seed, x, y, height, humidity, mountain, ravine) if face in (NORTH, SOUTH) else np.zeros_like(height)
    if face == NORTH:
        _volcano(seed, x, y, height, mountain, ravine, stride)
    return Land(height, humidity, mountain, ravine, np.zeros_like(height), cold)


@dataclass(frozen=True, slots=True)
class Base:
    """The broad land by itself: what a graphics card can lay everywhere at once, before the rest is put on it. See view/bedrock.py."""

    fields: Fields  # as the surface left them, and what every later step reads
    humidity: I64
    ranges: I64  # steps that the mountains add to the surface
    mountain: I64  # with the giants
    height: I64  # surface, mountains, giants and seas. No knolls, no ravines, and neither poles nor joins


def base(seed: int, face: int, x: I64, y: I64, stride: int) -> Base:
    """What bedrock.py has to agree with to the bit. In quads from the corner of one face, whose own land it is."""
    own = seed_of(seed, face)
    f = _surface(own, x << QUAD_BITS, y << QUAD_BITS)
    humidity, before = _humidity(own, f), f.height
    f.height = before.copy()
    mountain = _mountains(own, f, stride)
    ranges = f.height - before
    _giants(own, f, mountain, x, y, stride)
    _oceans(own, f)
    return Base(replace(f, height=before), humidity, ranges, mountain, f.height)


def ordinary(face: int, x: int, y: int, wide: int) -> bool:
    """Is a square of a face, in quads from its corner, its own land and nothing else: no pole, no edge that is shared, no level sea at a corner?"""
    if face in (NORTH, SOUTH):
        return False
    aside, below = (min(at, FACE_QUADS - at - wide) for at in (x, y))
    return min(aside, below) >= SEAM and not (aside < BASIN[1] and below < BASIN[1])


def _face(seed: int, face: int, x: I64, y: I64, stride: int, wet: int) -> Land:
    """One face's own land, in quads from its corner. It goes on past the edges."""
    seed ^= face * _FACE_SALT

    land = _dry(seed, face, x, y, stride)
    if wet == WHOLE:
        land.water[:] = lakes.fill(seed, x, y, land.height, stride, partial(_natural, seed, face), SEAM, BASIN[1], partial(_by_a_river, seed, face))
        if face == NORTH:  # and what stands in the crater is no water, but it stands as level
            each = volcano(seed ^ NORTH * _FACE_SALT)
            inside = (x - (each.x - 2 * FACE_QUADS * NORTH)) ** 2 + (y - each.y) ** 2 < RIM * RIM
            land.water[inside] = each.lava
    if wet and stride <= 240:
        from .rivers import carve  # which reads this file
        carve(seed, face, x, y, stride, land.height, land.humidity, land.mountain, land.ravine, land.water)
    return land


def _natural(seed: int, face: int, x: I64, y: I64) -> Land:
    return shaped(_dry(seed, face, x.ravel(), y.ravel(), 1), x.shape)


def current(seed: int, x: int, y: int) -> tuple[int, int]:
    """How fast water runs at a place in quads, east and north in steps a second. Ask only where it does: there its level is odd."""
    from .rivers import current as runs  # which reads this file
    face = (x + FACE_QUADS // 2) // (2 * FACE_QUADS)
    return runs(seed_of(seed, face), face, x - 2 * FACE_QUADS * face, y)


def _by_a_river(own: int, face: int, lake: Lake) -> bool:
    """Then it is not there: its water would run out into the valley."""
    from .rivers import beside  # which reads this file
    return beside(own, face, lake.x, lake.y, lake.reach)


def lakes_near(seed: int, x: int, y: int, reach: int) -> list[Lake]:
    """Every lake with its middle this near a place, all in quads, named by the face of that place."""
    face = (x + FACE_QUADS // 2) // (2 * FACE_QUADS)
    left, own = 2 * FACE_QUADS * face, seed ^ face * _FACE_SALT
    found = [each for each in lakes.near(own, x - left, y, reach, partial(_natural, own, face), SEAM, BASIN[1]) if not _by_a_river(own, face, each)]
    return [replace(each, x=each.x + left) for each in found]


def shaped(land: Land, shape: tuple[int, ...]) -> Land:
    return Land(*(part.reshape(shape) for part in (land.height, land.humidity, land.mountain, land.ravine, land.water, land.cold)))


def _joined(seed: int, face: int, x: I64, y: I64, stride: int, wet: int) -> Land:
    """One face's land, sharing with its neighbours along the edges and sunk at the corners."""
    land = _face(seed, face, x, y, stride, wet)
    size = FACE_QUADS
    inside = np.stack([size - x, size - y, x, y])  # how far in from each side
    if inside.min() >= SEAM and not (np.minimum(inside[0], inside[2]).min() < BASIN[1]
                                     and np.minimum(inside[1], inside[3]).min() < BASIN[1]):
        return land
    parts = [land.height, land.humidity, land.mountain, land.ravine]

    mixed = np.zeros(len(x), dtype=np.bool_)
    nearest = inside.argmin(axis=0)
    for side in range(4):
        at = np.flatnonzero((nearest == side) & (inside[side] < SEAM))
        if not len(at):
            continue
        mixed[at] = True
        there_x, there_y = beyond(x[at] + 2 * size * face, y[at], face, side, size)
        there = int(there_x[0] + size // 2) // (2 * size)
        other = _face(seed, there, there_x - 2 * size * there, there_y, stride, False)
        # Both faces must weigh a place alike, so the lower one does the measuring.
        deep = inside[side][at] if face < there else -inside[side][at]
        lower = ramp(deep, -SEAM, SEAM)
        mine = lower if face < there else ONE - lower
        for part, theirs in zip(parts, (other.height, other.humidity, other.mountain, other.ravine), strict=True):
            part[at] = (part[at] * mine + theirs * (ONE - mine)) >> 16

    across = np.minimum(inside[0], inside[2])
    along = np.minimum(inside[1], inside[3])
    near, far = (r * r for r in BASIN)
    away = np.minimum(across * across + along * along, far)
    away[(across < 0) & (along < 0)] = 0  # past the corner there is only sea
    at = np.flatnonzero(away < far)
    if len(at):
        mixed[at] = True
        real = ramp(away[at], near, far)
        for part, sunk in zip(parts, (BASIN_FLOOR, ONE // 2, 0, 0), strict=True):
            part[at] = (part[at] * real + sunk * (ONE - real)) >> 16
    # Mix a mountain or a ravine with a sea and it can end up under water, where neither belongs.
    at = np.flatnonzero(mixed)
    for part in parts[2:]:
        part[at] = times(part[at], ramp(parts[0][at], 0, 9 * M))
    return Land(parts[0], parts[1], parts[2], parts[3], land.water, land.cold)  # lakes keep clear of the edges, so there is nothing to mix


def grow(seed: int, cx: I64, cy: I64, stride: int = 1, wet: int = True) -> Land:
    """The land at quad corners, named as in planet.py. Any shape of arrays.

    `stride` is how many quads apart the corners are. Grain finer than that could only
    show up as static, so it is left out. Stride 1 is the true ground.

    Finding out where the lakes are costs hundreds of places for every one asked about, if those
    lie far apart. Whoever only glances over a country can go without: `wet` is off then.
    """
    x, y = cx.ravel(), cy.ravel()
    size = FACE_QUADS
    faces = (x + size // 2) // (2 * size)
    first = int(faces[0]) if len(faces) else 0
    if (faces == first).all():
        land = _joined(seed, first, x - 2 * size * first, y, stride, wet)
        return shaped(land, cx.shape)
    else:
        parts = tuple(np.empty_like(x) for _ in range(6))
        for face in range(FACES):
            at = np.flatnonzero(faces == face)
            if len(at):
                land = _joined(seed, face, x[at] - 2 * size * face, y[at], stride, wet)
                for part, got in zip(parts, (land.height, land.humidity, land.mountain, land.ravine, land.water, land.cold), strict=True):
                    part[at] = got
    return shaped(Land(*parts), cx.shape)
