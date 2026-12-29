"""Draws what grows: a few shapes, many times over, coarser the farther away.

Near by its cells have broken edges, like the ground's. Farther off they are plain boxes, and
beyond that a pole with a few bushels. Every shape lies in one buffer, and one call draws them all.
"""

import math
import time
from collections.abc import Container, Iterable
from functools import partial
from typing import Final

import numpy as np
import numpy.typing as npt

from ..world import terrain
from ..world.cells import CHUNK_BITS
from ..world.ground import Ground
from ..world.planet import home
from ..world.plants import BY_NAME, KINDS, PLOT_BITS, Plant
from ..world.ring import I64, QUAD_BITS, STEPS_PER_M
from ..world.runner import Runner, SisterRunner, job
from ..world.segments import STRIDES, WIDTH_M
from ..world.shapes import SHAPES, Leaves, shapes
from ..world.stream import Key
from . import gl
from .fire import Light, shine
from .scene import Sight, aim, in_sight
from .shaders import WOOD_FRAGMENT, WOOD_VERTEX
from .kit import Kit
from .skins import FINE, LAYER, SKINS, pages

type Rows = npt.NDArray[np.float32]
type Name = tuple[int, int]
type Grown = tuple[I64, list[Plant]]  # rows for what grows, veins and what miners left; and the plants, which come first

NEAR_M: Final = 32.0  # broken edges
MIDDLE_M: Final = 150.0
FAR_M: Final = 620.0  # and none beyond this
SMALL_M: Final = 90.0  # flowers and stones
PLOT_M: Final = 1 << PLOT_BITS - 10
TOO_FAST: Final = 900.0  # m/s: a wood is behind us before it has grown
LAND_LEVELS: Final = 3  # things grow on land drawn this coarse, and on none coarser
_STANDS: Final = 6  # the column of a row that says whether it still stands; the ground at the other levels follows
_LANTERN: Final = BY_NAME["lantern"]
_FACES: Final = [(axis, sign) for axis in range(3) for sign in (-1, 1)]
SHADE_SIDE: Final = 512  # the map of shade, in halves of a metre
SHADE_M: Final = SHADE_SIDE / 2


def plain_boxes(low: npt.NDArray[np.floating], high: npt.NDArray[np.floating], layer: int, light: float = 1.0) -> Rows:
    """Plain boxes: twelve triangles each, as rows of place, normal, shade and picture."""
    out: list[Rows] = []
    for axis, sign in _FACES:
        a, b = (axis + 1) % 3, (axis + 2) % 3
        corners = np.zeros((len(low), 6, 3), dtype=np.float32)
        corners[..., axis] = (high if sign > 0 else low)[:, None, axis]
        order = ((0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1))
        for i, (u, v) in enumerate(order if sign > 0 else order[::-1]):
            corners[:, i, a] = (high if u else low)[:, a]
            corners[:, i, b] = (high if v else low)[:, b]
        rows = np.zeros((len(low) * 6, 8), dtype=np.float32)
        rows[:, :3] = corners.reshape(-1, 3)
        rows[:, 3 + axis] = sign
        rows[:, 6], rows[:, 7] = light, layer
        out.append(rows)
    return np.concatenate(out)


