"""Maps, as a bird would draw them: the whole planet unfolded, and the country round one place."""

from functools import lru_cache
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from PIL import Image, ImageDraw

from ..world.planet import FACES, apart, face_of, home, home_all
from ..world.ring import FACE_QUADS, FACE_STEPS, QUAD_BITS, STEPS_PER_M
from ..world.starts import LEVELS, SHIPPED, Start, kinds, round_about
from ..world.surface import GENERATOR_VERSION
from ..world.terrain import FOOT, RIM, Land, from_the_volcano, grow, shaped, volcano
from .board import GOLD, face

type Colours = npt.NDArray[np.float64]

SIDE: Final = 104  # pixels to a face of the planet
CLOSE_M: Final = 60_000  # from the middle of a close map to its edge
_CROSS: Final = ((0, 1), (1, 1), (2, 1), (3, 1), (0, 0), (0, 2))  # where each face lies when unfolded: see planet.py
_LANDS: Final = np.array([(38, 76, 122), (214, 196, 142), (112, 150, 70), (166, 160, 84), (62, 112, 58), (84, 106, 76),
                          (214, 178, 112), (36, 92, 50), (214, 224, 230), (156, 96, 66), (134, 128, 124), (236, 238, 242),
                          (226, 240, 250)], dtype=float)
_MILD, _WILD = np.array((92, 158, 92), float), np.array((188, 58, 48), float)


def _shaded(colours: Colours, land: Land, apart_m: float) -> Image.Image:
    """Lit from the upper left, like any map, with north at the top."""
    height = np.maximum(land.height, 0) / STEPS_PER_M
    north, east = np.gradient(height)
    steep = (east - north) / max(apart_m, 1.0) * 3.0
    lit = colours * np.clip(1.0 + steep, 0.62, 1.3)[..., None]
    lit[land.height < land.water] = (70, 128, 180)
    return Image.fromarray(np.clip(lit, 0, 255).astype(np.uint8)[::-1])


def _of_levels(land: Land) -> Colours:
    """Green where anyone may go, red where few come back from."""
    middle = np.array([(low + high) / 2 for _, low, high in LEVELS])[kinds(land)]
    part = np.clip((middle - 3.0) / 32.0, 0.0, 1.0)[..., None]
    colours: Colours = _MILD * (1 - part) + _WILD * part
    colours[land.height < 0] = _LANDS[0]
    return colours


def _kept(seed: int) -> Path:
    return SHIPPED / f"planet_{seed}_v{GENERATOR_VERSION}.png"


@lru_cache(maxsize=4)
def planet(seed: int) -> Image.Image:
    """All six faces, laid out as in planet.py. That of our own seed comes with the game; any other takes a while."""
    if _kept(seed).exists():
        return Image.open(_kept(seed)).convert("RGB")
    return draw_planet(seed)


def draw_planet(seed: int) -> Image.Image:
    page = Image.new("RGB", (4 * SIDE, 3 * SIDE), (14, 14, 20))
    between = FACE_QUADS // SIDE
    along = np.arange(SIDE, dtype=np.int64) * between + between // 2
    for number in range(FACES):
        x, y = np.meshgrid(2 * FACE_QUADS * number + along, along)
        land = grow(seed, x, y, 1, wet=False)
        across, down = _CROSS[number]
        page.paste(_shaded(_LANDS[kinds(land)], land, between * 4 / 40), (across * SIDE, down * SIDE))
    return page


def on_planet(x: int, y: int) -> tuple[float, float]:
    """Where a place, in steps, lies on that map, in its pixels."""
    number = face_of(x)
    across, down = _CROSS[number]
    return (across + (x - 2 * FACE_STEPS * number) / FACE_STEPS) * SIDE, (down + 1 - y / FACE_STEPS) * SIDE


def marked(seed: int, places: tuple[Start, ...], chosen: int, size: int = 2) -> Image.Image:
    """The planet with every start on it, numbered."""
    page = planet(seed).resize((4 * SIDE * size, 3 * SIDE * size), Image.Resampling.BILINEAR)
    pen = ImageDraw.Draw(page)
    put: list[tuple[float, float]] = []
    for n, start in enumerate(places):
        x, y = (at * size for at in on_planet(start.x, start.y))
        while any(abs(x - a) < 24 and abs(y - b) < 24 for a, b in put):  # two that face each other over a sea are one dot from out here
            x += 24
        put.append((x, y))
        wide = 13 if n == chosen else 10
        pen.ellipse((x - wide, y - wide, x + wide, y + wide), fill=GOLD[:3] if n == chosen else (24, 24, 30), outline=(255, 255, 255), width=2)
        pen.text((x, y), str(n + 1), font=face(16), anchor="mm", fill=(20, 18, 12) if n == chosen else (255, 255, 255))
    return page


