"""Names for the land. Humidity picks the biome, altitude can overrule it.

Mountains and ravines are features, not biomes: they come from the plates and the
carve, and take the name of whatever biome they stand in. Snow is only a colour on
high ground, so a snowy peak still belongs to its biome. "Jungle Mountains" and
"Desert Mountains" are both just mountains, somewhere.
"""

from enum import StrEnum
from typing import Final

import numpy as np
import numpy.typing as npt

from .lakes import SORTS
from .noise import ONE
from .planet import home_all
from .ring import FACE_QUADS, I64, QUAD_BITS, STEPS_PER_M
from .seasons import NAMES, shares
from .terrain import ARID, CUT, DRY, FROZEN, MILD, ORDINARY_M, SEA_LEVEL, WET, Land, giants, grow, lakes_near

M: Final = STEPS_PER_M

SHELF_M: Final = -200
BEACH_M: Final = 4
SWAMP_M: Final = 20  # wet land lower than this never drains
TUNDRA_M: Final = 900
COLD_BITS: Final = 26


class Biome(StrEnum):
    DEEP_OCEAN = "Deep Ocean"
    SHALLOWS = "Shallows"
    BEACH = "Beach"
    DESERT = "Desert"
    SAVANNA = "Savanna"
    GRASSLAND = "Grassland"
    SWAMP = "Swamp"
    FOREST = "Forest"
    JUNGLE = "Jungle"
    TUNDRA = "Tundra"


_SEASONED: Final = (Biome.GRASSLAND, Biome.FOREST)  # where it may always be spring, autumn or winter: see seasons.py


def by_humidity(humidity: int) -> Biome:
    if humidity < ARID:
        return Biome.DESERT
    if humidity < DRY:
        return Biome.SAVANNA
    if humidity < MILD:
        return Biome.GRASSLAND
    return Biome.FOREST if humidity < WET else Biome.JUNGLE


def biome_at(height: int, humidity: int) -> Biome:
    if height < SEA_LEVEL:
        return Biome.SHALLOWS if height >= SHELF_M * M else Biome.DEEP_OCEAN
    if height < BEACH_M * M:
        return Biome.BEACH
    if height >= TUNDRA_M * M and humidity >= ARID:
        return Biome.TUNDRA
    if height < SWAMP_M * M and humidity >= MILD:
        return Biome.SWAMP
    return by_humidity(humidity)


def name_at(height: int, climate: int, water: int = SEA_LEVEL) -> str:
    """The full name, such as "Jungle Mountains", from a corner's packed climate and how high water stands there."""
    humidity, mountain, ravine = (climate >> shift & 0xFF for shift in (0, 8, 16))
    if water & 1 and height < water:  # it runs: see rivers.py
        return "River"
    if climate >> COLD_BITS >= FROZEN:
        return f"Polar {'Lake' if water > SEA_LEVEL else 'Sea'}" if height < water else (
            f"Polar {'Ravine' if ravine > 127 else 'Snow' if mountain <= 127 else 'Mountains' if height < ORDINARY_M * M else 'Giant'}")
    if water > SEA_LEVEL and height < water:
        return "Lake" if ravine <= 127 else "Ravine Pool"
    humidity = humidity * ONE // 255
    if height >= BEACH_M * M:
        if ravine > 127:
            return f"{by_humidity(humidity)} Ravine"
        if mountain > 127:  # named for what grows at its feet, snow on top or not
            return f"{by_humidity(humidity)} {'Mountains' if height < ORDINARY_M * M else 'Giant'}"
    return biome_at(height, humidity)


def in_season(name: str, which: int, much: int) -> str:
    """What a place is called that has so much of a season, of 256. All that lives in a forest lives in these too, so that word stays."""
    return NAMES[which] if much >= 128 and name in _SEASONED else name


def pack(land: Land) -> I64:
    """Humidity, mountain and ravine in one integer, a byte each, and above them how much of a pole it is. Signed and sent as is.
    Bits 24 and 25 are left free for the screen."""

    def byte(value: I64) -> I64:
        return value * 255 >> 16

    return byte(land.humidity) | byte(land.mountain) << 8 | byte(land.ravine) << 16 | land.cold << COLD_BITS


def find_home(seed: int) -> tuple[int, int]:
    """A gentle place to start: open grass with a giant on its horizon, the nearest to the middle of face 0."""
    middle = FACE_QUADS // 2
    great = [each for each in giants(seed, middle, middle, 8_000_000) if each.tall > 45_000]
    great.sort(key=lambda each: (each.x - middle) ** 2 + (each.y - middle) ** 2)
    for grass in (True, False):  # or a forest, if none of them has open grass
        for each in great:
            spot = gentle(seed, each.x, each.y, each.wide, grass)
            if spot:
                return spot
    raise RuntimeError(f"seed {seed} has no giant with green lowland near it")