def _cut_cube() -> tuple[Rows, Rows]:
    """A cube with its edges and corners cut: which corner each point belongs to, which way it is pulled in, and normals."""
    points: list[tuple[int, ...]] = []
    normals: list[tuple[float, ...]] = []

    def add(corners: list[tuple[tuple[int, int, int], int]], normal: tuple[int, int, int]) -> None:
        # Each point is a corner of the cube, held at full size along one axis and pulled in along the others.
        size = math.sqrt(sum(part * part for part in normal))
        way = [(*corner, *(0 if axis == keep else 1 for axis in range(3))) for corner, keep in corners]
        a, b, c = (np.array(at[:3], float) - 0.2 * np.array(at[:3]) * np.array(at[3:]) for at in way[:3])
        if np.dot(np.cross(b - a, c - a), normal) < 0:
            way.reverse()
        for n in range(1, len(way) - 1):
            points.extend((way[0], way[n], way[n + 1]))
            normals.extend([tuple(part / size for part in normal)] * 3)

    for axis, sign in _FACES:
        a, b = (axis + 1) % 3, (axis + 2) % 3

        def corner(u: int, v: int, axis: int = axis, sign: int = sign, a: int = a, b: int = b) -> tuple[int, int, int]:
            at = [0, 0, 0]
            at[axis], at[a], at[b] = sign, u, v
            return at[0], at[1], at[2]

        add([(corner(u, v), axis) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))], corner(0, 0))
        for side in (-1, 1):  # the edges this face shares with the next axis, once each
            add([(corner(side, -1), axis), (corner(side, 1), axis), (corner(side, 1), a), (corner(side, -1), a)], corner(side, 0))
    for x in (-1, 1):
        for y in (-1, 1):
            for z in (-1, 1):
                add([((x, y, z), keep) for keep in range(3)], (x, y, z))
    return np.array(points, dtype=np.float32), np.array(normals, dtype=np.float32)


_CUT: Final = _cut_cube()


def bevelled(low: npt.NDArray[np.floating], high: npt.NDArray[np.floating], layer: int, cut: float = 0.03) -> Rows:
    """Boxes with broken edges, like the ground's: 44 triangles each."""
    points, normals = _CUT
    middle, half = (low + high) / 2, (high - low) / 2
    pull = np.minimum(cut, half.min(axis=1) * 0.45)[:, None, None]
    at = middle[:, None] + points[None, :, :3] * (half[:, None] - pull * points[None, :, 3:])
    rows = np.zeros((len(low) * len(points), 8), dtype=np.float32)
    rows[:, :3] = at.reshape(-1, 3)
    rows[:, 3:6] = np.tile(normals, (len(low), 1))
    rows[:, 6], rows[:, 7] = 1.0, layer
    return rows


def _bushels(leaves: list[Leaves], cells: int, layer: int) -> Rows:
    at = np.array(leaves, dtype=np.float32) / cells
    half = at[:, [3, 3, 4]]
    rows = plain_boxes(at[:, :3] - half, at[:, :3] + half, layer)
    low, high = float(rows[:, 2].min()), float(rows[:, 2].max())
    rows[:, 6] = 2.0 + 0.55 + 0.45 * (rows[:, 2] - low) / max(high - low, 0.1)  # over 2 means a leaf: it stirs
    return rows


def _trunk(at: npt.NDArray[np.float64]) -> list[int]:
    """Which boxes carry a shape, from the ground up: each stands on the last and overlaps it."""
    carry: list[int] = []
    left = {n for n in range(len(at)) if at[n, 2] <= 0.0}  # it starts in the ground
    while left:
        carry.append(max(left, key=lambda n: float((at[n, 3] - at[n, 0]) * (at[n, 4] - at[n, 1]) * (at[n, 5] - at[n, 2]))))
        last = at[carry[-1]]
        left = {n for n in range(len(at)) if at[n, 2] <= last[5] < at[n, 5] - 0.01
                and (at[n, :2] < last[3:5]).all() and (at[n, 3:5] > last[:2]).all()}
    return carry


