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
from .ring import FACE_QUADS, I64, QUAD_BITS, STEPS_PER_M
from .seasons import AUTUMN, SPRING, WINTER, shares
from .shapes import ROCKS, SHAPES, Stem, shapes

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
    Kind("void", 64, "pick", 3), Kind("crust", 18, "pick", 1), Kind("ledge", 20, "pick", 1), Kind("crag", 70, "pick", 1), Kind("tor", 130, "pick", 1),
    Kind("driftwood", 9, "axe"), Kind("wrack", 1), Kind("seagrass", 1), Kind("kelp", 2),
    Kind("brain coral", 7), Kind("table coral", 7), Kind("fan coral", 4), Kind("tube sponge", 3),
    Kind("blossom tree", 24, "axe", 1), Kind("autumn oak", 24, "axe", 1), Kind("snowy oak", 24, "axe", 1), Kind("snowy pine", 24, "axe", 1),
    Kind("mushroom tree", 16, "axe", 1), Kind("great mushroom", 90, "axe", 2),
    Kind("spring oak", 24, "axe", 1), Kind("birch", 20, "axe", 1), Kind("maple", 24, "axe", 1))  # timber, rail and lantern stand in old mines: nobody takes those
BY_NAME: Final = {kind.name: i for i, kind in enumerate(KINDS)}
TREES: Final = frozenset(BY_NAME[name] for name in ("oak", "pine", "kapok", "mangrove", "acacia", "cactus", "blossom tree", "autumn oak", "snowy oak", "snowy pine", "mushroom tree", "great mushroom",
                                                     "spring oak", "birch", "maple"))
# These are part of the rock they stand on, from small to large. The first is a patch of small jagged blocks, and nine tenths of every cliff are covered with it. On that lie the others,
# the larger the rarer.
CLIFFS: Final = ("crust", "ledge", "crag", "tor")

WEEDS: Final = ("kelp", "seagrass")  # these sway with the sea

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
# And where it is always the same season, in place of a forest or of grassland.
_TREES_IN: Final[dict[int, tuple[tuple[str, int], ...]]] = {
    SPRING: (("blossom tree", 90), ("spring oak", 60)), AUTUMN: (("autumn oak", 72), ("maple", 36), ("birch", 36), ("pine", 10)), WINTER: (("snowy pine", 110), ("snowy oak", 50))}
_SMALL_IN: Final[dict[int, tuple[tuple[str, int], ...]]] = {
    SPRING: (("herb", 74), ("bush", 26), ("flax", 16), ("greens", 20), ("stone", 10), ("branch", 10), ("cotton", 4)),
    AUTUMN: (("mushroom", 56), ("branch", 40), ("bramble", 18), ("stone", 14), ("greens", 6)), WINTER: (("branch", 22), ("stone", 16), ("bramble", 4))}
