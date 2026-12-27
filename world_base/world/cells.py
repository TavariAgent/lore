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
from .ring import FACE_STEPS, I64, STEPS_PER_M

type Bools = npt.NDArray[np.bool_]
type Bytes = npt.NDArray[np.uint8]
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
RAGGED: Final = 22  # each 1 m and 2 m cube is a little stricter or looser than the next


@dataclass(frozen=True, slots=True)
class Removal:
    """A ball of ground that is gone. Everything in steps."""

    x: int
    y: int
    z: int
    radius: int


def _fill(chunk: Chunk, removals: tuple[Removal, ...]) -> I64:
    """How full each smallest cell is, 0 to FULL, after every removal. Overlaps take the least."""
    middle = (np.arange(SIDE, dtype=np.int64) << CELL_BITS) + CELL // 2
    left = np.full((SIDE, SIDE, SIDE), FULL, dtype=np.int64)
    for r in removals:
        dx = middle + (chunk[0] << CHUNK_BITS) - r.x
        dy = middle + (chunk[1] << CHUNK_BITS) - r.y
        dz = middle + (chunk[2] << CHUNK_BITS) - r.z
        square = (dx * dx)[:, None, None] + (dy * dy)[:, None] + dz * dz
        # (d^2 - r^2) / 2r is the distance past the edge, near enough at the edge.
        beyond = (square - r.radius * r.radius) // (2 * r.radius)
        np.minimum(left, np.clip(FULL // 2 + beyond * FULL // CELL, 0, FULL), out=left)
    return left


@lru_cache(maxsize=2048)
def carve(seed: int, chunk: Chunk, removals: tuple[Removal, ...]) -> tuple[Bools, Bytes]:
    """The cells of one 16 m chunk: which smallest cells are gone, and the size each belongs to.

    Works from the largest cube down. A cube is settled as soon as its average says it is
    whole or gone; the rest split in eight. Results are remembered: treat them as read-only.
    """
    fill = _fill(chunk, removals)
    gone = np.zeros_like(fill, dtype=np.bool_)
    size = np.zeros(fill.shape, dtype=np.uint8)
    for across, whole in WHOLE.items():
        count = SIDE // across
        mean = fill.reshape(count, across, count, across, count, across).mean(axis=(1, 3, 5))
        average = mean.astype(np.int64)  # sums of small integers over a power of two: exact
        limit = np.full_like(average, whole)
        if across in (2, 4):
            at = np.arange(count, dtype=np.int64)
            gx, gy, gz = np.meshgrid(*(at + (c * count) for c in chunk), indexing="ij")
            luck = lattice(seed, 40 + across, gx, gy * 0x10001 + gz).view(np.int64) & 0xFF
            limit += (luck * 2 * RAGGED >> 8) - RAGGED
        solid, empty = average >= limit, average <= FULL - limit
        if across == 1:
            empty = ~solid
        for settled, is_gone in ((solid, False), (empty, True)):
            wide = settled.repeat(across, 0).repeat(across, 1).repeat(across, 2) & (size == 0)
            gone[wide] = is_gone
            size[wide] = across
    return gone, size


def metres(size: int) -> float:
    """A cell's width in metres from its width in smallest cells."""
    return size * CELL / STEPS_PER_M
