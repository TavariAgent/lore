"""What stands on a plot of 128 m, ready to be drawn: two jobs, one for what grows there and one for what sits in the walls under it.

Nothing here knows about drawing, so a browser can send both to a worker. They see the land as nature made it. What somebody took or dug since then
is known only to whoever asks (view/woods.py), and is taken off what comes back.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np

from . import terrain
from .ground import Ground
from .plants import BY_NAME, CLIFFS, PLOT_BITS, Plant
from .ring import I64, QUAD_BITS
from .runner import job
from .segments import STRIDES
from .shapes import SHAPES

type Name = tuple[int, int]
type What = tuple[bool, int, int]  # what lies below, or what grows; and the plot

LEVELS: Final = 3  # things grow on land drawn this coarse, and on none coarser
STANDS: Final = 6  # the column of a row that says whether it stands; the ground at the coarser levels follows
_WIDTH: Final = STANDS + LEVELS
STEP: Final = QUAD_BITS + 1 - 3  # an eighth of a climb, over two quads
HALF: Final = 1 << STEP - 1
_ROCK: Final = [BY_NAME[name] for name in CLIFFS]


@dataclass(frozen=True, slots=True)
class Found:
    """A row for each: place, kind and shape, turn, from how far it is seen, whether it stands, and how high the ground is drawn there at each coarser level."""

    rows: I64
    plants: list[Plant]  # those of the first rows. What miners left has rows and no plant: nobody takes it


@job(urgent=True)
def find(ground: Ground, what: What) -> tuple[What, Found]:
    """Runs elsewhere, ahead of the land: it takes a moment, and would wait for half a second behind that. Under a mountain full of caves the walls take
    twenty times as long as all that grows on it, so whoever draws asks for them only close by."""
    below, across, along = what
    return what, (_below if below else _above)(ground, across, along)


def _above(ground: Ground, across: int, along: int) -> Found:
    plants = list(ground.grown(across, along).values())
    rows = _rows([(p.x, p.y, p.z, p.kind * SHAPES + p.shape, p.turn, _seen(p), int(ground.stands(p)), 0, 0) for p in plants])
    if plants:
        rock = np.isin(rows[:, 3] // SHAPES, _ROCK)
        if rock.any():
            rows[rock, 4] += of_cliff(ground.seed, rows[rock, 0], rows[rock, 1])
        for level in range(1, LEVELS):
            rows[:, STANDS + level] = _drawn_height(ground.seed, (across, along), rows[:, 0], rows[:, 1], STRIDES[level])
    return Found(rows, plants)


def _seen(plant: Plant) -> int:
    """From how far it is seen: 1 for a tree, 2 for a large rock in a cliff, 3 for small ones there, and 0 for all that is small. See `REACHES` in view/woods.py."""
    return 1 if plant.is_tree else 0 if plant.kind not in _ROCK else 2 if _ROCK.index(plant.kind) > 1 else 3


def of_cliff(seed: int, x: I64, y: I64) -> I64:
    """What WOOD_VERTEX has to know of the cliffs at these places, above the turn: that it is one, how humid it is in 16 steps, how much of a ravine in 4,
    and how much the slope climbs, east and north, in eighths and from -4 on. All of it is less than 22 bits, so a float holds it."""
    a, b = x >> QUAD_BITS, y >> QUAD_BITS
    n = len(a)
    land = terrain.grow(seed, np.concatenate([a, a + 1, a - 1, a, a]), np.concatenate([b, b, b, b + 1, b - 1]))
    high = land.height.astype(np.int64)
    over, up = (np.clip((high[i * n : (i + 1) * n] - high[(i + 1) * n : (i + 2) * n] + HALF >> STEP) + 32, 0, 63) for i in (1, 3))
    humid, ravine = np.clip(land.humidity[:n] * 16 >> 16, 0, 15), np.clip(land.ravine[:n] * 4 >> 16, 0, 3)
    out: I64 = 8 + (humid << 4) + (ravine << 8) + (over << 10) + (up << 16)
    return out


def _below(ground: Ground, across: int, along: int) -> Found:
    """Under the ground no sky shines on it, which `turn` says too: see WOOD_VERTEX."""
    plants = list(ground.veins(across, along).values())
    found = [(p.x, p.y, p.z, p.kind * SHAPES + p.shape, p.turn + 4, _seen(p), int(ground.stands(p)), p.z, p.z) for p in plants]
    left = ground.field.caves.props(across << PLOT_BITS, along << PLOT_BITS, 1 << PLOT_BITS)
    found += [(p.x, p.y, p.z, BY_NAME[p.kind] * SHAPES + (p.x + p.y >> 11) % SHAPES, p.turn + 4, 0, 1, p.z, p.z) for p in left]
    return Found(_rows(found), plants)


def _rows(found: Sequence[tuple[int, ...]]) -> I64:
    return np.array(found, dtype=np.int64).reshape(-1, _WIDTH)


def _drawn_height(seed: int, plot: Name, x: I64, y: I64, stride: int) -> I64:
    """How high the land is drawn at these places of a plot, where its quads are this many times wider."""
    bits = QUAD_BITS + stride.bit_length() - 1
    across = np.arange((1 << PLOT_BITS - bits) + 1, dtype=np.int64)
    i, j = np.meshgrid((plot[0] << PLOT_BITS - bits) + across, (plot[1] << PLOT_BITS - bits) + across, indexing="ij")
    height = terrain.grow(seed, i * stride, j * stride, stride).height.astype(np.int64)
    a, b = (x >> bits) - i[0, 0], (y >> bits) - j[0, 0]
    u, v = x & (1 << bits) - 1, y & (1 << bits) - 1
    h00, h10, h01, h11 = height[a, b], height[a + 1, b], height[a, b + 1], height[a + 1, b + 1]
    rise = np.where(u >= v, (h10 - h00) * u + (h11 - h10) * v, (h01 - h00) * v + (h11 - h01) * u)
    out: I64 = h00 + (rise >> bits)
    return out
