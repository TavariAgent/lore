"""Sheets of pictures: one file with many tiles in a grid, each of which repeats, and a second file with how high every dot of them stands.

    python -m world_base.view.sheets outdoors layer.zip          all of its tiles
    python -m world_base.view.sheets outdoors layer.zip grass    only this one, and the others stay as they are

An image AI paints them, and another one reads from that how high each dot stands. What comes from there is never quite right: lines are off by
some dots, a neighbour reaches into a tile, tiles do not go on at their far side, and one corner is lighter than another. So each tile is found,
trimmed, evened out and sewn to itself, once, and what comes out is kept in `world_assets/world_textures/sheets`. The game only cuts that up.

Leaves have holes between them, and a third file says where. The one that reads heights knows nothing of holes: it paints them grey, or leaves them the
pink they were marked with. If the picture as it was painted lies in the same folder as `painted.png`, colours and holes are taken from that.
If there is nothing else in it, the heights are guessed: a leaf is highest in its middle, and where it is light.
"""

import io
import sys
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from PIL import Image

WHERE: Final = Path(__file__).parents[2] / "world_assets" / "world_textures" / "sheets"
# What is on each, row by row. If two have the same, the upper one is used. Those with four tiles have them twice as fine.
SHEETS: Final[dict[str, tuple[str, ...]]] = {
    "outdoors": ("cliff", "floor", "gravel", "grass"),
    "plain": ("sand", "snow", "dry_grass", "dirt"),
    "deep": ("charred", "slate", "glowmoss", "obsidian"),
    "cursed": ("cursed", "gnarled", "tar", "temple"),
    "ground": ("grass", "dry_grass", "dirt", "rock", "sand", "snow", "strata", "gravel",
               "bark", "planks", "blocks", "thatch", "hammered", "pebbles", "cooled", "granite"),
    "land": ("tilled", "mud", "leaves", "moss", "tundra", "ice", "seabed", "sandstone",
             "cobbles", "bricks", "shingles", "plaster", "marble", "linen", "leather", "mossy"),
    "leaves": ("oak", "pine", "jungle", "acacia"),
    "seasons": ("autumn", "snowy oak", "snowy pine", "mangrove"),
    "blooms": ("cherry", "spring oak", "birch", "maple"),
    "floors": ("fallen", "meadow", "forest floor", "thin snow"),
}
HOLED: Final = "leaves", "seasons", "blooms"
OPEN: Final = 0.33  # of a tile of leaves, that much is hole: the lowest leaves go too, or a crown would be a wall
SIDE: Final = 1024  # dots along a whole sheet

OFF: Final = 0.03  # how far a line may lie from where it should, of a tile
TRIM: Final = 0.02  # what is cut off beside each line
SEAM: Final = 0.12  # how wide the strip is in which a tile is sewn to itself
SHORT: Final = 0.25  # and by how much it may be cut shorter, if it goes on better from there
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


def cut(whole: Floats, across: int) -> list[Floats]:
    """Its tiles, row by row, without what lies beside the lines."""
    grey: Floats = whole[..., :3].mean(axis=2)
    columns, rows = lines(grey, across), lines(grey.T, across)
    out: list[Floats] = []
    for top, bottom in zip(rows, rows[1:], strict=False):
        for left, right in zip(columns, columns[1:], strict=False):
            x, y = max(round((right - left) * TRIM), 1), max(round((bottom - top) * TRIM), 1)
            out.append(whole[top + y:bottom - y, left + x:right - x])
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


def _softly(what: Floats, by: int) -> Floats:
    """The mean of all that is so near, round and round."""
    summed = np.pad(what.astype(np.float64), ((by + 1, by), (by + 1, by), (0, 0)), mode="wrap").cumsum(0).cumsum(1)
    wide = 2 * by + 1
    return np.asarray((summed[wide:, wide:] - summed[:-wide, wide:] - summed[wide:, :-wide] + summed[:-wide, :-wide]) / wide**2, dtype=np.float32)


