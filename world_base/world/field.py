"""The cube-field: empty until something is removed, then only as big as the hole.

It keeps a list of removals and nothing else. The ground wakes in columns 16 m square.
A woken column works out its cells, builds its walls, and names the 4 m quads of the
surface it has broken open, which the land mesh then stops drawing.

A hole may lie over an edge of the planet. Each chunk keeps its removals by the grain of
its own face, so its cells come out the same whoever asks, and a neighbour on another
face turns them to fit.
"""

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import partial
from threading import Lock
from typing import Final

import numpy as np
import numpy.typing as npt

from . import hewing, kernels, shade, terrain
from .biomes import COLD_BITS, pack
from .cells import (CELL, CELL_BITS, CHUNK, CHUNK_BITS, FACE_CHUNKS, SIDE, Bools, Chunk, Removal,
                    carve)
from .caves import Caves
from .changes import Changes
from .edges import wall
from .noise import key_of, lattice
from .planet import JOINS, face_of, home, past_a_corner, seen_from, sun_at
from .ring import FACE_STEPS, I64, QUAD_BITS, STEPS_PER_M
from .runner import Runner, job
from .shade import WIDE, crowding, reach, sample

type F32 = npt.NDArray[np.float32]
type F64 = npt.NDArray[np.float64]
type Column = tuple[int, int]

M: Final = STEPS_PER_M
SOIL: Final = 2 * M  # deeper than this is rock
QUADS_WIDE: Final = CHUNK >> QUAD_BITS  # surface quads along a column
_EDGE: Final = QUADS_WIDE + 1  # spare quads sampled round a column, for its neighbours' shade
_ROUGH: Final = M // 5  # how far walls are pushed off true, to look broken
_CELLS: Final = CHUNK_BITS - CELL_BITS  # a chunk is 2**5 cells tall
_EMPTY: Final = 2048  # chunks to remember that of
_EXPLORE: Final = 10  # columns around a player whose caves are built: 160 m
_OUTWARD: Final = sorted(((i, j) for i in range(-_EXPLORE, _EXPLORE + 1) for j in range(-_EXPLORE, _EXPLORE + 1)
                          if i * i + j * j <= _EXPLORE * _EXPLORE), key=lambda at: at[0] ** 2 + at[1] ** 2)
_BUCKET: Final = 30  # columns: saved holes are looked up by squares this wide
_FAR: Final = 56  # columns away that a saved hole is still drawn from: 900 m
_AT_ONCE: Final = 12  # cave columns in the queue, so a dig never waits behind many
_CRUST: Final = CELL * 3 // 4  # thinner ground than this over a hole falls in
_BLUR: Final = 5  # cells a rim is evened out over
_RIM: Final = _BLUR // 2 + 1  # and so how far from a hole a rim can still move
_LUMP: Final = 5 * M // 4  # and how wide the lumps are


class Sheet:
    """The untouched surface over one column, ready to be asked anywhere."""

    def __init__(self, seed: int, column: Column) -> None:
        along = np.arange(-_EDGE - 1, QUADS_WIDE + _EDGE + 2, dtype=np.int64)
        x, y = np.meshgrid(column[0] * QUADS_WIDE + along, column[1] * QUADS_WIDE + along, indexing="ij")
        land = terrain.grow(seed, x, y)
        climate = pack(land)
        self.corners = land.height[1:-1, 1:-1]
        east = land.height[2:, 1:-1] - land.height[:-2, 1:-1]
        north = land.height[1:-1, 2:] - land.height[1:-1, :-2]
        layers = [east / (2 << QUAD_BITS), north / (2 << QUAD_BITS)]
        layers += [(climate[1:-1, 1:-1] >> shift & 0xFF) / 255 for shift in (0, 8, 16)]
        layers[2] = layers[2] + 2.0 * (climate[1:-1, 1:-1] >> COLD_BITS >= terrain.FROZEN)  # two more than it could be: a pole
        self.layers = np.stack(layers, axis=-1)

    @staticmethod
    def _place(x: I64, y: I64) -> tuple[I64, I64, I64, I64]:
        qx, qy = x >> QUAD_BITS, y >> QUAD_BITS
        return qx + _EDGE, qy + _EDGE, x - (qx << QUAD_BITS), y - (qy << QUAD_BITS)

    def height(self, x: I64, y: I64) -> I64:
        """Exactly what ground.py says, for many points in steps from the column's corner."""
        qx, qy, u, v = self._place(x, y)
        h = self.corners
        h00, h10, h01, h11 = h[qx, qy], h[qx + 1, qy], h[qx, qy + 1], h[qx + 1, qy + 1]
        rise: I64 = np.where(u >= v, (h10 - h00) * u + (h11 - h10) * v, (h01 - h00) * v + (h11 - h01) * u)
        return h00 + (rise >> QUAD_BITS)

    def look(self, x: I64, y: I64) -> F64:
        """Slope east, slope north, humidity, mountain, ravine: for drawing only."""
        qx, qy, u, v = self._place(x, y)
        s, t = (u / (1 << QUAD_BITS))[..., None], (v / (1 << QUAD_BITS))[..., None]
        a = self.layers
        low = a[qx, qy] * (1 - s) + a[qx + 1, qy] * s
        out: F64 = low * (1 - t) + (a[qx, qy + 1] * (1 - s) + a[qx + 1, qy + 1] * s) * t
        return out