@lru_cache(maxsize=16)
def country(seed: int, x: int, y: int, others: tuple[tuple[int, int], ...] = (), reach_m: int = CLOSE_M, across: int = 240) -> tuple[Image.Image, Image.Image]:
    """The land round a place, and the levels to come there with. Where others begin there is a white dot, or at the edge if it is farther than that."""
    land = round_about(seed, x, y, reach_m, across, wet=True)
    between = 2 * reach_m / across
    out = _shaded(_LANDS[kinds(land)], land, between / 3), _shaded(_of_levels(land), land, between / 3)
    for page in out:
        middle = across / 2
        pen = ImageDraw.Draw(page)
        for dx, dy in (apart(x, y, *each) for each in others):
            px, py = middle + dx / STEPS_PER_M / between, middle - dy / STEPS_PER_M / between
            if (dx or dy) and max(abs(dx), abs(dy)) < 3 * reach_m * STEPS_PER_M:  # over the edge, and it stands at the edge: that way it lies
                px, py = (min(max(at, 5), across - 6) for at in (px, py))
                pen.ellipse((px - 4, py - 4, px + 4, py + 4), fill=(255, 255, 255), outline=(20, 18, 12))
        pen.ellipse((middle - 4, middle - 4, middle + 4, middle + 4), fill=GOLD[:3], outline=(20, 18, 12))
    return out


def around(seed: int, x: int, y: int, reach_m: int, marks: tuple[tuple[int, int, str, tuple[int, int, int]], ...], across: int = 260) -> tuple[Image.Image, int, int]:
    """A map to find one's way by, and where its middle is. That moves in steps, so that it is not drawn anew all the time. `marks` are places, with a word and a colour."""
    step = max(reach_m * STEPS_PER_M // 3, 1)
    x, y, _ = home((x + step // 2) // step * step, (y + step // 2) // step * step)
    page = _around(seed, x, y, reach_m, across).resize((across * 3, across * 3), Image.Resampling.BILINEAR)
    pen, size, reach = ImageDraw.Draw(page), across * 3, reach_m * STEPS_PER_M
    for mx, my, _, colour in marks:
        dx, dy = apart(x, y, mx, my)
        px, py = size * (0.5 + dx / reach / 2), size * (0.5 - dy / reach / 2)
        if max(abs(dx), abs(dy)) < reach:
            pen.ellipse((px - 7, py - 7, px + 7, py + 7), fill=colour, outline=(16, 14, 10), width=2)
    said: list[tuple[float, float]] = []
    for mx, my, word, _ in reversed(marks):  # the last ones count most
        dx, dy = apart(x, y, mx, my)
        if max(abs(dx), abs(dy)) < reach:
            px, py = size * (0.5 + dx / reach / 2), size * (0.5 - dy / reach / 2)
            if any(abs(px - ox) < 200 and abs(py - oy) < 20 for ox, oy in said):
                continue  # two words on top of each other say nothing
            said.append((px, py))
            pen.text((px + 12, py), word, font=face(19), anchor="lm", fill=(255, 255, 255), stroke_width=2, stroke_fill=(10, 10, 14))
    return page, x, y


@lru_cache(maxsize=32)
def _around(seed: int, x: int, y: int, reach_m: int, across: int) -> Image.Image:
    step = max(2 * reach_m // 4 // across, 1)
    along = (np.arange(across, dtype=np.int64) - across // 2) * step
    qx, qy = (axis.ravel() for axis in np.meshgrid((x >> QUAD_BITS) + along, (y >> QUAD_BITS) + along))
    qx, qy = home_all(qx, qy, FACE_QUADS)
    land = shaped(grow(seed, qx, qy, step, wet=reach_m <= 60_000), (across, across))
    page = _shaded(_LANDS[kinds(land)], land, 2 * reach_m / across / 3)
    far = np.array([from_the_volcano(seed, int(a), int(b)) for a, b in zip(qx[::97].tolist(), qy[::97].tolist(), strict=True)])
    if far.min() < FOOT + 200 * step:  # the mountain of fire is as dark as it is in truth
        each = volcano(seed)
        away = np.sqrt(((qx - each.x) ** 2 + (qy - each.y) ** 2).astype(np.float64)).reshape(across, across)[::-1]
        dots = np.asarray(page).astype(float)
        dots[away < FOOT] *= 0.32
        dots[away < max(RIM, 1.5 * step)] = (255, 130, 30)
        page = Image.fromarray(dots.astype(np.uint8))
    return page


if __name__ == "__main__":  # after the land has changed: python -m world_base.view.chart, and commit what it writes
    from ..world import valleys
    from ..world.starts import find_starts, keep
    draw_planet(2026).save(_kept(2026))
    keep(2026, find_starts(2026), SHIPPED)
    if found := valleys.find(2026):
        keep(2026, (found,), SHIPPED, valleys.KIND, valleys.RULE)
