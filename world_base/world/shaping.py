"""The shaping of the land as one compiled loop, place by place: what `_surface` to `_ravines` of terrain.py work out with NumPy, step by step for all places.

terrain.py says what each of it is for, and stays the one that is right: every line here has its like there, in the same order and with the same names. Both give the very
same land, to the last bit, or people would fall through it. What only few places have, the poles and the volcano and what two faces share, is done there alone.
"""

# mypy: disable-error-code="untyped-decorator,no-any-return"
# pyright: basic

from functools import lru_cache
from typing import Any, Final

import numpy as np

from . import lakes, terrain as t
from .kernels import _compiled, _fold, _noise, _point, _times
from .noise import ONE, key_of
from .ring import I64, QUAD_BITS, STEPS_PER_M

M: Final = STEPS_PER_M
SALTS: Final = 100
PEAKS, RIBS, CUTS, BUMPS, WINDS = (np.array(each, dtype=np.int64) for each in (t.PEAKS, t.RIBS, t.CUTS, t.BUMPS, t.WINDS))
ARID, DRY, MILD, WET, EDGE, HILLS, SHORT = t.ARID, t.DRY, t.MILD, t.WET, t.EDGE, t.HILLS, t.SHORT  # a loop reads names of its own file alone
REALM, PLATE, CONTINENT, HIGHLAND, CALM, TORS, FAULT = t.REALM, t.PLATE, t.CONTINENT, t.HIGHLAND, t.CALM, t.TORS, t.FAULT
LAND_BIAS, BEND, SEA_LEVEL, VARIES, FOOT_OF_WALL, RIBBED, GIANTS = t.LAND_BIAS, t.BEND, t.SEA_LEVEL, t.VARIES, t.FOOT_OF_WALL, t.RIBBED, t.GIANTS
WET_FAR, WET_NEAR, TALLEST = t.WEATHER[0], t.WEATHER[1], t.GIANT_M[1]
BROAD, BOWS, LOWER, SAGS = t.BROAD, t.BOWS, t.LOWER, t.SAGS
SWING_1, SWING_2, SWING_3 = t.SWINGS


@lru_cache(maxsize=64)
def keys_of(seed: int) -> Any:
    """What each noise of a seed begins its hashes with, by its salt."""
    return np.array([key_of(seed, salt) for salt in range(SALTS)], dtype=np.uint64)


@lru_cache(maxsize=2048)
def raised(seed: int, squares: tuple[tuple[int, int], ...]) -> tuple[I64, I64, I64]:
    """What stands on these squares of a face: the square and its giant, if it has one; its walls, all in one list; and where those of each begin."""
    giants, walls, begins = list[tuple[int, ...]](), list[tuple[int, ...]](), [0]
    for i, j in squares:
        each = t._giant(seed, i, j)
        giants.append((i, j, each.x, each.y, each.wide, each.tall) if each else (i, j, 0, 0, 0, 0))
        walls += [(w.one.x, w.one.y, w.one.wide, w.one.tall, w.other.x, w.other.wide, w.other.tall, w.long, w.east, w.north, w.reach) for w in t.walls_of(seed, i, j)]
        begins.append(len(walls))
    return np.array(giants, dtype=np.int64).reshape(-1, 6), np.array(walls, dtype=np.int64).reshape(-1, 11), np.array(begins, dtype=np.int64)


@_compiled(small=True)
def _clamp(value: int) -> Any:
    return min(max(value, 0), ONE)


