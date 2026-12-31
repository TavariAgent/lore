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


def _fill(chunk: Chunk, removals: tuple[Removal, ...], before: Shorts | None = None) -> Shorts:
    """How full each smallest cell is, 0 to FULL, after every removal. Overlaps take the least, so it can go on from what others left `before`, which stays as it is.

    A ball changes nothing half a cell beyond its edge, so only the box round it is looked at, and of that no more at once than `_PORTION`.
    """
    middle = (np.arange(SIDE, dtype=np.int64) << CELL_BITS) + CELL // 2
    left = np.full((SIDE, SIDE, SIDE), FULL, dtype=np.int16) if before is None else before.copy()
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


@lru_cache(maxsize=512)
def _latest(chunk: Chunk) -> list[tuple[tuple[Removal, ...], Shorts | None]]:
    """A place for one thing: the last removals somebody asked about in this chunk, and how full those left it."""
    return [((), None)]


def _filled(chunk: Chunk, removals: tuple[Removal, ...]) -> Shorts:
    """What `_fill` says, but a chunk that was dug in a thousand times only looks at what is new. Treat it as read-only.

    Both halves of what is kept are put there at once, so any thread may come by. If one is overtaken, the next has more to do and finds the same.
    """
    place = _latest(chunk)
    had, left = place[0]
    if removals[: len(had)] != had:  # something was undone, or came in another order
        had, left = (), None
    left = _fill(chunk, removals[len(had) :], left)
    place[0] = removals, left
    return left


@lru_cache(maxsize=2048)
def carve(seed: int, chunk: Chunk, removals: tuple[Removal, ...]) -> tuple[Bools, Bytes]:
    """The cells of one 16 m chunk: which smallest cells are gone, and the size each belongs to.

    Works from the largest cube down. A cube is settled as soon as its average says it is
    whole or gone; the rest split in eight. Results are remembered: treat them as read-only.

    Every wall, every ore and every step in a cave comes through here, on all cores at once. So it only looks at what is not settled yet: on Windows
    all threads wait at one lock for arrays over 16 KB, and one of whole numbers for every cell has 256.
    """
    sums: list[npt.NDArray[np.integer]] = [_filled(chunk, removals)]  # over cubes of 1, 2, 4 ... cells
    while len(sums[-1]) > 1:
        half = len(sums[-1]) // 2
        sums.append(sums[-1].reshape(half, 2, half, 2, half, 2).sum(axis=(1, 3, 5), dtype=np.int32))
    gone, size = np.zeros((1, 1, 1), dtype=np.bool_), np.zeros((1, 1, 1), dtype=np.uint8)
    for turn, (across, whole) in enumerate(WHOLE.items()):
        count = SIDE // across
        if turn:
            gone, size = gone.repeat(2, 0).repeat(2, 1).repeat(2, 2), size.repeat(2, 0).repeat(2, 1).repeat(2, 2)
        at = np.flatnonzero(size == 0)  # what is still open
        if not len(at):
            continue
        level = across.bit_length() - 1
        average = sums[level].ravel()[at].astype(np.int64) >> 3 * level
        limit = np.full_like(average, whole)
        if across in (2, 4):
            gx, gy, gz = (each + c * count for each, c in zip(np.unravel_index(at, size.shape), chunk, strict=True))
            luck = lattice(seed, 40 + across, gx, gy * 0x10001 + gz).view(np.int64) & 0xFF
            limit += (luck * 2 * RAGGED >> 8) - RAGGED
        solid, empty = average >= limit, average <= FULL - limit
        if across == 1:
            empty = ~solid
        size.reshape(-1)[at[solid | empty]] = across
        gone.reshape(-1)[at[empty]] = True
    return gone, size


def metres(size: int) -> float:
    """A cell's width in metres from its width in smallest cells."""
    return size * CELL / STEPS_PER_M
