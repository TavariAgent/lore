"""What the ground is covered with: seven pictures that repeat, how high every dot of them stands, and how it shines.

They come from our own sheets (sheets.py) or, if they are packed, from the bought HoaKit textures (kit.py), whichever is better. Those have
heights of their own, and ours are read off how bright they are. Either way the slopes come from the heights, here. The small pictures in
`tile_textures` say what colour each is meant to have, and are all there is if the sheets are missing.
"""

from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from PIL import Image

from . import sheets
from .kit import Kit

OURS: Final = Path(__file__).parents[2] / "world_assets" / "world_textures" / "tile_textures"

# Name: how tall its relief is in metres, how many quads of 4 m it takes to repeat, and how much its low and its high parts shine, of 1.
# The order is that of `GROUND_FRAGMENT` in shaders.py, which has these numbers too: a test compares them.
SOILS: Final[dict[str, tuple[float, int, float, float]]] = {
    "grass": (0.10, 1, 0.05, 0.30), "dry_grass": (0.09, 1, 0.05, 0.22), "dirt": (0.02, 1, 0.10, 0.18), "rock": (0.20, 2, 0.15, 0.45),
    "sand": (0.12, 2, 0.12, 0.25), "snow": (0.14, 2, 0.35, 0.65), "strata": (0.22, 2, 0.12, 0.35),
}
KEEPS: Final = 0.7  # how far a large picture is drawn to the colour of our small one
type Dots = npt.NDArray[np.uint8]
type Heights = npt.NDArray[np.float32]


def _soft(what: Heights, times: int) -> Heights:
    """Blurred a little, over the edges and round."""
    for _ in range(times):
        for axis in (0, 1):
            what = ((np.roll(what, 1, axis) + what * 2 + np.roll(what, -1, axis)) / 4).astype(np.float32)
    return what


def _ours(name: str) -> tuple[Dots, Heights]:
    """One of our own pictures. Its bright dots stand high."""
    colour = np.asarray(Image.open(OURS / f"{'rock' if name == 'strata' else name}.png").convert("RGB"))
    high = _soft(colour.mean(axis=2, dtype=np.float32), 1)
    if name == "strata":  # rock again, in beds that lie on each other
        size = len(colour)
        y, x = np.mgrid[0:size, 0:size] / size * 2 * np.pi
        beds = np.sin(3 * y + 0.5 * np.sin(x)) + 0.6 * np.sin(7 * y + 0.7 * np.sin(2 * x + 1)) + 0.3 * np.sin(16 * y + np.sin(x))
        high = high * 0.4 + (np.tanh(beds * 2.5) * 40).astype(np.float32)
        colour = np.clip(colour * (1 + 0.16 * np.tanh(beds * 2.5))[..., None], 0, 255).astype(np.uint8)
    return colour, high


def slopes(high: Heights, name: str) -> Dots:
    """For every dot how it leans east and north, how high it stands, and how it shines."""
    tall, repeats, low, shine = SOILS[name]
    least, most = np.percentile(high, (0.5, 99.5))
    high = np.clip((high - least) / max(float(most - least), 1e-6), 0, 1).astype(np.float32)
    per_metre = len(high) / (4 * repeats)
    lean = [(np.roll(high, 1, axis) - np.roll(high, -1, axis)) * tall * per_metre / 2 for axis in (1, 0)]
    long = np.sqrt(1 + lean[0] ** 2 + lean[1] ** 2)
    parts = [lean[0] / long * 0.5 + 0.5, lean[1] / long * 0.5 + 0.5, high, low + (shine - low) * high]
    return np.asarray((np.stack(parts, axis=-1) * 255 + 0.5).astype(np.uint8))


def soils(kit: Kit | None) -> tuple[Dots, Dots, bool]:
    """Every colour and every relief, layer by layer, and whether they are the large ones."""
    found = [sheets.look(name, kit) for name in SOILS]
    large = all(found)
    side = max((pair[0].width for pair in found if pair), default=0)  # they lie in one stack, so all are as large as the largest
    colours: list[Dots] = []
    reliefs: list[Dots] = []
    for name, pair in zip(SOILS, found, strict=True):
        if large and pair:
            theirs, high = (np.asarray(each.resize((side, side), Image.Resampling.BICUBIC), dtype=np.float32) for each in pair)
            towards = _ours(name)[0].mean(axis=(0, 1)) / theirs.mean(axis=(0, 1))  # the trees and all the rest are painted to go with ours
            colour = np.clip(theirs * (1 + KEEPS * (towards - 1)), 0, 255).astype(np.uint8)
        else:
            colour, high = _ours(name)
        colours.append(colour)
        reliefs.append(slopes(high, name))
    return np.stack(colours), np.stack(reliefs), large
