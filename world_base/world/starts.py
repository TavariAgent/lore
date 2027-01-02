"""Where players may begin: two that face each other over a sea, one on each of four more faces of the planet, and what lies round them. All are grassland.

The nearer to a start, the milder the land. How mild is told as levels: come with one of these, and what
lives there is a fair match. Whatever hunts there is as strong as that (elites.py), and nobody is kept out.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import astuple, dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np

from .biomes import Biome, by_humidity, find_home, gentle
from .coasts import facing
from .noise import ONE, lattice
from .planet import FACES
from .ring import FACE_QUADS, I64, QUAD_BITS, STEPS_PER_M
from .rivers import beside
from .surface import GENERATOR_VERSION
from .terrain import ARID, DRY, FROZEN, MILD, POLE_SEA, SHELVES, WET, Land, from_the_pole, giants, grow, seed_of

M: Final = STEPS_PER_M
SHIPPED: Final = Path(__file__).parents[2] / "world_assets" / "world_maps"

# The lands, mildest first, and the levels to come with. The order is their number in `kinds`.
LEVELS: Final[tuple[tuple[str, int, int], ...]] = (
    ("Ocean", 1, 12), ("Beach", 1, 4), ("Grassland", 1, 6), ("Savanna", 3, 10), ("Forest", 6, 15), ("Swamp", 10, 20),
    ("Desert", 12, 22), ("Jungle", 16, 30), ("Tundra", 20, 34), ("Ravine", 14, 26), ("Mountains", 24, 40), ("Giant", 45, 60),
    ("Polar", 250, 1000))
KINDS: Final = {name: n for n, (name, _, _) in enumerate(LEVELS)}
_NAMES: Final = ("Elderfield", "Harrowdown", "Mistleford", "Ravensgate", "Stonehollow", "Windmere", "Thornwick", "Ashenmoor",
                 "Larkrise", "Oldbarrow", "Fallowmere", "Greywater", "Hollin Vale", "Kestrel Heath", "Brackenholt", "Sallowfen")
SIX: Final = 6  # that is how many there are
RULE: Final = 2  # goes up when they are chosen in another way, or what was kept from before would still be used
RINGS_M: Final = (3_000, 15_000, 60_000)  # near, a day out, and far


@dataclass(frozen=True, slots=True)
class Start:
    name: str
    x: int  # steps
    y: int
    rings: tuple[int, ...]  # the level that nine tenths of the land asks for at most, out to each of RINGS_M


def kinds(land: Land) -> I64:
    """What each place is, as its number in LEVELS."""
    lands = [KINDS[each.value] for each in (Biome.DESERT, Biome.SAVANNA, Biome.GRASSLAND, Biome.FOREST, Biome.JUNGLE)]
    out: I64 = np.array(lands, dtype=np.int64)[np.digitize(land.humidity, (ARID, DRY, MILD, WET))]
    out = np.where((land.height >= 900 * M) & (land.humidity >= ARID), KINDS["Tundra"], out)
    out = np.where((land.height < 20 * M) & (land.humidity >= MILD), KINDS["Swamp"], out)
    out = np.where(land.mountain > ONE // 2, np.where(land.height > 7500 * M, KINDS["Giant"], KINDS["Mountains"]), out)
    out = np.where(land.ravine > ONE // 2, KINDS["Ravine"], out)
    out = np.where(land.height < 4 * M, KINDS["Beach"], out)
    out = np.where(land.height < 0, KINDS["Ocean"], out)
    return np.where(land.cold >= FROZEN, KINDS["Polar"], out)


def round_about(seed: int, x: int, y: int, reach_m: int, across: int, wet: bool = False) -> Land:
    """The land as a bird sees it: so many places each way, out to so far from the middle, given in steps."""
    step = max(2 * reach_m // 4 // across, 1)
    along = (np.arange(across, dtype=np.int64) - across // 2) * step
    qx, qy = np.meshgrid((x >> QUAD_BITS) + along, (y >> QUAD_BITS) + along)
    return grow(seed, qx, qy, step, wet=wet)


def rings(seed: int, x: int, y: int) -> tuple[int, ...]:
    """The level that nine tenths of the land round there asks for at most, out to each of RINGS_M."""
    most = np.array([high for _, _, high in LEVELS], dtype=np.int64)
    found: list[int] = []
    for reach in RINGS_M:
        level = np.sort(most[kinds(round_about(seed, x, y, reach, 60))].ravel())
        found.append(int(level[len(level) * 9 // 10]))
    return tuple(found)


def _mild(x: int, y: int) -> bool:
    """Well away from any pole, and on this side of its sea."""
    far = from_the_pole(x, y)
    return far is None or far > POLE_SEA[1] + SHELVES + 250_000  # a thousand km


def _on(seed: int, face: int) -> tuple[int, int]:
    """The best place to begin on a face: on grass, with a great mountain to be seen if the face has one."""
    mx, my = 2 * FACE_QUADS * face + FACE_QUADS // 2, FACE_QUADS // 2
    great = sorted((each for each in giants(seed, mx, my, 16_000_000) if _mild(each.x, each.y)), key=lambda each: (each.tall < 30_000, (each.x - mx) ** 2 + (each.y - my) ** 2, each.x))
    for each in great[:40]:
        spot = gentle(seed, each.x, each.y, each.wide, grass=True)
        if spot:
            return spot
    for n in range(100):  # no mountain, then. Anywhere will do
        way = lattice(seed, 95, np.array([face]), np.array([n]))[0]
        spot = gentle(seed, mx + (int(way) & 0xFFFFFF) % 4_000_000 - 2_000_000, my + (int(way) >> 24 & 0xFFFFFF) % 4_000_000 - 2_000_000, 0, grass=True)
        if spot:
            return spot
    raise RuntimeError(f"seed {seed} has no grass on face {face}")


def _out_of_the_way(seed: int, x: int, y: int) -> tuple[int, int]:
    """The same place, in steps, or the nearest grass beside it if a river comes through there. The land was looked at without them."""
    face = ((x >> QUAD_BITS) + FACE_QUADS // 2) // (2 * FACE_QUADS)
    left, own = 2 * FACE_QUADS * face, seed_of(seed, face)
    for far in range(0, 20_000, 1000):  # quads
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)) if far else ((0, 0),):
            qx, qy = (x >> QUAD_BITS) + dx * far, (y >> QUAD_BITS) + dy * far
            if beside(own, face, qx - left, qy, 500):
                continue
            land = grow(seed, np.array([[qx]]), np.array([[qy]]))
            if not far or land.height[0, 0] > max(int(land.water[0, 0]), 2 * M) and kinds(land)[0, 0] == KINDS["Grassland"]:
                return x + (dx * far << QUAD_BITS), y + (dy * far << QUAD_BITS)
    return x, y


def called(seed: int, n: int) -> str:
    """Every land has its names in an order of its own."""
    order: list[int] = np.argsort(lattice(seed, 96, np.arange(len(_NAMES)), np.zeros(len(_NAMES), dtype=np.int64)), kind="stable").tolist()
    return _NAMES[order[n]]


def find_starts(seed: int) -> tuple[Start, ...]:
    """All six: the two that face each other over a sea, and then the mildest first. Where whoever says nothing begins is the first. Takes a while: see `starts`.

    There is one on each face, and a second by the sea. So the face with the hardest land goes without."""
    found: list[Start] = []
    with ThreadPoolExecutor(FACES, "starts") as hands:
        others = [hands.submit(_on, seed, face) for face in range(1, FACES)]
        coasts = facing(seed, FACE_QUADS // 2, FACE_QUADS // 2) or (find_home(seed),)
        places = *coasts, *(each.result() for each in others)
    for n, (x, y) in enumerate(_out_of_the_way(seed, *each) for each in places):
        found.append(Start(called(seed, n), x, y, rings(seed, x, y)))

    def mild(each: Start) -> tuple[tuple[int, ...], int]:
        return tuple(reversed(each.rings)), each.x

    return (*sorted(found[: len(coasts)], key=mild), *sorted(found[len(coasts) :], key=mild))[:SIX]


def _file(seed: int, folder: Path, kind: str = "starts", rule: int = RULE) -> Path:
    return folder / f"{kind}_{seed}_v{GENERATOR_VERSION}_{rule}.json"


def keep(seed: int, found: tuple[Start, ...], folder: Path, kind: str = "starts", rule: int = RULE) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    _file(seed, folder, kind, rule).write_text(json.dumps([astuple(each) for each in found], indent=1), encoding="utf-8")


def kept(seed: int, folder: Path | None, many: int, kind: str = "starts", rule: int = RULE) -> tuple[Start, ...] | None:
    """What came with the game, or has been worked out on this machine before."""
    for where in (SHIPPED, folder):
        try:
            rows: Any = json.loads(_file(seed, where, kind, rule).read_text(encoding="utf-8")) if where else []
            old = tuple(Start(str(name), int(x), int(y), tuple(map(int, levels))) for name, x, y, levels in rows)
            if len(old) == many:
                return old
        except (OSError, ValueError, TypeError):
            continue
    return None


def starts(seed: int, folder: Path | None = None) -> tuple[Start, ...]:
    """The same, looked up if that is possible."""
    had = kept(seed, folder, SIX)
    if had is not None:
        return had
    found = find_starts(seed)
    if folder:
        keep(seed, found, folder)
    return found


assert {each.value for each in (Biome.DESERT, Biome.SAVANNA, Biome.GRASSLAND, Biome.FOREST, Biome.JUNGLE)} <= KINDS.keys()
assert by_humidity(ARID - 1) == Biome.DESERT and by_humidity(MILD - 1) == Biome.GRASSLAND
