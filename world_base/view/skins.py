"""The look of what grows and of what is made: small pictures, painted here from numbers, and how deep each of them is.

Each covers a metre with 32 by 32 dots. They are ours, so they can go anywhere the code goes. To change one, change its row in
`SKINS`: a colour, how much it varies, and the way its grain runs. Those in `LARGE` have a large picture instead, from our
sheets (sheets.py), with heights of its own, drawn toward these colours.
"""

from typing import Final, NamedTuple

import numpy as np
import numpy.typing as npt
from PIL import Image

from . import sheets

SIDE: Final = 32
FINE: Final = 256  # dots along each picture on the card, whoever painted it
type Dots = npt.NDArray[np.float64]
type Bytes = npt.NDArray[np.uint8]

# Name: red, green, blue; how rough; grain: "" none, "v" upright, "h" level, "o" lumps, "l" leaves with holes between
# them, "p" planks, "w" wood along its grain and "u" the same upright, "b" bricks, "m" metal, "r" plates with rivets; and a second colour for its flecks, with how many of 100 dots have it.
SKINS: Final[dict[str, tuple[tuple[int, int, int], float, str, tuple[int, int, int], int]]] = {
    "bark": ((118, 90, 64), 0.30, "v", (72, 53, 38), 22), "leaf": ((74, 124, 48), 0.30, "l", (122, 168, 70), 14),
    "jungle": ((40, 104, 46), 0.34, "l", (96, 158, 60), 12), "moss": ((86, 106, 52), 0.30, "l", (128, 134, 78), 18),
    "dry": ((150, 142, 62), 0.26, "l", (190, 172, 90), 16), "needle": ((38, 82, 56), 0.30, "l", (70, 116, 78), 12),
    "petal": ((206, 96, 140), 0.18, "o", (246, 220, 120), 16), "stalk": ((96, 136, 58), 0.16, "v", (70, 104, 44), 10),
    "mushroom": ((196, 70, 58), 0.12, "o", (240, 226, 206), 12), "cactus": ((62, 122, 66), 0.14, "v", (206, 210, 160), 6),
    "stone": ((122, 122, 126), 0.18, "o", (92, 92, 98), 14), "coal": ((96, 96, 100), 0.18, "o", (26, 26, 30), 34),
    "copper": ((118, 112, 108), 0.16, "o", (206, 118, 66), 26), "tin": ((116, 118, 120), 0.16, "o", (206, 212, 216), 24),
    "iron": ((112, 106, 104), 0.16, "o", (172, 104, 78), 28), "mithril": ((70, 78, 96), 0.16, "o", (130, 226, 240), 24),
    "wood": ((158, 116, 70), 0.14, "p", (122, 86, 50), 6), "brick": ((132, 130, 134), 0.12, "b", (104, 104, 110), 8),
    "thatch": ((184, 156, 84), 0.24, "h", (146, 120, 60), 18), "metal": ((158, 162, 170), 0.06, "m", (196, 200, 208), 6),
    "ghost": ((120, 200, 255), 0.05, "g", (210, 240, 255), 0), "earth": ((112, 84, 56), 0.20, "o", (84, 62, 42), 16),
    "basalt": ((62, 57, 60), 0.34, "o", (24, 21, 24), 20),
    "diamond": ((188, 226, 240), 0.42, "m", (250, 254, 255), 5), "ruby": ((176, 24, 44), 0.42, "m", (255, 116, 120), 5),
    "sapphire": ((34, 72, 190), 0.42, "m", (128, 176, 255), 5), "emerald": ((20, 142, 74), 0.42, "m", (130, 244, 170), 5),
    "sulfur": ((128, 122, 96), 0.18, "o", (236, 208, 52), 36),
    "lamp": ((250, 196, 104), 0.12, "o", (255, 236, 170), 30), "ice": ((160, 204, 226), 0.12, "o", (226, 242, 250), 16),
    "amber": ((96, 78, 58), 0.20, "o", (255, 166, 38), 40), "quartz": ((214, 204, 220), 0.36, "m", (255, 250, 255), 5),
    "void": ((58, 30, 104), 0.42, "m", (178, 122, 255), 5),
    "crag": ((150, 146, 140), 0.20, "h", (112, 108, 104), 14),
    "iron plate": ((98, 100, 105), 0.10, "r", (140, 108, 88), 7), "steel plate": ((146, 155, 170), 0.05, "r", (170, 180, 196), 4),
    "berry": ((186, 26, 58), 0.16, "o", (240, 120, 130), 5),
    "barred": ((255, 96, 76), 0.05, "g", (255, 205, 190), 0),
    "coral": ((224, 92, 104), 0.20, "o", (255, 176, 160), 18), "sun coral": ((236, 158, 62), 0.20, "o", (255, 222, 140), 18),
    "sea fan": ((138, 82, 176), 0.20, "o", (206, 160, 232), 18),
    "brain coral": ((178, 168, 84), 0.26, "o", (112, 116, 58), 26), "table coral": ((96, 148, 158), 0.20, "o", (176, 214, 206), 16), "tube sponge": ((226, 190, 70), 0.20, "o", (160, 112, 44), 16),
    "kelp": ((112, 122, 44), 0.24, "h", (156, 152, 66), 14), "seagrass": ((72, 138, 74), 0.20, "v", (118, 176, 92), 12),
    "driftwood": ((176, 164, 146), 0.20, "w", (136, 122, 104), 14), "wrack": ((84, 76, 38), 0.32, "l", (122, 112, 54), 18),
    "cotton": ((238, 236, 226), 0.10, "o", (255, 255, 252), 20),
    "grain": ((146, 104, 62), 0.10, "w", (112, 76, 42), 10), "grain up": ((146, 104, 62), 0.10, "u", (112, 76, 42), 10), "paint": ((240, 228, 200), 0.05, "", (240, 228, 200), 0),
    "marked": ((255, 196, 72), 0.05, "g", (255, 236, 170), 0), "held": ((214, 246, 255), 0.05, "g", (255, 255, 255), 0),
    "blossom": ((240, 122, 170), 0.24, "l", (252, 214, 226), 20), "autumn": ((206, 104, 34), 0.30, "l", (232, 168, 52), 20),
    "snowy leaf": ((206, 216, 226), 0.20, "l", (120, 128, 112), 12), "spring leaf": ((134, 186, 52), 0.28, "l", (176, 216, 84), 16), "birch leaf": ((226, 180, 36), 0.26, "l", (246, 216, 92), 18), "maple leaf": ((178, 26, 34), 0.28, "l", (222, 66, 50), 16),
    "birch bark": ((224, 220, 208), 0.12, "h", (58, 52, 48), 13), "snowy needle": ((190, 206, 214), 0.22, "l", (60, 96, 78), 16),
    "stem": ((236, 214, 170), 0.10, "v", (198, 180, 148), 10), "cap": ((178, 50, 38), 0.14, "o", (204, 84, 56), 12),
}
METALS: Final = "metal", "iron plate", "steel plate"  # these ring
MOST: Final = 64  # as many as `suits` in view/shaders.py has room for
LAYER: Final = {name: i for i, name in enumerate(SKINS)}


