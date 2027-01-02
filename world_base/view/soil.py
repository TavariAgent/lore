"""What the ground looks like close by: a picture for every kind of it, and how high each dot of that stands.

They come from our own sheets (sheets.py). The slopes come from the heights, here. Each is drawn toward a colour that the trees and all the
rest that is painted go with.
"""

from typing import Final

import numpy as np
import numpy.typing as npt
from PIL import Image

from . import sheets

# Name: how tall its relief is in metres, how many quads of 4 m it takes to repeat, how much its low and its high parts shine, of 1, which tile
# of our sheets it is, and what colour it is meant to have. The order is that of `GROUND_FRAGMENT` in shaders.py, which has the first two too: a test compares them.
SOILS: Final[dict[str, tuple[float, float, float, float, str, tuple[int, int, int]]]] = {
    "grass": (0.10, 1, 0.05, 0.30, "grass", (76, 110, 45)), "dry_grass": (0.09, 1, 0.05, 0.22, "dry_grass", (126, 120, 67)), "dirt": (0.02, 1, 0.10, 0.18, "dirt", (103, 81, 58)),
    "rock": (0.20, 2, 0.15, 0.45, "cliff", (115, 112, 106)), "sand": (0.12, 2, 0.12, 0.25, "sand", (207, 182, 128)), "snow": (0.11, 2, 0.35, 0.65, "snow", (232, 236, 242)), "strata": (0.22, 2, 0.12, 0.35, "slate", (115, 112, 106)),
    "fallen": (0.09, 0.5, 0.08, 0.25, "fallen", (150, 78, 34)), "meadow": (0.08, 0.5, 0.05, 0.30, "meadow", (88, 120, 44)),
    "forest_floor": (0.07, 0.5, 0.05, 0.20, "forest floor", (82, 76, 36)), "thin_snow": (0.05, 0.5, 0.30, 0.55, "thin snow", (206, 212, 208)),
}
KEEPS: Final = 0.9  # how far a tile is drawn to that
SHADE: Final = 0.3  # how much darker than the middle the lowest dot is, and how much lighter the highest: far off this is all that is left of the relief
type Dots = npt.NDArray[np.uint8]
type Heights = npt.NDArray[np.float32]


def slopes(high: Heights, name: str) -> Dots:
    """For every dot how it leans east and north, how high it stands, and how it shines."""
    tall, repeats, low, shine, *_ = SOILS[name]
    least, most = np.percentile(high, (0.5, 99.5))
    high = np.clip((high - least) / max(float(most - least), 1e-6), 0, 1).astype(np.float32)
    per_metre = len(high) / (4 * repeats)
    lean = [(np.roll(high, 1, axis) - np.roll(high, -1, axis)) * tall * per_metre / 2 for axis in (1, 0)]
    long = np.sqrt(1 + lean[0] ** 2 + lean[1] ** 2)
    parts = [lean[0] / long * 0.5 + 0.5, lean[1] / long * 0.5 + 0.5, high, low + (shine - low) * high]
    return np.asarray((np.stack(parts, axis=-1) * 255 + 0.5).astype(np.uint8))


def soils() -> tuple[Dots, Dots]:
    """Every colour and every relief, layer by layer."""
    found = {name: sheets.tile(row[4]) for name, row in SOILS.items()}
    side = max(colour.width for colour, _ in found.values())  # they lie in one stack, so all are as large as the largest
    colours: list[Dots] = []
    reliefs: list[Dots] = []
    for name, pair in found.items():
        colour, high = (np.asarray(each.resize((side, side), Image.Resampling.BICUBIC), dtype=np.float32) for each in pair)
        towards = 1 + KEEPS * (np.array(SOILS[name][5], dtype=np.float32) / colour.mean(axis=(0, 1)) - 1)
        light = 1 + SHADE * (high - high.mean()) / 127.5
        colours.append(np.clip(colour * towards * light[..., None], 0, 255).astype(np.uint8))
        reliefs.append(slopes(high, name))
    return np.stack(colours), np.stack(reliefs)
