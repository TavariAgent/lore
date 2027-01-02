"""Dynamic cells: what is left at the edge of the parts that were removed.

Nothing is stored but removals. A cell is an answer, not a record: the largest cube,
from 16 m down to half a metre, that is close enough to all solid or all gone. Where
a large one fits it takes the wall, and smaller ones fill in whatever is left.

Overlap costs nothing, and order never matters: the same removals give the same cells.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Final

import numpy as np
import numpy.typing as npt

from .noise import lattice
from .ring import FACE_STEPS, STEPS_PER_M

type Bools = npt.NDArray[np.bool_]
type Bytes = npt.NDArray[np.uint8]
type Shorts = npt.NDArray[np.int16]
type Chunk = tuple[int, int, int]

CELL_BITS: Final = 9  # the smallest cell is 2**9 steps, half a metre
CELL: Final = 1 << CELL_BITS
CHUNK_BITS: Final = 14  # the largest is 2**14 steps, 16 m: a quarter of a brick
CHUNK: Final = 1 << CHUNK_BITS
SIDE: Final = 1 << (CHUNK_BITS - CELL_BITS)  # smallest cells along the largest
FACE_CHUNKS: Final = FACE_STEPS >> CHUNK_BITS

FULL: Final = 256
# How full a cube must be, on average, to count as whole. Large cubes must be nearly
# perfect, small ones may round off more, and the smallest just picks a side.
WHOLE: Final = {32: FULL, 16: FULL, 8: 246, 4: 226, 2: 192, 1: 128}
_PORTION: Final = 2048  # cells looked at together: 16 KB of whole numbers
RAGGED: Final = 22  # each 1 m and 2 m cube is a little stricter or looser than the next


@dataclass(frozen=True, slots=True)
class Removal:
    """A ball of ground that is gone. Everything in steps."""

    x: int
    y: int
    z: int
    radius: int


def _fill(chunk: Chunk, removals: tuple[Removal, ...], before: npt.NDArray[np.integer] | None = None) -> Shorts:
    """How full each smallest cell is, 0 to FULL, after every removal. Overlaps take the least, so it can go on from what others left `before`, which stays as it is.

    A ball changes nothing half a cell beyond its edge, so only the box round it is looked at, and of that no more at once than `_PORTION`.
    """
    middle = (np.arange(SIDE, dtype=np.int64) << CELL_BITS) + CELL // 2
    left = np.full((SIDE, SIDE, SIDE), FULL, dtype=np.int16) if before is None else before.astype(np.int16)
    for r in removals:
        reach = r.radius + CELL
        off = [middle + (c << CHUNK_BITS) - at for c, at in zip(chunk, (r.x, r.y, r.z), strict=True)]
        (i0, i1), (j0, j1), (k0, k1) = (np.searchsorted(each, (-reach, reach)).tolist() for each in off)
        if i0 == i1 or j0 == j1 or k0 == k1:
            continue
        flat = (off[1][j0:j1] ** 2)[:, None] + off[2][k0:k1] ** 2 - r.radius * r.radius
        step = max(_PORTION // flat.size, 1)
        for i in range(i0, i1, step):
            n = min(i + step, i1)
            # (d^2 - r^2) / 2r is the distance past the edge, near enough at the edge.
            beyond = ((off[0][i:n] ** 2)[:, None, None] + flat) // (2 * r.radius)
            part = left[i:n, j0:j1, k0:k1]
            np.minimum(part, np.clip(FULL // 2 + beyond * FULL // CELL, 0, FULL).astype(np.int16), out=part)
    return left


type Span = tuple[slice, slice, slice]


@dataclass(frozen=True, slots=True)
class _Shape:
    """All that was found out about a chunk, to go on from. Treat it as read-only."""

    removals: tuple[Removal, ...]
    sums: list[npt.NDArray[np.integer]]  # how full it is, added up over cubes of 1, 2, 4 ... cells
    turns: list[tuple[Bools, Bytes]]  # what was settled by the time each size of cube had its turn, the largest first


@lru_cache(maxsize=512)
def _latest(seed: int, chunk: Chunk) -> list[_Shape | None]:
    """A place for one thing: the last that somebody asked about in this chunk."""
    return [None]


def _box(chunk: Chunk, removals: tuple[Removal, ...]) -> list[tuple[int, int]]:
    """From which smallest cell to which these can change anything, along each axis."""
    found: list[tuple[int, int]] = []
    for axis, c in zip(("x", "y", "z"), chunk, strict=True):
        ends = [(getattr(r, axis) - (c << CHUNK_BITS), r.radius + CELL) for r in removals]
        found.append((max(min(at - reach for at, reach in ends) >> CELL_BITS, 0), min((max(at + reach for at, reach in ends) >> CELL_BITS) + 1, SIDE)))
    return found


def _span(box: list[tuple[int, int]], level: int) -> Span:
    """The cubes of a level that a box of smallest cells is in, by whole eights, since those split together."""
    a, b, c = (slice(low >> level + 1 << 1, (high - 1 >> level + 1) + 1 << 1) for low, high in box)
    return a, b, c


def _eighth(span: Span) -> Span:
    """The cubes those came out of."""
    a, b, c = (slice(each.start >> 1, each.stop >> 1) for each in span)
    return a, b, c


def _shape(seed: int, chunk: Chunk, removals: tuple[Removal, ...]) -> _Shape:
    """Works from the largest cube down. A cube is settled as soon as its average says it is whole or gone; the rest split in eight.

    A chunk that was dug in a thousand times only looks at what the new holes come near, and at what lies in a larger cube that they settled or broke up.
    Any thread may come by: if one is overtaken, the next has more to do and finds the same.
    """
    place = _latest(seed, chunk)
    had = place[0]
    if had is not None and removals[: len(had.removals)] != had.removals:  # something was undone, or came in another order
        had = None
    fresh = removals[len(had.removals) :] if had else removals
    if had is not None and not fresh:
        return had
    box = _box(chunk, fresh) if had else [(0, SIDE)] * 3
    if had is not None and any(low >= high for low, high in box):  # none of it comes in here
        place[0] = had = _Shape(removals, had.sums, had.turns)
        return had
    sums: list[npt.NDArray[np.integer]] = [_fill(chunk, fresh, had.sums[0] if had else None)]
    for level in range(1, SIDE.bit_length()):
        half = SIDE >> level
        if level == SIDE.bit_length() - 1:  # one cube, which has no neighbours
            sums.append(sums[-1].sum(dtype=np.int32).reshape(1, 1, 1))
            continue
        here = _span(box, level)
        a, b, c = (slice(2 * each.start, 2 * each.stop) for each in here)
        i, j, k = (each.stop - each.start for each in here)
        new = sums[-1][a, b, c].reshape(i, 2, j, 2, k, 2).sum(axis=(1, 3, 5), dtype=np.int32)
        if had is not None:
            all_ = had.sums[level].astype(np.int32)  # a copy
            all_[here] = new
            new = all_
        assert len(new) == half
        sums.append(new)
    turns: list[tuple[Bools, Bytes]] = []
    look = box
    for turn, (across, whole) in enumerate(WHOLE.items()):
        count, level = SIDE // across, across.bit_length() - 1
        if turn:
            span = _span(look, level)
            above = _eighth(span)
            was = turns[-1]
            gone: Bools = was[0][above].repeat(2, 0).repeat(2, 1).repeat(2, 2)
            size: Bytes = was[1][above].repeat(2, 0).repeat(2, 1).repeat(2, 2)
        else:
            span = slice(0, 1), slice(0, 1), slice(0, 1)
            gone, size = np.zeros((1, 1, 1), dtype=np.bool_), np.zeros((1, 1, 1), dtype=np.uint8)
        at = np.flatnonzero(size == 0)  # what is still open
        if len(at):
            average = sums[level][span].ravel()[at].astype(np.int64) >> 3 * level
            limit: int | npt.NDArray[np.int64] = whole
            if across in (2, 4):
                gx, gy, gz = (each + from_.start + c * count for each, from_, c in zip(np.unravel_index(at, size.shape), span, chunk, strict=True))
                luck = lattice(seed, 40 + across, gx, gy * 0x10001 + gz).view(np.int64) & 0xFF
                limit = whole + (luck * 2 * RAGGED >> 8) - RAGGED
            solid, empty = average >= limit, average <= FULL - limit
            if across == 1:
                empty = ~solid
            size.reshape(-1)[at[solid | empty]] = across
            gone.reshape(-1)[at[empty]] = True
        if had is not None:
            was_gone, was_size = had.turns[turn]
            other = np.nonzero((size != was_size[span]) | (gone != was_gone[span]))
            if len(other[0]):  # what lies in these has another cube over it now
                look = [(min(low, int(each.min()) + from_.start << level), max(high, int(each.max()) + from_.start + 1 << level))
                        for (low, high), each, from_ in zip(look, other, span, strict=True)]
            all_gone, all_size = was_gone.copy(), was_size.copy()
            all_gone[span], all_size[span] = gone, size
            gone, size = all_gone, all_size
        turns.append((gone, size))
    place[0] = found = _Shape(removals, sums, turns)
    return found


@lru_cache(maxsize=2048)
def carve(seed: int, chunk: Chunk, removals: tuple[Removal, ...]) -> tuple[Bools, Bytes]:
    """The cells of one 16 m chunk: which smallest cells are gone, and the size each belongs to. Results are remembered: treat them as read-only.

    Every wall, every ore and every step in a cave comes through here, on all cores at once. So it only looks at what is not settled yet: on Windows
    all threads wait at one lock for arrays over 16 KB, and one of whole numbers for every cell has 256.
    """
    return _shape(seed, chunk, removals).turns[-1]


def metres(size: int) -> float:
    """A cell's width in metres from its width in smallest cells."""
    return size * CELL / STEPS_PER_M