def gentle(seed: int, from_x: int, from_y: int, wide: int, grass: bool = False) -> tuple[int, int] | None:
    """Green lowland a good way south of a giant with its middle here, where it can be seen whole. All in quads."""
    along = np.arange(-60, 61, dtype=np.int64) * 1249  # 5 km apart, 300 km each way
    dx, dy = (axis.ravel() for axis in np.meshgrid(along, along))
    x, y = from_x + dx, from_y - wide - 50_000 + dy
    away = (x - from_x) ** 2 + (y - from_y) ** 2
    land = grow(seed, x, y, wet=False)
    good = (land.height > 25 * M) & (land.height < 250 * M) & (land.humidity > (DRY + MILD) // 2)
    good &= (land.humidity < (MILD if grass else WET)) & (land.mountain == 0) & (land.ravine == 0)
    good &= away > (wide + 25_000) ** 2
    good &= shares(seed, x, y, land.humidity).sum(axis=1) == 0  # nobody begins in the snow
    near = np.argsort(np.where(good, dx * dx + dy * dy, np.iinfo(np.int64).max), kind="stable")
    near = near[:min(int(good.sum()), 60)]
    if not len(near):
        return None
    around = np.arange(-600, 601, 40, dtype=np.int64)  # nothing wild within 2.4 km of the door
    ax, ay = (axis.ravel() for axis in np.meshgrid(around[::6], around[::6]))
    for n in near[_calm(grow(seed, x[near, None] + ax, y[near, None] + ay, wet=False)).all(axis=1)].tolist():  # a few places of every yard first, all at once
        east, north = np.meshgrid(x[n] + around, y[n] + around)
        if not _calm(grow(seed, east, north, wet=False)).all():
            continue
        door = doorstep(seed, int(x[n]), int(y[n]))
        if door:
            return door
    return None


def _calm(land: Land) -> npt.NDArray[np.bool_]:
    return np.asarray((land.ravine == 0) & (land.mountain == 0) & (land.height > 8 * M), dtype=np.bool_)


def doorstep(seed: int, x: int, y: int) -> tuple[int, int] | None:
    """The nearest dry spot to this one, in quads. Lakes are welcome, but not over the door. It may stand a little to the side."""
    aside = np.arange(-100, 101, 10, dtype=np.int64)
    ax, ay = (axis.ravel() for axis in np.meshgrid(aside, aside))
    dry = grow(seed, x + ax, y + ay).water == 0
    if not dry.any():
        return None
    door = np.where(dry, ax * ax + ay * ay, 1 << 40).argmin()
    return int(x + ax[door]) << QUAD_BITS, int(y + ay[door]) << QUAD_BITS


def nearest(seed: int, x: int, y: int, name: str) -> tuple[int, int] | None:
    """The nearest land of this kind, in steps. Looks close by first, then farther and farther out."""
    here_x, here_y = x >> QUAD_BITS, y >> QUAD_BITS
    if name in ("Lake", "Ravine Pool"):
        for reach in (800, 5000, 20_000):
            for lake in lakes_near(seed, here_x, here_y, reach):
                if SORTS[lake.sort].ravine == (name == "Ravine Pool"):
                    return lake.x << QUAD_BITS, lake.y << QUAD_BITS
        return None
    for apart in (25, 250, 2500, 25_000):  # quads between the places looked at
        along = np.arange(-150, 151, dtype=np.int64) * apart
        dx, dy = (axis.ravel() for axis in np.meshgrid(along, along))
        qx, qy = home_all(here_x + dx, here_y + dy, FACE_QUADS)
        land = grow(seed, qx, qy, wet=CUT if apart < 2500 else False)  # a river changes what it comes through, but over whole countries they would take minutes to find
        climate = pack(land)
        sought: tuple[str, ...] = (name,)
        fits = np.ones(len(qx), dtype=np.bool_)
        if name in NAMES or name in _SEASONED:
            much = shares(seed, qx, qy, land.humidity)
            if name in NAMES:
                sought, fits = _SEASONED, (much[:, NAMES.index(name)] > 0.8) & (land.cold == 0)
            else:
                fits = much.sum(axis=1) < 0.2
        for n in np.argsort(dx * dx + dy * dy, kind="stable").tolist():
            if fits[n] and name_at(int(land.height[n]), int(climate[n])) in sought:
                return int(qx[n]) << QUAD_BITS, int(qy[n]) << QUAD_BITS
    return None
