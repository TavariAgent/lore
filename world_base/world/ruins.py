"""Where ruins will stand. There are none yet, but their ground is kept free from the start, so that none of them ever comes down on somebody's house.

A face is divided into squares of 2 km, and a square has a site or none. Its hash says where in it, how large and which way it faces, and the land says
whether that is a place anybody would have built: dry, open and nearly level. All of a site lies in its own square, so whoever asks about a place has
one square to look at. Like the land it is a function of the seed and nothing else, and both sides know it without a word.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Final

import numpy as np

from . import terrain
from .noise import lattice
from .planet import home
from .ring import FACE_QUADS, QUAD_BITS, STEPS_PER_M

M: Final = STEPS_PER_M
SQUARE: Final = 512  # quads: 2 km
CHANCE: Final = 120  # of 256 squares that have one, if their land will do
WIDE: Final = (7, 36)  # quads from the middle to the edge: 28 m for a house or two, up to 144 m for what was a town
LEVEL: Final = 14 * M  # how much the ground of it may differ
LOW: Final = 6 * M  # nobody built so near the sea
BESIDE: Final = 4 * M  # and so far round it nothing may be built either


@dataclass(frozen=True, slots=True)
class Site:
    """In steps, named by its face."""

    x: int
    y: int
    wide: int  # from the middle to the edge, all round
    turn: int  # quarter turns
    luck: int  # 22 bits for whoever builds it, to choose by


def site(seed: int, x: int, y: int) -> Site | None:
    """The ruin that this place, in steps, belongs to, or whose edge it is near."""
    x, y, _ = home(x, y)
    found = in_square(seed, (x >> QUAD_BITS) // SQUARE, (y >> QUAD_BITS) // SQUARE)
    if found is None or (x - found.x) ** 2 + (y - found.y) ** 2 > (found.wide + BESIDE) ** 2:
        return None
    return found


@lru_cache(maxsize=1024)
def in_square(seed: int, across: int, along: int) -> Site | None:
    """The one site of a square, if it has any. Squares are counted from the corner of the first face."""
    luck = int(lattice(seed, 140, np.array([across]), np.array([along]))[0])
    if luck & 0xFF >= CHANCE:
        return None
    least, most = WIDE
    small = (luck >> 8 & 0xFF) * (luck >> 16 & 0xFF) >> 8  # towns are rarer than houses
    wide = least + (most - least) * small // 256
    clear = wide + 2 + BESIDE // (1 << QUAD_BITS)
    room = SQUARE - 2 * clear
    x = across * SQUARE + clear + (luck >> 24 & 0xFF) * room // 256
    y = along * SQUARE + clear + (luck >> 32 & 0xFF) * room // 256
    left, down = x % (2 * FACE_QUADS), y
    if max(left, down) >= FACE_QUADS - clear or min(left, down) < clear:
        return None  # over an edge
    parts = np.array([(i, j) for i in range(-3, 4) for j in range(-3, 4) if i * i + j * j <= 10], dtype=np.int64)
    qx, qy = x + parts[:, 0] * wide // 3, y + parts[:, 1] * wide // 3
    if not _will_do(terrain.grow(seed, qx, qy, wet=False)) or not _will_do(terrain.grow(seed, qx, qy)):  # to look for lakes costs far more, so that comes last
        return None
    return Site(x << QUAD_BITS, y << QUAD_BITS, wide << QUAD_BITS, luck >> 40 & 3, luck >> 42)


def _will_do(land: terrain.Land) -> bool:
    height = land.height
    return not (land.ravine.any() or land.mountain.any() or land.water.any()) and int(height.min()) > LOW and int(np.ptp(height)) < LEVEL