# In autumn giant mushrooms stand in groves, and in the middle of some is one that is far larger, with room in its foot for somebody.
GROVE: Final = 6  # cells from one to the next, if there is one
_GROVES: Final = 3  # of eight
_IN_GROVE: Final = (("mushroom tree", 130), ("autumn oak", 40))
# What came later stands last in each row, so that everything before it still grows where it did.
# Ore belongs in the walls of caves (veins.py). In the open there is only a piece here and there, where rock shows or a lake lies: how much of each, and from what height on.
ORES: Final = (("coal", 14, 0), ("copper", 14, 0), ("tin", 10, 0), ("iron", 12, 300), ("mithril", 6, 9000))
OPEN: Final = 82  # of `FINE` cells there that have one: half a percent
FINE: Final = 1 << 14
SHORE: Final = 3  # quads from a lake that count as beside it
TREE_LINE_M: Final = 3200  # nothing with leaves above this
# And on the bed of the sea, with no rock to be seen: how far down it begins, in metres. All of it gets richer down to `RICH_M`.
_SEA_ORES: Final = (("copper", 14, 3), ("tin", 12, 3), ("iron", 16, 15), ("mithril", 3, 250))
RICH_M: Final = 60
CORAL_M: Final = (50, 110)  # it thins out over these: too little light
# Which coral it is, of 16, in good light and below `DIM_M`, where those are at home that live on what drifts by.
_CORALS: Final = (("coral", 6), ("brain coral", 3), ("table coral", 4), ("fan coral", 2), ("tube sponge", 1))
_DIM_CORALS: Final = (("coral", 4), ("brain coral", 2), ("fan coral", 6), ("tube sponge", 4))
DIM_M: Final = 30
# Seaweed stands where there is no reef: grass in the shallows, and from where there is room for it to stand, kelp in forests.
GRASS_M: Final = 14
KELP_M: Final = (7, 45)
BEACH: Final = 2 * STEPS_PER_M  # below this there is only what the sea has left behind, and most of it lies near the water
BOULDERS: Final = 4  # chances of 256 on rocky land. There were ten times as many, and the faces of cliffs are drawn instead: see `bluff` in view/shaders.py
BARE: Final = 40  # and of so many of those spots nothing else makes use
CLIFF: Final = STEPS_PER_M << QUAD_BITS - 10  # a quad that climbs this much is at 45 degrees. From there on there is only ore, and two degrees on it is a cliff
# What juts out of a cliff comes in clumps round points of chance, one for each so many cells each way: large blocks in the middle, small ones
# further out, and a few on their own in between. Some clumps have ore in them.
RAISED: Final = 3 * STEPS_PER_M // 2
COVERED: Final = 236  # chances of 256 that a cell of a cliff has its small blocks
CLUMP: Final = 5
_WIDE: Final = (260, 760)  # how far a clump reaches, in 256ths of a cell of 8 m
_BEARS: Final = 3  # of eight clumps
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
        return self.kind in TREES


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
    seasons = shares(seed, qx[::4, ::4], qy[::4, ::4], humidity[::4, ::4]) if heights.max() > BEACH else np.zeros((1, 1, 3))  # every 16 m: they change slowly
    seasons[..., WINTER] = np.minimum(seasons[..., WINTER] * 2, 1)  # nothing green stands in the snow
    tells: list[list[list[int]]] = (seasons.cumsum(axis=2) * 256).astype(np.int64).tolist() if seasons.any() else []
    face_edge = corner_x // (2 * FACE_QUADS) * 2 * FACE_QUADS + FACE_QUADS
    cells = np.arange(ACROSS, dtype=np.int64)
    cx, cy = np.meshgrid((across << PLOT_BITS - CELL_BITS) + cells, (along << PLOT_BITS - CELL_BITS) + cells, indexing="ij")
    found: Plot = {}
    clumps: tuple[list[list[int]], list[list[int]]] | None = None  # worked out only where there is a cliff
    groves = _groves(seed, cx, cy) if seasons[..., AUTUMN].any() else None
    for place in range(PLACES):
        luck = lattice(seed, 90 + place, cx, cy).tolist()
        for i in range(ACROSS):
            for j in range(ACROSS):
                roll: int = luck[i][j]
                if place == 0 and (crust := _crust(heights, water, i, j)) is not None:  # its blocks reach from one cell to the next, so it stands in the middle
                    x, y = (int(cx[i, j]) << CELL_BITS) + (1 << CELL_BITS - 1), (int(cy[i, j]) << CELL_BITS) + (1 << CELL_BITS - 1)
                    if roll & 0xFF < COVERED and x >> QUAD_BITS < face_edge and y >> QUAD_BITS < FACE_QUADS:
                        name = int(cx[i, j]), int(cy[i, j]), place
                        found[name] = Plant(name, BY_NAME["crust"], (roll >> 40 & 0xFF) % ROCKS, roll >> 48 & 3, x, y, crust, ())
                    continue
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
                    kind = _below(place, roll & 0xFF, -z, steep, int(reefs[a, b]), roll >> 50)
                elif z < int(water[a, b]) + STEPS_PER_M // 8:
                    continue  # nothing grows in a lake
                else:
                    season = sum(upto <= roll >> 56 for upto in tells[a >> 2][b >> 2]) if tells else 3  # where two meet, the trees of both stand among each other
                    grove = groves[i][j] if groves else 0
                    if grove > 1 and place == 0:  # no dice for a great one and its room, or an oak of the next forest would stand in it
                        autumn = tells[a >> 2][b >> 2][AUTUMN] - tells[a >> 2][b >> 2][AUTUMN - 1]
                        season, grove = (AUTUMN, grove) if autumn > (128 if grove == 3 else 0) else (season, 0)
                    elif season != AUTUMN:
                        grove = 0
                    kind = _what(place, roll & 0xFF, z, steep, int(humidity[a, b]), int(wild[a, b]), roll >> 50, bool(bare[a, b]), (cliff := over * over + up * up >= CLIFF * CLIFF),
                                 season, grove)
                    if cliff and place and kind is None and z > 2 * STEPS_PER_M:
                        clumps = clumps or _clumps(seed, cx, cy)
                        kind = _juts(place, roll & 0xFF, roll >> 50, clumps[0][i][j], clumps[1][i][j], z)
                if kind is None or cold[a, b] >= terrain.FROZEN // 2 and kind != "stone" and KINDS[BY_NAME[kind]].tool != "pick":
                    continue  # and nothing with leaves at the poles
                shape, turn = (roll >> 40 & 0xFF) % SHAPES, roll >> 48 & 3
                if kind in CLIFFS:  # it looks down the slope
                    shape %= ROCKS
                    turn = (0 if over < 0 else 2) if abs(over) >= abs(up) else 1 if up < 0 else 3
                elif z > 0 and over * over + up * up >= CLIFF * CLIFF:
                    z += RAISED  # ore, and the small blocks round it are not to hide it
                stems = tuple((*turned(sx, sy, turn), half, tall) for sx, sy, half, tall in shapes(kind)[shape].stems)
                name = int(cx[i, j]), int(cy[i, j]), place
                found[name] = Plant(name, BY_NAME[kind], shape, turn, x, y, z, stems)
    return found


