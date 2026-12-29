"""Caves: scattered points under the ground, joined by hash and by volume.

One point may lie in each cell of a 96 m lattice. It gets a volume from its hash, and
lives only where caves may be:

    in mountains, or in the edge of a ravine, above the sea, and nowhere else

Points near each other join up when their hash says so and their volumes together are
large enough to reach. The way between them is a fractal: halved six times, and shoved
aside a little less each time. Some points also find the lowest ground in reach and
break out there, which makes a mouth you can walk into.

Where there is rock enough overhead, some points are singular. Beside them a great hollow
opens, and that breaks: smaller hollows out of its sides, smaller ones out of those, three
times over. Each begins inside the one it broke from, so a cavern is always a single space.
Where a piece may not be, nothing that would have come out of it is there either.

A cave is nothing but removals, the same balls that digging makes, so cells, walls,
shade and collision need know nothing about it. It is a pure function of the seed:
nothing is stored, nothing is sent, and a client and a server have the same caves.

They are worked out a patch at a time, and one takes a moment. Whoever stands, digs or judges asks and waits for it. Whoever only draws asks `known` first.
That has them worked out by a job if they are not, and what hangs on them is drawn a little later.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from functools import lru_cache, partial
from typing import Final

import numpy as np
import numpy.typing as npt

from . import terrain
from .mines import Cube, Lode, Prop, dig
from .cells import CELL, CHUNK, CHUNK_BITS, Bools, Chunk, Removal
from .kept import Kept
from .noise import ONE, lattice
from .planet import apart
from .ring import FACE_QUADS, I64, QUAD_BITS, STEPS_PER_M
from .runner import BROWSER, Runner, job

type Column = tuple[int, int]
type At = tuple[int, int]  # where a patch lies, counted in patches

M: Final = STEPS_PER_M
LATTICE: Final = 24  # quads between points: 96 m
PATCH: Final = 10  # points along a patch, which is worked out in one go
CELL8: Final = 13  # bits of a cube of 8 m, as in plants.py
GRAIN: Final = 2  # quads between the places the land is read
_READ: Final = LATTICE // GRAIN  # readings to a cell
_MARGIN: Final = 32  # readings beyond a patch, so its neighbours come out the same
_CELLS: Final = FACE_QUADS // LATTICE  # points across a face
_PATCHES: Final = _CELLS // PATCH
_KEPT: Final = 256  # patches that are remembered
_SOUGHT: Final = 4  # and that are worked out aside at once, for whoever draws
_PATIENCE: Final = 20  # pictures after which one that nobody has asked for again is not wanted any more
_PORTION: Final = 2048  # readings at once: 16 KB. For any larger array all threads wait at one lock on Windows

EDGE: Final = 10  # readings from a ravine's bed that still count as its edge: 80 m
FOOT: Final = 2  # readings into the bed that do too: 16 m
BED: Final = 4 * ONE // 5  # more ravine than this is the bed itself
MOUTH: Final = 9  # readings a mouth may be away: 72 m
DRY: Final = 2 * M  # every cave floor stays this far above the sea
COVER: Final = 4 * M  # ground left standing over a way
WALL: Final = 7 * M  # how far the ground must rise in the first third of the way in
SMALL, LARGE = 7 * M // 2, 8 * M  # a point's size: the cave that opens round it
REACH: Final = 9 * M  # sizes that must add up to this for two points to join
JOINED: Final = 200  # of 256 pairs that could join, how many do
OPEN: Final = 150  # of 256 points that could break out, how many do
_HALVINGS: Final = 6

SINGULAR: Final = 110  # of 256 points with the rock for it, how many open into a cavern
HOLLOW: Final = (12 * M, 21 * M)  # the size of its first hollow
GREAT: Final = 11 * M  # and how much more it is inside a giant
BREAKS: Final = (5, 4, 3)  # how many come out of each hollow, each time over

_WAYS: Final = ((1, 0), (0, 1), (1, 1), (1, -1))  # each pair is looked at once
_COMPASS: Final = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))


@dataclass(frozen=True, slots=True)
class Patch:
    """Every ball that belongs to one patch's points. They reach a cell beyond it."""

    x: I64
    y: I64
    z: I64
    radius: I64
    mouths: I64  # (n, 3) where ways come out
    props: tuple[Prop, ...] = ()  # what miners left behind: see mines.py
    lodes: dict[Cube, Lode] = field(default_factory=dict[Cube, Lode])  # and what they had not dug out yet
    adit: tuple[int, int, int] | None = None  # the way into the mine