@dataclass(frozen=True, slots=True)
class Cutout:
    """One woken column, ready to draw."""

    column: Column
    base: int  # height of the mesh's zero, in steps
    vertices: F32  # (n, 13) position, normal, humidity, mountain, ravine, metres below
    # ground, and the three shade factors: sky, sun, corner
    opened: frozenset[tuple[int, int]]  # surface quads the land mesh must stop drawing
    soil: float  # cubic metres this strike took out
    rock: float


@dataclass(frozen=True, slots=True)
class Strike:
    """Everything one impact changed. Applied whole, so a hole never shows half made."""

    cutouts: list[Cutout]
    dug: bool = True  # False for caves coming and going

    @property
    def soil(self) -> float:
        return sum(c.soil for c in self.cutouts)

    @property
    def rock(self) -> float:
        return sum(c.rock for c in self.cutouts)


type Stack = dict[Chunk, tuple[Removal, ...]]


def _beside(column: Column, i: int, j: int) -> tuple[Column, int] | None:
    """The column so many steps away, by its name at home, and the turn on the way there.

    Nothing past a corner of the planet: no such place exists.
    """
    x, y = column[0] + i, column[1] + j
    if past_a_corner(x, y, FACE_CHUNKS):
        return None
    x, y, turn = home(x, y, FACE_CHUNKS)
    return (x, y), turn