def _crust(heights: I64, water: I64, i: int, j: int) -> int | None:
    """How high the middle of a cell is, if there is a cliff. A cell is two quads each way."""
    a, b = 2 * i + 1, 2 * j + 1
    z, over, up = int(heights[a, b]), int(heights[a + 1, b]) - int(heights[a - 1, b]), int(heights[a, b + 1]) - int(heights[a, b - 1])
    return z if over * over + up * up >= 4 * CLIFF * CLIFF and z > max(2 * STEPS_PER_M, int(water[a, b])) else None


def girth(plant: Plant) -> int:
    """Half of how wide a part of a cliff is, in steps."""
    return max((half for *_, half, _ in plant.stems), default=1 << CELL_BITS - 1)


def _clumps(seed: int, cx: I64, cy: I64) -> tuple[list[list[int]], list[list[int]]]:
    """Of each cell how deep it is in a clump, 256 in its middle and nothing outside, and the luck of that clump."""
    deep: I64 = np.zeros_like(cx)
    whose: I64 = np.zeros_like(cx)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            gx, gy = cx // CLUMP + i, cy // CLUMP + j
            luck = lattice(seed, 94, gx, gy).view(np.int64)
            dx, dy = (((g * 256 + (luck >> shift & 0xFF)) * CLUMP - c * 256 - 128) for g, c, shift in ((gx, cx, 0), (gy, cy, 8)))
            wide = _WIDE[0] + (luck >> 16 & 0xFF) * (_WIDE[1] - _WIDE[0]) // 256
            here = 256 - (dx * dx + dy * dy) * 256 // (wide * wide)
            whose = np.where(here > deep, luck >> 24 & 0xFFFFFF, whose)
            deep = np.where(here > deep, here, deep)
    depths: list[list[int]] = deep.tolist()
    lucks: list[list[int]] = whose.tolist()
    return depths, lucks


