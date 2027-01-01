"""The rock of cliffs: the walls of caves, turned inside out.

A cave is cells taken out of the ground, and `edges.wall` stitches what is left into a wall. Here cells are put onto
the ground instead, and the same stitching gives a crust: no holes, outer edges cut, notches filled.

It comes in squares of 32 cells, and each size has cells twice as wide as the one before. So near by a cell is a quarter
of a metre, and far off it is two. Where a square's crust stands is up to what grows there (`crust` in plants.py): this only
gives it its looks, so it is for whoever draws, and no server ever asks for it.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from . import terrain
from .biomes import pack
from .edges import wall
from .field import lumps
from .noise import lattice
from .plants import CELL_BITS as PATCH_BITS
from .plants import KINDS, turned
from .ring import I64, QUAD_BITS, STEPS_PER_M
from .runner import job
from .shapes import shapes

type F32 = npt.NDArray[np.float32]
type F64 = npt.NDArray[np.float64]
type Bools = npt.NDArray[np.bool_]
type Square = tuple[int, int, int]  # its size, and which one of those it is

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
BEYOND: Final = (3 * M // 2, 6 * M)  # so far past the edge of a patch the crust is whole, and by there it has run out
_STEEP: Final = (0.60, 0.92)  # climbs: on the gentler one there is nothing, from the steeper one on all of it
_ORE: Final = 7 * M // 5  # nothing large this near to ore, or nobody would find it
_SALT: Final = 96


@dataclass(frozen=True, slots=True)
class Crust:
    """One square of it. By corner: place in metres from the corner of the square and from `base`, how far it stands above the land, what climate it has, and how the land leans and how open it is."""

    square: Square
    base: int
    corners: F32
    faces: npt.NDArray[np.int32]


class _Land:
    """The land under a square and a little round it."""

    def __init__(self, seed: int, x: int, y: int, wide: int) -> None:
        self._x, self._y = (x >> QUAD_BITS) - 3, (y >> QUAD_BITS) - 3
        many = (wide >> QUAD_BITS) + 8
        land = terrain.grow(seed, *np.meshgrid(self._x + np.arange(many), self._y + np.arange(many), indexing="ij"), wet=False)
        self._high = land.height.reshape(many, many)
        self._climate = pack(land).reshape(many, many)
        self._lean = np.stack(np.gradient(self._high / (1 << QUAD_BITS)), axis=-1)

    def high(self, x: I64, y: I64) -> I64:
        """As ground.py has it."""
        a, b, u, v = (x >> QUAD_BITS) - self._x, (y >> QUAD_BITS) - self._y, x & (1 << QUAD_BITS) - 1, y & (1 << QUAD_BITS) - 1
        h = self._high
        h00, h10, h01, h11 = h[a, b], h[a + 1, b], h[a, b + 1], h[a + 1, b + 1]
        rise: I64 = np.where(u >= v, (h10 - h00) * u + (h11 - h10) * v, (h01 - h00) * v + (h11 - h01) * u)
        return h00 + (rise >> QUAD_BITS)

    def lean(self, x: I64, y: I64) -> F64:
        """How much it climbs, east and north."""
        a, b = (x >> QUAD_BITS) - self._x, (y >> QUAD_BITS) - self._y
        u, v = ((at & (1 << QUAD_BITS) - 1)[..., None] / (1 << QUAD_BITS) for at in (x, y))
        g = self._lean
        out: F64 = (g[a, b] * (1 - u) + g[a + 1, b] * u) * (1 - v) + (g[a, b + 1] * (1 - u) + g[a + 1, b + 1] * u) * v
        return out

    def climate(self, x: I64, y: I64) -> I64:
        out: I64 = self._climate[(x + (1 << QUAD_BITS - 1) >> QUAD_BITS) - self._x, (y + (1 << QUAD_BITS - 1) >> QUAD_BITS) - self._y] & 0xFFFFFF
        return out


def _smooth(low: float, high: float, at: F64) -> F64:
    part = np.clip((at - low) / (high - low), 0.0, 1.0)
    out: F64 = part * part * (3 - 2 * part)
    return out


def _share(x: I64, y: I64, patches: I64, corner: tuple[int, int]) -> F64:
    """How much of the crust there is at a place: all of it on a patch that stands and a metre beyond, then less and less. `patches` begins at `corner`, in patches."""
    away = np.full(x.shape, float(BEYOND[1]))
    half = 1 << PATCH_BITS - 1
    for i, j in np.argwhere(patches == STANDS).tolist():
        mx, my = (corner[0] + i << PATCH_BITS) + half, (corner[1] + j << PATCH_BITS) + half
        away = np.minimum(away, np.hypot(np.maximum(np.abs(x - mx) - half, 0), np.maximum(np.abs(y - my) - half, 0)))
    free = patches[np.clip((x >> PATCH_BITS) - corner[0], 0, patches.shape[0] - 1), np.clip((y >> PATCH_BITS) - corner[1], 0, patches.shape[1] - 1)] == TAKEN
    return np.where(free, 0.0, 1.0 - _smooth(*BEYOND, away))


def _blocks(seed: int, land: _Land, size: int, layer: tuple[int, int, int, int], low: tuple[int, int, int], many: tuple[int, int, int], patches: I64, corner: tuple[int, int],
            ores: I64) -> Bools:
    """Which cells belong to blocks of this layer. A block stands or does not as a whole, and behind one that stands there are others, down into the hill."""
    wide, share, least, most = layer
    cell = 1 << FINEST + size
    at = [(start + np.arange(n)) * cell // wide for start, n in zip(low, many, strict=True)]
    first = [int(each[0]) for each in at]
    bx, by, bz = (np.arange(int(each[0]), int(each[-1]) + 1, dtype=np.int64) for each in at)
    x, y = np.meshgrid(bx * wide + wide // 2, by * wide + wide // 2, indexing="ij")
    high, lean = land.high(x, y), land.lean(x, y)
    climb = np.hypot(lean[..., 0], lean[..., 1])
    here = _share(x, y, patches, corner) * _smooth(*_STEEP, climb)
    for ox, oy in ores.tolist() if wide > M // 2 else ():
        here = np.where(np.hypot(x - ox, y - oy) < _ORE + wide // 2, 0.0, here)
    # Blocks lie in rows that point out of the cliff, and how far a row reaches is its luck. So nothing ever floats.
    east = np.abs(lean[..., 0]) >= np.abs(lean[..., 1])
    row = np.where(east, by[None, :], bx[:, None])
    which = np.where(east, 2 * (bx[:, None] * wide >> 14), 2 * (by[None, :] * wide >> 14) + 1)  # every 16 m another
    luck = lattice(seed, _SALT + wide.bit_length(), (row * 0x10001 + which)[..., None] + np.zeros_like(bz), np.zeros_like(x)[..., None] + bz).view(np.int64)
    far = least + (luck >> 8 & 0xFF) * (most - least) // 256
    out = far * here[..., None] - (1.0 - here[..., None]) * wide
    off = (bz * wide + wide // 2 - high[..., None]) / np.sqrt(1 + climb * climb)[..., None]
    stands = (off < out - wide / 2) & ((luck & 0xFF) < share) & (here[..., None] > 0)
    picked: Bools = stands[np.ix_(at[0] - first[0], at[1] - first[1], at[2] - first[2])]
    return picked


def _plain(solid: Bools, cell: int) -> I64:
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
    out: I64 = np.concatenate(made) * cell
    return out


def _rocks(solid: Bools, rocks: I64, size: int, low: tuple[int, int, int]) -> None:
    """Put those in that jut out of the cliff. They have a shape of their own, since one can walk into them."""
    bits = FINEST + size
    half = 1 << bits - 1
    each: list[list[int]] = rocks.tolist()
    for x, y, z, kind, n, turn in each:
        shape = shapes(KINDS[kind].name)[n]
        for x0, y0, z0, x1, y1, z1 in shape.solid:
            (a0, b0), (a1, b1) = turned(x0, y0, turn), turned(x1, y1, turn)
            ends = [(at + min(p, q) * M // shape.cells, at + max(p, q) * M // shape.cells) for at, p, q in ((x, a0, a1), (y, b0, b1), (z, z0, z1))]
            # A cell belongs to it if its middle does.
            i, j, k = (slice(max((start + half >> bits) - first, 0), max((end + half >> bits) - first, 0)) for (start, end), first in zip(ends, low, strict=True))
            solid[i, j, k] = True


def build(seed: int, square: Square, patches: I64, ores: I64, rocks: I64) -> Crust:
    """`patches` says what each patch of 8 m is, with one more all round. `rocks`: place, kind, shape and turn of each that juts out."""
    size, across, along = square
    bits, cell = WIDE_BITS[size], 1 << FINEST + size
    x0, y0 = across << bits, along << bits
    empty = Crust(square, 0, np.zeros((0, 6), dtype=np.float32), np.zeros((0, 3), dtype=np.int32))
    if not (patches == STANDS).any() and not len(rocks):
        return empty
    land = _Land(seed, x0, y0, 1 << bits)
    corner = (x0 >> PATCH_BITS) - 1, (y0 >> PATCH_BITS) - 1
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
    for layer in layers:
        solid |= _blocks(seed, land, size, layer, low, shape, patches, corner, ores)

    _rocks(solid, rocks, size, low)

    along_ = np.arange(CELLS + 1, dtype=np.int64)
    gx, gy, gz = np.meshgrid(low[0] + 1 + along_, low[1] + 1 + along_, floor + 1 + np.arange(many - 1, dtype=np.int64), indexing="ij")
    luck = lattice(seed, _SALT, gx, gy * 0x100001 + gz).view(np.int64) & 0xFF
    at = (wall(solid, cell * (110 + luck * 120 // 256) // 512, cell) if size < PLAIN else _plain(solid, cell)).reshape(-1, 3)
    if not len(at):
        return empty
    base = (floor + 1) * cell
    at += 1 << 12  # an edge that is cut may lean out of the square
    spots, whose = np.unique(at[:, 0] + (at[:, 1] << 20) + (at[:, 2] << 40), return_inverse=True)
    at = np.stack([spots & 0xFFFFF, spots >> 20 & 0xFFFFF, spots >> 40], axis=1) - (1 << 12)
    near = np.clip((at + cell // 2) >> FINEST + size, 0, np.array([CELLS, CELLS, many - 2]))
    x, y, z = x0 + at[:, 0], y0 + at[:, 1], base + at[:, 2]
    push = lumps(seed, x, y, z)
    x, y, z = x + push[:, 0], y + push[:, 1], z + push[:, 2]
    above = z - land.high(x, y)
    faces = whose.reshape(-1, 3)
    faces = faces[(above[faces] > 0).any(axis=1)]  # the rest lies in the hill
    if not len(faces):
        return empty
    used, whose = np.unique(faces, return_inverse=True)
    x, y, z, above, near = x[used], y[used], z[used], above[used], near[used]

    # How much rock there is round each corner: seven cells of eight in a notch, and one at the end of an edge.
    full = np.pad(solid.astype(np.int64), 1, mode="edge").cumsum(axis=0).cumsum(axis=1).cumsum(axis=2)
    full = np.pad(full, ((1, 0), (1, 0), (1, 0)))
    a, b = near, near + 4  # two cells to either side
    count = sum((-1) ** (i + j + k + 1) * full[(b if i else a)[:, 0], (b if j else a)[:, 1], np.minimum((b if k else a)[:, 2], full.shape[2] - 1)] for i in (0, 1) for j in (0, 1) for k in (0, 1))
    open_ = np.clip((1.0 - count / 64) * 2.0 + 0.2, 0.45, 1.5)  # what sticks out sees more of the sky than flat ground does

    lean = land.lean(x, y)
    flat = 1 / np.sqrt(1 + (lean**2).sum(axis=1))
    look = [np.clip(np.rint(each), 0, 255).astype(np.int64) for each in (128 - 127 * lean[:, 0] * flat, 128 - 127 * lean[:, 1] * flat, open_ * 170)]
    corners = np.column_stack([(x - x0) / M, (y - y0) / M, (z - base) / M, np.maximum(above, 0) / M, land.climate(x, y), look[0] + (look[1] << 8) + (look[2] << 16)])
    return Crust(square, base, corners.astype(np.float32), whose.reshape(-1, 3).astype(np.int32))


@job(urgent=True)
def crust(seed: int, square: Square, patches: I64, ores: I64, rocks: I64, number: int) -> tuple[int, Crust]:
    """Runs elsewhere. `number` comes back with it, so whoever asked can tell whether it is still what they want."""
    return number, build(seed, square, patches, ores, rocks)
