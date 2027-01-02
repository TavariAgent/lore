"""Sheets of pictures: one file with many tiles in a grid, each of which repeats.

    python -m world_base.view.sheets ground picture.png          all of its tiles
    python -m world_base.view.sheets ground picture.png grass    only this one, and the others stay as they are

An image AI paints them, and what comes from there is never quite right: lines are off by some dots, a neighbour reaches into a tile, tiles do
not go on at their far side, and one corner is lighter than another. So each tile is found, trimmed, evened out and sewn to itself, once, and
what comes out is kept in `world_assets/world_textures/sheets`. The game only cuts that up.
"""

import sys
from functools import lru_cache
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from PIL import Image

from .kit import Kit

WHERE: Final = Path(__file__).parents[2] / "world_assets" / "world_textures" / "sheets"
# What is on each, row by row. `ground` has the names of kit.TILES, and gravel besides.
SHEETS: Final[dict[str, tuple[str, ...]]] = {
    "ground": ("grass", "dry_grass", "dirt", "rock", "sand", "snow", "strata", "gravel",
               "bark", "planks", "blocks", "thatch", "hammered", "pebbles", "cooled", "granite"),
    "land": ("tilled", "mud", "leaves", "moss", "tundra", "ice", "seabed", "sandstone",
             "cobbles", "bricks", "shingles", "plaster", "marble", "linen", "leather", "mossy"),
}
ACROSS: Final = 4  # tiles in a row
SIDE: Final = 256  # dots along each
FIRST: Final = "bark", "strata"  # these are taken from here even if there are bought ones

OFF: Final = 0.03  # how far a line may lie from where it should, of a tile
TRIM: Final = 0.02  # what is cut off beside each line
OUTER: Final = 0.12  # and at the left and right end of the sheet: what is beyond the other end likes to reach in there
SEAM: Final = 0.12  # how wide the strip is in which a tile is sewn to itself
SHORT: Final = 0.25  # and by how much it may be cut shorter, if it goes on better from there
GRAIN: Final = 0.25  # how much of the finest grain counts as height
type Floats = npt.NDArray[np.float32]
type Dots = npt.NDArray[np.uint8]


def lines(grey: Floats, many: int) -> list[int]:
    """Where the tiles begin, along the second axis, and where the last one ends: where most changes at once, near where it should."""
    wide = grey.shape[1]
    jump = np.abs(np.diff(grey, axis=1)).mean(axis=0)
    found = [0]
    for n in range(1, many):
        at, off = round(wide * n / many), max(round(wide / many * OFF), 1)
        found.append(at - off + 1 + int(jump[at - off:at + off + 1].argmax()))
    return [*found, wide]


def cut(sheet: Image.Image, across: int = ACROSS) -> list[Floats]:
    """Its tiles, row by row, without what lies beside the lines."""
    whole = np.asarray(sheet.convert("RGB"), dtype=np.float32)
    grey: Floats = whole.mean(axis=2)
    columns, rows = lines(grey, across), lines(grey.T, across)
    out: list[Floats] = []
    for top, bottom in zip(rows, rows[1:], strict=False):
        for left, right in zip(columns, columns[1:], strict=False):
            wide, high = right - left, bottom - top
            west, east = (max(round(wide * (OUTER if outer else TRIM)), 1) for outer in (left == 0, right == columns[-1]))
            out.append(whole[top + max(round(high * TRIM), 1):bottom - max(round(high * TRIM), 1), left + west:right - east])
    return out


def evened(tile: Floats) -> Floats:
    """Without one side lighter than another. Only what is as large as a third of the tile goes, so spots and stones stay."""
    small = Image.fromarray(np.clip(tile, 0, 255).astype(np.uint8)).resize((3, 3), Image.Resampling.BOX)
    large = np.asarray(small.resize((tile.shape[1], tile.shape[0]), Image.Resampling.BICUBIC), dtype=np.float32)
    return np.asarray(tile * (tile.mean(axis=(0, 1)) / np.maximum(large, 1.0)), dtype=np.float32)