class Form(NamedTuple):
    """How a picture stands out."""

    tall: float  # metres from its lowest to its highest dot
    shine: float = 0.15  # of 1, where it is highest
    glow: float = 0.0  # light of its own


_ORE: Final = Form(0.05, 0.8)
FORMS: Final[dict[str, Form]] = {
    "birch bark": Form(0.012, 0.2), "stem": Form(0.008, 0.2, 0.10), "cap": Form(0.02, 0.5),
    "bark": Form(0.06), "stalk": Form(0.02), "cactus": Form(0.03, 0.3), "mushroom": Form(0.01, 0.35), "berry": Form(0.01, 0.5), "stone": Form(0.055, 0.25), "crag": Form(0.055, 0.25), "coal": _ORE, "copper": _ORE,
    "tin": _ORE, "iron": _ORE, "mithril": Form(0.05, 0.9, 0.05), "wood": Form(0.015, 0.2), "grain": Form(0.012, 0.2), "grain up": Form(0.012, 0.2), "brick": Form(0.045, 0.25), "thatch": Form(0.05),
    "metal": Form(0.008, 0.85), "earth": Form(0.04), "basalt": Form(0.05, 0.35), "diamond": Form(0.01, 1.0, 0.22), "ruby": Form(0.01, 1.0, 0.30),
    "sapphire": Form(0.01, 1.0, 0.30), "emerald": Form(0.01, 1.0, 0.26), "lamp": Form(0.0, 0.0, 0.55), "sulfur": Form(0.05, 0.5, 0.04),
    "amber": Form(0.05, 1.0, 0.10), "quartz": Form(0.01, 1.0, 0.16), "void": Form(0.01, 1.0, 0.30), "iron plate": Form(0.02, 0.6), "steel plate": Form(0.02, 0.9),
    "coral": Form(0.02, 0.3), "sun coral": Form(0.02, 0.3), "sea fan": Form(0.02, 0.3), "brain coral": Form(0.03, 0.25), "table coral": Form(0.02, 0.3), "tube sponge": Form(0.02, 0.2), "driftwood": Form(0.02, 0.1), "marked": Form(0.0, 0.0, 0.45), "barred": Form(0.0, 0.0, 0.30), "held": Form(0.0, 0.0, 0.55)}