def _drawn(kind: str, n: int) -> tuple[Rows, Rows, Rows]:
    """One shape three times: near, middle and far."""
    shape = shapes(kind)[n]
    solid, leaf, layer = shape.solid, shape.leaves, LAYER[shape.skin]
    empty = np.zeros((0, 8), dtype=np.float32)
    at = np.array(solid, dtype=np.float32).reshape(-1, 6) / shape.cells
    near, middle, far = [empty], [empty], [empty]
    if solid:
        near.append(bevelled(at[:, :3], at[:, 3:], layer))
        middle.append(plain_boxes(at[:, :3], at[:, 3:], layer))
        # The trunk comes first and whole. A tree that lost a slice of it hangs in the air.
        carry = _trunk(at)
        rest = [n for n in np.argsort(-(at[:, 5] - at[:, 2]) * (at[:, 3] - at[:, 0])).tolist() if n not in carry]
        thick = at[carry + rest[: max(8 - len(carry), 2)]]
        far.append(plain_boxes(thick[:, :3], thick[:, 3:], layer))
    if leaf:
        whole = _bushels(leaf, shape.cells, LAYER[shape.leaf])
        near.append(whole)
        middle.append(whole)
        far.append(_bushels(sorted(leaf, key=lambda each: -each[3])[:7], shape.cells, LAYER[shape.leaf]))
    made = [np.concatenate(each) for each in (near, middle, far)]
    for rows in made:  # darker toward the foot, where a trunk stands in its own shade
        bark = rows[:, 6] < 2
        rows[bark, 6] = np.clip(0.55 + rows[bark, 2] / (4 if leaf else 1.2), 0.5, 1.0)
    return made[0], made[1], made[2]


