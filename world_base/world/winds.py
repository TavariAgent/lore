"""Winds: currents of air that stay where they are, so that a pilot can learn them.

Air goes from where it is dry to where it is wet, and turns as it rises: every 150 m it points an eighth of a turn farther to the
right. So over one place there are winds to all sides, one above the other, and whoever wants to go somewhere looks for the height that blows there. How
hard it blows comes from how fast the land changes from dry to wet, and from a hash of its own.
"""

from functools import lru_cache
from math import isqrt
from typing import Final

import numpy as np

from . import terrain
from .noise import lattice
from .ring import QUAD_BITS, STEPS_PER_M

M: Final = STEPS_PER_M
LAYER: Final = 150 * M  # as thick as one current is
_WIDE: Final = 21  # bits: 2 km squares, between which it is mixed
_REACH: Final = 512  # quads to where it is compared how wet the land is
LEAST, MOST = 2 * M, 15 * M  # a second
_CALM: Final = 60 * M  # this close to the ground it is only half awake
_TURNS: Final = ((1024, 0), (724, -724), (0, -1024), (-724, -724), (-1024, 0), (-724, 724), (0, 1024), (724, 724))  # clockwise, seen from above


@lru_cache(maxsize=4096)
def _draw(seed: int, i: int, j: int) -> tuple[int, int]:
    """Which way air is drawn at a corner of a square, and how hard, in steps a second."""
    x, y = i << _WIDE - QUAD_BITS, j << _WIDE - QUAD_BITS
    at = np.array([(x + _REACH, y), (x - _REACH, y), (x, y + _REACH), (x, y - _REACH)], dtype=np.int64)
    wet = terrain.grow(seed, at[:, 0], at[:, 1], wet=False).humidity.ravel().tolist()
    luck = int(lattice(seed, 140, np.array([i]), np.array([j]))[0])
    east, north = int(wet[0] - wet[1]) + (luck & 0x3FF) - 512, int(wet[2] - wet[3]) + (luck >> 10 & 0x3FF) - 512
    long = max(isqrt(east * east + north * north), 1)
    hard = min(LEAST + long * 5 + (luck >> 20 & 0xFF) * M // 40, MOST)
    return east * hard // long, north * hard // long


def wind(seed: int, x: int, y: int, z: int, over: int) -> tuple[int, int]:
    """East and north, in steps a second, `over` so far above the ground."""
    i, u = x >> _WIDE, (x & (1 << _WIDE) - 1) >> _WIDE - 8
    j, v = y >> _WIDE, (y & (1 << _WIDE) - 1) >> _WIDE - 8
    east = north = 0
    for a, b, share in ((0, 0, (256 - u) * (256 - v)), (1, 0, u * (256 - v)), (0, 1, (256 - u) * v), (1, 1, u * v)):
        draw = _draw(seed, i + a, j + b)
        east, north = east + draw[0] * share, north + draw[1] * share
    east, north = east >> 16, north >> 16
    layer, part = divmod(max(z, 0) * 256 // LAYER, 256)
    turned = [((c * east - s * north) >> 10, (s * east + c * north) >> 10) for c, s in (_TURNS[layer % 8], _TURNS[(layer + 1) % 8])]
    much = min(max(over, 0) * 256 // _CALM, 256)
    return ((turned[0][0] * (256 - part) + turned[1][0] * part >> 8) * much >> 8, (turned[0][1] * (256 - part) + turned[1][1] * part >> 8) * much >> 8)