def sewn(tile: Floats) -> Floats:
    """A tile that goes on at its right side as it begins at its left. It ends where it looks most like its beginning, and the seam runs where
    the two differ least, so no stone is cut through if there is a way round it."""
    wide = tile.shape[1]
    strip = max(round(wide * SEAM), 4)
    start = tile[:, :strip]
    ends = range(round(wide * (1 - SHORT)) - strip, wide - strip + 1)
    size = min(ends, key=lambda at: float(((tile[:, at:at + strip] - start) ** 2).mean()) * (1 + 0.3 * (wide - strip - at) / wide))
    end = tile[:, size:size + strip]
    cost = ((end - start) ** 2).sum(axis=2)
    for row in range(1, len(cost)):  # the cheapest way down to each dot
        before = np.pad(cost[row - 1], 1, constant_values=np.inf)
        cost[row] += np.minimum(np.minimum(before[:-2], before[2:]), before[1:-1])
    at = int(cost[-1].argmin())
    way = np.zeros(len(cost), dtype=np.int64)
    for row in range(len(cost) - 1, -1, -1):
        low = max(at - 1, 0)
        at = low + int(cost[row, low:at + 2].argmin())
        way[row] = at
    past = np.arange(strip, dtype=np.float32) - way[:, None].astype(np.float32)
    soft: Floats = np.clip(past / 3 + 0.5, 0, 1).astype(np.float32)[..., None]  # over three dots
    soft[:, 0], soft[:, -1] = 0, 1
    out = tile[:, :size].copy()
    out[:, :strip] = end * (1 - soft) + start * soft
    return out


def mended(sheet: Image.Image, side: int = SIDE) -> list[Dots]:
    """Every tile of a sheet, `side` dots wide and high, and each goes on at all four sides."""
    out: list[Dots] = []
    for tile in cut(sheet):
        whole = sewn(sewn(evened(tile)).transpose(1, 0, 2)).transpose(1, 0, 2)
        image = Image.fromarray(np.clip(whole, 0, 255).astype(np.uint8))
        out.append(np.asarray(image.resize((side, side), Image.Resampling.LANCZOS)))
    return out


def heights(tile: Dots) -> Dots:
    """How high each dot stands, read off how bright it is. Large shapes count in full and grain hardly, or every grain of sand would be a pit."""
    grey = tile.mean(axis=2, dtype=np.float64)
    side = len(grey)
    waves = np.fft.fftfreq(side)[:, None] ** 2 + np.fft.fftfreq(side)[None, :] ** 2  # round and round, so it goes on at its edges
    large = np.fft.ifft2(np.fft.fft2(grey) * np.exp(-waves * 2 * (np.pi * side / 64) ** 2)).real
    high = large + GRAIN * (grey - large)
    low, top = np.percentile(high, (0.5, 99.5))
    out: Dots = np.clip((high - low) / max(float(top - low), 1e-6) * 255, 0, 255).astype(np.uint8)
    return out


@lru_cache(maxsize=None)
def _tiles(sheet: str) -> dict[str, Dots]:
    """What is kept of a sheet, or nothing if it isn't there."""
    path = WHERE / f"{sheet}.png"
    if not path.is_file():
        return {}
    whole = np.asarray(Image.open(path).convert("RGB"))
    side = len(whole) // ACROSS
    return {name: whole[n // ACROSS * side:(n // ACROSS + 1) * side, n % ACROSS * side:(n % ACROSS + 1) * side] for n, name in enumerate(SHEETS[sheet])}


def tile(name: str) -> tuple[Image.Image, Image.Image] | None:
    """What it looks like, and how high each dot of it stands."""
    for sheet, names in SHEETS.items():
        if name in names and (found := _tiles(sheet).get(name)) is not None:
            return Image.fromarray(found), Image.fromarray(heights(found))
    return None


def look(name: str, kit: Kit | None) -> tuple[Image.Image, Image.Image] | None:
    """The best there is of a kind of ground or stuff: from a sheet if that is better, or else bought, or else from a sheet after all."""
    ours = tile(name) if name in FIRST else None
    return ours or (kit.soil(name) if kit else None) or tile(name)


def keep(sheet: str, picture: Path, only: tuple[str, ...] = ()) -> Path:
    """Mend what was painted and put it where the game looks. Says what is wrong instead of keeping half of it."""
    names = SHEETS[sheet]
    if unknown := set(only) - set(names):
        raise ValueError(f"{sheet} has no {', '.join(sorted(unknown))}. It has {', '.join(names)}")
    was = _tiles(sheet)
    if only and not was:
        raise ValueError(f"there is no {sheet} yet to change a tile of")
    new = dict(zip(names, mended(Image.open(picture)), strict=True))
    out = Image.new("RGB", (ACROSS * SIDE, ACROSS * SIDE))
    for n, name in enumerate(names):
        out.paste(Image.fromarray(new[name] if not only or name in only else was[name]), (n % ACROSS * SIDE, n // ACROSS * SIDE))
    WHERE.mkdir(parents=True, exist_ok=True)
    out.save(WHERE / f"{sheet}.png", optimize=True)
    _tiles.cache_clear()
    return WHERE / f"{sheet}.png"


if __name__ == "__main__":
    print(f"kept in {keep(sys.argv[1], Path(sys.argv[2]), tuple(sys.argv[3:]))}")
