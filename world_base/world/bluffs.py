"""The rock of cliffs: the walls of caves, turned inside out.

A cave is cells taken out of the ground, and `edges.wall` stitches what is left into a wall. Here cells are put onto
the ground instead, and the same stitching gives a crust: no holes, outer edges cut, notches filled.

It comes in squares of 32 cells, and each size has cells twice as wide as the one before. So near by a cell is a quarter
of a metre, and far off it is two. Where a square's crust stands is up to what grows there (`crust` in plants.py). Of the smallest
cells everyone asks who walks there, servers too, so what one sees close by is what one bumps into (`Shell`).
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from functools import cache, lru_cache
from threading import Thread
from typing import Final, NamedTuple

import numpy as np
import numpy.typing as npt

from . import kernels, lakes, terrain
from .biomes import pack
from .cells import CHUNK, CHUNK_BITS, Removal
from .edges import stitched
from .field import cut as hollow
from .field import Stack, lumps
from .noise import key_of, lattice, perlin, scatter, simplex
from .plants import CELL_BITS as PATCH_BITS
from .plants import KINDS, turned
from .ring import I64, QUAD_BITS, STEPS_PER_M
from .runner import job
from .shapes import shapes

type F32 = npt.NDArray[np.float32]
type F64 = npt.NDArray[np.float64]
type Bools = npt.NDArray[np.bool_]
type Square = tuple[int, int, int]  # its size, and which one of those it is
type Told = tuple[I64, I64, I64]  # what each patch of 8 m is, with AROUND more all round, where ore sits, and of each rock that juts out its place, kind, shape and turn

M: Final = STEPS_PER_M
SIZES: Final = 4
CELLS: Final = 32  # to a side of a square
PLAIN: Final = 2  # from this size on edges are not cut
FINEST: Final = 8  # bits: cells of a quarter of a metre
WIDE_BITS: Final = tuple(FINEST + 5 + size for size in range(SIZES))

# From small to large: how wide the blocks are in steps, how many of 256 places have one, and how far it stands out of the slope, in steps.
# The small ones come first and cover nearly all of it. The larger the rarer.
LAYERS: Final = ((M // 4, 120, 150, 620), (M // 2, 236, 200, 820), (M, 90, 350, 1150), (2 * M, 34, 600, 1650), (4 * M, 12, 900, 2300))
_COVERS: Final = (236, 200, 900)  # and the smallest there are at a size do that, whichever they are

NOTHING, STANDS, TAKEN = 0, 1, 2  # of a patch of 8 m: no cliff, its crust, or a place that has to stay free
AROUND: Final = 2  # so many patches round a square matter to it
BEYOND: Final = (3 * M // 2, 6 * M)  # so far past the edge of a patch the crust is whole, and by there it has run out
_STEEP: Final = (0.60, 0.92)  # climbs: on the gentler one there is nothing, from the steeper one on all of it
_ORE: Final = 7 * M // 5  # nothing large this near to ore, or nobody would find it
_SALT: Final = 96
_SIGNS: Final = [(a, b, c) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]
_WAYS: Final = np.array(_SIGNS, dtype=np.int64)
_DEEP: Final = 5 * M // 2  # no cut is larger
_BARE: Final = M // 2, 2 * M  # so far round a cut nothing small grows, and so far out of the cliff from there
_STEPS: Final = [np.array([(a, b, c) for a in range(n) for b in range(n - a) for c in range(n - a - b)], dtype=np.int64).reshape(-1, 3) for n in range(_DEEP // (1 << FINEST) + 1)]
_RIMS: Final = [np.array([(a, b, c) for a in range(n + 3) for b in range(n + 3 - a) for c in range(n + 3 - a - b)
                          if a + b + c >= n > max(a - 1, 0) + max(b - 1, 0) + max(c - 1, 0)], dtype=np.int64).reshape(-1, 3) for n in range(len(_STEPS))]  # those that touch a cell of the pyramid


@dataclass(frozen=True, slots=True)
class Crust:
    """One square of it. By corner: place in metres from the corner of the square and from `base`, how far it stands above the land, what climate it has, and how the land leans and how open it is."""

    square: Square
    base: int
    corners: F32
    faces: npt.NDArray[np.int32]
    shell: "Shell | None"  # of the smallest size, for whoever walks there


_TILE: Final = 32  # quads to a side of a tile, 128 m: as much as what grows comes in, and two of the largest squares
_BEFORE, _AFTER = 3, 5  # and so many more round a square, and so round a tile


@lru_cache(maxsize=256)
def _tile(seed: int, across: int, along: int) -> tuple[I64, F64, I64]:
    """How high a tile of land is, how much it climbs, and its climate. Kept once, and every square that lies on it takes its piece as it is: nothing is copied."""
    many = _TILE + _BEFORE + _AFTER + 2  # one more all round, so that a place climbs the same whoever asks
    x, y = (at * _TILE - _BEFORE - 1 + np.arange(many) for at in (across, along))
    land = terrain.grow(seed, *np.meshgrid(x, y, indexing="ij"), wet=terrain.CUT)
    high, climate = land.height.reshape(many, many), pack(land).reshape(many, many)
    east, north = np.gradient(high / (1 << QUAD_BITS))
    lean: F64 = np.stack([east, north], axis=-1)
    for each in (high, lean, climate):
        each.flags.writeable = False  # many threads read it
    return high, lean, climate


class _Land:
    """The land under a square and a little round it: a piece of a tile."""

    def __init__(self, seed: int, x: int, y: int, wide: int) -> None:
        x, y, many = x >> QUAD_BITS, y >> QUAD_BITS, (wide >> QUAD_BITS) + _BEFORE + _AFTER
        self.x, self.y = x - _BEFORE, y - _BEFORE  # of its first corner, in quads
        piece = tuple(slice(at % _TILE + 1, at % _TILE + 1 + many) for at in (x, y))
        heights, leans, climate = _tile(seed, x // _TILE, y // _TILE)
        self.heights, self.leans, self._climate = heights[piece], leans[piece], climate[piece]

    def high(self, x: I64, y: I64) -> I64:
        """As ground.py has it."""
        a, b, u, v = (x >> QUAD_BITS) - self.x, (y >> QUAD_BITS) - self.y, x & (1 << QUAD_BITS) - 1, y & (1 << QUAD_BITS) - 1
        h = self.heights
        h00, h10, h01, h11 = h[a, b], h[a + 1, b], h[a, b + 1], h[a + 1, b + 1]
        rise: I64 = np.where(u >= v, (h10 - h00) * u + (h11 - h10) * v, (h01 - h00) * v + (h11 - h01) * u)
        return h00 + (rise >> QUAD_BITS)

    def lean(self, x: I64, y: I64) -> F64:
        """How much it climbs, east and north."""
        a, b = (x >> QUAD_BITS) - self.x, (y >> QUAD_BITS) - self.y
        u, v = ((at & (1 << QUAD_BITS) - 1)[..., None] / (1 << QUAD_BITS) for at in (x, y))
        g = self.leans
        out: F64 = (g[a, b] * (1 - u) + g[a + 1, b] * u) * (1 - v) + (g[a, b + 1] * (1 - u) + g[a + 1, b + 1] * u) * v
        return out

    def climate(self, x: I64, y: I64) -> I64:
        out: I64 = self._climate[(x + (1 << QUAD_BITS - 1) >> QUAD_BITS) - self.x, (y + (1 << QUAD_BITS - 1) >> QUAD_BITS) - self.y] & 0xFFFFFF
        return out


class _Slope(_Land):
    """Made up, and steep everywhere: to try things out on, wherever the real land has its mountains."""

    def __init__(self) -> None:
        many = (1 << WIDE_BITS[-1] - QUAD_BITS) + _BEFORE + _AFTER + 2
        heights = np.arange(many, dtype=np.int64)[:, None] * (3 << QUAD_BITS - 1) + np.zeros((many, many), dtype=np.int64)
        leans, climate = np.zeros((many, many, 2)) + np.array([1.5, 0.0]), np.zeros_like(heights)
        for each in (heights, leans, climate):
            each.flags.writeable = False
        self.x = self.y = -_BEFORE
        self.heights, self.leans, self._climate = heights[1:-1, 1:-1], leans[1:-1, 1:-1], climate[1:-1, 1:-1]  # pieces of something larger, as those of tiles are


def _smooth(low: float, high: float, at: F64) -> F64:
    part = np.clip((at - low) / (high - low), 0.0, 1.0)
    out: F64 = part * part * (3 - 2 * part)
    return out


def _long(x: I64 | F64, y: I64 | F64) -> F64:
    """The length of these. Roots come out the same on every machine, which `hypot` does not promise, and here people stand on what follows from it."""
    out: F64 = np.sqrt(x * x + y * y)
    return out


def _share(x: I64, y: I64, patches: I64, corner: tuple[int, int]) -> F64:
    """How much of the crust there is at a place: all of it on a patch that stands and a metre beyond, then less and less. `patches` begins at `corner`, in patches."""
    away = np.full(x.shape, float(BEYOND[1]))
    half = 1 << PATCH_BITS - 1
    for i, j in np.argwhere(patches == STANDS).tolist():
        mx, my = (corner[0] + i << PATCH_BITS) + half, (corner[1] + j << PATCH_BITS) + half
        away = np.minimum(away, _long(np.maximum(np.abs(x - mx) - half, 0), np.maximum(np.abs(y - my) - half, 0)))
    free = patches[np.clip((x >> PATCH_BITS) - corner[0], 0, patches.shape[0] - 1), np.clip((y >> PATCH_BITS) - corner[1], 0, patches.shape[1] - 1)] == TAKEN
    return np.where(free, 0.0, 1.0 - _smooth(*BEYOND, away))


def _blocks(seed: int, land: _Land, size: int, layer: tuple[int, int, int, int], low: tuple[int, int, int], many: tuple[int, int, int], patches: I64, corner: tuple[int, int],
            ores: I64) -> tuple[Bools, I64]:
    """Which cells belong to blocks of this layer. A block stands or does not as a whole, and behind one that stands there are others, down into the hill.
    Where three sides of one meet in the open its corner is cut off. Each of those cuts is told too: the corner in cells, which way it points, and how long the edges of the pyramid are, in steps."""
    wide, share, least, most = layer
    cell = 1 << FINEST + size
    if kernels.on[0]:
        made = np.zeros(many, dtype=np.bool_)
        cut: I64 = kernels.blocks(key_of(seed, _SALT + wide.bit_length()), land.heights, land.leans, land.x, land.y, cell, layer, low, patches, corner, PATCH_BITS, ores,
                                  1 if wide < M else 2 + sum(_BARE) // wide, (float(BEYOND[0]), float(BEYOND[1])), _STEEP, _ORE, _WAYS, made)
        return made, cut
    at = [(start + np.arange(n)) * cell // wide for start, n in zip(low, many, strict=True)]
    first = [int(each[0]) for each in at]
    more = 1 if wide < M else 2 + sum(_BARE) // wide  # all round, to know which corners are free, and what is cut close by
    bx, by, bz = (np.arange(int(each[0]) - more, int(each[-1]) + more + 1, dtype=np.int64) for each in at)
    x, y = np.meshgrid(bx * wide + wide // 2, by * wide + wide // 2, indexing="ij")
    high, lean = land.high(x, y), land.lean(x, y)
    climb = _long(lean[..., 0], lean[..., 1])
    here = _share(x, y, patches, corner) * _smooth(*_STEEP, climb)
    for ox, oy in ores.tolist() if wide > M // 2 else ():
        here = np.where(_long(x - ox, y - oy) < _ORE + wide // 2, 0.0, here)
    # Blocks lie in rows that point out of the cliff, and how far a row reaches is its luck. So nothing ever floats.
    east = np.abs(lean[..., 0]) >= np.abs(lean[..., 1])
    row = np.where(east, by[None, :], bx[:, None])
    which = np.where(east, 2 * (bx[:, None] * wide >> 14), 2 * (by[None, :] * wide >> 14) + 1)  # every 16 m another
    rows, whose = np.unique(row * 0x10001 + which, return_inverse=True)  # a row has one luck all along, so that is worked out once
    whose = whose.reshape(x.shape)
    lucks = lattice(seed, _SALT + wide.bit_length(), rows[:, None] + np.zeros_like(bz), np.zeros_like(rows)[:, None] + bz).view(np.int64)
    far = least + (lucks >> 8 & 0xFF) * (most - least) // 256
    slant = np.sqrt(1 + climb * climb)
    top = high + slant * (far[whose].transpose(2, 0, 1) * here - (1.0 - here) * wide - wide / 2)  # how high up the middle of a block may be
    stands = (bz * wide + wide // 2 < top.transpose(1, 2, 0)) & ((lucks & 0xFF) < share)[whose] & (here[..., None] > 0)
    picked = stands
    for axis, (each, start) in enumerate(zip(at, first, strict=True)):  # one after the other takes a third of the time
        picked = picked.take(each - start + more, axis=axis)
    if wide < M or wide // cell < 4:
        return picked, np.zeros((0, 7), dtype=np.int64)
    inner = slice(1, -1)
    ends = [np.append(each[1:-1], each[-1]) * wide for each in (bx, by, bz)]  # where they begin and end
    under = land.high(*np.meshgrid(ends[0], ends[1], indexing="ij"))[..., None] < ends[2]
    cuts: list[I64] = []
    for n, signs in enumerate(_SIGNS):
        beside = [stands[tuple(slice(2, None) if a == axis and sign > 0 else slice(0, -2) if a == axis else inner for a in range(3))] for axis, sign in enumerate(signs)]
        shows = under[tuple(slice(1, None) if sign > 0 else slice(0, -1) for sign in signs)]  # the rest lies in the hill
        free = np.argwhere(stands[inner, inner, inner] & shows & ~beside[0] & ~beside[1] & ~beside[2])
        deep = np.maximum(wide * (8 - (lucks[whose[free[:, 0] + 1, free[:, 1] + 1], free[:, 2] + 1] >> 16 + 2 * n & 3)) // 16, M // 2)
        corners = (np.array(first) - more + 1 + free + (np.array(signs) > 0)) * (wide // cell) - np.array(low)
        cuts.append(np.column_stack([corners, np.broadcast_to(signs, corners.shape), deep]))
    every = np.concatenate(cuts)
    _cut(picked, every, cell)
    return picked, every


def _each(cuts: I64, cell: int, steps: Callable[[int], I64]) -> Iterator[tuple[I64, I64, I64]]:
    """Cuts that are as deep as each other, all at once: of each of their places the cut, and how many steps it lies in from the corner."""
    for many in np.unique(cuts[:, 6] // cell - 1).tolist():
        if many > 0:
            those, offs = cuts[cuts[:, 6] // cell - 1 == many], steps(many)
            yield np.repeat(those, len(offs), axis=0), np.tile(offs, (len(those), 1)), np.repeat(np.where(those[:, 3:6] > 0, 1, 0), len(offs), axis=0)


def _cut(solid: Bools, cuts: I64, cell: int, mark: bool = False, steps: Callable[[int], I64] = _STEPS.__getitem__, off: int = 0) -> None:
    """Take the cells of pyramids away. What is left of them in steps `_flatten` makes a plane."""
    if kernels.on[0] and steps == _STEPS.__getitem__ and not off:
        return kernels.cut(solid, cuts, cell, mark)
    for whose, in_, up in _each(cuts, cell, steps):
        at = whose[:, :3] - np.where(up, in_ + 1, -in_)
        at[:, :2] += off
        at = at[((at >= 0) & (at < solid.shape)).all(axis=1)]
        solid[at[:, 0], at[:, 1], at[:, 2]] = mark


@cache
def _round(many: int, more: int) -> I64:
    """The cells before a cut face: those of the pyramid, and some more to every side."""
    a, b, c = np.meshgrid(*[np.arange(-more, many + 1)] * 3, indexing="ij")
    out: I64 = np.argwhere(a + b + c < many) - more
    return out


def _bare(cuts: I64, cell: int, shape: tuple[int, int, int], lean: F64) -> Bools:
    """Where nothing small may grow, or nobody would ever see a cut face. Small blocks stand in rows that point out of the cliff, and whatever is
    farther out in a row than such a place goes too, for it would float."""
    beside, out = (max(each // cell, 1) for each in _BARE)
    wide = beside + out
    there = np.zeros((shape[0] + 2 * wide, shape[1] + 2 * wide, shape[2]), dtype=np.bool_)
    _cut(there, cuts, cell, True, lambda many: _round(many, beside), wide)
    east = np.abs(lean[..., 0]) >= np.abs(lean[..., 1])
    bare = np.zeros(shape, dtype=np.bool_)
    for axis in (0, 1):
        for sign in (-1, 1):
            far, done = there.copy(), 0
            while done < out:
                step = min(done + 1, out - done)
                ahead, behind = (slice(step, None), slice(None, -step)) if sign > 0 else (slice(None, -step), slice(step, None))
                moved = far.copy()
                moved[(ahead, slice(None)) if axis == 0 else (slice(None), ahead)] |= far[(behind, slice(None)) if axis == 0 else (slice(None), behind)]
                far, done = moved, done + step
            here = (east if axis == 0 else ~east) & ((lean[..., axis] < 0) == (sign > 0))  # out of the cliff is down
            bare |= far[wide:-wide, wide:-wide] & here[..., None]
    return bare


def _flatten(solid: Bools, cuts: I64, cell: int) -> tuple[npt.NDArray[np.int32], Bools]:
    """How far each grid corner has to go, so that every cut is one flat face, and which of them lie in one. Seen from straight before it the steps left over by cubes cover the
    plane once, so nothing folds and nothing tears."""
    shape = solid.shape[0] - 1, solid.shape[1] - 1, solid.shape[2] - 1
    shift, flat = np.zeros((*shape, 3), dtype=np.int32), np.zeros(shape, dtype=np.bool_)
    for whose, steps, up in _each(cuts, cell, _RIMS.__getitem__):
        signs = whose[:, 3:6]
        at = whose[:, :3] - 1 - signs * steps  # grid corners count from the first inner cell, and cells from the one outside of it
        good = ((at >= 0) & (at < shape)).all(axis=1)
        whose, steps, up, signs, at = whose[good], steps[good], up[good], signs[good], at[good]
        # The cell toward the corner of the pyramid has to be open, and the one away from it whole. Else something else stands here.
        good = ~solid[tuple((at + up).T)] & solid[tuple((at + 1 - up).T)]
        whose, steps, signs, at = whose[good], steps[good], signs[good], at[good]
        free = steps > 0  # what lies on a side of the block stays on it, and so the face ends in a clean edge
        shift[tuple(at.T)] = signs * free * ((steps.sum(axis=1) * cell - whose[:, 6]) // free.sum(axis=1))[:, None]
        flat[tuple(at.T)] = True
    return shift, flat


def _plain(solid: Bools, cell: int, shift: npt.NDArray[np.int32]) -> tuple[I64, I64]:
    """The same wall with edges as they are: two triangles for each side. Far off nobody sees more."""
    made: list[I64] = []
    for axis in range(3):
        b, c = (axis + 1) % 3, (axis + 2) % 3
        behind = solid[tuple(slice(0, -2) if a == axis else slice(1, -1) for a in range(3))]
        ahead = solid[tuple(slice(1, -1) for _ in range(3))]
        at = np.argwhere(behind != ahead)
        up = behind[at[:, 0], at[:, 1], at[:, 2]]
        corners = np.repeat(at[:, None], 4, axis=1)
        corners[:, 1:3, b] += 1
        corners[:, 2:, c] += 1
        corners[~up] = corners[~up][:, ::-1]
        made.append(corners[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3, 3))
    at = np.concatenate(made).reshape(-1, 3)
    _, first, whose = np.unique(at[:, 0] + (at[:, 1] << 20) + (at[:, 2] << 40), return_index=True, return_inverse=True)
    at = at[first]
    return at * cell + shift[at[:, 0], at[:, 1], at[:, 2]], whose.reshape(-1, 3)


@cache
def _boxes(kind: int, n: int, turn: int) -> tuple[list[list[tuple[int, int]]], list[tuple[int, int]]]:
    """The boxes of such a rock, in steps from its foot, and which corners of which of them are free: no other box goes on from there."""
    shape = shapes(KINDS[kind].name)[n]
    boxes: list[list[tuple[int, int]]] = []
    for x0, y0, z0, x1, y1, z1 in shape.solid:
        (a0, b0), (a1, b1) = turned(x0, y0, turn), turned(x1, y1, turn)
        boxes.append([(min(p, q) * M // shape.cells, max(p, q) * M // shape.cells) for p, q in ((a0, a1), (b0, b1), (z0, z1))])
    free: list[tuple[int, int]] = []
    for b, box in enumerate(boxes):
        for c, signs in enumerate(_SIGNS):
            inside = [end - 8 if sign > 0 else start + 8 for (start, end), sign in zip(box, signs, strict=True)]
            beside = [[at + signs[a] * 16 * (a == axis) for a, at in enumerate(inside)] for axis in range(3)]
            if box[2][signs[2] > 0] > 0 and not any(all(start <= at < end for at, (start, end) in zip(spot, other, strict=True)) for spot in beside for other in boxes):
                free.append((b, c))
    return boxes, free


def _rocks(solid: Bools, rocks: I64, size: int, low: tuple[int, int, int]) -> I64:
    """Put those in that jut out of the cliff. They have a shape of their own, a few boxes each, and the free corners of those are cut off too."""
    cell, half = 1 << FINEST + size, 1 << FINEST + size - 1
    each: list[list[int]] = rocks.tolist()
    every: list[I64] = [np.zeros((0, 7), dtype=np.int64)]
    near = sum(_BARE) // cell + 2
    for x, y, z, kind, n, turn in each:
        parts, free = _boxes(kind, n, turn)
        boxes = [[((at + start + half) // cell - first, (at + end + half) // cell - first) for (start, end), at, first in zip(part, (x, y, z), low, strict=True)] for part in parts]
        if any(max(box[axis][1] for box in boxes) < -near or min(box[axis][0] for box in boxes) > CELLS + near for axis in (0, 1)):
            continue  # a cell belongs to it if its middle does, and here none does
        mine = np.zeros_like(solid)
        for box in boxes:
            mine[tuple(slice(max(start, 0), max(end, 0)) for start, end in box)] = True
        cuts: list[tuple[int, ...]] = []
        for b, c in free:
            signs, short = _SIGNS[c], min(end - start for start, end in parts[b])
            at = [end if sign > 0 else start for (start, end), sign in zip(boxes[b], signs, strict=True)]
            deep = min(max(short * (8 - ((x >> 4) + (y >> 4) * 3 + b * 5 + c * 7 & 3)) // 16, M // 2), short // 2, _DEEP)
            cuts.append((*at, *signs, deep))
        every.append(np.array(cuts, dtype=np.int64).reshape(-1, 7))
        _cut(mine, every[-1], cell)
        solid |= mine
    return np.concatenate(every)


class _Cells(NamedTuple):
    """Which cells of a square are rock, with one more all round."""
    low: tuple[int, int, int]  # the first of them
    solid: Bools
    cuts: I64


def _cells(seed: int, square: Square, land: _Land, told: Told) -> _Cells:
    size, across, along = square
    bits, cell = WIDE_BITS[size], 1 << FINEST + size
    x0, y0 = across << bits, along << bits
    patches, ores, rocks = told
    corner = (x0 >> PATCH_BITS) - AROUND, (y0 >> PATCH_BITS) - AROUND
    edge = np.arange(-1, CELLS + 1, dtype=np.int64)
    middles = np.meshgrid(x0 + edge * cell + cell // 2, y0 + edge * cell + cell // 2, indexing="ij")
    high = land.high(*middles)
    hill = high - (np.abs(land.lean(*middles)).sum(axis=2) * cell / 2).astype(np.int64) - M // 8  # so far down that no step of it shows on a slope
    floor = (int(hill.min()) >> FINEST + size) - 2
    many = (max(int(high.max()) + 6 * M, int(rocks[:, 2].max()) + 9 * M if len(rocks) else 0) >> FINEST + size) + 2 - floor
    low, shape = ((x0 >> FINEST + size) - 1, (y0 >> FINEST + size) - 1, floor), (CELLS + 2, CELLS + 2, many)

    solid = (floor + np.arange(many, dtype=np.int64)) * cell + cell <= hill[..., None]  # the hill itself
    layers = [each for each in LAYERS if each[0] >= cell]
    if layers[0][0] > M // 4:
        layers[0] = layers[0][0], *_COVERS
    small, large = (np.zeros(shape, dtype=np.bool_) for _ in range(2))
    cuts: list[I64] = []
    for layer in layers:
        those, cut = _blocks(seed, land, size, layer, low, shape, patches, corner, ores)
        which = small if layer[0] < M else large
        which |= those
        cuts.append(cut)
    cuts.append(_rocks(large, rocks, size, low))
    every = np.concatenate(cuts)
    if kernels.on[0]:
        beside, far = (max(each // cell, 1) for each in _BARE)
        kernels.bare(small, every, cell, beside, far, land.lean(*middles))
    else:
        small &= ~_bare(every, cell, shape, land.lean(*middles))
    return _Cells(low, solid | small | large, every)


@dataclass(frozen=True, slots=True)
class Shell:
    """The rock of 8 m each way, for whoever walks there: the very cells that are drawn close by."""

    low: tuple[int, int, int]  # the first cell
    tall: int
    bits: npt.NDArray[np.uint8]  # a server keeps very many of these, so eight cells go in a byte

    @property
    def solid(self) -> Bools:
        return np.unpackbits(self.bits, axis=-1, count=self.tall).astype(np.bool_)

    def any(self, x: tuple[int, int], y: tuple[int, int], z: tuple[int, int]) -> bool:
        """Is there rock between these, in steps?"""
        i, j, k = (slice(max((start >> FINEST) - first, 0), max((end >> FINEST) - first + 1, 0)) for (start, end), first in zip((x, y, z), self.low, strict=True))
        return bool(np.unpackbits(self.bits[i, j], axis=-1, count=self.tall)[..., k].any())

    def floor(self, x: int, y: int, z: int, lifts: bool) -> int | None:
        """The top of what lies under z here. In the rock it is the top of that, if it `lifts`, and else nothing."""
        column = np.unpackbits(self.bits[(x >> FINEST) - self.low[0], (y >> FINEST) - self.low[1]], count=self.tall)
        at = min((z >> FINEST) - self.low[2], len(column) - 1)
        if at < 0:
            return None
        if column[at]:
            if not lifts:
                return None
            while at + 1 < len(column) and column[at + 1]:
                at += 1
        else:
            while at >= 0 and not column[at]:
                at -= 1
            if at < 0:
                return None
        return at + 1 + self.low[2] << FINEST


def shell(seed: int, across: int, along: int, told: Told) -> Shell | None:
    """Of one patch of 8 m. Nothing if no rock is near."""
    if not is_any(told):
        return None
    square = 0, across, along
    cells = _cells(seed, square, _Land(seed, across << WIDE_BITS[0], along << WIDE_BITS[0], 1 << WIDE_BITS[0]), told)
    return _shell(cells)


def _shell(cells: _Cells) -> Shell:
    low = cells.low
    return Shell((low[0] + 1, low[1] + 1, low[2]), cells.solid.shape[2], np.packbits(cells.solid[1:-1, 1:-1], axis=-1))


def is_any(told: Told) -> bool:
    return bool((told[0] == STANDS).any()) or len(told[2]) > 0


def tell(patches: I64, ores: I64, rocks: I64, corner: tuple[int, int], is_open: Callable[[int, int], bool]) -> Told:
    """Put it all so that whoever asks about the same place gets the very same. `corner`: the first patch."""
    low, high = np.array(corner) << PATCH_BITS, np.array([at + many for at, many in zip(corner, patches.shape, strict=True)]) << PATCH_BITS
    ores, rocks = (each[((each[:, :2] >= low) & (each[:, :2] < high)).all(axis=1)] for each in (ores, rocks))
    return closed(patches, corner, is_open), ores[np.lexsort(ores.T[::-1])], rocks[np.lexsort(rocks.T[::-1])]


def closed(patches: I64, corner: tuple[int, int], is_open: Callable[[int, int], bool]) -> I64:
    """The same, but what runs out over the edge of a cliff is not to run over a hole, nor into somebody's yard."""
    beside = np.zeros_like(patches, dtype=np.bool_)
    stands = np.pad(patches == STANDS, 1)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            beside |= stands[1 + i : stands.shape[0] - 1 + i, 1 + j : stands.shape[1] - 1 + j]
    quad, half = 1 << QUAD_BITS, 1 << QUAD_BITS - 1
    out = patches.copy()
    for i, j in np.argwhere(beside & (patches == NOTHING)).tolist():
        x, y = corner[0] + i << PATCH_BITS, corner[1] + j << PATCH_BITS
        if any(is_open(x + half + a * quad, y + half + b * quad) for a in (0, 1) for b in (0, 1)):
            out[i, j] = TAKEN
    return out