def holed(colour: Image.Image) -> tuple[Floats, Floats]:
    """Leaves without what shows between them, and how solid each dot is, of 1. Their colour goes on a little into the holes, so no rim of another shows."""
    if colour.mode == "RGBA":
        whole = np.asarray(colour, dtype=np.float32)
        rgb, solid = whole[..., :3].copy(), whole[..., 3] / 255
    else:
        rgb = np.asarray(colour.convert("RGB"), dtype=np.float32).copy()
        pink = (rgb[..., 0] > 190) & (rgb[..., 2] > 190) & (rgb[..., 1] < 90)
        behind = pink if pink.mean() > 0.01 else (np.ptp(rgb, axis=2) < 10) & (np.abs(rgb.mean(axis=2) - 128) < 32)
        if behind.mean() < 0.005:
            raise ValueError("there are no holes between these leaves")
        solid = np.clip((np.abs(rgb - np.median(rgb[behind], axis=0)).max(axis=2) - 14) / 14, 0, 1)
    sure = (solid > 0.95).astype(np.float32)[..., None]
    left = sure[..., 0] == 0
    for by in (2, 6, 20, 60):
        share = _softly(sure, by)
        here = left & (share[..., 0] > 0.02)
        rgb[here] = (_softly(rgb * sure, by) / np.maximum(share, 1e-3))[here]
        left &= ~here
    return rgb, solid.astype(np.float32)


def leafy(colour: Image.Image, high: Image.Image, across: int) -> list[tuple[Dots, Dots, Dots]]:
    """As `mended`, with how solid every dot is."""
    rgb, solid = holed(colour)
    tall = np.asarray(high.convert("L").resize(colour.size), dtype=np.float32)
    side = SIDE // across
    out: list[tuple[Dots, Dots, Dots]] = []
    for tile in cut(np.dstack([rgb, tall * solid, solid * 255]), across):
        tile = np.dstack([evened(tile[..., :3]), tile[..., 3:]])
        tile = sewn(sewn(tile).transpose(1, 0, 2)).transpose(1, 0, 2)
        red, green, blue, stands, full = (np.asarray(Image.fromarray(tile[..., n]).resize((side, side), Image.Resampling.LANCZOS)) for n in range(5))
        up = stretched(stands)
        least = float(np.quantile(up, OPEN)) / 255
        full = np.minimum(full, np.clip((up / 255.0 - least) / 0.04 + 0.5, 0, 1) * 255)
        out.append((np.clip(np.dstack([red, green, blue]), 0, 255).astype(np.uint8), up, np.clip(full, 0, 255).astype(np.uint8)))
    return out


def mended(colour: Image.Image, high: Image.Image, across: int) -> list[tuple[Dots, Dots]]:
    """Every tile of a sheet, what it looks like and how high it stands, and each goes on at all four sides. Both are cut and sewn in the same places."""
    whole = np.dstack([np.asarray(colour.convert("RGB"), dtype=np.float32), np.asarray(high.convert("L").resize(colour.size), dtype=np.float32)])
    side = SIDE // across
    out: list[tuple[Dots, Dots]] = []
    for tile in cut(whole, across):
        tile = np.dstack([evened(tile[..., :3]), tile[..., 3:]])
        tile = sewn(sewn(tile).transpose(1, 0, 2)).transpose(1, 0, 2)
        red, green, blue, stands = (np.asarray(Image.fromarray(tile[..., n]).resize((side, side), Image.Resampling.LANCZOS)) for n in range(4))
        out.append((np.clip(np.dstack([red, green, blue]), 0, 255).astype(np.uint8), stretched(stands)))
    return out


def stretched(high: Floats) -> Dots:
    """From the lowest to the highest there is. What was nearly flat came in few steps, and those are smoothed, or they would be stairs."""
    low, top = np.percentile(high, (0.5, 99.5))
    spread = max(float(top - low), 1e-6)
    waves = np.fft.fftfreq(len(high))[:, None] ** 2 + np.fft.fftfreq(len(high))[None, :] ** 2  # round and round, so it goes on at its edges
    soft = np.fft.ifft2(np.fft.fft2(high) * np.exp(-waves * 2 * (np.pi * min(60 / spread, 3)) ** 2)).real
    out: Dots = np.clip((soft - low) / spread * 255, 0, 255).astype(np.uint8)
    return out


