"""Where water stands, a square of quads at a time: what fog lies over. It is asked for by view/mists.py and worked out by anyone who has the time, so it has to live among the rules."""

from typing import Final

import numpy as np
import numpy.typing as npt

from .ring import STEPS_PER_M
from .runner import job
from .terrain import grow

TILE: Final = 4  # bits of quads: water is looked up in squares of them


@job()
def standing(seed: int, a: int, b: int) -> tuple[tuple[int, int], npt.NDArray[np.float64]]:
    """The quads of a square where water covers the ground, and how high it stands there."""
    size = 1 << TILE
    x, y = np.meshgrid(np.arange(size, dtype=np.int64) + (a << TILE), np.arange(size, dtype=np.int64) + (b << TILE), indexing="ij")
    land = grow(seed, x, y)
    wet = land.height < land.water - STEPS_PER_M // 4
    return (a, b), np.column_stack([x[wet], y[wet], land.water[wet]]).astype(np.float64)