def build(seed: int, square: Square, told: Told, land: _Land | None = None) -> Crust:
    """How a square looks. `land` if it is to be another than what is there."""
    size, across, along = square
    bits, cell = WIDE_BITS[size], 1 << FINEST + size
    x0, y0 = across << bits, along << bits
    empty = Crust(square, 0, np.zeros((0, 6), dtype=np.float32), np.zeros((0, 3), dtype=np.int32), None)
    if not is_any(told):
        return empty
    land = land or _Land(seed, x0, y0, 1 << bits)
    cells = _cells(seed, square, land, told)
    low, solid, cuts = cells
    floor, many = low[2], solid.shape[2]
    walked = _shell(cells) if not size else None
    shift, flat = _flatten(solid, cuts, cell)

    def bevel(at: I64) -> I64:
        gx, gy, gz = at.T
        luck = lattice(seed, _SALT, low[0] + 1 + gx, (low[1] + 1 + gy) * 0x100001 + floor + 1 + gz).view(np.int64) & 0xFF
        return np.where(flat[gx, gy, gz], 0, cell * (110 + luck * 120 // 256) // 512)

    at, faces = stitched(solid, bevel, cell, shift=shift) if size < PLAIN else _plain(solid, cell, shift)
    if not len(faces):
        return replace(empty, shell=walked)
    base = (floor + 1) * cell
    at += 1 << 12  # an edge that is cut may lean out of the square
    spots, whose = np.unique(at[:, 0] + (at[:, 1] << 20) + (at[:, 2] << 40), return_inverse=True)
    at = np.stack([spots & 0xFFFFF, spots >> 20 & 0xFFFFF, spots >> 40], axis=1) - (1 << 12)
    near = np.clip((at + cell // 2) >> FINEST + size, 0, np.array([CELLS, CELLS, many - 2]))
    x, y, z = x0 + at[:, 0], y0 + at[:, 1], base + at[:, 2]
    push = lumps(seed, x, y, z)
    x, y, z = x + push[:, 0], y + push[:, 1], z + push[:, 2]
    above = z - land.high(x, y)
    faces = whose[faces]
    faces = faces[(faces != faces[:, [1, 2, 0]]).all(axis=1)]  # two corners in one place. Three in a line stay, for whoever bends that line later would tear it open
    faces = faces[(above[faces] > 0).any(axis=1)]  # the rest lies in the hill
    if not len(faces):
        return replace(empty, shell=walked)
    used, whose = np.unique(faces, return_inverse=True)
    x, y, z, above, near = x[used], y[used], z[used], above[used], near[used]

    # How much rock there is round each corner: seven cells of eight in a notch, and one at the end of an edge.
    full = np.zeros([n + 3 for n in solid.shape], dtype=np.int32)
    full[1:, 1:, 1:] = np.pad(solid, 1, mode="edge")
    for axis in range(3):
        np.cumsum(full, axis=axis, out=full)
    a, b = near, near + 4  # two cells to either side
    count = sum((-1) ** (i + j + k + 1) * full[(b if i else a)[:, 0], (b if j else a)[:, 1], np.minimum((b if k else a)[:, 2], full.shape[2] - 1)] for i in (0, 1) for j in (0, 1) for k in (0, 1))
    open_ = np.clip((1.0 - count / 64) * 2.0 + 0.2, 0.45, 1.5)  # what sticks out sees more of the sky than flat ground does

    lean = land.lean(x, y)
    upright = 1 / np.sqrt(1 + (lean**2).sum(axis=1))
    look = [np.clip(np.rint(each), 0, 255).astype(np.int64) for each in (128 - 127 * lean[:, 0] * upright, 128 - 127 * lean[:, 1] * upright, open_ * 170)]
    corners = np.column_stack([(x - x0) / M, (y - y0) / M, (z - base) / M, np.maximum(above, 0) / M, land.climate(x, y), look[0] + (look[1] << 8) + (look[2] << 16)])
    return Crust(square, base, corners.astype(np.float32), whose.reshape(-1, 3).astype(np.int32), walked)


type Hewn = tuple[tuple[int, int], bytes, Shell | None]  # which patch, what it was made of, and the rock


@job()
def hew(seed: int, patch: tuple[int, int], key: bytes, told: Told) -> Hewn:
    """`shell`, for whoever does not want to wait for it."""
    return patch, key, shell(seed, *patch, told)


@job(urgent=True)
def crust(seed: int, square: Square, told: Told, number: int) -> tuple[int, Crust]:
    """Runs elsewhere. `number` comes back with it, so whoever asked can tell whether it is still what they want."""
    return number, build(seed, square, told)


def ready(*more: Callable[[], object]) -> Thread | None:
    """Have the kernels compiled, before anybody stands before a cliff. Each with the very kinds of arrays it gets later: another kind is compiled when
    it turns up, and the game would stand still for that. `more`: what else is to be done on the way, by whoever has kernels that this cannot know."""
    def once() -> None:
        at = np.zeros(1, dtype=np.int64)
        for noise in (perlin, simplex, scatter):
            noise(0, 0, at, at, 1)
        whole = np.full((1 + 2 * AROUND, 1 + 2 * AROUND), STANDS, dtype=np.int64)
        build(0, (0, 0, 0), (whole, np.zeros((0, 2), dtype=np.int64), np.zeros((0, 6), dtype=np.int64)), _Slope())
        _cut(np.zeros((8, 8, 8), dtype=np.bool_), np.array([[4, 4, 4, 1, 1, 1, 1 << 11]], dtype=np.int64), 1 << FINEST)  # of a boulder, and here is none
        from .shaping import lay  # which reads terrain.py
        from .rivers import warm
        warm()
        here = np.meshgrid(at, at, indexing="ij")
        terrain.grow(0, *here, wet=False)  # with water it would look for the rivers of a world that nobody plays
        lay(0, lakes.Lake(0, 0, 0, 9, 1, 0), lakes.SORTS[0], at, at, at.copy(), at.copy())
        deep = int(terrain.grow(0, *here, wet=False).height[0, 0]) - 3 * CHUNK
        hole: Stack = {(0, 0, deep >> CHUNK_BITS): (Removal(CHUNK // 2, CHUNK // 2, deep, 2 * STEPS_PER_M),)}
        hollow(0, (0, 0), range((deep >> CHUNK_BITS) - 1, (deep >> CHUNK_BITS) + 2), hole, {})
        for each in more:
            each()
    return kernels.warm(once)