LARGE: Final = {  # by skin: which it is, and over how many metres one goes. Names are those of sheets.py
    "bark": ("bark", 1.0), "stone": ("granite", 2.0), "crag": ("cliff", 5.0), "wood": ("planks", 1.5), "brick": ("blocks", 1.6), "thatch": ("thatch", 1.5), "metal": ("hammered", 1.0),
    "earth": ("pebbles", 2.0), "basalt": ("cooled", 2.0), **{ore: ("granite", 2.0) for ore in ("coal", "copper", "tin", "iron", "mithril", "sulfur", "amber")}}
# By skin: which leaves of ours, over how many metres one goes, and how far they are drawn to the colour of the skin.
LEAVES: Final = {"leaf": ("oak", 1.0, 0.6), "needle": ("pine", 1.0, 0.6), "jungle": ("jungle", 1.5, 0.6), "dry": ("acacia", 1.0, 0.6), "moss": ("mangrove", 1.0, 0.6),
                 "autumn": ("autumn", 1.0, 0.3), "snowy leaf": ("snowy oak", 1.0, 0.8), "snowy needle": ("snowy pine", 1.0, 0.8), "blossom": ("cherry", 1.0, 0.9),
                 "spring leaf": ("spring oak", 1.0, 0.3), "birch leaf": ("birch", 1.0, 0.3), "maple leaf": ("maple", 1.0, 0.3)}
LIT: Final = {"needle": 1.55, "blossom": 1.35, "snowy leaf": 1.6, "snowy needle": 1.7}  # and how much lighter, where it isn't by a quarter: a crown shades itself
KEEPS: Final = 0.85  # how far a large picture is drawn to our own colour
SHADE: Final = 0.35  # how much darker than the middle its lowest dot is, and how much lighter the highest