def _juts(place: int, luck: int, more: int, deep: int, clump: int, z: int) -> str | None:
    """What juts out of a cliff there."""
    if luck >= (24 + deep * 5 // 8 if deep else 6):
        return None
    if place == 2 and more & 1 and clump & 7 < _BEARS:  # all the ore of a clump is of one kind
        here = tuple((name, share) for name, share, over in ORES if z >= over * STEPS_PER_M)
        return _pick(here, (clump >> 3) % sum(share for _, share in here))
    if place == 2 or deep < 90:
        return "ledge"
    return "tor" if deep > 200 and more & 3 == 0 else "crag" if more & 12 else "ledge"


def _groves(seed: int, cx: I64, cy: I64) -> list[list[int]]:
    """Of each cell whether mushrooms stand there: 1 in a grove, 2 beside a great one, where nothing else has room, and 3 where that stands."""
    what: I64 = np.zeros_like(cx)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            gx, gy = cx // GROVE + i, cy // GROVE + j
            luck = lattice(seed, 470, gx, gy).view(np.int64)
            dx, dy = (g * GROVE + ((luck >> shift & 0xFF) * GROVE >> 8) - c for g, c, shift in ((gx, cx, 0), (gy, cy, 8)))
            there, great = (luck >> 16 & 7) < _GROVES, (luck >> 19 & 3) == 0
            deep = np.where(great & (np.maximum(abs(dx), abs(dy)) <= 1), np.where((dx == 0) & (dy == 0), 3, 2), np.where(dx * dx + dy * dy <= 6, 1, 0))
            what = np.maximum(what, np.where(there, deep, 0))
    found: list[list[int]] = what.tolist()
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
    here = tuple((name, share) for name, share, over in ORES if z >= over * STEPS_PER_M)
    return _pick(here, fine * sum(share for _, share in here) // OPEN)


def _what(place: int, luck: int, z: int, steep: int, humidity: int, wild: int, more: int, bare: bool = False, cliff: bool = False, season: int = 3, grove: int = 0) -> str | None:
    if z < BEACH:
        return _washed_up(place, luck, z, steep)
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
    if season > WINTER or biome not in (Biome.GRASSLAND, Biome.FOREST):
        return _pick(_TREES[biome], luck * 2 if rocky else luck) if place == 0 else _pick(_SMALL[biome], luck)
    if place:
        return _pick(_SMALL_IN[season], luck)
    if grove == 2:
        return None
    if grove == 3 and not rocky:
        return "great mushroom" if steep < 2 * STEPS_PER_M else "mushroom tree"
    return _pick(_IN_GROVE if grove else _TREES_IN[season], luck * 2 if rocky else luck)


def _washed_up(place: int, luck: int, z: int, steep: int) -> str | None:
    """And on a beach."""
    if steep > 3 * STEPS_PER_M:
        return None
    if place == 0:
        return "driftwood" if luck < 12 else None
    return "wrack" if luck < (70 if 2 * z < BEACH else 14) else None


def _below(place: int, luck: int, deep: int, steep: int, reef: int, more: int = 0) -> str | None:
    """And on the bed of the sea. The deeper the richer, but breath is short, and coral wants some light."""
    if deep < 2 * STEPS_PER_M or steep > 6 * STEPS_PER_M:
        return None
    rich = 64 + 192 * min(deep, RICH_M * STEPS_PER_M) // (RICH_M * STEPS_PER_M)  # of 256
    if place == 2:
        return _pick(tuple((name, chance * rich >> 8) for name, chance, under in _SEA_ORES if deep >= under * STEPS_PER_M), luck)
    first, last = (at * STEPS_PER_M for at in CORAL_M)
    light = min(max(last - deep, 0), last - first) * 256 // (last - first)
    much = 8 + max(reef, 0) * 900 // ONE  # it stands in reefs, with little between them
    if luck < min(much, 230) * (128 + rich // 2) * light >> 16:
        return _pick(_CORALS if deep < DIM_M * STEPS_PER_M else _DIM_CORALS, more & 15)
    meadow = min(max(-reef, 0) * 700 // ONE, 200)
    if 255 - luck >= meadow:
        return None
    if KELP_M[0] * STEPS_PER_M <= deep < KELP_M[1] * STEPS_PER_M and (more >> 4 & 3 or deep >= GRASS_M * STEPS_PER_M):
        return "kelp"
    return "seagrass" if deep < GRASS_M * STEPS_PER_M else None
