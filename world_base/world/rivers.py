"""Rivers: from a pool in every giant, down the lowest way there is, to the sea or to a great lake.

A face is laid out in countries of 1,856 km. All rivers of one are found together, as a pure function of the seed, and none of them gets near its border. So
a place asks one country and no more, and whoever works it out finds the same.

    net       how high the land is, every 2 km
    way       from every sea upward, always the lowest spot next: so each spot knows its way down, over the lowest gaps
    flow      what the giants give, added up where rivers meet. It says how wide and deep one is
    level     how high the water stands. It only ever falls, and is never higher than the ground beside it was. Odd, in steps, where it runs, and even where it is still
    lakes     in the hollows on the way, and at the end if no sea is near
    carving   the bed, the floor of the valley and its walls, for whatever piece of land is asked for

Where a river comes to a rise it cuts a canyon. All of it is known before anybody gets there: `country` keeps it on disk.
"""

# mypy: disable-error-code="untyped-decorator,no-any-return"
# pyright: basic

import hashlib
import heapq
import io
import math
import os
from functools import cache, lru_cache
from pathlib import Path
from threading import Lock, get_ident
from typing import Any, Final, NamedTuple
from zipfile import BadZipFile

import numpy as np
import numpy.typing as npt

from . import kernels, terrain as t
from .kernels import _compiled, _noise
from .lakes import squares_of
from .noise import ONE, key_of, lattice, perlin
from .ring import FACE_QUADS, I64, QUAD_BITS, STEPS_PER_M
from .runner import BROWSER
from .shaping import plain

type F64 = npt.NDArray[np.float64]
type I32 = npt.NDArray[np.int32]

M: Final = STEPS_PER_M
SQUARES: Final = 4  # of giants, each way
COUNTRY: Final = SQUARES * t.GIANTS  # quads
STEP: Final = 500  # quads, 2 km
SIDE: Final = COUNTRY // STEP
MARGIN: Final = 14  # spots from the border that no river comes nearer to
SHUNNED: Final = 60  # and within so many they would rather not be
SEA: Final = 100  # spots, 400 km2. What is smaller is no end for a river
COARSEST: Final = 240  # no land coarser than this has them: it is laid by the graphics card alone

# The table of a giant: how many rivers, and cubic metres a second in all of them.
MANY: Final = (2, 8)
GIVES: Final = (6_000, 400_000)
RAIN: Final = 12  # and what comes in on the way, for each spot

BENDS: Final = (900, 210)  # noise that moves all of it aside: over how many quads, and by how many at most
SHORE: Final = (260, 0.25)  # one that frays the shores of rivers and the walls of valleys, by this part of how wide they are
COAST: Final = (2600, 0.45)  # and one for great lakes
FLOOR: Final = 0.012  # how much the floor of a valley climbs, and how much its walls
WALLS: Final = 0.75
CLOSED: Final = 1200 * M  # no river cuts deeper than this, but ends where it is and makes a lake. So valleys that are closed stay closed
ROUNDS: Final = 8  # a hollow may have others in it
DEEP: Final = 100 * M  # a hollow deeper than this holds a great lake, if it is as large as this, in spots
LARGE: Final = 60
LAKE: Final = (800, 9000)  # quads from its middle to its shore
LAKE_DEEP: Final = (150, 700)  # metres
POOL: Final = 350  # quads, 1.4 km
RING: Final = 1500  # and the rivers leave it this far from its middle
LEVEE: Final = 30  # quads: over so many the bank climbs two metres. Ground that was lower than that is raised, or the water would stand over it like a wall
OUTSIDE: Final = (0.2, 1 / 400)  # on its other side it falls off like this, and the farther out the steeper: or it would reach for miles down the side of a giant
ASIDE: Final = (-1.4, -0.7, 0.0, 0.7, 1.4)  # where the ground is measured across a river, in parts of half its width
QUAD_STEPS: Final = 4 * M
FASTEST: Final = 4.0  # metres a second

GREEN: Final = 62 * ONE // 100  # how wet it is by a river at least

COLUMNS: Final = 15  # x0 y0 x1 y1, wide0 wide1, level0 level1, deep0 deep1, flow0 flow1, floor, reach, is it a lake: 1, or 0.5 for a pool, which never freezes
BIN: Final = 2000  # quads
BINS: Final = COUNTRY // BIN


type Spring = tuple[int, int, int, int, int, float, float]  # where a river leaves the pool, the middle of its giant, how much flows, which way in turns, and how far its slice goes


class Rivers(NamedTuple):
    """Of one country. Places in quads from the corner of its face, levels and depths in steps, flow in cubic metres a second."""

    rows: F64  # a piece of a river each, or a lake
    begins: I64  # of each bin, where its own begin in `which`
    which: I32


@_compiled(small=True)
def _turn(level: Any, height: Any, spot: Any) -> Any:
    """Whose turn it is: the lowest level first, and of a hollow, which has one level everywhere, the deepest. So the way through it is along its bottom."""
    return (max(int(level), 0) << 36) + (max(0xFFFF - (int(level) - int(height) >> 5), 0) << 20) + int(spot)