def _grown(where: Bools, by: int) -> Bools:
    """Everywhere within `by` readings of a marked one."""
    out = where
    for axis in (0, 1):
        total = np.cumsum(np.pad(out.astype(np.int64), [(by + 1, by) if a == axis else (0, 0) for a in (0, 1)]), axis)
        size = out.shape[axis]
        out = np.take(total, range(2 * by + 1, size + 2 * by + 1), axis) > np.take(total, range(size), axis)
    return out


def _way(seed: int, salt: int, key: tuple[I64, I64], start: I64, end: I64, sway: tuple[int, int]) -> I64:
    """Points along a fractal way for many pairs at once, as (pairs, points, 3).

    `sway` is how far the middle may be shoved, sideways and up, in 256ths of the length.
    """
    count = 1 << _HALVINGS
    at = np.zeros((len(start), count + 1, 3), dtype=np.int64)
    at[:, 0], at[:, -1] = start, end
    length = np.abs(end - start)[:, :2].max(axis=1)
    step = count
    while step > 1:
        half = step // 2
        middles = np.arange(half, count, step)
        luck = lattice(seed, salt, key[0][:, None], key[1][:, None] * 256 + middles).view(np.int64)
        for axis in range(3):
            shove = ((luck >> 9 * axis & 0xFF) - 128) * length[:, None] * sway[axis == 2] // (128 * 256)
            at[:, middles, axis] = (at[:, middles - half, axis] + at[:, middles + half, axis]) // 2 + shove * step // count
        step = half
    return at


def _land(seed: int, x: I64, y: I64, wet: bool = True) -> terrain.Land:
    """The land of a whole patch. With every core at work this way takes a third as long."""
    if BROWSER:  # nobody there to wait for
        return terrain.grow(seed, x, y, wet=wet)
    east, north = x.ravel(), y.ravel()
    some = [terrain.grow(seed, east[n : n + _PORTION], north[n : n + _PORTION], wet=wet) for n in range(0, x.size, _PORTION)]
    return terrain.shaped(terrain.Land(*(np.concatenate([getattr(one, part.name) for one in some]) for part in fields(terrain.Land))), x.shape)


