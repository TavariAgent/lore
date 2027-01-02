"""Fields of grass: where there are any and how thick they stand.

Grass is counted in patches of 2 m. How lush one is follows from the land and a smooth hash, so nobody has to be told. A patch that was mown
is written down like anything else that was taken, with a place that no plant has, and grows again like the rest. What single blades look
like is nobody's business but the screen's: see view/grass.py. The rule for mowing is in crafts.py.
"""

from functools import lru_cache
from typing import TYPE_CHECKING, Final

import numpy as np

from .biomes import Biome, biome_at
from .noise import ONE, lattice
from .plants import TREE_LINE_M
from .terrain import FROZEN
from .ring import STEPS_PER_M
from .seasons import WINTER

if TYPE_CHECKING:
    from .ground import Ground

M: Final = STEPS_PER_M
BITS: Final = 11  # 2 m
PATCH: Final = 1 << BITS
PLACE: Final = -1  # what stands in the name of a mown one where a plant has its number
WAIST: Final = 90  # from this lush on it is worth mowing
# How high the hash has to be, of 256, for grass to stand there, and how lush it gets at most.
_GROWS: Final = {Biome.GRASSLAND: (92, 255), Biome.SAVANNA: (108, 235), Biome.FOREST: (150, 170), Biome.TUNDRA: (168, 130), Biome.SWAMP: (140, 220), Biome.JUNGLE: (150, 220)}


@lru_cache(maxsize=16384)
def _luck(seed: int, salt: int, i: int, j: int) -> int:
    return int(lattice(seed, salt, np.array([i]), np.array([j]))[0] >> np.uint64(40)) & 0xFF


def _lump(seed: int, salt: int, i: int, j: int, bits: int) -> int:
    """Smooth luck over so many patches."""
    size = 1 << bits
    a, b, u, v = i >> bits, j >> bits, i & size - 1, j & size - 1
    low = _luck(seed, salt, a, b) * (size - u) + _luck(seed, salt, a + 1, b) * u
    high = _luck(seed, salt, a, b + 1) * (size - u) + _luck(seed, salt, a + 1, b + 1) * u
    return low * (size - v) + high * v >> 2 * bits


def lush(ground: "Ground", i: int, j: int) -> int:
    """How much grass the land would bear on this patch, of 255, whatever became of it."""
    x, y = (i << BITS) + M, (j << BITS) + M
    height, (humid, mountain, ravine) = ground.height(x, y), ground.climate(x, y)
    if ground.cold(x, y) >= FROZEN // 2:
        return 0
    if height < max(ground.water(x, y), 2 * M) + M // 2 or height > TREE_LINE_M * M or max(mountain, ravine) > 110:
        return 0
    corners = [ground.height((i + a << BITS) + 0, (j + b << BITS) + 0) for a in (0, 1) for b in (0, 1)]
    if max(corners) - min(corners) > 3 * M // 2:
        return 0
    biome = biome_at(height, humid * ONE // 255)
    which, much = ground.season(x, y)
    if much >= 128 and biome in (Biome.GRASSLAND, Biome.FOREST):
        if which == WINTER:
            return 0
        biome = Biome.FOREST
    least, most = _GROWS.get(biome, (256, 0))
    high = (_lump(ground.seed, 700, i, j, 4) * 5 + _lump(ground.seed, 710, i, j, 1) * 3) // 8
    return min(max(high - least, 0) * 5, most) * (110 - max(mountain, ravine)) // 110