def _around(column: Column) -> list[Column]:
    """A column and its neighbours."""
    found = [_beside(column, i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
    return [each[0] for each in found if each]


def _by_grain(ball: Removal, column: Column) -> Removal:
    """The same ball, named by the grain of a column's face."""
    face = face_of(column[0], FACE_CHUNKS)
    if face_of(ball.x) == face:
        return ball
    seen = seen_from(face, ball.x, ball.y)
    if seen is None:
        raise ValueError("a ball on the far side of the planet")
    return Removal(seen[0], seen[1], ball.z, ball.radius)


def _gone(seed: int, column: Column, floors: range, stack: Stack) -> Bools:
    """Removed cells of a column and the eight around it, with one spare layer below and above."""
    out = np.zeros((3 * SIDE, 3 * SIDE, len(floors) * SIDE + 2), dtype=np.bool_)
    for ox in (-1, 0, 1):
        for oy in (-1, 0, 1):
            beside = _beside(column, ox, oy)
            if beside is None:
                continue
            at, turn = beside
            for i, floor in enumerate(floors):
                chunk = (*at, floor)
                if chunk in stack:
                    gone, _ = carve(seed, chunk, stack[chunk])
                    if turn:  # from their grain back to ours
                        gone = np.rot90(gone, -turn)
                    x, y, z = (1 + ox) * SIDE, (1 + oy) * SIDE, 1 + i * SIDE
                    out[x : x + SIDE, y : y + SIDE, z : z + SIDE] = gone
    return out


def lumps(seed: int, x: I64, y: I64, z: I64) -> I64:
    """A gentle push in three directions, the same for everyone who asks about a point."""
    if kernels.on[0] and x.ndim == 1:
        out: I64 = kernels.lumps(key_of(seed, 51), x, y, z, _LUMP, _ROUGH)
        return out
    cells = [(at // _LUMP, ((at % _LUMP) << 8) // _LUMP) for at in (x, y, z)]
    total = np.zeros((*x.shape, 3), dtype=np.int64)
    for corner in range(8):
        weight = np.ones_like(x)
        at: list[I64] = []
        for axis, (cell, part) in enumerate(cells):
            far = corner >> axis & 1
            weight = weight * (part if far else 256 - part)
            at.append(cell + far)
        luck = lattice(seed, 51, at[0], at[1] * 0x100001 + at[2]).view(np.int64)
        for i in range(3):
            total[..., i] += ((luck >> 8 * i & 0xFF) - 128) * weight
    pushed: I64 = total * _ROUGH >> 31
    return pushed


def _rim(holed: Bools) -> F64:
    """How far to slide the ground at each fine corner so a hole's rim runs smooth, in cells.

    Cells give a rim in steps. Blurred, the same cells have a smooth line running where they
    are half open, and everything near the rim slides toward that line. The slide depends on
    place alone and dies out before the edge of the opened quads, so nothing tears.
    """
    half = _BLUR // 2
    padded = np.pad(holed.astype(np.float64), _BLUR + half)
    size = len(holed) + 2 * _BLUR
    open_part: F64 = np.zeros((size, size), dtype=np.float64)
    for i in range(_BLUR):
        for j in range(_BLUR):
            open_part += padded[i : i + size, j : j + size] / _BLUR**2
    # From the middles of cells to their corners.
    corner = (open_part[:-1, :-1] + open_part[1:, :-1] + open_part[:-1, 1:] + open_part[1:, 1:]) / 4
    slope = np.stack([np.gradient(corner, axis=0), np.gradient(corner, axis=1)], axis=-1)
    steep = np.linalg.norm(slope, axis=-1)
    off = 0.5 - corner
    pull = np.clip(1.5 - np.abs(off) * 3.6, 0.0, 1.0)
    slide = slope * (off * pull / np.maximum(steep, 0.05) ** 2)[..., None]
    length = np.linalg.norm(slide, axis=-1, keepdims=True)
    slide *= np.minimum(1.0, 0.8 / np.maximum(length, 1e-9))
    trim = slice(_BLUR - 1, 1 - _BLUR)
    out: F64 = slide[trim, trim]
    return out


def _between(field: F64, x: I64, y: I64) -> F64:
    """Read values kept at fine corners, at any point. The first corner is WIDE cells out."""
    cx, cy = (x >> CELL_BITS) + WIDE, (y >> CELL_BITS) + WIDE
    s, t = ((x & CELL - 1) / CELL)[..., None], ((y & CELL - 1) / CELL)[..., None]
    low = field[cx, cy] * (1 - s) + field[cx + 1, cy] * s
    out: F64 = low * (1 - t) + (field[cx, cy + 1] * (1 - s) + field[cx + 1, cy + 1] * s) * t
    return out


def _ours(column: Column) -> tuple[tuple[bool, bool], tuple[bool, bool]]:
    """Which of a column's low and high sides are its own to wall. Of two faces of the planet
    that meet, the lower-numbered one owns what stands on the edge between them."""
    face = face_of(column[0], FACE_CHUNKS)
    place = column[0] - 2 * FACE_CHUNKS * face, column[1]
    low = [at > 0 or face < JOINS[face, side][0] for at, side in zip(place, (2, 3), strict=True)]
    high = [at == FACE_CHUNKS - 1 and face < JOINS[face, side][0] for at, side in zip(place, (0, 1), strict=True)]
    return (low[0], low[1]), (high[0], high[1])


def cut(seed: int, column: Column, floors: range, stack: Stack, before: Stack) -> Cutout:
    """Build a column's walls. A pure function, so any thread may run it."""
    sheet = Sheet(seed, column)
    base = floors.start << CHUNK_BITS
    gone_wide = _gone(seed, column, floors, stack)
    if kernels.on[0]:
        return _hewn(seed, column, floors, stack, before, sheet, gone_wide)
    inner = slice(WIDE - 1, WIDE + SIDE + 1)  # the column and one cell round it
    dug = gone_wide[inner, inner]
    tall = dug.shape[2]

    # Cells are world-aligned cubes. A cube with any ground in it counts as ground, and
    # whatever sticks out above is pressed down onto the true surface at the end.
    fine = np.arange(-WIDE, SIDE + WIDE + 1, dtype=np.int64) << CELL_BITS
    top_wide = sheet.height(*np.meshgrid(fine, fine, indexing="ij"))
    corners_wide = np.stack([top_wide[:-1, :-1], top_wide[1:, :-1], top_wide[:-1, 1:], top_wide[1:, 1:]])
    highest_wide, lowest_wide = corners_wide.max(axis=0)[..., None], corners_wide.min(axis=0)[..., None]
    floor_of = base + (np.arange(-1, tall - 1, dtype=np.int64) << CELL_BITS)
    # A crust too thin to stand over a hole falls in, or it would flicker through the land.
    thin = (floor_of < highest_wide) & (floor_of + _CRUST > lowest_wide)
    gone_wide[..., 1:] |= thin[..., 1:] & gone_wide[..., :-1]
    gone = gone_wide[inner, inner]
    holed = (gone_wide & (floor_of < highest_wide) & (floor_of + CELL >= lowest_wide)).any(axis=2)
    top = top_wide[WIDE - 1 : WIDE + SIDE + 2, WIDE - 1 : WIDE + SIDE + 2]
    ground = floor_of < highest_wide[inner, inner]
    solid = ground & ~gone

    near = np.zeros_like(holed)
    for ox in range(-_RIM, _RIM + 1):
        for oy in range(-_RIM, _RIM + 1):
            near |= np.roll(holed, (ox, oy), axis=(0, 1))
    per_quad = SIDE // QUADS_WIDE
    own = slice(WIDE, WIDE + SIDE)
    quads = near[own, own].reshape(QUADS_WIDE, per_quad, QUADS_WIDE, per_quad).any(axis=(1, 3))

    # Bevel width varies corner by corner. On the surface it is zero except at the rim of
    # a hole, so the ground beside it stays exactly where it was.
    along = np.arange(SIDE + 1, dtype=np.int64)
    gx, gy, gz = np.meshgrid(column[0] * SIDE + along, column[1] * SIDE + along,
                             floors.start * SIDE + np.arange(tall - 1, dtype=np.int64), indexing="ij")
    luck = lattice(seed, 50, gx, gy * 0x100001 + gz).view(np.int64) & 0xFF
    # On an edge of the planet both faces must make the same choice, whatever they call it.
    size = FACE_CHUNKS * SIDE
    edge = (gx % (2 * size) == 0) | (gx % (2 * size) == size) | (gy == 0) | (gy == size)
    luck[edge] = 128
    bevel = CELL * (150 + luck * 106 // 256) // 512
    hollow = gone & ground
    rim = np.zeros(bevel.shape, dtype=np.bool_)
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                rim |= hollow[i : SIDE + 1 + i, j : SIDE + 1 + j, k : tall - 1 + k]
    bevel[((gz << CELL_BITS) >= top[1:-1, 1:-1, None]) & ~rim] = 0

    points = wall(solid, bevel, CELL, *_ours(column))
    x, y = points[..., 0], points[..., 1]
    z = points[..., 2] + base
    surface = sheet.height(x, y)
    on_top = (z >= surface).all(axis=1)
    middle = points.sum(axis=1) // 3
    quad_x = np.clip(middle[:, 0] >> QUAD_BITS, 0, QUADS_WIDE - 1)
    quad_y = np.clip(middle[:, 1] >> QUAD_BITS, 0, QUADS_WIDE - 1)
    keep = ~on_top | quads[quad_x, quad_y]
    x, y, z, surface, on_top = x[keep], y[keep], z[keep], surface[keep], on_top[keep]

    # Push the walls about a little. It depends on place alone, so shared corners agree,
    # and it fades out toward the surface.
    under = np.maximum(surface - z, 0)
    grip = np.minimum(under, CELL)
    wide_x, wide_y = x + (column[0] << CHUNK_BITS), y + (column[1] << CHUNK_BITS)
    push = lumps(seed, wide_x, wide_y, z) * grip[..., None] // CELL
    # None by an edge, as above, nor as far to either side as a bevel can lean.
    along_x = (wide_x + FACE_STEPS // 2) % (2 * FACE_STEPS) - FACE_STEPS // 2
    inland = np.minimum.reduce([np.abs(at) for at in (along_x, along_x - FACE_STEPS, wide_y, wide_y - FACE_STEPS)])
    push = push * np.clip(inland - CELL, 0, _LUMP)[..., None] // _LUMP
    if holed.any():
        sway = np.clip(1.0 - under / (3 * CELL), 0.0, 1.0)[..., None]
        push[..., :2] += np.rint(_between(_rim(holed), x, y) * sway * CELL).astype(np.int64)
    x, y, z = x + push[..., 0], y + push[..., 1], z + push[..., 2]
    surface = sheet.height(x, y)
    z = np.where(under == 0, surface, np.minimum(z, surface))

    position = np.stack([x, y, z - base], axis=-1)
    normal = np.cross(position[:, 1] - position[:, 0], position[:, 2] - position[:, 0]).astype(np.float64)
    length = np.linalg.norm(normal, axis=1)
    real = length > 0
    position, on_top, surface, z = position[real], on_top[real], surface[real], z[real]
    normal = np.repeat((normal[real] / length[real, None])[:, None], 3, axis=1)
    look = sheet.look(position[..., 0], position[..., 1])
    smooth = np.stack([-look[..., 0], -look[..., 1], np.ones(look.shape[:2])], axis=-1)
    smooth /= np.linalg.norm(smooth, axis=-1, keepdims=True)
    normal[on_top] = smooth[on_top]
    depth = (surface - z) / M
    depth[on_top] = -1.0

    # Shade is read a little way off the wall, in the open air it faces.
    outside = floor_of >= highest_wide
    solid_wide = ~outside & ~gone_wide
    sky, sun = reach(solid_wide, outside, sun_at(*((c << CHUNK_BITS) + CHUNK // 2 for c in column)))
    close = slice(WIDE - 4, WIDE + SIDE + 4)
    place_in = position / CELL + np.array([WIDE, WIDE, 1])
    open_wide = (~solid_wide).astype(np.float32)
    # Where many ledges meet, a small stitch can fold over and face into the ground.
    middles = place_in.mean(axis=1)
    folded = sample(open_wide, middles - normal[:, 0] * 0.6) > sample(open_wide, middles + normal[:, 0] * 0.6) + 0.1
    normal[folded & ~on_top] *= -1.0
    ahead = place_in + normal * 0.9
    # Only the open cells of a blend have light to give; the solid ones must not dim it.
    air = np.maximum(sample(open_wide, ahead), 0.2)
    shade = np.stack([
        # The root stands in for bounced light: a little sky goes a long way, none stays none.
        np.sqrt(np.minimum(sample(sky, ahead) / air, 1.0)),
        np.minimum(sample(sun, ahead) / air, 1.0),
        # A flat wall leaves three fifths of its surroundings open. Less is a corner.
        np.clip(sample(crowding(solid_wide[close, close]), place_in + normal - [WIDE - 4, WIDE - 4, 0]) / 0.6,
                0.0, 1.15) ** 1.2,
    ], axis=-1)
    shade[on_top] = 1.0
    vertices = np.concatenate([position / M, normal, look[..., 2:], depth[..., None], shade], axis=-1)

    soil, rock = (0.0, 0.0) if before == stack else _came_out(seed, column, floors, before, dug[1:-1, 1:-1], top_wide)
    return Cutout(column, base, vertices.reshape(-1, 13).astype(np.float32), _quads_of(column, quads), soil, rock)


def _quads_of(column: Column, quads: Bools) -> frozenset[tuple[int, int]]:
    return frozenset((column[0] * QUADS_WIDE + i, column[1] * QUADS_WIDE + j) for i, j in np.argwhere(quads).tolist())


def _came_out(seed: int, column: Column, floors: range, before: Stack, dug: Bools, top_wide: I64) -> tuple[float, float]:
    """Soil and rock, in cubic metres: of the cells of the column that are gone now and were not before, as far as they held ground."""
    own = slice(WIDE, WIDE + SIDE)
    fresh = (dug & ~_gone(seed, column, floors, before)[own, own])[..., 1:-1]
    top = top_wide[WIDE : WIDE + SIDE + 1, WIDE : WIDE + SIDE + 1]
    floor_of = (floors.start << CHUNK_BITS) + (np.arange(fresh.shape[2], dtype=np.int64) << CELL_BITS)
    level = ((top[:-1, :-1] + top[1:, :-1] + top[:-1, 1:] + top[1:, 1:]) // 4)[..., None] - floor_of
    held = np.clip(level, 0, CELL) * fresh
    loose = np.clip(level, 0, CELL) - np.clip(level - SOIL, 0, CELL)
    per_step = (CELL / M) ** 2 / M
    soil = float((loose * fresh).sum()) * per_step
    return soil, float(held.sum()) * per_step - soil


_NO_SLIDE: Final = np.zeros((1, 1, 2), dtype=np.float64)
_BY_WAY: Final = np.array([(*way, every, share, longest) for way, every, share, longest in shade.WAYS], dtype=np.float64)


def _hewn(seed: int, column: Column, floors: range, stack: Stack, before: Stack, sheet: Sheet, gone: Bools) -> Cutout:
    """The rest of `cut`, compiled. What is worked out at each step stands there."""
    base, size = floors.start << CHUNK_BITS, FACE_CHUNKS * SIDE
    fine = np.arange(-WIDE, SIDE + WIDE + 1, dtype=np.int64) << CELL_BITS
    top = sheet.height(*np.meshgrid(fine, fine, indexing="ij"))
    solid, holed, high, _, quads = hewing.hollowed(gone, top, base, CELL, _CRUST, WIDE, SIDE, _RIM, QUADS_WIDE)

    def bevel(corners: I64) -> I64:
        out: I64 = hewing.cut_back(corners, key_of(seed, 50), column[0] * SIDE, column[1] * SIDE, floors.start * SIDE, size, gone, high, top, CELL, WIDE)
        return out

    height, layers = (np.ascontiguousarray(each) for each in (sheet.corners, sheet.layers))
    broken = bool(holed.any())
    at, on_top, under = hewing.pressed(wall(solid, bevel, CELL, *_ours(column)), key_of(seed, 51), base, height, _EDGE, quads,
                                       (column[0] << CHUNK_BITS, column[1] << CHUNK_BITS), _LUMP, _ROUGH, CELL, FACE_STEPS, broken,
                                       np.ascontiguousarray(_rim(holed)) if broken else _NO_SLIDE, WIDE)
    low, _, sky, lit = hewing.light(gone, high, base, CELL, _BY_WAY, sun_at(*((c << CHUNK_BITS) + CHUNK // 2 for c in column)))
    crowd = hewing.crowded(gone, high, base, CELL, WIDE - 4, SIDE + 8)
    vertices: F32 = hewing.dressed(at, on_top, under, layers, _EDGE, gone, high, base, CELL, M, WIDE, low, sky, lit, crowd, WIDE - 4)
    own = slice(WIDE, WIDE + SIDE)
    soil, rock = (0.0, 0.0) if before == stack else _came_out(seed, column, floors, before, gone[own, own], top)
    return Cutout(column, base, vertices, _quads_of(column, quads), soil, rock)


type Job = tuple[int, Cutout]


class Field:
    """Every hole in the world: the caves that were always there, and what has been removed since.

    `walls` runs the jobs that build what can be seen. A server has none: it keeps the
    same holes and stands bodies in them, and never draws.
    """

    def __init__(self, seed: int, walls: Runner[Job] | None = None, caves: Caves | None = None) -> None:
        self._writing = Lock()  # one change at a time. Whoever only looks never waits
        self.log = Changes()  # holes made or undone and where, for whoever draws what stood on them
        self.caves = caves or Caves(seed)
        self._seed = seed
        self._walls = walls
        self._removals: Stack = {}
        self._woken: dict[Column, tuple[int, int]] = {}  # lowest and highest chunk dug into
        self._jobs = 0
        self._come: list[Job] = []  # done, but not handed out yet
        self._waiting: dict[int, tuple[int, list[Cutout]]] = {}
        self._strikes: deque[int] = deque()  # jobs whose results must appear in order
        self._shown: dict[Column, int] = {}  # the newest job to have drawn each column
        self._dug: set[Column] = set()  # columns a strike has rebuilt; these stay
        self._explored: dict[Column, bool] = {}  # columns near the player: does it hold cave walls?
        self._middle: Column | None = None
        self._ahead: Iterator[Column] = iter(())
        self._next: Column | None = None  # the first of them, while its caves are still being worked out
        self._exploring: set[int] = set()
        self._saved: dict[Column, set[Column]] = {}  # columns of loaded holes, by bucket
        self._empty: dict[Chunk, tuple[tuple[Removal, ...], Bools]] = {}  # what is gone of a chunk, and the holes that did it
        self._joined: dict[Chunk, tuple[tuple[Removal, ...], tuple[Removal, ...], tuple[Removal, ...]]] = {}  # caves, digging, and both in one

    def _touched(self, ball: Removal, reach: int) -> dict[Chunk, Removal]:
        """Chunks within so much of a ball's middle, each with the ball by that chunk's grain."""
        spans = [range((at - reach) >> CHUNK_BITS, ((at + reach) >> CHUNK_BITS) + 1) for at in (ball.x, ball.y, ball.z)]
        found: dict[Chunk, Removal] = {}
        for cx in spans[0]:
            for cy in spans[1]:
                beside = _beside((cx, cy), 0, 0)
                if beside is None:
                    continue
                theirs = _by_grain(ball, beside[0])
                for cz in spans[2]:
                    found[(*beside[0], cz)] = theirs
        return found

    def load(self, holes: Iterable[Removal]) -> None:
        """Take in a saved world. Walls are built as a player comes near, like those of caves."""
        for ball in holes:
            touched = self._touched(ball, ball.radius + CELL)
            for chunk, theirs in touched.items():
                self._removals[chunk] = (*self._removals.get(chunk, ()), theirs)
            self._wake(touched)
            for chunk in self._touched(ball, ball.radius + _RIM * CELL):
                self._saved.setdefault((chunk[0] // _BUCKET, chunk[1] // _BUCKET), set()).add(chunk[:2])
        self._middle = None

    def remove(self, removal: Removal) -> None:
        """Take a ball of ground away. Collision knows at once; walls follow from `pump`."""
        with self._writing:
            self._remove(removal)

    def _remove(self, removal: Removal) -> None:
        touched = self._touched(removal, removal.radius + CELL)
        self._note(removal)
        before = {chunk: self._removals.get(chunk, ()) for chunk in touched}
        for chunk, ball in touched.items():
            self._removals[chunk] = (*before[chunk], ball)
        self._change(removal, before)

    def _note(self, hole: Removal) -> None:
        self.log.note(*((hole.x, hole.y),) if hole.radius <= 8 * STEPS_PER_M else ())  # one as large as that is felt everywhere

    @property
    def digs(self) -> int:
        return self.log.count

    def restore(self, removal: Removal) -> None:
        """Undo one `remove`, leaving no trace that it ever happened."""
        with self._writing:
            self._restore(removal)

    def _restore(self, removal: Removal) -> None:
        touched = self._touched(removal, removal.radius + CELL)
        self._note(removal)
        before = {chunk: self._removals[chunk] for chunk in touched}
        for chunk, ball in touched.items():
            left = list(before[chunk])
            left.remove(ball)
            if left:
                self._removals[chunk] = tuple(left)
            else:
                del self._removals[chunk]
        self._change(removal, before)

    def _wake(self, chunks: Iterable[Chunk]) -> None:
        """Note how low and how high each column is dug, after a change."""
        levels: dict[Column, list[int]] = {}
        for x, y, z in chunks:
            levels.setdefault((x, y), []).append(z)
        for column, changed in levels.items():
            low, high = self._woken.get(column, (changed[0], changed[0]))
            dug = [z for z in range(min(low, *changed), max(high, *changed) + 1) if (*column, z) in self._removals]
            if dug:
                self._woken[column] = dug[0], dug[-1]
            else:
                self._woken.pop(column, None)

    def _change(self, removal: Removal, before: Stack) -> None:
        """`before` holds what every chunk that changed had until now."""
        self._wake(before)
        if self._walls is None:
            return

        # One rim beyond, the neighbours' walls and rims change too.
        columns = {chunk[:2] for chunk in self._touched(removal, removal.radius + _RIM * CELL)}
        # Holes a little farther off gain or lose light.
        lit = {chunk[:2] for chunk in self._touched(removal, removal.radius + CHUNK)}
        columns |= {c for c in lit if c in self._woken or self._explored.get(c)}
        for column in columns:
            self._submit(self._walls, self._jobs, column, before)
        self._dug |= columns
        self._waiting[self._jobs] = len(columns), []
        self._strikes.append(self._jobs)
        self._jobs += 1

    def _submit(self, walls: Runner[Job], number: int, column: Column, before: Stack) -> None:
        """Queue one column, with a copy of all the digging it can feel."""
        touched = {chunk[2] for chunk in before}
        near = _around(column)
        levels = {cz for c in near if c in self._woken for cz in range(self._woken[c][0], self._woken[c][1] + 1)}
        chunks = [(*c, cz) for c in near for cz in levels | touched]
        now = {c: self._removals[c] for c in chunks if c in self._removals}
        old = {c: had for c in chunks if (had := before.get(c, self._removals.get(c, ())))}
        walls.submit(partial(_build, number, self._seed, self.caves, column, now, old, frozenset(touched)))

    def explore(self, x: int, y: int) -> None:
        """Build the cave walls around a player, nearest first, and let far ones go."""
        if self._walls is None:
            return
        x, y, _ = home(x, y)
        middle = x >> CHUNK_BITS, y >> CHUNK_BITS
        if middle != self._middle:
            self._middle = middle
            near = (_beside(middle, i, j) for i, j in _OUTWARD)
            self._ahead, self._next = iter([*(each[0] for each in near if each), *self._saved_near(middle)]), None
        while len(self._exploring) < _AT_ONCE:
            column = self._next or next(self._ahead, None)
            self._next = None
            if column is None:
                break
            if column in self._explored or column in self._dug:
                continue
            if not self.caves.known(column):  # or every job would stand and wait for the same patch
                self._next = column
                break
            self._explored[column] = True  # until its job says otherwise
            self._submit(self._walls, self._jobs, column, {})
            self._exploring.add(self._jobs)
            self._jobs += 1

    def _away(self, column: Column) -> int:
        """Columns between here and there, the longer way of the two."""
        middle = self._middle or column
        seen = seen_from(face_of(middle[0], FACE_CHUNKS), *column, FACE_CHUNKS, points=False)
        return max(abs(seen[0] - middle[0]), abs(seen[1] - middle[1])) if seen else FACE_CHUNKS

    def _saved_near(self, middle: Column) -> list[Column]:
        """Columns of saved holes close enough to draw, nearest first."""
        size = FACE_CHUNKS // _BUCKET
        found: set[Column] = set()
        for i in (-2, -1, 0, 1, 2):
            for j in (-2, -1, 0, 1, 2):
                x, y = middle[0] // _BUCKET + i, middle[1] // _BUCKET + j
                if self._saved and not past_a_corner(x, y, size):
                    found |= self._saved.get(home(x, y, size)[:2], set())
        return sorted((c for c in found if self._away(c) <= _FAR), key=self._away)

    def _let_go(self) -> list[Cutout]:
        """Far columns go back to being plain land."""
        if self._middle is None or len(self._explored) < 2 * len(_OUTWARD):
            return []
        gone: list[Cutout] = []
        for column, held in list(self._explored.items()):
            away = self._away(column)
            if away > _EXPLORE + 2 and (away > _FAR + 4 or column not in self._woken):
                del self._explored[column]
                if held and column not in self._dug:
                    self._shown[column] = self._jobs  # anything still being built is too late
                    gone.append(_nothing(column))
        self._jobs += 1
        return gone

    def pump(self, most: int | None = None) -> list[Strike]:
        """What to draw anew: finished caves, and strikes whole and in the order they were made. `most`: no more columns of caves than that at once, for each is
        a megabyte or two for the card."""
        self.caves.hear()
        if self._walls is None:
            return []
        ready: list[Strike] = []
        self._come += self._walls.drain()
        left: list[Job] = []
        for number, cutout in self._come:
            if number in self._exploring:
                if most is not None and len(ready) >= most and len(cutout.vertices):
                    left.append((number, cutout))
                    continue
                self._exploring.remove(number)
                held = bool(len(cutout.vertices) or cutout.opened)
                if cutout.column in self._explored:
                    self._explored[cutout.column] = held
                if held:
                    ready.append(Strike(self._newest(number, [cutout]), dug=False))
            else:
                self._waiting[number][1].append(cutout)
        self._come = left
        while self._strikes:
            expected, cutouts = self._waiting[self._strikes[0]]
            if len(cutouts) < expected:
                break
            number = self._strikes.popleft()
            del self._waiting[number]
            ready.append(Strike(self._newest(number, cutouts)))
        far = self._let_go()
        return [*ready, Strike(far, dug=False)] if far else ready

    def _newest(self, number: int, cutouts: list[Cutout]) -> list[Cutout]:
        """Leave out columns that something newer has already drawn."""
        fresh = [c for c in cutouts if self._shown.get(c.column, -1) < number]
        self._shown.update((c.column, number) for c in fresh)
        return fresh

    def known(self, x: int, y: int, reach: int = 0) -> bool:
        """Are the caves here worked out, and so far to every side? See `Caves.known`."""
        spots = ((0, 0), (-reach, -reach), (reach, -reach), (-reach, reach), (reach, reach)) if reach else ((0, 0),)
        homes = (home(x + dx, y + dy) for dx, dy in spots)
        return all([self.caves.known((at_x >> CHUNK_BITS, at_y >> CHUNK_BITS)) for at_x, at_y, _ in homes])  # every one, so that all are begun at once

    def dug(self, x: int, y: int) -> bool:
        """Has anybody taken ground away in this 16 m column? Never mind the caves."""
        x, y, _ = home(x, y)
        return (x >> CHUNK_BITS, y >> CHUNK_BITS) in self._woken

    def woken(self, x: int, y: int) -> bool:
        """Is there any hole in this 16 m column?"""
        x, y, _ = home(x, y)
        column = x >> CHUNK_BITS, y >> CHUNK_BITS
        return column in self._woken or bool(self.caves.column(column))

    def hollow(self, x: int, y: int, z: int) -> bool:
        """Is this point inside a cave, never mind what was dug?"""
        chunk = x >> CHUNK_BITS, y >> CHUNK_BITS, z >> CHUNK_BITS
        balls = self.caves.at(chunk)
        if not balls:
            return False
        gone, _ = carve(self._seed, chunk, balls)
        mask = SIDE - 1
        return bool(gone[x >> CELL_BITS & mask, y >> CELL_BITS & mask, z >> CELL_BITS & mask])

    def hollows(self, chunk: Chunk) -> Bools | None:
        """All of a chunk that is inside a cave, cell by cell, or nothing if none of it is."""
        balls = self.caves.at(chunk)
        return carve(self._seed, chunk, balls)[0] if balls else None

    def _holes(self, chunk: Chunk) -> tuple[Removal, ...]:
        """Caves and digging together. The same tuple each time until either changes, since a new one has to be hashed from end to end before `carve` knows it again."""
        caves, dug = self.caves.at(chunk), self._removals.get(chunk, ())
        if not caves or not dug:
            return caves or dug
        kept = self._joined.get(chunk)
        if kept is None or kept[0] is not caves or kept[1] is not dug:
            kept = self._joined[chunk] = caves, dug, caves + dug
        return kept[2]

    def gone(self, x: int, y: int, z: int) -> bool:
        """Is the cell at this point part of a hole?"""
        x, y, _ = home(x, y)
        hollow = self._hollow((x >> CHUNK_BITS, y >> CHUNK_BITS, z >> CHUNK_BITS))
        mask = SIDE - 1
        return hollow is not None and bool(hollow[x >> CELL_BITS & mask, y >> CELL_BITS & mask, z >> CELL_BITS & mask])

    def rim(self, x: int, y: int, cell: int, most: int) -> tuple[int, bool]:
        """From this cell of a column down to the last one that is gone, if it is gone itself. Else up to the last that is whole, but no farther than `most`. And which it was."""
        x, y, _ = home(x, y)
        across, along, mask = x >> CHUNK_BITS, y >> CHUNK_BITS, SIDE - 1
        i, j, level = x >> CELL_BITS & mask, y >> CELL_BITS & mask, cell >> _CELLS
        hollow = self._hollow((across, along, level))
        down = hollow is not None and bool(hollow[i, j, cell & mask])
        while down or cell < most:
            after = cell - 1 if down else cell + 1
            if after >> _CELLS != level:
                level = after >> _CELLS
                hollow = self._hollow((across, along, level))
            if (hollow is not None and bool(hollow[i, j, after & mask])) != down:
                break
            cell = after
        return cell, down

    def _hollow(self, chunk: Chunk) -> Bools | None:
        """All that is gone of a chunk, cell by cell, or nothing if all of it is there."""
        removals = self._holes(chunk)
        if not removals:
            return None
        had = self._empty.get(chunk)
        if had is None or had[0] is not removals:  # `carve` would know too, but only after going through all the holes
            if len(self._empty) >= _EMPTY:
                self._empty = {}
            had = self._empty[chunk] = removals, carve(self._seed, chunk, removals)[0]
        return had[1]


def _nothing(column: Column) -> Cutout:
    """A column of plain land."""
    return Cutout(column, 0, np.zeros((0, 13), dtype=np.float32), frozenset(), 0.0, 0.0)


@job()
def _build(number: int, seed: int, caves: Caves, column: Column, now: Stack, old: Stack, touched: frozenset[int]) -> Job:
    """Add the caves to the digging, and cut the column if either comes near it."""
    natural: Stack = {}
    for at in _around(column):
        natural |= {(*at, cz): balls for cz, balls in caves.column(at).items()}
    if not now and not old and not _comes_near(column, natural):
        return number, _nothing(column)
    levels = {chunk[2] for chunk in (*natural, *now, *old)} | touched
    if not natural and not now:
        return number, _nothing(column)
    floors = range(min(levels) - 1, max(levels) + 2)

    def both(dug: Stack) -> Stack:
        return natural | {chunk: natural.get(chunk, ()) + balls for chunk, balls in dug.items()}

    return number, cut(seed, column, floors, both(now), both(old))


def _comes_near(column: Column, holes: Stack) -> bool:
    """Does any ball reach this column, or close enough that a rim would?"""
    half = CHUNK // 2
    middle = [(c << CHUNK_BITS) + half for c in column]
    mine = {_by_grain(ball, column) for balls in holes.values() for ball in balls}
    return any(max(abs(ball.x - middle[0]), abs(ball.y - middle[1])) <= half + ball.radius + _RIM * CELL for ball in mine)


def place(column: Column, x: int, y: int) -> tuple[float, float, int] | None:
    """Metres from a camera to a column's nearest corner by the camera's grain, and the turn
    from the column's grain to it. None from the far side of the planet."""
    seen = seen_from(face_of(x), *column, FACE_CHUNKS, points=False)
    if seen is None:
        return None
    return ((seen[0] << CHUNK_BITS) - x) / M, ((seen[1] << CHUNK_BITS) - y) / M, seen[2]
