"""The integers everything stands on.

The planet has six square faces, each N = 2**20 - 1 tiles across, and a tile is 2**16
steps wide. A position along one axis is therefore one integer:   tile << 16 | local

Walking is addition. Crossing a tile is the carry. Nothing is re-centred.

A tile is 16 quads across, 4 m each. Quads are the finest ground there is: the
noise, the mesh and the collision all read the same quad corners.

How the faces join is in planet.py.
"""

from typing import Final

import numpy as np
import numpy.typing as npt

type I64 = npt.NDArray[np.int64]

N_BITS: Final = 20
N: Final = (1 << N_BITS) - 1  # tiles across a face = 3 * 5**2 * 11 * 31 * 41

TILE_M: Final = 64
LOCAL_BITS: Final = 16
STEPS_PER_M: Final = (1 << LOCAL_BITS) // TILE_M  # 1024, so a step is ~1 mm
FACE_STEPS: Final = N << LOCAL_BITS

QUAD_BITS: Final = 12  # a quad is 2**12 steps
QUADS_PER_TILE: Final = 1 << (LOCAL_BITS - QUAD_BITS)
QUAD_M: Final = TILE_M // QUADS_PER_TILE
FACE_QUADS: Final = N * QUADS_PER_TILE

# Address: face 3 | x 20 | y 20 | height 20 = 63 bits, a non-negative int64.
HEIGHT_BITS: Final = 20
HEIGHT_BIAS: Final = 1 << (HEIGHT_BITS - 1)  # brick 0 is sea level


def pack_brick(face: int, x: int, y: int, height: int) -> int:
    """One int64 key for any 64 m brick on or under the planet."""
    level = height + HEIGHT_BIAS
    if not (0 <= face < 6 and 0 <= x < N and 0 <= y < N and 0 <= level < 1 << HEIGHT_BITS):
        raise ValueError(f"brick outside the world: {(face, x, y, height)}")
    return ((face << N_BITS | x) << N_BITS | y) << HEIGHT_BITS | level


def unpack_brick(key: int) -> tuple[int, int, int, int]:
    height = (key & ((1 << HEIGHT_BITS) - 1)) - HEIGHT_BIAS
    key >>= HEIGHT_BITS
    return key >> (2 * N_BITS), key >> N_BITS & N, key & N, height