def _land_under(plants: I64, live: Container[Key]) -> I64:
    """Which size of land is drawn under each plant: the finest that stands there, or none of these."""
    level = np.full(len(plants), LAND_LEVELS, dtype=np.int64)
    for each in range(LAND_LEVELS - 1, -1, -1):
        wide = WIDTH_M[each] * STEPS_PER_M
        there, which = np.unique(plants[:, 0] // wide << 32 | plants[:, 1] // wide, return_inverse=True)
        stands = np.array([(each, at >> 32, at & 0xFFFFFFFF) in live for at in there.tolist()], dtype=np.bool_)
        level[stands[which]] = each
    return level


class Woods:
    def __init__(self, ctx: gl.Context, ground: Ground, kit: Kit | None = None) -> None:
        self._ctx, self._ground = ctx, ground
        self.program = ctx.program(vertex_shader=WOOD_VERTEX, fragment_shader=WOOD_FRAGMENT)
        colours, reliefs, suits = pages(kit)
        self.texture, self.forms = (ctx.texture_array((FINE, FINE, len(SKINS)), 4, each, smaller=True) for each in (colours, reliefs))
        for texture, near in ((self.texture, gl.NEAREST), (self.forms, gl.LINEAR)):
            texture.build_mipmaps()
            texture.looked_at(min_filter=gl.LINEAR_MIPMAP_LINEAR, mag_filter=near, anisotropy=8.0)
        self.program["suits"] = suits
        self.deep = True  # whether what is near has relief
        self.lanterns: list[tuple[int, int, int]] = []  # old ones that still burn, near by
        rows: list[Rows] = []
        self._part = np.zeros((len(KINDS) * SHAPES * 3, 2), dtype=np.int64)  # first corner and how many, by shape and distance
        self._reach = np.zeros(len(self._part))  # and how far from its foot any of it is, in metres
        total = 0
        for k, kind in enumerate(KINDS):
            for n in range(SHAPES):
                for level, each in enumerate(_drawn(kind.name, n)):
                    self._part[(k * SHAPES + n) * 3 + level] = total, len(each)
                    if len(each):
                        self._reach[(k * SHAPES + n) * 3 + level] = np.linalg.norm(each[:, :3], axis=1).max() + 0.1  # leaves stir
                    rows.append(each)
                    total += len(each)
        self._mesh = ctx.buffer(np.concatenate(rows).tobytes())
        self._spots = ctx.buffer(reserve=1 << 20, dynamic=True)
        self._vao = self._arrange()
        self.shade = ctx.texture((SHADE_SIDE, SHADE_SIDE), 1, bytes(SHADE_SIDE * SHADE_SIDE))
        self.shade.looked_at(min_filter=gl.NEAREST, mag_filter=gl.NEAREST, wrap_x="clamp_to_edge", wrap_y="clamp_to_edge")
        self._stamps: dict[tuple[int, int, int], tuple[int, int, npt.NDArray[np.uint8]]] = {}
        self._plots: dict[Name, Grown] = {}
        self._asked: set[Name] = set()
        self._jobs: Runner[tuple[Name, Grown | None]] = SisterRunner("grow")
        self._middle = (0, 0)  # the plot the player is on, for jobs to look at
        self._anchor = (1 << 60, 0)
        self._stale, self._count, self._resettled, self._gathered = True, 0, False, 0.0
        self._base, self._shade_from = 0, (0, 0)
        self.spares = True  # whether plots out of sight are left out: nobody sees a difference, so only a test turns it off
        self._rows: Rows = np.zeros((0, 4), dtype=np.float32)  # all that may be drawn, by shape
        self._first: I64 = np.zeros(0, dtype=np.int64)  # where each shape begins in there
        self._which: I64 = np.zeros(0, dtype=np.int64)  # by row: which of those shapes it is
        self._plot: I64 = np.zeros(0, dtype=np.int64)  # by row: which plot it stands on
        self._balls: tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]] = np.zeros((0, 3)), np.zeros(0)  # by plot: middle and reach of all that stands there
        self._sight = Sight()
        self._seen: npt.NDArray[np.bool_] = np.zeros(0, dtype=np.bool_)  # the plots that were in sight when the card was last told
        self._many: list[int] = []  # and how many of each shape that made

    def _arrange(self) -> gl.VertexArray:
        return self._ctx.vertex_array(self.program, [(self._mesh, "3f 3f 2f", "in_position", "in_normal", "in_look"),
                                                     (self._spots, "4f/i", "in_spot")])

    def changed(self, columns: Iterable[Name] | None = None) -> None:
        """Something was taken, or grew back, or lost its ground: anywhere, or in these columns of 16 m."""
        shift = PLOT_BITS - CHUNK_BITS
        touched = set(self._plots) if columns is None else {(a >> shift, b >> shift) for a, b in columns}
        for key in touched & self._plots.keys():
            rows, plants = self._plots[key]
            rows[: len(plants), _STANDS] = [self._ground.stands(p) for p in plants]
            self._stale = True

    def resettled(self) -> None:
        """The land that is drawn has changed, and what stands on it may have to move."""
        self._resettled = True

    @property
    def settled(self) -> bool:
        """Nothing is still being worked out."""
        return not self._asked and not self._stale and not self._resettled

    def _near(self, key: Name) -> bool:
        """Is the player still where this plot is wanted? A plot is always the same, so one that is given up is lost to nobody."""
        return max(abs(key[0] - self._middle[0]), abs(key[1] - self._middle[1])) <= math.ceil(FAR_M / PLOT_M) + 1

    @job(urgent=True)
    def _grow(self, key: Name) -> tuple[Name, Grown | None]:
        """Runs elsewhere, ahead of the land: it takes a moment, and would wait for half a second behind that.
        Whether caves have swallowed any of it takes the longest, so that is asked here too."""
        if not self._near(key):
            return key, None  # the player is somewhere else by now
        ground = self._ground
        plants = list(ground.grown(*key).values())
        above, wide = len(plants), 1 << PLOT_BITS
        plants += ground.veins(*key).values()
        left = ground.field.caves.props(key[0] << PLOT_BITS, key[1] << PLOT_BITS, wide)
        found = [(p.x, p.y, p.z, p.kind * SHAPES + p.shape, p.turn, int(p.is_tree), int(ground.stands(p)), 0, 0) for p in plants]
        if not self._near(key):
            return key, None  # nobody can stop a job from outside, so it looks again half way
        # Under the ground no sky shines on it, which `turn` says too: see WOOD_VERTEX.
        found += [(p.x, p.y, p.z, BY_NAME[p.kind] * SHAPES + (p.x + p.y >> 11) % SHAPES, p.turn, 0, 1, 0, 0) for p in left]
        rows = np.array(found, dtype=np.int64).reshape(-1, 9)
        rows[above:, 4] += 4
        for level in range(1, LAND_LEVELS):
            rows[above:, _STANDS + level] = rows[above:, 2]
            if above:
                rows[:above, _STANDS + level] = self._drawn_height(key, rows[:above, 0], rows[:above, 1], STRIDES[level])
        return key, (rows, plants)

    def _drawn_height(self, key: Name, x: I64, y: I64, stride: int) -> I64:
        """How high the land is drawn at these places of a plot, where its quads are this many times wider."""
        bits = QUAD_BITS + stride.bit_length() - 1
        across = np.arange((1 << PLOT_BITS - bits) + 1, dtype=np.int64)
        i, j = np.meshgrid((key[0] << PLOT_BITS - bits) + across, (key[1] << PLOT_BITS - bits) + across, indexing="ij")
        height = terrain.grow(self._ground.seed, i * stride, j * stride, stride).height.astype(np.int64)
        a, b = (x >> bits) - i[0, 0], (y >> bits) - j[0, 0]
        u, v = x & (1 << bits) - 1, y & (1 << bits) - 1
        h00, h10, h01, h11 = height[a, b], height[a + 1, b], height[a, b + 1], height[a + 1, b + 1]
        rise = np.where(u >= v, (h10 - h00) * u + (h11 - h10) * v, (h01 - h00) * v + (h11 - h01) * u)
        out: I64 = h00 + (rise >> bits)
        return out

    def update(self, x: int, y: int, height_m: float, live: Container[Key], speed_m: float = 0.0) -> None:
        """Have what grows round here worked out, a few plots at a time, and gather what is to be drawn.

        `live` is the land that stands. Everything is put on the ground as it is drawn there.
        """
        self._middle = x >> PLOT_BITS, y >> PLOT_BITS
        for key, found in self._jobs.drain():
            self._asked.discard(key)
            if found is not None:
                for n, plant in enumerate(found[1]):  # it may have been taken in the meantime
                    if plant.name in self._ground.taken:
                        found[0][n, _STANDS] = 0
                self._plots[key] = found
                self._stale = True
        reach = FAR_M if height_m < 1500 and speed_m < TOO_FAST else 0.0
        px, py = x >> PLOT_BITS, y >> PLOT_BITS
        many = math.ceil(reach / PLOT_M)
        want = [(px + i, py + j) for i in range(-many, many + 1) for j in range(-many, many + 1)
                if math.hypot(max(abs(i) - 1, 0), max(abs(j) - 1, 0)) * PLOT_M < reach]
        self._asked = {key for key in self._asked if self._near(key)}  # what is behind us makes room at once
        if len(self._asked) < 6:
            for key in sorted(want, key=lambda at: (at[0] - px) ** 2 + (at[1] - py) ** 2):
                if key not in self._plots and key not in self._asked:
                    if home(key[0] << PLOT_BITS, key[1] << PLOT_BITS)[:2] != (key[0] << PLOT_BITS, key[1] << PLOT_BITS):
                        continue  # it lies on the next face, and shows once we are there
                    self._asked.add(key)
                    self._jobs.submit(partial(self._grow, key), partial(self._near, key))
                    if len(self._asked) >= 6:
                        break
        for key in [key for key in self._plots if max(abs(key[0] - px), abs(key[1] - py)) > many + 2]:
            del self._plots[key]
        now = time.perf_counter()
        moved = max(abs(x - self._anchor[0]), abs(y - self._anchor[1])) > max(6.0, speed_m * 0.1) * STEPS_PER_M
        if self._stale or ((moved or self._resettled) and now - self._gathered > 0.06):
            self._gathered = now
            self._gather(x, y, live)

    def _gather(self, x: int, y: int, live: Container[Key]) -> None:
        self._stale, self._resettled, self._anchor, self._count = False, False, (x, y), 0
        if not self._plots:
            return
        all_of = np.concatenate([rows for rows, _ in self._plots.values()])
        dx, dy = (all_of[:, 0] - x) / STEPS_PER_M, (all_of[:, 1] - y) / STEPS_PER_M
        plot = np.repeat(np.arange(len(self._plots), dtype=np.int64), [len(rows) for rows, _ in self._plots.values()])
        far = np.hypot(dx, dy)
        seen = (all_of[:, 6] > 0) & (far < np.where(all_of[:, 5] > 0, FAR_M, SMALL_M))
        level = _land_under(all_of, live)
        seen &= level < np.where(all_of[:, 5] > 0, LAND_LEVELS, 1)
        all_of, dx, dy, far, level, plot = all_of[seen], dx[seen], dy[seen], far[seen], level[seen], plot[seen]
        foot = np.choose(level, [all_of[:, 2], *(all_of[:, _STANDS + each] for each in range(1, LAND_LEVELS))])
        self._shade(all_of[far < SHADE_M / 2 + 12], x, y)
        hangs = all_of[all_of[:, 3] // SHAPES == _LANTERN]
        self.lanterns = [(int(row[0]), int(row[1]), int(row[2]) + 9 * STEPS_PER_M // 5) for row in hangs]
        part = all_of[:, 3] * 3 + (far > NEAR_M) + (far > MIDDLE_M)
        order = np.argsort(part, kind="stable")
        # The height is kept in whole steps from a round number, so that a float can hold it.
        self._base = int(foot[0]) if len(all_of) else 0
        place = np.column_stack([dx, dy, (foot - self._base) / STEPS_PER_M])
        spots = np.column_stack([place, all_of[:, 4]])[order].astype(np.float32)
        kinds, first, many = np.unique(part[order], return_index=True, return_counts=True)
        orders = np.column_stack([self._part[kinds, 1], many, self._part[kinds, 0], first])
        if self._spots.size < spots.nbytes:
            self._spots.release()
            self._spots = self._ctx.buffer(reserve=spots.nbytes * 2, dynamic=True)
            self._vao.release()
            self._vao = self._arrange()
        if len(spots):
            self._vao.orders(orders)
            begins = np.flatnonzero(np.diff(plot, prepend=-1)).astype(np.intp)  # they still stand plot by plot
            low, high = np.minimum.reduceat(place, begins), np.maximum.reduceat(place, begins)
            self._balls = (low + high) / 2, np.linalg.norm(high - low, axis=1) / 2 + np.maximum.reduceat(self._reach[part], begins)
            self._rows, self._first = spots, first
            self._which, self._plot = np.repeat(np.arange(len(kinds), dtype=np.int64), many), np.cumsum(np.diff(plot, prepend=plot[0]) > 0, dtype=np.int64)[order]
            self._seen = np.zeros(0, dtype=np.bool_)  # it has been told nothing of these yet
            self._sight.forget()
        self._count = len(orders)

    def _turn(self, seen: npt.NDArray[np.bool_]) -> None:
        """Tell the card what stands on the plots in sight. Each shape keeps its place among the rows, and has those to be drawn first."""
        if np.array_equal(seen, self._seen):
            return
        kept = seen[self._plot]
        rows, which = self._rows[kept], self._which[kept]
        many = np.bincount(which, minlength=len(self._first))
        if len(rows):
            page = self._rows.copy()
            page[(self._first - np.cumsum(many) + many)[which] + np.arange(len(rows), dtype=np.int64)] = rows
            self._spots.write(page.tobytes())
        self._seen, self._many = seen, many.tolist()

    def _stamp(self, kind: int, n: int, turn: int) -> tuple[int, int, npt.NDArray[np.uint8]]:
        """The shade under a shape, seen from the sun, which stands high in the south-west: dark by the bushel."""
        key = kind, n, turn
        if key not in self._stamps:
            shape = shapes(KINDS[kind].name)[n]
            patches: list[tuple[int, int, int, int]] = []
            for x, y, z, half, _ in shape.leaves:
                x, y = ((x, y), (-y, x), (-x, -y), (y, -x))[turn]
                x, y = x + z // 3, y + z // 3
                patches.append(tuple(at * 2 // shape.cells for at in (x - half, y - half, x + half, y + half)))  # type: ignore[arg-type]
            low_x, low_y = min(p[0] for p in patches), min(p[1] for p in patches)
            page = np.zeros((max(p[3] for p in patches) - low_y + 1, max(p[2] for p in patches) - low_x + 1), dtype=np.int64)
            for x0, y0, x1, y1 in patches:
                page[y0 - low_y : y1 - low_y + 1, x0 - low_x : x1 - low_x + 1] += 60
            self._stamps[key] = low_x, low_y, np.minimum(110 + page, 215).astype(np.uint8) * (page > 0)
        return self._stamps[key]

    def _shade(self, plants: npt.NDArray[np.int64], x: int, y: int) -> None:
        half = SHADE_SIDE // 2
        corner_x, corner_y = (x >> 9) - half, (y >> 9) - half  # in halves of a metre
        page = np.zeros((SHADE_SIDE + 128, SHADE_SIDE + 128), dtype=np.uint8)
        for px, py, _, shape, turn, tree in plants[:, :6].tolist():
            kind, n = divmod(shape, SHAPES)
            if not tree or KINDS[kind].name == "cactus":
                continue
            left, below, stamp = self._stamp(kind, n, turn)
            i, j = (py >> 9) - corner_y + below + 64, (px >> 9) - corner_x + left + 64
            if 0 <= i < SHADE_SIDE + 128 - stamp.shape[0] and 0 <= j < SHADE_SIDE + 128 - stamp.shape[1]:
                spot = page[i : i + stamp.shape[0], j : j + stamp.shape[1]]
                np.maximum(spot, stamp, out=spot)
        self.shade.write(page[64:-64, 64:-64].tobytes())
        self._shade_from = corner_x << 9, corner_y << 9

    def shade_corner(self, x: int, y: int) -> tuple[float, float, float]:
        """Where the map of shade begins, from the camera, and whether there is one."""
        if not self._count:
            return 0.0, 0.0, 0.0
        return (self._shade_from[0] - x) / STEPS_PER_M, (self._shade_from[1] - y) / STEPS_PER_M, 1.0

    def dress(self) -> None:
        """Have the pictures ready, for what grows and for what is built."""
        self.texture.use(5)
        self.forms.use(7)
        self.program["deep"] = self.deep and "relief" not in self._ctx.how.without

    def draw(self, target: gl.Framebuffer, eye: tuple[int, int, int], yaw: float, pitch: float, clock: float, lantern: float,
             lights: list[Light]) -> None:
        if not self._count:
            return
        shift = tuple((a - b) / STEPS_PER_M for a, b in zip((*self._anchor, self._base), eye, strict=True))
        if self._sight.stale(eye, yaw, pitch, target.size, self.spares):
            middle, reach = self._balls
            self._turn(in_sight(middle + np.array(shift), reach, yaw, pitch, target.size) if self.spares else np.ones(len(reach), dtype=np.bool_))
        program = self.program
        aim(program, target, *eye, yaw, pitch)
        shine((program,), lights, [])
        program["canopy_at"] = 0.0, 0.0, 0.0  # leaves have shade of their own
        program["shift"] = shift
        program["time"], program["lantern"], program["far"] = clock, lantern, FAR_M
        self.dress()
        self._ctx.enable(gl.DEPTH_TEST)
        self._ctx.disable(gl.CULL_FACE | gl.BLEND)
        self._vao.draw_each(self._many)
