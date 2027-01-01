"""Where things grow, and what they are. Nothing is planted: like the land it is all worked out from the seed,
and only what somebody took is remembered.

The land is laid out in cells of 8 m. Each has room for a tree and for two small things, and its hash and the
biome there say what they are. So a plant has a name, (cell x, cell y, place), that both sides know it by.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from . import terrain
from .biomes import Biome, by_humidity
from .noise import ONE, lattice, perlin
from .ring import FACE_QUADS, QUAD_BITS, STEPS_PER_M
from .shapes import SHAPES, Stem, shapes

CELL_BITS: Final = 13  # 8 m
PLOT_BITS: Final = 17  # 128 m, worked out at once
ACROSS: Final = 1 << PLOT_BITS - CELL_BITS
PLACES: Final = 3
GROWN: Final = 90 * 60  # seconds until something taken has grown again

type Name = tuple[int, int, int]
type Plot = dict[Name, "Plant"]
type Bools = npt.NDArray[np.bool_]


@dataclass(frozen=True, slots=True)
class Kind:
    name: str
    work: int  # blows of a bare hand to take it
    tool: str = ""  # what makes that quicker
    needs: int = 0  # how good that tool must be. 0 is a hand


KINDS: Final = (
    Kind("oak", 24, "axe", 1), Kind("pine", 24, "axe", 1), Kind("kapok", 48, "axe", 2), Kind("mangrove", 24, "axe", 1), Kind("acacia", 20, "axe", 1),
    Kind("cactus", 10, "axe", 1), Kind("bush", 3), Kind("flax", 2), Kind("herb", 1), Kind("mushroom", 1), Kind("branch", 1),
    Kind("stone", 4), Kind("coal", 20, "pick", 1), Kind("copper", 24, "pick", 1), Kind("tin", 24, "pick", 1),
    Kind("iron", 32, "pick", 2), Kind("mithril", 60, "pick", 3),
    Kind("boulder", 26, "pick", 1), Kind("diamond", 70, "pick", 3), Kind("ruby", 50, "pick", 2), Kind("sapphire", 50, "pick", 2), Kind("emerald", 50, "pick", 2),
    Kind("timber", 1), Kind("rail", 1), Kind("lantern", 1), Kind("sulfur", 18, "pick", 1),
    Kind("amber", 36, "pick", 2), Kind("quartz", 44, "pick", 2),
    Kind("greens", 1), Kind("bramble", 2), Kind("coral", 7), Kind("cotton", 2),
    Kind("void", 64, "pick", 3))  # timber, rail and lantern stand in old mines: nobody takes those
BY_NAME: Final = {kind.name: i for i, kind in enumerate(KINDS)}

# What stands in a biome, as chances of 256: one tree at most, then twice one small thing at most.
_TREES: Final[dict[Biome, tuple[tuple[str, int], ...]]] = {
    Biome.FOREST: (("oak", 130), ("pine", 40)), Biome.JUNGLE: (("kapok", 110), ("oak", 80)), Biome.SWAMP: (("mangrove", 110),),
    Biome.GRASSLAND: (("oak", 9),), Biome.SAVANNA: (("acacia", 16),), Biome.DESERT: (("cactus", 9),), Biome.TUNDRA: (("pine", 40),)}
_SMALL: Final[dict[Biome, tuple[tuple[str, int], ...]]] = {
    Biome.FOREST: (("bush", 50), ("branch", 30), ("mushroom", 14), ("stone", 14), ("herb", 8), ("greens", 14), ("bramble", 10)),
    Biome.JUNGLE: (("bush", 90), ("branch", 26), ("mushroom", 20), ("herb", 14), ("stone", 8), ("greens", 14), ("bramble", 6)),
    Biome.SWAMP: (("flax", 44), ("mushroom", 30), ("branch", 24), ("stone", 6), ("greens", 14), ("bramble", 8)),
    Biome.GRASSLAND: (("flax", 14), ("herb", 14), ("stone", 14), ("branch", 9), ("bush", 6), ("greens", 9), ("bramble", 4), ("cotton", 5)),
    Biome.SAVANNA: (("flax", 16), ("stone", 16), ("branch", 8), ("bush", 6), ("greens", 5), ("bramble", 3), ("cotton", 14)), Biome.DESERT: (("stone", 14),),
    Biome.TUNDRA: (("stone", 24), ("branch", 8), ("herb", 4), ("greens", 4), ("bramble", 4))}
# What came later stands last in each row, so that everything before it still grows where it did.
# Ore belongs in the walls of caves (veins.py). In the open there is only a piece here and there, where rock shows or a lake lies: how much of each, and from what height on.
_ORES: Final = (("coal", 14, 0), ("copper", 14, 0), ("tin", 10, 0), ("iron", 12, 300), ("mithril", 6, 9000))
OPEN: Final = 82  # of `FINE` cells there that have one: half a percent
FINE: Final = 1 << 14
SHORE: Final = 3  # quads from a lake that count as beside it
TREE_LINE_M: Final = 3200  # nothing with leaves above this
# And on the bed of the sea, with no rock to be seen: how far down it begins, in metres. All of it gets richer down to `RICH_M`.
_SEA_ORES: Final = (("copper", 14, 3), ("tin", 12, 3), ("iron", 16, 15), ("mithril", 3, 250))
RICH_M: Final = 60
CORAL_M: Final = (50, 110)  # it thins out over these: too little light
BOULDERS: Final = 4  # chances of 256 on rocky land. There were ten times as many, and the faces of cliffs are drawn instead: see `bluff` in view/shaders.py
BARE: Final = 40  # and of so many of those spots nothing else makes use
CLIFF: Final = STEPS_PER_M << QUAD_BITS - 10  # a quad that climbs this much is at 45 degrees. From there on there is only ore, and two degrees on it is a cliff
SEA_BED_M: Final = 500  # nobody looks for anything below this
_REEF: Final = 28  # quads from one reef to the next, about


@dataclass(frozen=True, slots=True)
class Plant:
    name: Name
    kind: int
    shape: int
    turn: int  # quarter turns
    x: int
    y: int
    z: int
    stems: tuple[Stem, ...]  # what one walks into, turned already
    root: tuple[int, int, int] | None = None  # the rock it sits in, if that is not simply the ground under it

    @property
    def is_tree(self) -> bool:
        return self.kind <= 5


def turned(x: int, y: int, turn: int) -> tuple[int, int]:
    return ((x, y), (-y, x), (-x, -y), (y, -x))[turn]


def _pick(table: tuple[tuple[str, int], ...], luck: int) -> str | None:
    for name, chance in table:
        if luck < chance:
            return name
        luck -= chance
    return None


def plot(seed: int, across: int, along: int) -> Plot:
    """Everything that ever grew on one plot of 128 m, taken or not."""
    corner_x, corner_y = across << PLOT_BITS - QUAD_BITS, along << PLOT_BITS - QUAD_BITS  # in quads
    step = np.arange((ACROSS << CELL_BITS - QUAD_BITS) + 1, dtype=np.int64)
    qx, qy = np.meshgrid(corner_x + step, corner_y + step, indexing="ij")
    land = terrain.grow(seed, qx, qy)
    heights = land.height.reshape(qx.shape)
    humidity, wild = land.humidity.reshape(qx.shape), np.maximum(land.mountain, land.ravine).reshape(qx.shape)
    if heights.max() < -SEA_BED_M * STEPS_PER_M:
        return {}
    reefs = perlin(seed, 93, qx << QUAD_BITS, qy << QUAD_BITS, _REEF) if heights.min() < -2 * STEPS_PER_M else np.zeros_like(heights)
    water, cold = land.water.reshape(qx.shape), land.cold.reshape(qx.shape)
    bare = (wild > ONE // 3) | _beside(water > np.maximum(heights, 0))
    face_edge = corner_x // (2 * FACE_QUADS) * 2 * FACE_QUADS + FACE_QUADS
    cells = np.arange(ACROSS, dtype=np.int64)
    cx, cy = np.meshgrid((across << PLOT_BITS - CELL_BITS) + cells, (along << PLOT_BITS - CELL_BITS) + cells, indexing="ij")
    found: Plot = {}
    for place in range(PLACES):
        luck = lattice(seed, 90 + place, cx, cy).tolist()
        for i in range(ACROSS):
            for j in range(ACROSS):
                roll: int = luck[i][j]
                x = (int(cx[i, j]) << CELL_BITS) + 512 + (roll >> 8 & 0xFFFF) * 7168 // 0x10000
                y = (int(cy[i, j]) << CELL_BITS) + 512 + (roll >> 24 & 0xFFFF) * 7168 // 0x10000
                a, b = (x >> QUAD_BITS) - corner_x, (y >> QUAD_BITS) - corner_y
                if (x >> QUAD_BITS) >= face_edge or (y >> QUAD_BITS) >= FACE_QUADS:
                    continue
                c00, c10, c01, c11 = (int(heights[a + p, b + q]) for p, q in ((0, 0), (1, 0), (0, 1), (1, 1)))
                u, v = x & (1 << QUAD_BITS) - 1, y & (1 << QUAD_BITS) - 1
                over, up = (c10 - c00, c11 - c10) if u >= v else (c11 - c01, c01 - c00)
                z = c00 + (over * u + up * v >> QUAD_BITS)  # the same two triangles as ground.py
                steep = max(c00, c10, c01, c11) - min(c00, c10, c01, c11)
                if z < 0 and not water[a, b]:
                    kind = _below(place, roll & 0xFF, -z, steep, int(reefs[a, b]))
                elif z < int(water[a, b]) + STEPS_PER_M // 8:
                    continue  # nothing grows in a lake
                else:
                    kind = _what(place, roll & 0xFF, z, steep, int(humidity[a, b]), int(wild[a, b]), roll >> 50, bool(bare[a, b]), over * over + up * up >= CLIFF * CLIFF)
                if kind is None or cold[a, b] >= terrain.FROZEN // 2 and kind != "stone" and KINDS[BY_NAME[kind]].tool != "pick":
                    continue  # and nothing with leaves at the poles
                shape, turn = (roll >> 40 & 0xFF) % SHAPES, roll >> 48 & 3
                stems = tuple((*turned(sx, sy, turn), half, tall) for sx, sy, half, tall in shapes(kind)[shape].stems)
                name = int(cx[i, j]), int(cy[i, j]), place
                found[name] = Plant(name, BY_NAME[kind], shape, turn, x, y, z, stems)
    return found


def _beside(lake: Bools) -> Bools:
    """A lake, and so many quads round it. What lies beyond the plot is not looked at."""
    if lake.any():
        for _ in range(SHORE):
            wide = np.pad(lake, 1)
            lake = wide[1:-1, 1:-1] | wide[2:, 1:-1] | wide[:-2, 1:-1] | wide[1:-1, 2:] | wide[1:-1, :-2]
    return lake


def _ore(fine: int, z: int) -> str | None:
    """What lies in the open there, if anything does."""
    if fine >= OPEN:
        return None
    here = tuple((name, share) for name, share, over in _ORES if z >= over * STEPS_PER_M)
    return _pick(here, fine * sum(share for _, share in here) // OPEN)


def _what(place: int, luck: int, z: int, steep: int, humidity: int, wild: int, more: int, bare: bool = False, cliff: bool = False) -> str | None:
    if z < 2 * STEPS_PER_M:
        return None
    biome = by_humidity(humidity)
    if z < 20 * STEPS_PER_M and humidity >= terrain.MILD:
        biome = Biome.SWAMP
    elif z >= 900 * STEPS_PER_M and humidity >= terrain.ARID:
        biome = Biome.TUNDRA
    rocky = wild > ONE // 3
    if place == 1 and rocky and luck < BARE and steep < 6 * STEPS_PER_M:
        return "boulder" if luck < BOULDERS and not cliff else None
    if place == 2 and (rocky or bare):
        name = _ore(luck << 6 | more >> 8 & 63, z)
        if name is not None:
            return name
        if rocky:
            luck = more & 0xFF
    if cliff:
        return None
    if z > TREE_LINE_M * STEPS_PER_M or steep > 5 * STEPS_PER_M:
        return "stone" if place and luck < 20 and steep < 6 * STEPS_PER_M else None
    if place == 0:
        return _pick(_TREES[biome], luck * 2 if rocky else luck)
    return _pick(_SMALL[biome], luck)


def _below(place: int, luck: int, deep: int, steep: int, reef: int) -> str | None:
    """And on the bed of the sea. The deeper the richer, but breath is short, and coral wants some light."""
    if deep < 2 * STEPS_PER_M or steep > 6 * STEPS_PER_M:
        return None
    rich = 64 + 192 * min(deep, RICH_M * STEPS_PER_M) // (RICH_M * STEPS_PER_M)  # of 256
    if place == 2:
        return _pick(tuple((name, chance * rich >> 8) for name, chance, under in _SEA_ORES if deep >= under * STEPS_PER_M), luck)
    first, last = (at * STEPS_PER_M for at in CORAL_M)
    light = min(max(last - deep, 0), last - first) * 256 // (last - first)
    much = 8 + max(reef, 0) * 420 // ONE  # it stands in reefs, with little between them
    return "coral" if luck < min(much, 230) * rich * light >> 16 else None