@lru_cache(maxsize=1 << 14)
def _patches(column: Column, spare: int = 0) -> tuple[At, ...]:
    """Every patch whose balls may touch a column, or anything so many steps beside it."""
    cell = LATTICE << QUAD_BITS
    near = [sorted({p for d in (-cell - spare, 0, cell + spare) if (p := ((c << CHUNK_BITS) + CHUNK // 2 + d) // (cell * PATCH)) % (2 * _PATCHES) < _PATCHES}) for c in column]
    return tuple((px, py) for px in near[0] for py in near[1])


@lru_cache(maxsize=2)
def those_of(seed: int) -> "Caves":
    return Caves(seed)


class Caves:
    """The caves of one seed. Safe to ask from any thread, but for `known` and `hear`: those are for the one that draws.

    `aside` runs the jobs that work them out ahead for it. Leave it out where nobody draws: then all of them are as good as known, and whoever asks waits.
    """

    def __init__(self, seed: int, aside: "Runner[Find] | None" = None) -> None:
        self._seed = seed
        self._aside = aside
        self._patches: Kept[At, Patch | None] = Kept(lambda at: self._patch(*at), _KEPT)
        self._sought: dict[At, int] = {}  # which jobs are to find, and the picture that last asked for each
        self._picture = 0
        self.column: Callable[[Column], dict[int, tuple[Removal, ...]]] = lru_cache(maxsize=1 << 15)(self._column)

    def __reduce__(self) -> "tuple[Callable[[int], Caves], tuple[int]]":
        """Sent to somebody who works elsewhere, it is the ones they have already."""
        return those_of, (self._seed,)

    def patch(self, px: int, py: int) -> Patch | None:
        """All that belongs to one patch, at once. If somebody is at it already we wait for theirs, which comes sooner than one of our own."""
        return self._patches((px, py))

    @property
    def drawn(self) -> bool:
        """Is there somebody who draws, and has things worked out ahead of that?"""
        return self._aside is not None

    def known(self, column: Column) -> bool:
        """May one ask about this column, and those beside it, without waiting? If not, that is seen to: ask again in the next picture."""
        if self._aside is None:
            return True
        lacking = self._patches.lacking(_patches(column, CHUNK * 3 // 2))
        for at in lacking:
            fresh = at not in self._sought
            if fresh and len(self._sought) >= _SOUGHT:
                continue
            self._sought[at] = self._picture  # before the job is begun, for that looks whether it is still sought
            if fresh:
                self._aside.submit(partial(_find, self, at), partial(self._sought.__contains__, at))
        return not lacking

    def hear(self) -> None:
        """Once in every picture: take in what the jobs have found, and forget what nobody asks for any more."""
        if self._aside is None:
            return
        for at, found in self._aside.drain():
            self._patches.put(at, found)  # in a browser it was found by somebody who shares nothing with us
            self._sought.pop(at, None)
        self._picture += 1
        for at in [at for at, asked in self._sought.items() if self._picture - asked > _PATIENCE]:
            del self._sought[at]

    def _patch(self, px: int, py: int) -> Patch | None:
        seed = self._seed
        corner = np.array([px, py]) * PATCH * LATTICE  # quads
        along = np.arange(-_MARGIN, PATCH * _READ + _MARGIN + 1, dtype=np.int64) * GRAIN
        # A look from afar first. Most of the world has nothing to offer.
        rough = np.meshgrid(*(c + along[::4] for c in corner), indexing="ij")
        far = _land(seed, rough[0], rough[1], wet=False)
        if not ((far.mountain > ONE // 4) | (far.ravine > ONE // 4)).any():
            return None
        fine = np.meshgrid(*(c + along for c in corner), indexing="ij")
        land = _land(seed, fine[0], fine[1])
        height = land.height
        bed = land.ravine > BED
        # The edge of a ravine is its walls, and the foot of them where they meet the bed.
        edge = _grown(bed, EDGE) & _grown(~bed, FOOT)
        allowed = ((land.mountain > ONE // 2) | edge) & (height > DRY)

        # The points of this patch, and one cell more all round for them to join.
        cells = np.arange(-1, PATCH + 1, dtype=np.int64)
        i, j = (a.ravel() for a in np.meshgrid(cells, cells, indexing="ij"))
        key = px * PATCH + i, py * PATCH + j
        # Caves keep clear of the planet's edges, so no way ever has to turn a corner in it.
        clear = [(k % (2 * _CELLS) > 0) & (k % (2 * _CELLS) < _CELLS - 1) for k in key]
        luck = lattice(seed, 60, *key).view(np.int64)
        a = _MARGIN + i * _READ + 3 + (luck & 0xFF) * 7 // 256  # the middle half of the cell
        b = _MARGIN + j * _READ + 3 + (luck >> 8 & 0xFF) * 7 // 256
        size = SMALL + (luck >> 16 & 0xFF) * (LARGE - SMALL) // 256

        # The lowest ground in reach is where a way could come out.
        rings = [(dx * r, dy * r) for r in (MOUTH // 2, MOUTH) for dx, dy in _COMPASS]
        around_it = np.stack([height[a + dx, b + dy] for dx, dy in rings])
        lowest = around_it.argmin(axis=0)
        low = np.maximum(around_it.min(axis=0), DRY)
        roof = height[a, b] - size - COVER
        floor = low + size * 3 // 4  # the middle of a cave standing level with that ground
        real = allowed[a, b] & (roof > floor) & clear[0] & clear[1]
        # A mouth wants a wall to open in. On gentle ground it would be a trench, not a cave.
        thirds = np.array(rings)[lowest] * 2 // 3
        steep = height[a + thirds[:, 0], b + thirds[:, 1]] > low + WALL
        opens = real & steep & ((luck >> 24 & 0xFF) < OPEN)
        depth = np.where(opens, floor, floor + (luck >> 32 & 0xFF) * np.minimum(roof - floor, 30 * M) // 256)
        place = np.stack([(a - _MARGIN) * GRAIN << QUAD_BITS, (b - _MARGIN) * GRAIN << QUAD_BITS, depth], axis=-1)

        def ground(x: I64, y: I64, of: npt.NDArray[np.int64]) -> I64:
            """The lowest of the four readings around a place."""
            u, v = (np.clip((at >> QUAD_BITS) // GRAIN + _MARGIN, 0, len(along) - 2) for at in (x, y))
            out: I64 = np.minimum(np.minimum(of[u, v], of[u + 1, v]), np.minimum(of[u, v + 1], of[u + 1, v + 1]))
            return out

        cell = LATTICE << QUAD_BITS

        def lawful(ball: I64) -> Bools:
            """May this ball be here? The rule holds for every one, not only for the points."""
            u, v = (np.clip((ball[..., axis] + (GRAIN << QUAD_BITS - 1)) // (GRAIN << QUAD_BITS) + _MARGIN,
                            0, len(along) - 1) for axis in (0, 1))
            wide = ball[..., 3, None]
            inside = ((ball[..., :2] > wide - cell) & (ball[..., :2] < (PATCH + 1) * cell - wide)).all(axis=-1)
            aloft = ball[..., 2] > height[u, v]  # a mouth steps out into the air
            out: Bools = inside & (allowed[u, v] | aloft) & (ball[..., 2] - ball[..., 3] >= np.maximum(DRY, land.water[u, v] + M))
            return out

        balls: list[I64] = []  # (n, 4): place and radius
        mine = (i >= 0) & (i < PATCH) & (j >= 0) & (j < PATCH)
        across = PATCH + 2
        for turn, (dx, dy) in enumerate(_WAYS):
            one = np.flatnonzero(mine & real)
            two = one + dx * across + dy
            gap = np.abs(place[one] - place[two])
            joined = real[two] & (size[one] + size[two] > REACH) & (gap[:, 2] * 2 < gap[:, :2].max(axis=1))
            joined &= (luck[one] >> 40 + 4 * turn & 0xFF) < JOINED
            one, two = one[joined], two[joined]
            if not len(one):
                continue
            way = _way(seed, 61 + turn, (key[0][one], key[1][one]), place[one], place[two], (70, 16))
            part = np.arange(way.shape[1], dtype=np.int64)
            swell = lattice(seed, 66 + turn, key[0][one][:, None], key[1][one][:, None] * 256 + part // 5).view(np.int64)
            wide = (size[one] + size[two])[:, None] // 6 + (swell & 0xFF) * M // 220
            # Pass under gullies instead of breaking into them.
            way[..., 2] = np.minimum(way[..., 2], ground(way[..., 0], way[..., 1], height) - wide - COVER)
            tunnel = np.concatenate([way, wide[..., None]], axis=-1)
            balls.append(tunnel[lawful(tunnel).all(axis=1)].reshape(-1, 4))  # whole, or not at all

        at = np.flatnonzero(mine & real)
        if len(at):
            # The room itself: a ball, and three more budding out of it.
            rooms = [np.column_stack([place[at], size[at]])]
            for bud in range(3):
                shape = lattice(seed, 70 + bud, key[0][at], key[1][at]).view(np.int64)
                off = np.stack([((shape >> 9 * axis & 0xFF) - 128) * size[at] // 128 for axis in range(3)], axis=-1)
                off[:, 2] //= 3
                rooms.append(np.column_stack([place[at] + off, size[at] * (110 + (shape >> 32 & 63)) // 256]))
            room = np.concatenate(rooms)
            balls.append(room[lawful(room)])

        balls.append(self._caverns(key, place, np.flatnonzero(mine & real), height, height[a, b], lawful))

        at = np.flatnonzero(mine & opens)
        mouths = np.zeros((0, 3), dtype=np.int64)
        if len(at):
            wide = np.maximum(size[at] * 2 // 5, 9 * M // 4)
            out = np.array(rings)[lowest[at]] * GRAIN << QUAD_BITS
            mouths = place[at] + np.column_stack([out, np.zeros(len(at), dtype=np.int64)])
            mouths[:, 2] = low[at] + wide * 3 // 4
            way = _way(seed, 75, (key[0][at], key[1][at]), place[at], mouths, (36, 6))
            tunnel = np.concatenate([way, np.repeat(wide[:, None, None], way.shape[1], axis=1)], axis=-1)
            whole = lawful(tunnel).all(axis=1)
            balls.append(tunnel[whole].reshape(-1, 4))
            mouths = mouths[whole]

        mine_ = dig(seed, px, py, height, allowed, GRAIN << QUAD_BITS, _MARGIN) if (land.mountain > ONE // 2).any() and terrain.under_a_giant(
            seed, int(corner[0]) + LATTICE * PATCH // 2, int(corner[1]) + LATTICE * PATCH // 2) else None
        if mine_ is not None:
            balls.append(mine_.balls[lawful(mine_.balls)])

        every = np.concatenate(balls) if balls else np.zeros((0, 4), dtype=np.int64)
        if not len(every):
            return None
        x, y = (every[:, axis] + (int(corner[axis]) << QUAD_BITS) for axis in (0, 1))
        mouths[:, :2] = mouths[:, :2] + (corner << QUAD_BITS)
        if mine_ is None:
            return Patch(x, y, every[:, 2], every[:, 3], mouths)
        cx, cy = (int(at) << QUAD_BITS for at in corner)
        lodes = {((cx + lx) >> CELL8, (cy + ly) >> CELL8, lz >> CELL8): (cx + lx, cy + ly, lz, way) for lx, ly, lz, way in mine_.lodes}
        props = tuple(Prop(cx + p.x, cy + p.y, p.z, p.kind, p.turn) for p in mine_.props)
        return Patch(x, y, every[:, 2], every[:, 3], mouths, props, lodes, (cx + mine_.adit[0], cy + mine_.adit[1], mine_.adit[2]))

    def _caverns(self, key: tuple[I64, I64], place: I64, at: I64, height: I64, over: I64,
                 lawful: Callable[[I64], Bools]) -> I64:
        """Every hollow of the caverns beside these points, as (n, 4)."""
        luck = lattice(self._seed, 80, key[0][at], key[1][at]).view(np.int64)
        least, most = HOLLOW
        size = least + (luck & 0xFF) * (most - least) // 256 + GREAT * (over[at] > terrain.ORDINARY_M * M)
        good = (luck >> 8 & 0xFF) < SINGULAR
        at, luck, size = at[good], luck[good], size[good]
        # To one side of the point and above it, so that the ways which end there come in by the floor.
        off = np.stack([((luck >> 16 & 0xFF) - 128) * size // 300, ((luck >> 24 & 0xFF) - 128) * size // 300, size // 2], axis=-1)
        hollow = np.column_stack([place[at] + off, size])
        name = np.column_stack([key[0][at], key[1][at] * 1024])  # what its luck is drawn by
        floor = hollow[:, 2] - size * 7 // 8

        def covered(ball: I64) -> Bools:
            """Is there rock over all of it?"""
            out = np.ones(len(ball), dtype=np.bool_)
            for dx, dy in ((0, 0), *_COMPASS):
                u, v = (np.clip((ball[:, axis] + step * ball[:, 3]) // (GRAIN << QUAD_BITS) + _MARGIN, 0, len(height) - 1)
                        for axis, step in ((0, dx), (1, dy)))
                out &= height[u, v] > ball[:, 2] + (ball[:, 3] // 2 if dx or dy else ball[:, 3]) + COVER
            return out

        found = [np.zeros((0, 4), dtype=np.int64)]
        for turn in range(len(BREAKS) + 1):
            real = lawful(hollow) & covered(hollow)
            hollow, name, floor = hollow[real], name[real], floor[real]
            found.append(hollow)
            if turn == len(BREAKS) or not len(hollow):
                break
            many = BREAKS[turn]
            parent, name, floor = np.repeat(hollow, many, axis=0), np.repeat(name, many, axis=0), np.repeat(floor, many)
            name[:, 1] = name[:, 1] + (np.tile(np.arange(many), len(hollow)) + 1) * (1, 6, 30)[turn]
            luck = lattice(self._seed, 81 + turn, name[:, 0], name[:, 1]).view(np.int64)
            way = np.stack([(luck >> 9 * axis & 0xFF) * 2 - 255 for axis in range(3)], axis=-1)  # odd, so never nowhere
            way[:, 2] = way[:, 2] * 5 // 8  # wider than they are tall
            long = np.sqrt((way * way).sum(axis=1).astype(np.float64)).astype(np.int64)
            far = parent[:, 3] * (200 + (luck >> 27 & 0x1F)) // 256
            hollow = np.column_stack([parent[:, :3] + way * (far // long)[:, None],
                                      parent[:, 3] * (118 + (luck >> 32 & 0x3F)) // 256])
            # Broken ground, but one floor to it: nothing breaks out far below the rest. It is lifted no
            # farther than leaves its middle inside the hollow it came from.
            hollow[:, 2] = np.maximum(hollow[:, 2], np.minimum(floor + hollow[:, 3] * 3 // 4, parent[:, 2]))
        return np.concatenate(found)

    def _column(self, column: Column) -> dict[int, tuple[Removal, ...]]:
        """The balls that touch each 16 m chunk of a column, by the chunk's height."""
        middle = [(c << CHUNK_BITS) + CHUNK // 2 for c in column]
        found: dict[int, list[Removal]] = {}
        for px, py in _patches(column):
            patch = self.patch(px, py)
            if patch is None:
                continue
            reach = patch.radius + CELL + CHUNK // 2
            off = [np.abs(at - m) for at, m in zip((patch.x, patch.y), middle, strict=True)]
            for n in np.flatnonzero((off[0] <= reach) & (off[1] <= reach)).tolist():
                ball = Removal(int(patch.x[n]), int(patch.y[n]), int(patch.z[n]), int(patch.radius[n]))
                tall = ball.radius + CELL
                for cz in range((ball.z - tall) >> CHUNK_BITS, ((ball.z + tall) >> CHUNK_BITS) + 1):
                    found.setdefault(cz, []).append(ball)
        return {cz: tuple(balls) for cz, balls in found.items()}

    def at(self, chunk: Chunk) -> tuple[Removal, ...]:
        return self.column(chunk[:2]).get(chunk[2], ())

    def _under(self, x: int, y: int) -> Patch | None:
        wide = LATTICE * PATCH
        px, py = (x >> QUAD_BITS) // wide, (y >> QUAD_BITS) // wide
        return self.patch(px, py) if px % (2 * _PATCHES) < _PATCHES and 0 <= py < _PATCHES else None

    def lode(self, cube: Cube) -> Lode | None:
        """Where miners laid a vein bare, in this cube of 8 m."""
        patch = self._under(cube[0] << CELL8, cube[1] << CELL8)
        return patch.lodes.get(cube) if patch else None

    def props(self, x: int, y: int, wide: int) -> list[Prop]:
        """What miners left in this square."""
        found: list[Prop] = []
        seen: set[int] = set()
        for at_x, at_y in ((x, y), (x + wide - 1, y), (x, y + wide - 1), (x + wide - 1, y + wide - 1)):
            patch = self._under(at_x, at_y)
            if patch is not None and id(patch) not in seen:
                seen.add(id(patch))
                found += [prop for prop in patch.props if x <= prop.x < x + wide and y <= prop.y < y + wide]
        return found

    def nearest_mine(self, x: int, y: int) -> tuple[int, int, int] | None:
        """The way into the nearest one, in steps. They are all in giants."""
        wide = LATTICE * PATCH
        by = x >> QUAD_BITS, y >> QUAD_BITS
        for giant in sorted(terrain.giants(self._seed, *by, 8_000_000), key=lambda each: math.dist((each.x, each.y), by))[:4]:
            for ring in range(0, 40):  # inward from its foot, on the side we come from
                turn = math.atan2(by[1] - giant.y, by[0] - giant.x)
                for off in (0, 1, -1, 2, -2, 3, -3):
                    far = giant.wide * (1 - ring / 40)
                    at = giant.x + round(math.cos(turn + off * 0.03) * far), giant.y + round(math.sin(turn + off * 0.03) * far)
                    patch = self._under(at[0] // wide * wide << QUAD_BITS, at[1] // wide * wide << QUAD_BITS)
                    if patch is not None and patch.adit is not None:
                        return patch.adit
        return None

    def nearest_cavern(self, x: int, y: int) -> tuple[int, int, int] | None:
        """The middle of the nearest great hollow, looking around the nearest mouth."""
        mouth = self.nearest_mouth(x, y)
        if mouth is None:
            return None
        wide = LATTICE * PATCH
        px, py = (at >> QUAD_BITS for at in mouth[:2])
        spots: list[tuple[int, int, int]] = []
        for i in range(-3, 4):
            for j in range(-3, 4):
                patch = self.patch(px // wide + i, py // wide + j)
                if patch is not None:
                    spots += [(int(patch.x[n]), int(patch.y[n]), int(patch.z[n])) for n in np.flatnonzero(patch.radius >= HOLLOW[0])]
        return min(spots, key=lambda spot: math.hypot(*apart(x, y, spot[0], spot[1])), default=None)

    def nearest_mouth(self, x: int, y: int) -> tuple[int, int, int] | None:
        """Somewhere to walk in, in steps. Looks at land up to 400 km away."""
        wide = LATTICE * PATCH
        along = np.arange(-400, 401, dtype=np.int64)
        px, py = (x >> QUAD_BITS) // wide, (y >> QUAD_BITS) // wide
        gx, gy = (g.ravel() for g in np.meshgrid(along, along))
        land = terrain.grow(self._seed, (px + gx) * wide + wide // 2, (py + gy) * wide + wide // 2, wet=False)
        good = np.flatnonzero((land.mountain > ONE // 2) | (land.ravine > ONE // 2))
        for n in good[np.argsort(gx[good] ** 2 + gy[good] ** 2, kind="stable")][:200].tolist():
            u, v = int(px + gx[n]), int(py + gy[n])
            if u % (2 * _PATCHES) >= _PATCHES or not 0 <= v < _PATCHES:
                continue  # over an edge, where this lattice does not reach
            patch = self.patch(u, v)
            if patch is not None and len(patch.mouths):
                far = [math.hypot(*apart(x, y, int(mx), int(my))) for mx, my, _ in patch.mouths]
                mx, my, mz = patch.mouths[int(np.argmin(far))].tolist()
                return mx, my, mz
        return None


type Find = tuple[At, Patch | None]


@job(urgent=True)
def _find(caves: Caves, at: At) -> Find:
    """Runs elsewhere, ahead of the land: grass, trees and cave walls all wait for it."""
    return at, caves.patch(*at)