@_compiled(small=True)
def _ramp(value: int, start: int, end: int) -> Any:
    part = min(max((value - start) * ONE // (end - start), 0), ONE)
    return _times(_times(part, part), 3 * ONE - 2 * part)


@_compiled(small=True)
def _sine(turn: int) -> Any:
    part = (turn & 0x7FFF) << 1
    arch = _times(part, ONE - part)
    value = 16 * arch * ONE // (5 * ONE - 4 * arch)
    return -value if turn & 0x8000 else value


@_compiled(small=True)
def _wave(phase: int) -> Any:
    half = phase & (1 << 23) - 1
    there = half * ((1 << 23) - half) >> 20
    return -there if phase >> 23 & 1 else there


@_compiled(small=True)
def _ridge(key: np.uint64, x: int, y: int, size: int) -> Any:
    """Folded and squared: sharp edges on top, broad valleys below."""
    fold = abs(_fold(key, x, y, size))
    if fold < EDGE:
        fold = (fold * fold // EDGE + EDGE) // 2
    ridge = _clamp(ONE - fold * 5 // 4)
    return _times(ridge, ridge)


@_compiled(small=True)
def _shows(size: int, stride: int) -> Any:
    return stride == 1 or size >= 3 * stride


@_compiled()
def _wall(wall: Any, calm: int, hills: int, x: int, y: int) -> Any:
    """How far up the side of a wall a place is, and how high it is there, in steps."""
    dx, dy, long, reach = x - wall[0], y - wall[1], wall[7] << 4, wall[10] << 4
    along, across = (dx * wall[8] + dy * wall[9]) >> 10, (dx * wall[9] - dy * wall[8]) >> 10
    past = max(-along, along - long, 0)
    if abs(across) >= reach or past >= reach:
        return 0, 0
    along = min(max(along, 0), long)
    part = (along << 24) // long
    arch = 4 * (part * ((1 << 24) - part) >> 24)
    one = _wave(along * SWING_1 + ((wall[0] & 0xFFFF) << 8)) * arch >> 24
    two = _wave(along * SWING_2 + ((wall[1] & 0xFFFF) << 8)) * arch >> 24
    swell = _wave(along * SWING_3 + ((wall[4] & 0xFFFF) << 8)) * arch >> 24
    wide = ((wall[2] << 4) + (part * ((wall[5] - wall[2]) << 4) >> 24)) * BROAD // 100
    ragged = min(max((calm * 3 + hills) >> 2, -ONE), ONE)
    across += ((one * 3 + two >> 2) * (BOWS << 4) >> 24) + _times(ragged, wide)
    wide += swell * wide >> 25
    if abs(across) >= wide or past >= wide:
        return 0, 0
    far = np.int64(np.sqrt(np.float64(across * across + past * past)))
    up = _clamp(ONE - (min(far, wide) << 16) // wide)
    side = _times(_times(up, up), 3 * ONE - 2 * up)
    crest = _times((wall[3] << 6) + (part * ((wall[6] - wall[3]) << 6) >> 24), LOWER - _times(arch >> 8, SAGS))
    return up, side * crest >> 12


@_compiled()
def _carve(keys: Any, x: int, y: int, height: int, gate: int, wide: int, stride: int) -> Any:
    """How deep a ravine is cut here, and how much of one it is."""
    fx, fy, dug, shape = x, y, 0, 0
    for turn in range(len(WINDS)):
        if _shows(WINDS[turn, 0], stride):
            east, north = _noise(keys[14 + turn], x, y, WINDS[turn, 0], 0), _noise(keys[14 + turn], x, y, WINDS[turn, 0], 20)
            x, y = x + _times(east, WINDS[turn, 1] << QUAD_BITS), y + _times(north, WINDS[turn, 1] << QUAD_BITS)
    for octave in range(len(CUTS)):
        size, depth = CUTS[octave, 0], CUTS[octave, 1]
        if stride > 1 and size < 3 * stride:
            break
        grain = abs(_noise(keys[8 + octave], x if octave < 2 else fx, y if octave < 2 else fy, size, 0))
        if grain < EDGE:
            grain = (grain * grain // EDGE + EDGE) // 2
        broad = _noise(keys[16], fx, fy, VARIES, 0) if octave == 0 else 0
        cut = _clamp(6 * ONE // 5 + 2 * wide // 5 - 6 * grain + broad)
        cut = _times(_times(cut, cut), 5 * ONE - 2 * cut) // 3
        if octave == 0:
            shape = _times(cut, gate)
            dug = _times(_times(shape, ONE + _noise(keys[16], fx, fy, VARIES, 20)), depth * M)
        else:
            dug += _times(_times(cut, gate), depth * M)
        gate = _times(gate, 2 * ONE // 5 + 3 * cut // 5)
    most = max(height - 9 * M, 0)
    near = max(FOOT_OF_WALL - abs(dug - most), 0)
    return max(min(dug, most) - near * near // (4 * FOOT_OF_WALL), 0), _ramp(shape, ONE // 24, ONE // 5)


@_compiled()
def shaped(keys: Any, across: Any, along: Any, stride: int, giants: Any, walls: Any, begins: Any, out: Any) -> None:
    """Height, humidity, mountain and ravine at these places, in quads from the corner of a face."""
    long_size, short_size = HILLS << QUAD_BITS, SHORT << QUAD_BITS
    here = 0  # most stand on the same square as the place before
    for n in range(len(across)):
        x, y = across[n] << QUAD_BITS, along[n] << QUAD_BITS

        # the surface
        land = (_noise(keys[19], x, y, REALM, 0) + _noise(keys[20], x, y, PLATE, 0) * 5 // 8 + _noise(keys[1], x, y, CONTINENT, 0) * 3 // 8 + LAND_BIAS)
        highland, hills, calm = _noise(keys[2], x, y, HIGHLAND, 0), _noise(keys[3], x, y, HILLS, 0), _noise(keys[12], x, y, CALM, 0)
        rise = _clamp(ONE // 2 + 2 * calm)
        long_wave = _times(_sine((((x + y) % long_size << 16) // long_size + 6 * highland + 2 * hills) & 0xFFFF), rise)
        short_wave = _times(_sine((((x - 2 * y) % short_size << 16) // short_size + 5 * hills + 4 * calm) & 0xFFFF), ONE - rise // 2)
        relief = _times(highland, 330 * M) + _times(hills, 120 * M) + _times(long_wave, 80 * M) + _times(short_wave, 28 * M)
        height = _times(land, 1150 * M) + _times(relief, ONE // 5 + 4 * _ramp(abs(land), 0, ONE // 3) // 5)
        drift = _noise(keys[13], x, y, SHORT, 0)
        x, y = x + _times(long_wave + drift, BEND * M), y + _times(short_wave // 2 - drift + hills, BEND * M)
        footing = ONE // 4 + 3 * _ramp(land, -ONE // 8, ONE // 8) // 4
        crest = _clamp((long_wave + hills + ONE) >> 1)
        lift, bite = _point(keys[6], x, y, HILLS)
        height += _times(_times(_times(_times(lift, lift), ONE // 4 + 3 * crest // 4), footing), 340 * M)
        lift, small_bite = _point(keys[7], x, y, TORS)
        height += _times(_times(_times(lift, lift), footing), 45 * M)
        bite += small_bite // 2
        fault = abs(_noise(keys[25], x, y, FAULT, 0) + highland // 6)
        belt = _times(_ramp(fault, ONE * 24 // 100, ONE * 4 // 100), _ramp(land, ONE // 40, ONE // 4))

        # how wet it is
        weather = _noise(keys[21], x, y, WET_FAR, 0) + _noise(keys[22], x, y, WET_NEAR, 0) * 3 // 4
        humidity = _clamp(ONE * 46 // 100 + weather * 3 // 4 + _ramp(land, ONE // 3, 0) // 9 - _ramp(height, 300 * M, 1800 * M) // 6
                          - highland // 10 - (crest - ONE // 2) // 12 + calm // 14)

        # what belongs to a biome
        dry = height > SEA_LEVEL
        if _shows(240, stride):
            height += _times(_noise(keys[4], x, y, 240, 0), 15 * M)
        if _shows(48, stride):
            height += _times(_noise(keys[5], x, y, 48, 0), 3 * M // 2)
            if dry and humidity < DRY and belt < ONE // 4:
                size = 60 << QUAD_BITS
                dune = (_sine((((x * 2 + y) % size << 16) // size + 2 * _noise(keys[23], x, y, 240, 0)) & 0xFFFF) + ONE) >> 1
                tall = _times(_times(_ramp(humidity, DRY, ARID), _ramp(height, 0, 30 * M)), _ramp(belt, ONE // 4, 0))
                height += _times(_times(_times(dune, dune), tall), 11 * M)
            if dry and humidity > MILD:
                tall = _times(_ramp(humidity, MILD, WET + ONE // 8), _ramp(height, 0, 30 * M))
                height += _times(_times(abs(_noise(keys[24], x, y, 48, 0)), tall), 20 * M)
            if dry:
                wet, shore = _ramp(humidity, DRY, WET), _ramp(height, 0, 30 * M)
                for layer in range(len(BUMPS)):
                    bulge, pit = _point(keys[50 + layer], x, y, BUMPS[layer, 0])
                    tall = BUMPS[layer, 1] * M + M // 3 + wet * (BUMPS[layer, 2] - BUMPS[layer, 1]) * M // ONE
                    height += _times(_times(bulge - pit, shore), tall)

        # mountains
        mountain = 0
        if belt > 0:
            tall, gate = 0, belt
            for octave in range(len(PEAKS)):
                if stride > 1 and PEAKS[octave, 0] < 3 * stride:
                    break
                ridge = _ridge(keys[30 + octave], x, y, PEAKS[octave, 0])
                tall += _times(_times(ridge, gate), PEAKS[octave, 1] * M)
                gate = _times(gate, ONE // 5 + 4 * ridge // 5)
            height += tall
            mountain = _ramp(tall, 60 * M, 500 * M)

        # giants, and the walls between them
        i, j = across[n] // GIANTS, along[n] // GIANTS
        if giants[here, 0] != i or giants[here, 1] != j:
            here = 0
            while giants[here, 0] != i or giants[here, 1] != j:
                here += 1
        up, tall, wide = 0, 0, giants[here, 4]
        dx, dy = across[n] - giants[here, 2], along[n] - giants[here, 3]
        if dx * dx + dy * dy < wide * wide:
            far = np.int64(np.sqrt(np.float64((dx * dx + dy * dy) << 8)))
            up = _clamp(ONE - (far << 16) // (wide << 4))
            tall = ((up * 9 + _times(_times(up, up), up) * 23) >> 5) * giants[here, 5] >> 6
        for each in range(begins[here], begins[here + 1]):
            side, high = _wall(walls[each], calm, hills, across[n], along[n])
            up, tall = max(up, side), max(tall, high)
        if up:
            ribs, gate = 0, _ramp(up, 0, ONE // 3)
            for octave in range(len(RIBS)):
                if stride > 1 and RIBS[octave, 0] < 3 * stride:
                    break
                ridge = _ridge(keys[61 + octave], x, y, RIBS[octave, 0])
                ribs += _times(gate, ridge - ONE // 4) * RIBS[octave, 1]
                gate = _times(gate, ONE // 3 + 2 * ridge // 3)
            tall += ribs * min((tall >> 10) * 3 // 2 + RIBBED, TALLEST) // TALLEST >> 6
            height += tall
            mountain = max(mountain, _ramp(tall >> 10, 60, 500))

        # the floor of the sea
        if height < SEA_LEVEL:
            power = min((-height << 16) // (160 * M), 5 * ONE)
            part = power & 0xFFFF
            depth = _times(((ONE + _times(part, 43033 + _times(part, 22503))) << (power >> 16)) - ONE, 200 * M)
            swell = _noise(keys[26], x, y, HIGHLAND, 0)
            trench = (_sine((((x + y) % long_size << 16) // long_size + 5 * swell + 2 * hills) & 0xFFFF) + ONE) >> 1
            depth += _times(depth, _times(trench, trench) // 2 + swell // 5)
            height = -depth

        # ravines
        zone = _times(_ramp(humidity, ARID - ONE // 12, ARID + ONE // 20), _ramp(humidity, MILD, DRY))
        hunger = _times(_clamp(2 * bite - ONE // 2), ONE // 5 + 4 * (ONE - crest) // 5)
        hunger = _clamp(_times(hunger, ONE // 2 + _times(zone, 5 * ONE // 4)))
        hunger = _times(_times(hunger, ONE - mountain), _ramp(height, 9 * M, 60 * M))
        ravine = 0
        if hunger > ONE // 64:
            dug, ravine = _carve(keys, x, y, height, hunger - ONE // 64, zone, stride)
            height -= dug
        out[0, n], out[1, n], out[2, n], out[3, n] = height, humidity, mountain, ravine


def _plain(each: I64) -> I64:
    """The one kind of array that the loops are compiled for."""
    flat = np.ascontiguousarray(each, dtype=np.int64)
    return flat if flat.flags.writeable else flat.copy()


def shape(seed: int, x: I64, y: I64, stride: int) -> I64:
    """Height, humidity, mountain and ravine, a row of each. `seed` is the face's own."""
    out = np.empty((4, len(x)), dtype=np.int64)
    shaped(keys_of(seed), _plain(x), _plain(y), stride, *raised(seed, tuple(lakes.squares_of(x, y, GIANTS))), out)
    return out


def lay(seed: int, lake: lakes.Lake, sort: lakes.Sort, x: I64, y: I64, height: I64, water: I64) -> None:
    """One lake. Changes `height` and `water`."""
    laid(key_of(seed, sort.salt + 10), key_of(seed, sort.salt + 20), np.array((lake.x, lake.y, lake.wide, lake.reach, lake.level, lake.deep), dtype=np.int64),
         np.array((sort.ravine, sort.lean, *lakes.SHORES), dtype=np.int64), _plain(x), _plain(y), height, water)


@_compiled()
def laid(key_one: np.uint64, key_two: np.uint64, lake: Any, sort: Any, x: Any, y: Any, height: Any, water: Any) -> None:
    """`out` and `_lay` of lakes.py: one lake, over the places it reaches. `lake`: x, y, wide, reach, level, deep. `sort`: is it a pool, how far it may lean,
    and the numbers of lakes.py that all of them share."""
    at_x, at_y, width, reach, level, deep = lake[0], lake[1], lake[2], lake[3], lake[4], lake[5]
    pool, most, least, bay, cove, sill_at, shore = sort[0], sort[1], sort[2], sort[3], sort[4], sort[5], sort[6]
    for n in range(len(x)):
        dx, dy = x[n] - at_x, y[n] - at_y
        if abs(dx) >= reach or abs(dy) >= reach:
            continue
        far = np.int64(np.sqrt(np.float64((dx * dx + dy * dy) << 8)))
        lean = ONE + _times(_noise(key_one, x[n] << QUAD_BITS, y[n] << QUAD_BITS, width * 5 // 4, 0), bay)
        lean += _times(_noise(key_two, x[n] << QUAD_BITS, y[n] << QUAD_BITS, max(width // 3, 2), 0), cove)
        far = (far << 28) // (width * min(max(lean, least), most))
        here = height[n]
        if pool:
            if far > ONE - ONE // 16 and far < shore + ONE // 4:
                here = max(here, level + M // 2 - _times(max(far - sill_at, 0), 40 * deep * M // 10))
            wet = far < sill_at
        else:
            if far < ONE:
                here = level - _times(_clamp(ONE - _times(far, far)), deep * M) - M // 16
            elif far < shore:
                rise = _ramp(far, ONE, shore)
                here = level + M // 4 + _times(rise, M) + _times(max(here - level - 5 * M // 4, 0), rise)
            wet = far < shore
        height[n] = here
        if wet:
            water[n] = level