@lru_cache(maxsize=None)
def _tiles(sheet: str) -> dict[str, tuple[Dots, Dots]]:
    """What is kept of a sheet, or nothing if it isn't there."""
    paths = WHERE / f"{sheet}.jpg", WHERE / f"{sheet}_height.png"
    if not all(path.is_file() for path in paths):
        return {}
    colour, high = np.asarray(Image.open(paths[0]).convert("RGB")), np.asarray(Image.open(paths[1]).convert("L"))
    names = SHEETS[sheet]
    across = round(len(names) ** 0.5)
    side = len(colour) // across
    spots = ((n // across * side, n % across * side) for n in range(len(names)))
    return {name: (colour[top:top + side, left:left + side], high[top:top + side, left:left + side]) for name, (top, left) in zip(names, spots, strict=True)}


def tile(name: str) -> tuple[Image.Image, Image.Image]:
    """What it looks like, and how high each dot of it stands."""
    for sheet, names in SHEETS.items():
        if name in names and name in (found := _tiles(sheet)):
            return Image.fromarray(found[name][0]), Image.fromarray(found[name][1])
    raise KeyError(f"no sheet in {WHERE} has {name}")


@lru_cache(maxsize=None)
def _holes(sheet: str) -> dict[str, Dots]:
    path = WHERE / f"{sheet}_solid.png"
    if not path.is_file():
        return {}
    whole, names = np.asarray(Image.open(path).convert("L")), SHEETS[sheet]
    across = round(len(names) ** 0.5)
    side = len(whole) // across
    return {name: whole[n // across * side:(n // across + 1) * side, n % across * side:(n % across + 1) * side] for n, name in enumerate(names)}


def solid(name: str) -> Image.Image:
    """Where a tile of leaves has any, and where one looks through it."""
    return Image.fromarray(next(_holes(sheet) for sheet in HOLED if name in SHEETS[sheet])[name])


def guessed(painted: Image.Image) -> Image.Image:
    """How high leaves stand, if nobody has said: higher the farther from a hole, and the lighter they are for where they are."""
    rgb, solid = holed(painted)
    light = rgb.mean(axis=2, keepdims=True)
    around = _softly(light, max(painted.width // 32, 2))
    inside = _softly(solid[..., None], max(painted.width // 80, 2))
    high = 0.5 * inside**2 + 0.5 * np.clip(0.5 + (light - around) / 110, 0, 1)
    return Image.fromarray(np.clip(high[..., 0] * solid * 255, 0, 255).astype(np.uint8))


def opened(where: Path) -> tuple[Image.Image, Image.Image]:
    """Colours and heights, out of the zip that they came in or the folder that it was unpacked to."""
    wanted = "basecolor.png", "height.png"
    if where.is_dir():
        if (where / "painted.png").is_file() and not (where / "height.png").is_file():
            painted = Image.open(where / "painted.png")
            return painted, guessed(painted)
        colour, high = (Image.open(where / name) for name in wanted)
        return Image.open(where / "painted.png") if (where / "painted.png").is_file() else colour, high
    with zipfile.ZipFile(where) as packed:
        names = {name.rsplit("/", 1)[-1]: name for name in packed.namelist()}
        if missing := [name for name in wanted if name not in names]:
            raise ValueError(f"{where.name} has no {' and no '.join(missing)}")
        colour, high = (Image.open(io.BytesIO(packed.read(names[name]))) for name in wanted)
    return colour, high


def keep(sheet: str, where: Path, only: tuple[str, ...] = ()) -> Path:
    """Mend what was painted and put it where the game looks. Says what is wrong instead of keeping half of it."""
    names = SHEETS[sheet]
    if unknown := set(only) - set(names):
        raise ValueError(f"{sheet} has no {', '.join(sorted(unknown))}. It has {', '.join(names)}")
    was: dict[str, tuple[Dots, ...]] = {name: (*pair, _holes(sheet)[name]) if sheet in HOLED else pair for name, pair in _tiles(sheet).items()}
    if only and not was:
        raise ValueError(f"there is no {sheet} yet to change a tile of")
    across = round(len(names) ** 0.5)
    found: list[tuple[Dots, ...]] = [*(leafy if sheet in HOLED else mended)(*opened(where), across)]
    new = dict(zip(names, found, strict=True))
    colours, heights, solids = (Image.new(mode, (SIDE, SIDE)) for mode in ("RGB", "L", "L"))
    for n, name in enumerate(names):
        for whole, part in zip((colours, heights, solids), new[name] if not only or name in only else was[name], strict=False):
            whole.paste(Image.fromarray(part), (n % across * SIDE // across, n // across * SIDE // across))
    WHERE.mkdir(parents=True, exist_ok=True)
    colours.save(WHERE / f"{sheet}.jpg", quality=93, subsampling=0, optimize=True)  # a browser fetches them, and as PNG they are four times as much
    heights.save(WHERE / f"{sheet}_height.png", optimize=True)
    if sheet in HOLED:
        solids.save(WHERE / f"{sheet}_solid.png", optimize=True)
    _tiles.cache_clear()
    _holes.cache_clear()
    return WHERE / f"{sheet}.jpg"


if __name__ == "__main__":
    print(f"kept in {keep(sys.argv[1], Path(sys.argv[2]), tuple(sys.argv[3:]))}")