@_compiled()
def drained(height: Any, barred: Any, least: int, sinks: Any) -> Any:
    """Of each spot the next one on its way down, how high water would have to stand to get there, and the order they were found in: from the end of every river up.

    `sinks`: where else than in a sea they may end."""
    side = height.shape[0]
    many = side * side
    down, level = np.full(many, -2, np.int32), np.zeros(many, np.int64)
    order, count = np.empty(many, np.int32), 0
    heap = [0]
    heap.clear()
    pool, seen = np.empty(many, np.int32), np.zeros(many, np.bool_)
    for first in range(many):
        if seen[first] or height[first // side, first % side] >= 0:
            continue
        pool[0], end, at = first, 1, 0
        seen[first] = True
        while at < end:
            i, j = pool[at] // side, pool[at] % side
            at += 1
            for way in range(4):
                a, b = i + (way == 0) - (way == 1), j + (way == 2) - (way == 3)
                if 0 <= a < side and 0 <= b < side and height[a, b] < 0 and not seen[a * side + b]:
                    seen[a * side + b] = True
                    pool[end] = a * side + b
                    end += 1
        if end >= least:
            for n in range(end):
                down[pool[n]] = -1
                heap.append(_turn(0, height[pool[n] // side, pool[n] % side], pool[n]))
    for n in range(len(sinks)):
        if down[sinks[n]] == -2:
            down[sinks[n]], level[sinks[n]] = -1, height[sinks[n] // side, sinks[n] % side]
            heap.append(_turn(level[sinks[n]], level[sinks[n]], sinks[n]))
    heapq.heapify(heap)
    while heap:
        key = heapq.heappop(heap)
        here = key & (1 << 20) - 1
        high = level[here]
        order[count] = here
        count += 1
        i, j = here // side, here % side
        for a in range(max(i - 1, 0), min(i + 2, side)):
            for b in range(max(j - 1, 0), min(j + 2, side)):
                n = a * side + b
                if down[n] != -2 or barred[a, b]:
                    continue
                down[n], level[n] = here, max(high, height[a, b])
                heapq.heappush(heap, _turn(level[n], height[a, b], n))
    return down, level, order[:count]


@_compiled()
def hollows(height: Any, level: Any) -> Any:
    """Where water would stand if all of it were filled: which hollow each spot is in, or -1, and of each its lowest spot, how deep it is there, and how many spots it has."""
    side = height.shape[0]
    whose, pool = np.full(side * side, -1, np.int32), np.empty(side * side, np.int32)
    about, count = np.zeros((side * side // 2, 3), np.int64), 0
    for first in range(side * side):
        if whose[first] >= 0 or level[first] <= height[first // side, first % side]:
            continue
        pool[0], end, at, whose[first] = first, 1, 0, count
        lowest = first
        while at < end:
            here = pool[at]
            i, j = here // side, here % side
            at += 1
            if height[i, j] < height[lowest // side, lowest % side]:
                lowest = here
            for a in range(max(i - 1, 0), min(i + 2, side)):
                for b in range(max(j - 1, 0), min(j + 2, side)):
                    n = a * side + b
                    if whose[n] < 0 and level[n] == level[here] and level[n] > height[a, b]:
                        whose[n] = count
                        pool[end] = n
                        end += 1
        about[count, 0], about[count, 1], about[count, 2] = lowest, level[lowest] - height[lowest // side, lowest % side], end
        count += 1
    return whose, about[:count].copy()


@_compiled()
def gathered(down: Any, order: Any, starts: Any, gives: Any, rain: int) -> Any:
    """What flows at each spot, and which spot above it brings the most."""
    flow, main = np.zeros(len(down), np.int64), np.full(len(down), -1, np.int32)
    for n in range(len(starts)):
        if down[starts[n]] != -2:
            flow[starts[n]] += gives[n]
    for n in range(len(order) - 1, -1, -1):
        here = order[n]
        below = down[here]
        if flow[here] and below >= 0:
            if main[below] < 0 or flow[main[below]] < flow[here]:
                main[below] = here
            flow[below] += flow[here] + rain
    return flow, main


@_compiled(small=True)
def _swing(turn: float) -> Any:
    """To and fro once a turn, made of parabolas: a real sine is not the same on every machine."""
    part = (turn - np.floor(turn)) * 2
    return 4 * part * (1 - part) if part < 1 else -4 * (part - 1) * (2 - part)


@_compiled()
def smoothed(at: Any, down: Any, main: Any, turns: int) -> Any:
    """Round off the corners of the net. Where rivers meet they stay together, for it is one spot for both."""
    for _ in range(turns):
        new = at.copy()
        for n in range(len(at)):
            if down[n] >= 0 and main[n] >= 0:
                for axis in range(2):
                    new[n, axis] = (2 * at[n, axis] + at[down[n], axis] + at[main[n], axis]) / 4
        at = new
    return at


@_compiled()
def winding(at: Any, down: Any, main: Any, height: Any, size: int, turn: Any) -> Any:
    """Two sines along every river, across its way. They are widest where the land is flat."""
    far, new = np.zeros(len(at), np.float64), at.copy()
    for n in range(len(at) - 1, -1, -1):
        if down[n] >= 0:
            far[n] = far[down[n]] + 1.0
            if main[n] >= 0:
                dx, dy = at[down[n], 0] - at[main[n], 0], at[down[n], 1] - at[main[n], 1]
                long = np.sqrt(dx * dx + dy * dy)
                if long > 0:
                    flat = 1.0 / (1.0 + abs(height[main[n]] - height[down[n]]) / (150.0 * M))
                    by = (_swing(far[n] / 13.0 + turn[0]) * 1.5 + _swing(far[n] / 5.7 + turn[1]) * 0.5) * flat * size * min(far[n] / 8.0, 1.0)
                    new[n, 0], new[n, 1] = at[n, 0] - dy / long * by, at[n, 1] + dx / long * by
    return new


@_compiled()
def turning(at: Any, down: Any, main: Any) -> Any:
    """Where a river really passes, if it is not to have a corner at each spot: see `curved`."""
    new = at.copy()
    for n in range(len(at)):
        if down[n] >= 0 and main[n] >= 0:
            for axis in range(2):
                new[n, axis] = at[n, axis] / 2 + (at[main[n], axis] + at[down[n], axis]) / 4
    return new


@_compiled()
def curved(rows: Any, at: Any, down: Any, main: Any) -> Any:
    """The same pieces, from the middle of one bend to the middle of the next. A bend is a parabola from halfway to the last spot to halfway to the next one, and two
    lines on either side of its middle are close enough to that. What comes in from aside runs to the middle of the bend."""
    out, count = np.empty((4 * len(rows), COLUMNS), np.float64), 0
    for n in range(len(rows)):
        d = down[n]
        if d < 0:
            continue
        x, y = np.empty(5, np.float64), np.empty(5, np.float64)
        for point in range(5):
            s = point / 4 * 2  # 0 at the middle of our bend, 1 halfway, 2 at the middle of the next
            a, b, c, p = (main[n], n, d, 0.5 + s / 2) if s <= 1 else (n, d, down[d], s / 2 - 0.5)
            if a >= 0 and c >= 0 and main[b] == a:
                u, v, w = (1 - p) * (1 - p), 2 * p * (1 - p), p * p
                x[point] = u * (at[a, 0] + at[b, 0]) / 2 + v * at[b, 0] + w * (at[b, 0] + at[c, 0]) / 2
                y[point] = u * (at[a, 1] + at[b, 1]) / 2 + v * at[b, 1] + w * (at[b, 1] + at[c, 1]) / 2
            else:  # no bend here. Straight to where the other one has its middle, if it has one
                hx, hy, ex, ey = (at[n, 0] + at[d, 0]) / 2, (at[n, 1] + at[d, 1]) / 2, at[b, 0], at[b, 1]
                if s > 1 and down[d] >= 0 and main[d] >= 0:
                    ex, ey = at[d, 0] / 2 + (at[main[d], 0] + at[down[d], 0]) / 4, at[d, 1] / 2 + (at[main[d], 1] + at[down[d], 1]) / 4
                far = abs(s - 1)
                x[point], y[point] = hx + (ex - hx) * far, hy + (ey - hy) * far
        for point in range(4):
            out[count] = rows[n]
            out[count, 0], out[count, 1], out[count, 2], out[count, 3] = x[point], y[point], x[point + 1], y[point + 1]
            for k in range(4, 12, 2):
                out[count, k], out[count, k + 1] = rows[n, k] + (rows[n, k + 1] - rows[n, k]) * (point / 4), rows[n, k] + (rows[n, k + 1] - rows[n, k]) * ((point + 1) / 4)
            count += 1
    return out[:count].copy()


@_compiled()
def levelled(down: Any, ground: Any, over: Any, lake: Any, ends: Any) -> Any:
    """How high the water stands at each spot of the rivers, which come from the top down. `over`: how far a straight line from a spot to the next would be over the ground.
    `lake`: the one it lies in, or -1. `ends`: whether the sea is there."""
    many = len(down)
    level = np.empty(many, np.float64)
    for n in range(many):
        level[n] = ground[n] - over[n]
    for n in range(many):
        if down[n] >= 0:
            level[down[n]] = min(level[down[n]], ground[down[n]] - over[n])
    lowest = np.full(int(lake.max()) + 1 if many else 0, 1e18)
    for turn in range(2):
        for n in range(many):
            level[n] = 0.0 if ends[n] else max(level[n], 2.0)  # never quite the sea's, and so one can tell them apart
            if lake[n] >= 0:
                lowest[lake[n]] = min(lowest[lake[n]], level[n])
                if turn:
                    level[n] = lowest[lake[n]]
            if down[n] >= 0:
                level[down[n]] = min(level[down[n]], level[n])
    return level, lowest


@_compiled()
def binned(rows: Any, left: int, below: int, size: int, bins: int, more: int) -> Any:
    """Which pieces may reach into each square."""
    begins, which = np.zeros(bins * bins + 1, np.int64), np.empty(0, np.int32)
    for turn in range(2):
        for n in range(len(rows)):
            far = max(rows[n, 4], rows[n, 5]) * 1.5 + COARSEST + rows[n, 13] + more
            i0, i1 = int((min(rows[n, 0], rows[n, 2]) - far - left) // size), int((max(rows[n, 0], rows[n, 2]) + far - left) // size)
            j0, j1 = int((min(rows[n, 1], rows[n, 3]) - far - below) // size), int((max(rows[n, 1], rows[n, 3]) + far - below) // size)
            for i in range(max(i0, 0), min(i1 + 1, bins)):
                for j in range(max(j0, 0), min(j1 + 1, bins)):
                    at = i * bins + j
                    if turn:
                        which[begins[at]] = n
                    begins[at] += 1
        if turn:
            for at in range(bins * bins, 0, -1):  # each has moved on to where the next begins
                begins[at] = begins[at - 1]
            begins[0] = 0
        else:
            total = 0
            for at in range(bins * bins + 1):
                begins[at], total = total, total + begins[at]
            which = np.empty(total, np.int32)
    return begins, which


def _far(x: Any, y: Any) -> Any:
    """How long that is. `hypot` is not the same on every machine, and neither are sine and cosine, but everybody has to stand on the same land."""
    return np.sqrt(np.square(x, dtype=np.float64) + np.square(y, dtype=np.float64))


def _towards(turn: float) -> tuple[float, float]:
    """East and north of one step that way, a whole turn being 1."""
    quarter = math.floor(turn * 4)
    part = turn * 4 - quarter
    half = part * (0.785 + 0.215 * part * part)  # the tangent of half the angle, as good as needed
    a, b = (1 - half * half) / (1 + half * half), 2 * half / (1 + half * half)
    return ((a, b), (-b, a), (-a, -b), (b, -a))[quarter % 4]


SLICE: Final = (1.0, 0.7265, 0.5774, 0.4816, 0.4142)  # how wide it gets on its way out, with 4 rivers to a giant or fewer, up to 8


def wide(flow: Any) -> Any:
    """From the middle of a river to its shore, in quads."""
    return np.sqrt(flow) * 2.0


def deep(flow: Any) -> Any:
    """In steps."""
    return (2 + np.sqrt(np.sqrt(flow)) * 1.3) * M


def _sampled(seed: int, face: int, x: Any, y: Any, stride: int) -> I64:
    """How high the land is there without water, in steps. Places in quads from the corner of the face, and some may lie past its edge."""
    x, y = (np.clip(np.asarray(each), 0, FACE_QUADS).astype(np.int64) for each in (x, y))
    return t._joined(seed, face, x.ravel(), y.ravel(), stride, False).height.reshape(x.shape)


def _bent(own: int, x: Any, y: Any) -> tuple[Any, Any]:
    """Where the noise moves a place to. The rivers are straight lines there."""
    size, far = BENDS
    at = np.asarray(x).astype(np.int64) << QUAD_BITS, np.asarray(y).astype(np.int64) << QUAD_BITS
    return x + perlin(own, 480, *at, size) * far / ONE, y + perlin(own, 481, *at, size) * far / ONE


def _back(own: int, x: Any, y: Any) -> tuple[Any, Any]:
    """And the place it moves to there."""
    a, b = x, y
    for _ in range(4):
        p, q = _bent(own, a, b)
        a, b = a + x - p, b + y - q
    return a, b


NONE: Final = Rivers(np.zeros((0, COLUMNS)), np.zeros(BINS * BINS + 1, dtype=np.int64), np.zeros(0, dtype=np.int32))


def found(seed: int, face: int, across: int, along: int) -> Rivers:
    """All rivers of one country, from nothing."""
    own = t.seed_of(seed, face)
    left, below = across * COUNTRY, along * COUNTRY
    springs = _springs(own, face, across, along)
    if not springs:
        return NONE
    spot = np.arange(SIDE, dtype=np.int64) * STEP + STEP // 2
    x, y = np.meshgrid(left + spot, below + spot, indexing="ij")
    height = np.concatenate([_sampled(seed, face, x[n : n + 16], y[n : n + 16], 16) for n in range(0, SIDE, 16)])
    barred = _barred(face, x, y, height)
    for _, _, mx, my, _, _, out in springs:
        barred |= (x - mx) ** 2 + (y - my) ** 2 < out * out  # inside, each river has a slice of the giant to itself
    spot = np.arange(SIDE, dtype=np.int64)
    beside = np.maximum(SHUNNED - np.minimum(spot, SIDE - 1 - spot), 0)
    real, height = height, np.where(height < 0, height, height + np.maximum(beside[:, None], beside[None, :]) * 25 * M)  # a border is no valley
    sinks = np.zeros(0, dtype=np.int64)
    down, level, order = drained(height, barred, SEA, sinks)
    if not len(order):  # no sea at all
        sinks = np.array([np.where(barred, 1 << 60, height).argmin()], dtype=np.int64)
        down, level, order = drained(height, barred, SEA, sinks)
    for _ in range(ROUNDS):
        whose, about = hollows(height, level)
        closed = np.array([n for n in about[about[:, 1] > CLOSED, 0].tolist() if _level(own, int(x.flat[n]), int(y.flat[n]))], dtype=np.int64)
        if not len(closed):
            break
        sinks = np.concatenate([sinks, closed])
        down, level, order = drained(height, barred, SEA, sinks)

    down, order = _slices(left, below, real, down, order, springs)
    starts, gives = np.empty(len(springs), dtype=np.int64), np.empty(len(springs), dtype=np.int64)
    for n, (sx, sy, _, _, much, _, _) in enumerate(springs):
        starts[n], gives[n] = (sx - left) // STEP * SIDE + (sy - below) // STEP, much
    flow, main = gathered(down, order, starts, gives, RAIN)
    used = order[::-1][flow[order[::-1]] > 0].astype(np.int64)  # from the top down
    if not len(used):
        return NONE
    number = np.full(SIDE * SIDE + 1, -1, dtype=np.int64)
    number[used] = np.arange(len(used))
    down, main, flow = number[down[used]] * (down[used] >= 0) - (down[used] < 0), number[main[used]] * (main[used] >= 0) - (main[used] < 0), flow[used]
    height = real
    ends = down < 0
    inland = ends & np.isin(used, sinks)

    at = np.column_stack([x.ravel()[used], y.ravel()[used]]).astype(np.float64)
    at = winding(smoothed(at, down, main, 8), down, main, real.ravel()[used], STEP, np.array([(own >> 7 & 255) / 256, (own >> 17 & 255) / 256]))
    half, depth = wide(flow), deep(flow)
    to = np.where(ends, np.arange(len(at)), down)
    px, py = at[:, 0], at[:, 1]
    ground = np.minimum.reduce([_sampled(seed, face, *_back(own, px + i * half, py + j * half), 4) for i, j in ((0, 0), (1.4, 0), (-1.4, 0), (0, 1.4), (0, -1.4))]).astype(np.float64)
    share = np.arange(1, 8) / 8
    way = at[to] - at
    long = np.maximum(_far(way[:, 0], way[:, 1]), 1.0)
    side = np.column_stack([way[:, 1], -way[:, 0]]) / long[:, None]
    between = np.minimum.reduce([_sampled(seed, face, *_back(own, px[:, None] + way[:, :1] * share + side[:, :1] * half[:, None] * k, py[:, None] + way[:, 1:] * share + side[:, 1:] * half[:, None] * k), 4)
                                 for k in ASIDE])
    highest = np.maximum(between.max(axis=1), ground)
    line = ground[:, None] * (1 - share) + ground[to][:, None] * share
    over = np.maximum((line - between).max(axis=1), 0.0) * ~ends
    half = half * np.maximum(1 / (1 + 4 * np.maximum(ground - ground[to], 0.0) / (long * QUAD_STEPS)), 0.3)  # narrow and fast where it falls
    legs, most = _pools(own, seed, face, springs, number, starts, at)
    ground = np.minimum(ground, most)
    lakes, whose = _great(own, used, at, inland, whose[used], about, height.ravel()[used], left, below)
    water, lowest = levelled(down, ground - 2 * M, over, whose, ends & ~inland)

    cut = np.maximum(highest - water, 0.0)
    flat = np.minimum(3 * half + 60, 1500)
    reach = np.minimum(flat + 200 + cut / M / 4 / WALLS * 1.7, (MARGIN - 3) * STEP - 2 * half)
    rows = [curved(np.column_stack([px, py, px[to], py[to], half, half[to], water, water[to], depth, depth[to], flow, flow[to], flat, reach, np.zeros(len(at))]), at, down, main)]
    at = turning(at, down, main)
    px, py = at[:, 0], at[:, 1]
    for n, (lx, ly, size, bottom) in enumerate(lakes):
        rows.append(np.array([[lx, ly, lx, ly, size, size, lowest[n], lowest[n], bottom, bottom, 0, 0, 400, 2600, 1]], dtype=np.float64))
    for mx, my, end, much, high in legs:
        size, bottom = float(wide(much)), float(deep(much))
        part = 0.8 * POOL / max(float(_far(px[end] - mx, py[end] - my)), 1.0)  # it leaves at the shore of the pool, and as high as that is
        rows.append(np.array([[mx + (px[end] - mx) * part, my + (py[end] - my) * part, px[end], py[end], min(size, 0.4 * POOL), float(half[end]), high, water[end], bottom, bottom, much, much, size + 30, 1500, 0]], dtype=np.float64))
        rows.append(np.array([[mx, my, mx, my, POOL, POOL, high, high, 80 * M, 80 * M, 0, 0, 60, 1500, 0.5]], dtype=np.float64))
    table = np.concatenate(rows)
    return _laid_out(table, across, along)


def _springs(own: int, face: int, across: int, along: int) -> list[Spring]:
    """The rivers of every giant, all round it."""
    out: list[Spring] = []
    for i in range(across * SQUARES, (across + 1) * SQUARES):
        for j in range(along * SQUARES, (along + 1) * SQUARES):
            each = t._giant(own, i, j)
            if each is None or face in (t.NORTH, t.SOUTH) and _far(each.x - FACE_QUADS // 2, each.y - FACE_QUADS // 2) < t.POLE_SEA[1] + t.SHELVES:
                continue
            luck = int(lattice(own, 482, np.array([i]), np.array([j]))[0])
            part = (each.tall - t.GIANT_M[0]) / (t.GIANT_M[1] - t.GIANT_M[0])
            many = MANY[0] + int(part * (MANY[1] - MANY[0]) + 0.5)
            much = GIVES[0] + int(part * (GIVES[1] - GIVES[0]))
            for n in range(many):
                turn = (n + (luck >> 5 * n & 31) / 62) / many + (luck >> 50 & 255) / 256
                share = 0.6 + (luck >> 3 * n & 7) / 8
                east, north = _towards(turn)
                x, y = each.x + int(east * RING), each.y + int(north * RING)
                out.append((x, y, each.x, each.y, int(much * share / many), turn, each.wide * 0.45))
    return out


def _slices(left: int, below: int, height: I64, down: Any, order: Any, springs: list[Spring]) -> tuple[Any, Any]:
    """The way of each river down its giant, and on from there by the way that the country has."""
    more = [order]
    for sx, sy, mx, my, _, turn, out in springs:
        reach = int(out) // STEP + 3
        ci, cj = (mx - left) // STEP, (my - below) // STEP
        i0, j0 = max(ci - reach, 0), max(cj - reach, 0)
        part = slice(i0, min(ci + reach + 1, SIDE)), slice(j0, min(cj + reach + 1, SIDE))
        i, j = np.meshgrid(np.arange(part[0].start, part[0].stop), np.arange(part[1].start, part[1].stop), indexing="ij")
        ex, ey = _towards(turn)
        dx, dy = (left + i * STEP + STEP // 2 - mx).astype(np.float64), (below + j * STEP + STEP // 2 - my).astype(np.float64)
        along, across = dx * ex + dy * ey, np.abs(dx * ey - dy * ex)
        far = _far(dx, dy)
        many = sum(each[2:4] == (mx, my) for each in springs)
        mine = (along > 0) & (across < np.maximum(along * SLICE[max(many, 4) - 4] * 0.8, 1.2 * STEP)) & (far >= RING - 2 * STEP)
        known = (down[i * SIDE + j] != -2) & (far >= out)
        ends = np.argwhere(mine & known & (far < out + 3 * STEP))
        start = (sx - left) // STEP - i0, (sy - below) // STEP - j0
        side = max(i.shape)
        if not len(ends) or not (0 <= start[0] < i.shape[0] and 0 <= start[1] < i.shape[1]):
            continue
        # A square of its own for the search, with all that is no part of the slice barred. It may end wherever the country has a way on.
        land, shut = np.full((side, side), 1 << 30, dtype=np.int64), np.ones((side, side), dtype=np.bool_)
        land[: i.shape[0], : i.shape[1]] = np.maximum(height[part], 0)
        taken = (down[i * SIDE + j] != -2) & (far < out)  # by another river of this giant
        shut[: i.shape[0], : i.shape[1]] = ~mine | taken | (far >= out + 3 * STEP)
        one = ends[land[ends[:, 0], ends[:, 1]].argmin()]
        way, _, _ = drained(land, shut, side * side, np.array([one[0] * side + one[1]], dtype=np.int64))
        here, chain = start[0] * side + start[1], list[int]()
        while way[here] >= 0 and not known[here // side, here % side]:
            chain.append((here // side + i0) * SIDE + here % side + j0)
            here = way[here]
        chain.append((here // side + i0) * SIDE + here % side + j0)
        if way[here] == -2 or len(chain) < 2 or any(down[each] != -2 for each in chain[:-1]):
            continue
        down[np.array(chain[:-1], dtype=np.int64)] = chain[1:]
        more.append(np.array(chain[-2::-1], dtype=order.dtype))
    return down, np.concatenate(more)


def _barred(face: int, x: I64, y: I64, height: I64) -> Any:
    """Where no river may go: near the border of the country, near the edges of the face, in the level corners of it, and within the sea round a pole."""
    spot = np.arange(SIDE)
    inner = np.minimum(spot, SIDE - 1 - spot) >= MARGIN
    barred = ~(inner[:, None] & inner[None, :])
    aside, under = np.minimum(x, FACE_QUADS - x), np.minimum(y, FACE_QUADS - y)
    barred |= np.minimum(aside, under) < t.SEAM + MARGIN * STEP
    land = height >= 0
    barred |= land & (aside * aside + under * under < (t.BASIN[1] + 10_000) ** 2)
    if face in (t.NORTH, t.SOUTH):
        barred |= land & ((x - FACE_QUADS // 2) ** 2 + (y - FACE_QUADS // 2) ** 2 < (t.POLE_SEA[1] + t.SHELVES) ** 2)
    return barred


def _level(own: int, x: int, y: int) -> bool:
    """Is there room for a great lake: neither on a giant nor on a wall between two?"""
    each = t._giant(own, x // t.GIANTS, y // t.GIANTS)
    return not (each is not None and _far(each.x - x, each.y - y) < each.wide * 0.9 or any(wall.away(x, y) < wall.reach * 0.5 for wall in t.walls_of(own, x // t.GIANTS, y // t.GIANTS)))


def _great(own: int, used: I64, at: F64, inland: Any, whose: Any, about: I64, here: I64, left: int, below: int) -> tuple[list[tuple[float, float, float, float]], I64]:
    """The great lakes, and which of them each spot of a river lies in. One at every end that is no sea, and one in every large hollow on the way."""
    holds = np.full(len(used), -1, dtype=np.int64)
    lakes: list[tuple[float, float, float, float]] = []
    picks = [(1 << 40, int(n)) for n in np.flatnonzero(inland)]
    for each in np.unique(whose[whose >= 0]).tolist():
        if about[each, 1] > DEEP and about[each, 2] > LARGE:
            those = np.flatnonzero(whose == each)
            n = int(those[here[those].argmin()])
            if _level(own, int(at[n, 0]), int(at[n, 1])):
                picks.append((int(about[each, 2]), n))
    for large, n in sorted(picks, key=lambda pick: (-pick[0], pick[1])):
        x, y = at[n]
        luck = int(lattice(own, 483, np.array([used[n]]), np.array([left + below]))[0])
        room = min(x - left, left + COUNTRY - x, y - below, below + COUNTRY - y) - 3 * STEP - 2600
        likes = math.sqrt(large) * STEP * 0.4 if large < 1 << 40 else LAKE[0] * 2 + (luck & 255) * (LAKE[1] - 2 * LAKE[0]) / 255
        size = min(max(likes, LAKE[0]), LAKE[1], room / 1.6)
        if size < LAKE[0] or any(_far(x - a, y - b) < 2 * (size + c) for a, b, c, _ in lakes):
            continue
        holds[_far(at[:, 0] - x, at[:, 1] - y) < size] = len(lakes)
        lakes.append((float(x), float(y), float(size), float((LAKE_DEEP[0] + (luck >> 8 & 255) * (LAKE_DEEP[1] - LAKE_DEEP[0]) // 255) * M)))
    return lakes, holds


def _pools(own: int, seed: int, face: int, springs: list[Spring], number: I64, starts: I64, at: F64) -> tuple[list[tuple[int, int, int, int, float]], F64]:
    """The pool in the middle of each giant, with the legs from there to where its rivers begin to look for their way, and how high the water may stand at each spot. A pool
    stands no higher than the ground along any of its legs, and no river higher than its pool."""
    share, high = np.arange(1, 17) / 16, np.full(len(at), 1e18)
    lows: dict[tuple[int, int], float] = {}
    legs: list[tuple[int, int, int, int, float]] = []
    for n, (_, _, mx, my, much, _, _) in enumerate(springs):
        end = int(number[starts[n]])
        if end >= 0:
            legs.append((mx, my, end, much, 0.0))
            x, y = mx + (at[end, 0] - mx) * share, my + (at[end, 1] - my) * share
            lows[mx, my] = min(lows.get((mx, my), 1e18), float(_sampled(seed, face, *_back(own, x, y), 4).min() - 3 * M))
    legs = [(mx, my, end, much, lows[mx, my]) for mx, my, end, much, _ in legs]
    for mx, my, end, _, low in legs:
        high[end] = min(high[end], low)
    return legs, high


@_compiled()
def carved(keys: Any, rows: Any, begins: Any, which: Any, left: int, below: int, stride: int,
           x: Any, y: Any, height: Any, humidity: Any, mountain: Any, ravine: Any, water: Any) -> None:
    """`_carve_slowly`, place by place. Both have to say the same to the bit, so every line has its like there."""
    key_x, key_y, key_shore, key_coast = keys
    for n in range(len(x)):
        i, j = (x[n] - left) // BIN, (y[n] - below) // BIN
        if not (0 <= i < BINS and 0 <= j < BINS) or begins[i * BINS + j] == begins[i * BINS + j + 1]:
            continue
        sx, sy = x[n] << QUAD_BITS, y[n] << QUAD_BITS
        px, py = x[n] + _noise(key_x, sx, sy, BENDS[0], 0) * BENDS[1] / ONE, y[n] + _noise(key_y, sx, sy, BENDS[0], 0) * BENDS[1] / ONE
        frays, bays = _noise(key_shore, sx, sy, SHORE[0], 0) / ONE, _noise(key_coast, sx, sy, COAST[0], 0) / ONE
        was = float(height[n])
        lowest, near, level, deepest, across, floor, runs = was, 1e18, 0.0, 0.0, 1.0, 1.0, 0
        for at in range(begins[i * BINS + j], begins[i * BINS + j + 1]):
            row = which[at]
            x0, y0, x1, y1 = rows[row, 0], rows[row, 1], rows[row, 2], rows[row, 3]
            vx, vy = x1 - x0, y1 - y0
            long = vx * vx + vy * vy
            part = min(max(((px - x0) * vx + (py - y0) * vy) / long, 0.0), 1.0) if long > 0 else 0.0
            dx, dy = px - x0 - vx * part, py - y0 - vy * part
            off = np.sqrt(dx * dx + dy * dy)
            half = max((rows[row, 4] + (rows[row, 5] - rows[row, 4]) * part) * (1 + (bays * COAST[1] if rows[row, 14] > 0 else frays * SHORE[1])), 0.8 * stride)
            out, reach = off - half, rows[row, 13]
            if out >= reach:
                continue
            stands = rows[row, 6] + (rows[row, 7] - rows[row, 6]) * part
            climbs = max(out, 0.0) * (1 + 0.35 * frays)
            most = stands + 2 * M + (min(climbs, rows[row, 12]) * FLOOR + max(climbs - rows[row, 12], 0.0) * WALLS) * QUAD_STEPS
            if was > most:
                fades = min(max((out / reach - 0.55) / 0.45, 0.0), 1.0)
                lowest = min(lowest, was - (was - most) * (1 - fades * fades * (3 - 2 * fades)))
            if out < near:
                near, level, across, floor, runs = out, stands, half, rows[row, 12], 1 - int(rows[row, 14])
                deepest = rows[row, 8] + (rows[row, 9] - rows[row, 8]) * part
        if near == 1e18:
            continue
        if near < 0:
            part = (near + across) / across
            bed = level - deepest * (1 - part * part) - M // 4
            lowest = max(min(lowest, bed), bed - 20 * M)  # a hole in the bed is filled
        else:
            lowest = max(lowest, level + M // 4 + 2 * M * min(near / LEVEE, 1.0) - (max(near - LEVEE, 0.0) * OUTSIDE[0] + max(near - LEVEE, 0.0) * max(near - LEVEE, 0.0) * OUTSIDE[1]) * QUAD_STEPS)
        height[n] = int(np.floor(lowest))
        if near < max(2, stride):
            water[n] = int(np.floor(level)) // 2 * 2 + runs
        part = min(max(near / (floor + 150), 0.0), 1.0)
        green = 1 - part * part * (3 - 2 * part)
        mountain[n] = int(np.floor(mountain[n] * (1 - green)))
        ravine[n] = int(np.floor(ravine[n] * (1 - green)))
        humidity[n] = int(np.floor(humidity[n] + max(GREEN - humidity[n], 0) * green))


def _carve_slowly(own: int, rivers: Rivers, left: int, below: int, stride: int, x: I64, y: I64, height: I64, humidity: I64, mountain: I64, ravine: I64, water: I64) -> None:
    i, j = (x - left) // BIN, (y - below) // BIN
    inside = (i >= 0) & (i < BINS) & (j >= 0) & (j < BINS)
    bins = np.where(inside, i * BINS + j, 0)
    at = np.flatnonzero(inside & (rivers.begins[bins] < rivers.begins[bins + 1]))
    if not len(at):
        return
    those = np.unique(np.concatenate([rivers.which[rivers.begins[n] : rivers.begins[n + 1]] for n in np.unique(bins[at]).tolist()]))
    x, y = x[at], y[at]
    px, py = _bent(own, x, y)
    frays, bays = (perlin(own, salt, x << QUAD_BITS, y << QUAD_BITS, size) / ONE for salt, size in ((484, SHORE[0]), (485, COAST[0])))
    was = height[at].astype(np.float64)
    lowest, near = was.copy(), np.full(len(at), 1e18)
    level, deepest, across, floor = (np.ones(len(at)) for _ in range(4))
    runs = np.zeros(len(at), dtype=np.int64)
    for x0, y0, x1, y1, half0, half1, level0, level1, deep0, deep1, _, _, flat, reach, lake in rivers.rows[those].tolist():
        vx, vy = x1 - x0, y1 - y0
        long = vx * vx + vy * vy
        part = np.clip(((px - x0) * vx + (py - y0) * vy) / long, 0.0, 1.0) if long > 0 else np.zeros(len(at))
        dx, dy = px - x0 - vx * part, py - y0 - vy * part
        half = np.maximum((half0 + (half1 - half0) * part) * (1 + (bays * COAST[1] if lake > 0 else frays * SHORE[1])), 0.8 * stride)
        out = np.sqrt(dx * dx + dy * dy) - half
        stands = level0 + (level1 - level0) * part
        climbs = np.maximum(out, 0.0) * (1 + 0.35 * frays)
        most = stands + 2 * M + (np.minimum(climbs, flat) * FLOOR + np.maximum(climbs - flat, 0.0) * WALLS) * QUAD_STEPS
        fades = np.clip((out / reach - 0.55) / 0.45, 0.0, 1.0)
        reaches = out < reach
        lowest = np.where(reaches & (was > most), np.minimum(lowest, was - (was - most) * (1 - fades * fades * (3 - 2 * fades))), lowest)
        nearer = reaches & (out < near)
        near, level, across, floor = np.where(nearer, out, near), np.where(nearer, stands, level), np.where(nearer, half, across), np.where(nearer, flat, floor)
        runs = np.where(nearer, 1 - int(lake), runs)
        deepest = np.where(nearer, deep0 + (deep1 - deep0) * part, deepest)
    part = (near + across) / across
    bed = level - deepest * (1 - part * part) - M // 4
    lowest = np.where(near < 0, np.maximum(np.minimum(lowest, bed), bed - 20 * M),
                      np.maximum(lowest, level + M // 4 + 2 * M * np.minimum(near / LEVEE, 1.0)
                                 - (np.maximum(near - LEVEE, 0.0) * OUTSIDE[0] + np.maximum(near - LEVEE, 0.0) * np.maximum(near - LEVEE, 0.0) * OUTSIDE[1]) * QUAD_STEPS))
    part = np.clip(near / (floor + 150), 0.0, 1.0)
    green = 1 - part * part * (3 - 2 * part)
    there = np.flatnonzero(near < 1e18)
    wet = np.flatnonzero(near < max(2, stride))
    height[at[there]] = np.floor(lowest[there]).astype(np.int64)
    water[at[wet]] = np.floor(level[wet]).astype(np.int64) // 2 * 2 + runs[wet]
    for what in (mountain, ravine):
        what[at[there]] = np.floor(what[at[there]] * (1 - green[there])).astype(np.int64)
    humidity[at[there]] = np.floor(humidity[at[there]] + np.maximum(GREEN - humidity[at[there]], 0) * green[there]).astype(np.int64)


type Name = tuple[int, int, int, int]  # the seed, the face, and which country of it

_KEPT: Final[dict[Name, Rivers]] = {}
_LOCKS: Final[dict[Name, Lock]] = {}
_ONE_AT_A_TIME: Final = Lock()
MOST: Final = 200  # countries in mind, about 2 MB each. The rest is on disk
FOLDER: Final[list[Path | None]] = [None]  # where they are kept, if anywhere


def country(seed: int, face: int, across: int, along: int) -> Rivers:
    """The rivers of a country: known, or from disk, or worked out now, which takes about a second."""
    name = seed, face, across, along
    had = _KEPT.get(name)
    if had is not None:
        return had
    with _ONE_AT_A_TIME:
        lock = _LOCKS.setdefault(name, Lock())
    with lock:  # whoever comes second waits for the first
        had = _KEPT.get(name)
        if had is None:
            had = _read(name) or _keep(name, _asked(name) if BROWSER else found(*name))
            with _ONE_AT_A_TIME:
                while len(_KEPT) >= MOST:
                    del _KEPT[next(iter(_KEPT))]
                _KEPT[name] = had
    return had


def held(name: Name) -> Rivers | None:
    """If it is in mind already."""
    return _KEPT.get(name)


def on_disk(name: Name) -> bool:
    file = _file(name)
    return file is not None and file.exists()


@cache
def edition() -> str:
    """Of the land: whatever is on disk from another is not read."""
    here, told = Path(__file__).parent, hashlib.sha256()
    for name in ("rivers", "terrain", "noise", "lakes", "shaping", "kernels"):
        told.update((here / f"{name}.py").read_bytes().replace(b"\r\n", b"\n"))
    return told.hexdigest()[:12]


def called(name: Name) -> str:
    return f"{edition()}_{'_'.join(map(str, name))}.npz"


def _file(name: Name) -> Path | None:
    return FOLDER[0] / called(name) if FOLDER[0] else None


def _rows(name: Name, file: Any) -> Rivers | None:
    try:
        with np.load(file, allow_pickle=False) as kept:
            rows = kept["rows"]
    except (OSError, ValueError, KeyError, EOFError, BadZipFile):
        return None
    return _laid_out(rows, name[2], name[3]) if rows.dtype == np.float64 and rows.shape[1:] == (COLUMNS,) else None


def _read(name: Name) -> Rivers | None:
    return _rows(name, _file(name)) if on_disk(name) else None


def _asked(name: Name) -> Rivers:
    """In a browser: from the server."""
    from ..browser.courses import ask
    had = ask(called(name))
    rivers = _rows(name, io.BytesIO(had)) if had else None
    if rivers is None:
        raise RuntimeError("the server has not told us of the rivers here yet")
    return rivers


def written(out: Any, rivers: Rivers) -> None:
    np.savez_compressed(out, rows=rivers.rows)


def _keep(name: Name, made: Rivers) -> Rivers:
    file = _file(name)
    if file is not None:
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            part = file.with_suffix(f".{os.getpid()}.{get_ident()}.part")
            with part.open("wb") as out:
                written(out, made)
            part.replace(file)  # whole, or not at all
        except OSError:
            pass  # then it is worked out again the next time
    return made


def _laid_out(rows: F64, across: int, along: int) -> Rivers:
    return Rivers(rows, *binned(rows, across * COUNTRY, along * COUNTRY, BIN, BINS, BENDS[1])) if len(rows) else NONE


def _keys(own: int) -> tuple[np.uint64, ...]:
    return tuple(key_of(own, salt) for salt in (480, 481, 484, 485))


def carve(own: int, face: int, x: I64, y: I64, stride: int, height: I64, humidity: I64, mountain: I64, ravine: I64, water: I64) -> None:
    """Lay the rivers into a piece of land, and change all that it is given. Places in quads from the corner of the face, whose own seed is `own`."""
    if stride > COARSEST:
        return
    aside, under = np.minimum(x, FACE_QUADS - x), np.minimum(y, FACE_QUADS - y)
    if (aside * aside + under * under < t.BASIN[1] ** 2).all():
        return  # `_barred` keeps them out of the corners
    for i, j in squares_of(x, y, COUNTRY):
        rivers = country(t.seed_of(own, face), face, i, j) if 0 <= i <= FACE_QUADS // COUNTRY and 0 <= j <= FACE_QUADS // COUNTRY else NONE
        if not len(rivers.rows):
            continue
        if kernels.on[0]:
            carved(_keys(own), *rivers, i * COUNTRY, j * COUNTRY, stride, plain(x), plain(y), height, humidity, mountain, ravine, water)
        else:
            _carve_slowly(own, rivers, i * COUNTRY, j * COUNTRY, stride, x, y, height, humidity, mountain, ravine, water)


@_compiled()
def flowing(rows: Any, begins: Any, which: Any, at: int, x: float, y: float, fray: float) -> Any:
    """How fast the water runs at a place, east and north in steps a second, from how much has to pass and how much room it has there. `x`, `y`: where the noise moved it to."""
    near, east, north = 1e18, 0.0, 0.0
    for n in range(begins[at], begins[at + 1]):
        x0, y0, half0, deep0, flow0 = rows[which[n], 0], rows[which[n], 1], rows[which[n], 4], rows[which[n], 8], rows[which[n], 10]
        vx, vy = rows[which[n], 2] - x0, rows[which[n], 3] - y0
        long = vx * vx + vy * vy
        part = min(max(((x - x0) * vx + (y - y0) * vy) / long, 0.0), 1.0) if long > 0 else 0.0
        dx, dy = x - x0 - vx * part, y - y0 - vy * part
        half = half0 + (rows[which[n], 5] - half0) * part
        out = np.sqrt(dx * dx + dy * dy) - half * (1 + (0.0 if rows[which[n], 14] > 0 else fray * SHORE[1]))
        if out >= near:
            continue
        near, east, north = out, 0.0, 0.0
        if out < 0 and long > 0:
            long = np.sqrt(long)
            room = 4 / 3 * half * 4 * (deep0 + (rows[which[n], 9] - deep0) * part) / M  # square metres, under a bed like a bow
            falls = (rows[which[n], 6] - rows[which[n], 7]) / (long * QUAD_STEPS)
            fast = min((flow0 + (rows[which[n], 11] - flow0) * part) / room * (1 + 10 * falls), FASTEST) * 1.5 * M
            off = 1 + out / half
            fast = fast * (1 - off * off)
            east, north = vx / long * fast, vy / long * fast
    return int(np.floor(east)), int(np.floor(north))


def current(own: int, face: int, x: int, y: int) -> tuple[int, int]:
    """Of a place in quads from the corner of its face."""
    i, j = x // COUNTRY, y // COUNTRY
    rivers = country(t.seed_of(own, face), face, i, j)
    if not len(rivers.rows):
        return 0, 0
    px, py = _bent(own, np.array([x]), np.array([y]))
    fray = float(perlin(own, 484, np.array([x << QUAD_BITS]), np.array([y << QUAD_BITS]), SHORE[0])[0]) / ONE
    return flowing(*rivers, (x - i * COUNTRY) // BIN * BINS + (y - j * COUNTRY) // BIN, float(px[0]), float(py[0]), fray)


@lru_cache(maxsize=65536)
def beside(own: int, face: int, x: int, y: int, far: int) -> bool:
    """Does a river come this near to a place, or its valley?"""
    i, j = x // COUNTRY, y // COUNTRY
    if not (0 <= i <= FACE_QUADS // COUNTRY and 0 <= j <= FACE_QUADS // COUNTRY):
        return False
    rivers = country(t.seed_of(own, face), face, i, j)
    if not len(rivers.rows):
        return False
    near = [rivers.which[rivers.begins[a * BINS + b] : rivers.begins[a * BINS + b + 1]]
            for a in range(max((x - far - i * COUNTRY) // BIN, 0), min((x + far - i * COUNTRY) // BIN + 1, BINS))
            for b in range(max((y - far - j * COUNTRY) // BIN, 0), min((y + far - j * COUNTRY) // BIN + 1, BINS))]
    rows = rivers.rows[np.unique(np.concatenate(near))]
    vx, vy = rows[:, 2] - rows[:, 0], rows[:, 3] - rows[:, 1]
    part = np.clip(((x - rows[:, 0]) * vx + (y - rows[:, 1]) * vy) / np.maximum(vx * vx + vy * vy, 1.0), 0.0, 1.0)
    off = _far(x - rows[:, 0] - vx * part, y - rows[:, 1] - vy * part)
    return bool((off < np.maximum(rows[:, 4], rows[:, 5]) * 1.5 + rows[:, 13] + BENDS[1] + far).any())


def warm() -> None:
    """Use every kernel once, with the kinds of arrays it gets later."""
    side = 8
    height = np.arange(side * side, dtype=np.int64).reshape(side, side) * M
    down, level, order = drained(height, np.zeros((side, side), dtype=np.bool_), SEA, np.zeros(1, dtype=np.int64))
    hollows(height, level)
    ones, at = np.zeros(1, dtype=np.int64), np.zeros((2, 2))
    gathered(down, order, ones, ones, RAIN)
    below, none = np.array([1, -1]), np.array([-1, -1])
    winding(smoothed(at, below, none, 1), below, none, np.zeros(2, dtype=np.int64), STEP, np.zeros(2))
    turning(at, below, none)
    curved(np.zeros((2, COLUMNS)), at, below, none)
    levelled(below, np.zeros(2), np.zeros(2), none, np.zeros(2, dtype=np.bool_))
    rivers = Rivers(np.ones((1, COLUMNS)), *binned(np.ones((1, COLUMNS)), 0, 0, BIN, BINS, BENDS[1]))
    one = np.zeros(1, dtype=np.int64)
    carved(_keys(0), *rivers, 0, 0, 1, one, one, *(one.copy() for _ in range(5)))
    flowing(*rivers, 0, 0.0, 0.0, 0.0)