def _smooth(dice: np.random.Generator, across: int, along: int) -> Dots:
    """Lumps of this many dots, that repeat without a seam."""
    coarse = dice.random((SIDE // along, SIDE // across))
    whole = np.repeat(np.repeat(coarse, along, 0), across, 1)
    for axis, size in ((0, along), (1, across)):
        whole = np.mean([np.roll(whole, step, axis) for step in range(-(size // 2), size // 2 + 1)], axis=0)
    return np.asarray(whole)


def _grown(dice: np.random.Generator) -> Dots:
    """Sawn wood, of 1: long lines that waver, and bend round two knots."""
    steps: Dots = np.arange(SIDE, dtype=np.float64)
    rows, columns = steps[:, None], steps[None, :]
    line: Dots = rows + 1.3 * np.sin(columns * 2 * np.pi / SIDE) + 0.6 * np.sin(columns * 4 * np.pi / SIDE + 1.0)
    knots: Dots = np.zeros((SIDE, SIDE))
    for row, column in ((8, 7), (23, 21)):
        down, along = ((each + SIDE / 2) % SIDE - SIDE / 2 for each in (rows - row, columns - column))
        line += np.sign(down) * 2.2 * np.exp(-((down / 4) ** 2 + (along / 6) ** 2))
        knots = np.maximum(knots, np.exp(-((down / 1.5) ** 2 + (along / 2.4) ** 2)))
    years: Dots = dice.random(SIDE)
    low = np.floor(line).astype(np.int64)
    part = line - low
    shade: Dots = years[low % SIDE] * (1 - part) + years[(low + 1) % SIDE] * part
    return np.asarray(np.clip(shade * (1 - 0.9 * knots), 0, 1))


def _painted(name: str) -> tuple[Bytes, Dots, npt.NDArray[np.bool_]]:
    """One of them: red, green, blue and how solid; how high every dot stands, of 1; and which are flecks."""
    colour, rough, grain, fleck, many = SKINS[name]
    dice = np.random.default_rng(sum(name.encode()) * 7919)
    light = 1 + rough * (dice.random((SIDE, SIDE)) - 0.5)
    solid = np.ones((SIDE, SIDE))
    lumps = _smooth(dice, 4, 4)
    joints = np.zeros((SIDE, SIDE), dtype=np.bool_)
    match grain:
        case "v":
            lumps = _smooth(dice, 2, 16)
        case "h":
            lumps = _smooth(dice, 16, 2)
        case "l":
            lumps = _smooth(dice, 4, 4) + 0.25 * dice.random((SIDE, SIDE))
            solid = (lumps > np.quantile(lumps, 0.30)).astype(float)
        case "p":
            rows = np.arange(SIDE)[:, None]
            joints |= rows % 8 == 0
            light *= np.where(joints, 0.62, 1.0) * (0.9 + 0.2 * dice.random(SIDE // 8)[rows // 8])
            lumps = _smooth(dice, 16, 2)
        case "w" | "u":
            lumps = _grown(np.random.default_rng(23))
            light *= 0.72 + 0.44 * lumps
            if grain == "u":
                lumps, light = lumps.T, light.T
        case "b":
            rows, columns = np.mgrid[:SIDE, :SIDE]
            joints = (rows % 8 == 0) | ((columns + rows // 8 * 8) % 16 == 0)
            light *= np.where(joints, 0.62, 1.0)
        case "m":
            light *= 0.9 + 0.2 * np.abs(np.sin((np.arange(SIDE) + np.arange(SIDE)[:, None]) * np.pi / SIDE))
        case "r":
            rows, columns = np.mgrid[:SIDE, :SIDE] % 16
            joints = (rows == 0) | (columns == 0)
            rivets = np.isin(rows, (3, 4, 12, 13)) & np.isin(columns, (3, 4, 12, 13))
            light *= np.where(joints, 0.55, np.where(rivets, 1.28, np.where((rows == 5) & np.isin(columns, (3, 4, 12, 13)), 0.72, 1.0)))
            lumps = np.where(rivets, 1.0, 0.45 + 0.1 * lumps)
            light *= 0.94 + 0.12 * dice.random((2, 2)).repeat(16, 0).repeat(16, 1)
        case "g":
            rows, columns = np.mgrid[:SIDE, :SIDE]
            solid = ((rows % 8 == 0) | (columns % 8 == 0)).astype(float)
        case _:
            pass
    light *= 1 + rough * (lumps - lumps.mean()) * 2
    flecks = lumps + 0.35 * dice.random((SIDE, SIDE))
    spots = (flecks > np.quantile(flecks, 1 - many / 100)) if many else np.zeros((SIDE, SIDE), dtype=np.bool_)
    rgb = np.where(spots[..., None], np.array(fleck), np.array(colour)) * light[..., None]
    high = (lumps - lumps.min()) / max(float(np.ptp(lumps)), 1e-6)
    high = np.where(joints, 0.0, 0.55 + 0.45 * high) if joints.any() else high
    return np.dstack([np.clip(rgb, 0, 255), solid * 255]).astype(np.uint8), high, spots


def paint(name: str) -> Bytes:
    """One of them, as rows of red, green, blue and how solid."""
    return _painted(name)[0]


def _relief(high: Dots, form: Form, metres: float, shiny: npt.NDArray[np.bool_] | None = None) -> Bytes:
    """For every dot how it leans along the picture and up it, how high it stands, and how it shines."""
    per_metre = len(high) / metres
    lean = [(np.roll(high, 1, axis) - np.roll(high, -1, axis)) * form.tall * per_metre / 2 for axis in (1, 0)]
    long = np.sqrt(1 + lean[0] ** 2 + lean[1] ** 2)
    shine = np.where(shiny, form.shine, 0.12) if shiny is not None else form.shine * (0.3 + 0.7 * high)
    return np.asarray((np.stack([lean[0] / long * 0.5 + 0.5, lean[1] / long * 0.5 + 0.5, high, shine], axis=-1) * 255 + 0.5).astype(np.uint8))


def _larger(what: npt.NDArray[np.generic], soft: bool = False) -> Image.Image:
    image = Image.fromarray(np.asarray(what, dtype=np.uint8))
    return image.resize((FINE, FINE), Image.Resampling.BICUBIC if soft else Image.Resampling.NEAREST)


def pages() -> tuple[bytes, bytes, bytes]:
    """All of them, layer by layer: the pictures, their reliefs, and for each how often it repeats in a metre, how tall it is and how it glows."""
    colours: list[bytes] = []
    reliefs: list[bytes] = []
    suits: list[tuple[float, float, float]] = []
    page: Dots
    for name in SKINS:
        own, high, spots = _painted(name)
        form, metres = FORMS.get(name, Form(0.0, 0.0)), 1.0
        flecked = form is _ORE or name == "mithril"
        if name in LEAVES:
            which, metres, towards = LEAVES[name]
            form = Form(0.03, 0.25)
            theirs, tall, solid = (np.asarray(each.resize((FINE, FINE), Image.Resampling.BOX), dtype=np.float64) for each in (*sheets.tile(which), sheets.solid(which)))
            there, tall = solid > 127, tall / 255
            to = (np.array(SKINS[name][0]) / theirs[there].mean(axis=0)) ** towards
            page = theirs * LIT.get(name, 1.25) * to * (1 + SHADE * (tall - tall[there].mean()))[..., None]
            colours.append(np.dstack([np.clip(page, 0, 255), solid]).astype(np.uint8).tobytes())
            reliefs.append(_relief(tall, form, metres).tobytes())
        elif name in LARGE:
            which, metres = LARGE[name]
            theirs, tall = (np.asarray(each.resize((FINE, FINE), Image.Resampling.BOX), dtype=np.float64) for each in sheets.tile(which))
            whole = np.array(SKINS[name][0] if flecked else own[..., :3].mean(axis=(0, 1)), dtype=np.float64)
            page = theirs * (1 + KEEPS * (whole / theirs.mean(axis=(0, 1)) - 1))
            if name not in ("bark", "earth"):  # and as even in colour as ours: these vary far more than a tree or a wall of cells wants
                grey = theirs.mean(axis=2, keepdims=True) / theirs.mean()
                page = page * 0.45 + whole * grey * 0.55
            least, most = np.percentile(tall, (0.5, 99.5))
            tall = np.clip((tall - least) / max(float(most - least), 1e-6), 0, 1)
            light: Dots = 1 + SHADE * 2 * (tall - float(tall.mean()))
            page = page * light[..., None]
            shiny = None
            if flecked:  # ore, in clean-edged veins through the rock
                shiny = np.asarray(_larger(spots * 255, True)) > 128
                shiny = np.roll(shiny, (40, 90), (0, 1)) & (tall > 0.25)
                page = np.where(shiny[..., None], np.array(SKINS[name][3]) * (0.75 + 0.5 * tall[..., None]), page)
            colours.append(np.dstack([np.clip(page, 0, 255), np.full((FINE, FINE), 255.0)]).astype(np.uint8).tobytes())
            reliefs.append(_relief(tall, form, metres, shiny).tobytes())
        else:
            wide = np.asarray(_larger(high * 255, True), dtype=np.float64) / 255
            colours.append(np.asarray(_larger(own)).tobytes())
            reliefs.append(_relief(wide, form, metres, np.asarray(_larger(spots * 255)) > 0 if flecked else None).tobytes())
        suits.append((1 / metres, form.tall, form.glow))
    return b"".join(colours), b"".join(reliefs), np.array(suits + [(1.0, 0.0, 0.0)] * (MOST - len(suits)), dtype=np.float32).tobytes()
