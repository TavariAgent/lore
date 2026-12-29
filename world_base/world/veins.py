"""What sits in rock: ore and gems in the walls of caves and mines.

Like everything that grows it is worked out from the seed, and has a name both sides know it by: its cell of 8 m, and how many times
8 m it lies above the sea. In each such cube that a cave passes through there may be one. It begins at a point in the open, and goes
from there, sideways or down, to the first rock it meets.

What it is depends on how much rock is overhead. Gems lie deep. Sulfur is best left alone with a fire at hand: see damp.py.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING, Final

import numpy as np

from .noise import lattice
from .plants import BY_NAME, CELL_BITS, PLACES, PLOT_BITS, Plant, Plot
from .ring import STEPS_PER_M
from .shapes import SHAPES, shapes

if TYPE_CHECKING:
    from .field import Field

type Height = Callable[[int, int], int]  # of the ground, over a place

M: Final = STEPS_PER_M
SOME: Final = 160  # of 256 cubes that have room for one
DEEP: Final = 25 * M  # rock overhead, before there are gems
# What it is, as chances of 256, and how much rock there has to be over it.
_KINDS: Final = (("diamond", 7, 60 * M), ("ruby", 14, DEEP), ("sapphire", 14, DEEP), ("emerald", 14, DEEP), ("mithril", 9, 150 * M),
                 ("iron", 44, 12 * M), ("quartz", 12, DEEP), ("tin", 36, 0), ("copper", 45, 0), ("coal", 31, 0), ("amber", 7, 12 * M), ("sulfur", 23, 0))
_WAYS: Final = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, -1), (0, 0, -1), (0, 0, -1), (0, 0, -1))


def vein(seed: int, field: "Field", height: Height, across: int, along: int, level: int) -> Plant | None:
    """The one in this cube, or nothing."""
    column = across << CELL_BITS >> 14, along << CELL_BITS >> 14
    floors = field.caves.column(column)
    low = level << CELL_BITS
    if low >> 14 not in floors:
        return None
    luck = int(lattice(seed, 120, np.array([across]), np.array([(along << 14) + level]))[0])
    set_ = field.caves.lode((across, along, level))
    if set_ is None and (luck & 0xFF) >= SOME:
        return None
    size = 1 << CELL_BITS
    if set_ is not None:  # the miners knew where to dig
        x, y, z, (dx, dy, dz) = set_[0], set_[1], set_[2], _WAYS[set_[3]]
    else:
        x, y, z = (corner + 512 + (luck >> 8 + 13 * i & 0x1FFF) * (size - 1024) // size for i, corner in enumerate((across << CELL_BITS, along << CELL_BITS, low)))
        dx, dy, dz = _WAYS[luck >> 47 & 7]
        if not _natural(field, x, y, z):
            return None
    far = 0
    while _natural(field, x + dx * far, y + dy * far, z + dz * far):
        far += M // 4
        if far > 12 * M:
            return None
    x, y, z = x + dx * far, y + dy * far, z + dz * far
    over = height(x, y) - z
    if over < 3 * M:
        return None  # it broke out into the open
    roll = luck >> 50 & 0xFF
    kind = "stone"
    for name, chance, least in _KINDS:
        if roll < chance:
            kind = name if over >= least else "coal"
            break
        roll -= chance
    shape = (luck >> 58) % SHAPES
    if kind == "stone":
        return None
    root = x + dx * M // 2, y + dy * M // 2, z + dz * M // 2
    foot = z if dz else z - shapes(kind)[shape].tall // 3
    return Plant((across, along, PLACES + level), BY_NAME[kind], shape, luck >> 45 & 3, x, y, foot, (), root)


def _natural(field: "Field", x: int, y: int, z: int) -> bool:
    """Open since the world began, whatever has been dug since."""
    return field.hollow(x, y, z)


def plot(seed: int, field: "Field", height: Height, across: int, along: int) -> Plot:
    """All of them under one plot of 128 m."""
    found: Plot = {}
    wide = PLOT_BITS - CELL_BITS
    for i in range(1 << wide):
        for j in range(1 << wide):
            cx, cy = (across << wide) + i, (along << wide) + j
            floors = field.caves.column((cx << CELL_BITS >> 14, cy << CELL_BITS >> 14))
            for level in sorted({part for floor in floors for part in (2 * floor, 2 * floor + 1) if part >= 0}):
                made = vein(seed, field, height, cx, cy, level)
                if made is not None:
                    found[made.name] = made
    return found
