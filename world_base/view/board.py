"""Pages one can read, click and type on. A page is a few columns of entries; what an entry does is a function.

Everything is painted into one picture, and only again when something on it changes.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Final

import glfw
from PIL import Image, ImageDraw, ImageFont

from .kit import Kit
from .pictures import picture

type Ink = tuple[int, int, int, int]
type Font = ImageFont.FreeTypeFont | ImageFont.ImageFont

INK: Final = (240, 236, 226, 255)
FAINT: Final = (176, 172, 164, 255)
GOLD: Final = (240, 200, 110, 255)
GOOD: Final = (130, 205, 130, 255)
BAD: Final = (226, 122, 104, 255)
WIDE, TALL = 1180, 700  # before scaling
_HEAD: Final = 58


@dataclass(frozen=True, slots=True)
class Entry:
    text: str
    right: str = ""
    ink: Ink = INK
    size: int = 15
    do: Callable[[], object] | None = field(default=None, compare=False)
    able: bool = True  # `do` compares equal, so say here whether there is one
    thing: int = 0  # whose picture stands before it
    chip: int = -1  # or a colour
    icon: str = ""  # or one of the pack's
    on: bool = False  # marked
    part: float = -1.0  # how full it is, for a bar behind it
    view: Image.Image | None = field(default=None, compare=False)  # a picture as wide as the column
    seen: int = 0  # another number for another picture


@dataclass(frozen=True, slots=True)
class Column:
    title: str
    share: float
    entries: tuple[Entry, ...]
    tiles: int = 1  # how many side by side


@dataclass(frozen=True, slots=True)
class Tab:
    title: str
    do: Callable[[], object] = field(compare=False)
    on: bool = False


@lru_cache(maxsize=64)
def face(size: float) -> Font:
    return ImageFont.load_default(size)


@lru_cache(maxsize=4096)
def wrapped(words: str, size: float, wide: float) -> tuple[str, ...]:
    font, lines = face(size), [""]
    for word in words.split(" "):
        longer = f"{lines[-1]} {word}" if lines[-1] else word
        if lines[-1] and font.getlength(longer) > wide:
            lines.append(word)
        else:
            lines[-1] = longer
    return tuple(lines)


def _fitted(image: Image.Image, wide: int) -> Image.Image:
    return image.resize((wide, image.height * wide // image.width), Image.Resampling.BILINEAR)


class Board:
    """The picture of a page, and where on it one can click."""

    def __init__(self, kit: Kit) -> None:
        self._kit = kit
        self.image: Image.Image | None = None
        self.version = 0
        self._was: object = None
        self._hits: list[tuple[tuple[int, int, int, int], Callable[[], object], tuple[int, int, int, int]]] = []
        self.at = 0.0, 0.0  # where in what it hit the last click was, of its width and height
        self._columns: list[tuple[int, int]] = []
        self.scroll: list[int] = [0] * 8
        self._over: list[int] = [0] * 8  # how much of each column does not fit
        self._hover: tuple[int, int, int, int] | None = None
        self._shown: dict[int, set[int]] = {}  # which entries of each column are in sight

    def paint(self, tabs: tuple[Tab, ...], columns: tuple[Column, ...], foot: str, mouse: tuple[float, float], scale: float) -> None:
        """`mouse` is from the top left corner of the board, in its own pixels."""
        self._hover = next((box for box, *_ in self._hits if box[0] <= mouse[0] < box[2] and box[1] <= mouse[1] < box[3]), None)
        key = tabs, columns, foot, self._hover, tuple(self.scroll), scale
        if key == self._was:
            for tab_or_entry, hit in zip(self._doers(tabs, columns), range(len(self._hits)), strict=False):
                self._hits[hit] = self._hits[hit][0], tab_or_entry, self._hits[hit][2]  # what they do may have changed though they look the same
            return
        self._was = key
        self.version += 1
        self._hits = []
        wide, tall = round(WIDE * scale), round(TALL * scale)
        image = Image.new("RGBA", (wide, tall), (0, 0, 0, 0))
        pen = ImageDraw.Draw(image)
        pen.rounded_rectangle((0, 0, wide - 1, tall - 1), 12 * scale, fill=(14, 14, 20, 240), outline=(92, 84, 66, 255), width=max(1, round(1.5 * scale)))
        left = 18 * scale
        for tab in tabs:
            font = face(17 * scale)
            long = font.getlength(tab.title) + 22 * scale
            box = round(left), round(11 * scale), round(left + long), round(43 * scale)
            if tab.on or box == self._hover:
                pen.rounded_rectangle(box, 6 * scale, fill=(74, 62, 38, 255) if tab.on else (46, 44, 50, 255))
            pen.text((left + 11 * scale, 18 * scale), tab.title, font=font, fill=GOLD if tab.on else INK)
            self._hits.append((box, tab.do, box))
            left += long + 3 * scale
        pen.line((16 * scale, 50 * scale, wide - 16 * scale, 50 * scale), fill=(92, 84, 66, 255))
        left = 18 * scale
        room = wide - 36 * scale - 16 * scale * (len(columns) - 1)
        whole = sum(column.share for column in columns)
        self._columns = []
        for n, column in enumerate(columns):
            across = room * column.share / whole
            self._columns.append((round(left), round(left + across)))
            self._column(image, n, column, round(left), round(across), scale)
            left += across + 16 * scale
        pen.text((18 * scale, tall - 26 * scale), foot, font=face(13 * scale), fill=FAINT)
        self.image = image

    def _doers(self, tabs: tuple[Tab, ...], columns: tuple[Column, ...]) -> list[Callable[[], object]]:
        out: list[Callable[[], object]] = [tab.do for tab in tabs]
        for n, column in enumerate(columns):
            out += [entry.do for i, entry in enumerate(column.entries) if entry.do is not None and i in self._shown[n]]
        return out

    def _column(self, image: Image.Image, n: int, column: Column, left: int, wide: int, scale: float) -> None:
        pen = ImageDraw.Draw(image)
        top, low = round(_HEAD * scale), image.height - round(34 * scale)
        if column.title:
            pen.text((left, top), column.title, font=face(18 * scale), fill=GOLD)
            top += round(28 * scale)
        page = Image.new("RGBA", (wide, max(low - top, 1)), (0, 0, 0, 0))
        ink, down, gap = ImageDraw.Draw(page), -self.scroll[n] if n < len(self.scroll) else 0, round(3 * scale)
        shown: set[int] = set()
        begin, cell = down, (wide - gap * (column.tiles - 1)) // column.tiles
        row_top, row_tall = down, 0
        for i, entry in enumerate(column.entries):
            place = i % column.tiles
            if place == 0 and i:
                row_top += row_tall + gap
                row_tall = 0
            x = place * (cell + gap)
            size, pad = entry.size * scale, round(6 * scale)
            side = round(26 * scale) if entry.thing or entry.icon or entry.chip >= 0 else 0
            before = pad + (side + pad if side else 0) if entry.do or side else 0
            right = face(size).getlength(entry.right) + pad if entry.right else 0
            lines = wrapped(entry.text, size, cell - before - right - pad) if entry.text else ("",)
            view = _fitted(entry.view, cell) if entry.view else None
            tall = view.height + 2 if view else max(round(len(lines) * size * 1.32) + (round(6 * scale) if entry.do or entry.on else round(2 * scale)), side + 4 if side else 0)
            box = left + x, top + row_top, left + x + cell, top + row_top + tall
            row_tall = max(row_tall, tall)
            if row_top + tall > 0 and row_top < page.height:
                if entry.do is not None:
                    shown.add(i)
                    self._hits.append(((box[0], max(box[1], top), box[2], min(box[3], low)), entry.do, box))
                here = self._hover is not None and entry.do is not None and (self._hover[0], self._hover[3]) == (box[0], min(box[3], low))
                if entry.on or entry.do is not None:
                    ink.rounded_rectangle((x, row_top, x + cell - 1, row_top + tall - 1), 5 * scale,
                                          fill=(74, 62, 38, 255) if entry.on else (58, 56, 64, 255) if here else (34, 33, 40, 200),
                                          outline=GOLD if here else None)
                if entry.part >= 0:
                    ink.rectangle((x, row_top + tall - max(round(4 * scale), 2), x + round((cell - 1) * min(entry.part, 1.0)), row_top + tall - 2), fill=(150, 124, 66, 255))
                if entry.thing:
                    page.alpha_composite(picture(entry.thing, side), (x + pad, max(row_top + (tall - side) // 2, 0)))
                elif entry.icon:
                    self._icon(page, entry.icon, side, (x + pad, max(row_top + (tall - side) // 2, 0)))
                elif entry.chip >= 0:
                    ink.rounded_rectangle((x + pad, row_top + 2, x + pad + side, row_top + tall - 3), 4 * scale,
                                          fill=(entry.chip >> 16, entry.chip >> 8 & 255, entry.chip & 255, 255), outline=(0, 0, 0, 255))
                if view:
                    page.paste(view, (x, row_top))
                middle = row_top + (tall - len(lines) * size * 1.32) / 2
                for k, line in enumerate(lines):
                    ink.text((x + before, middle + k * size * 1.32), line, font=face(size), fill=entry.ink)
                if entry.right:
                    ink.text((x + cell - right, middle), entry.right, font=face(size), fill=entry.ink)
        length = row_top + row_tall - begin
        self._over[n] = max(length - page.height, 0)
        self.scroll[n] = min(self.scroll[n], self._over[n])
        if self._over[n]:  # how far down one is
            part = page.height / length
            start = self.scroll[n] / length * page.height
            ink.rectangle((wide - 3, start, wide - 1, start + part * page.height), fill=(120, 110, 88, 255))
        self._shown = {**self._shown, n: shown}
        image.alpha_composite(page, (left, top))

    def _icon(self, page: Image.Image, name: str, side: int, at: tuple[int, int]) -> None:
        drawn = self._kit.icon(name, side) or badge(name, side)
        if drawn.width > side:
            drawn = drawn.resize((side, side), Image.Resampling.NEAREST)
        page.alpha_composite(drawn, at)

    def click(self, mouse: tuple[float, float]) -> bool:
        for (x0, y0, x1, y1), do, whole in self._hits:
            if x0 <= mouse[0] < x1 and y0 <= mouse[1] < y1:
                self.at = (mouse[0] - whole[0]) / max(whole[2] - whole[0], 1), (mouse[1] - whole[1]) / max(whole[3] - whole[1], 1)
                do()
                return True
        return False

    def wheel(self, mouse: tuple[float, float], up: float) -> None:
        for n, (x0, x1) in enumerate(self._columns):
            if x0 <= mouse[0] < x1:
                self.scroll[n] = min(max(self.scroll[n] - round(up * 60), 0), self._over[n])

    def under(self, window: Any) -> tuple[float, float]:
        """The cursor, in the page's own pixels, when it hangs in the middle of a window."""
        (x, y), (wide, tall), (across, down) = glfw.get_cursor_pos(window), glfw.get_window_size(window), glfw.get_framebuffer_size(window)
        if self.image is None:
            return -1.0, -1.0
        return x * across / max(wide, 1) - (across - self.image.width) // 2, y * down / max(tall, 1) - (down - self.image.height) // 2

    def fresh(self) -> None:
        """Another page: begin at the top of it."""
        self.scroll = [0] * 8


@lru_cache(maxsize=256)
def badge(name: str, side: int) -> Image.Image:
    """An icon of our own, for the sixteen a player may wear, whether or not the bought ones are there."""
    from ..world.things import BEADS, BOW, DAGGERS, GREATSWORD, SHIELD, SWORD, TIDE_STAFF, WAND, gear
    from ..world.things import AXE as _axe
    own = {"sword": SWORD, "wand": WAND, "beads": BEADS, "bow": BOW, "daggers": DAGGERS, "staff": TIDE_STAFF, "greatsword": GREATSWORD,
           "shield": SHIELD, "hammer": _axe}
    if name in own:
        return picture(gear(own[name], 3), side)
    page = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    pen = ImageDraw.Draw(page)
    match name:
        case "leaf":
            pen.polygon([(16, 2), (26, 12), (22, 24), (16, 28), (10, 24), (6, 12)], fill=(96, 184, 84), outline=(40, 96, 40))
            pen.line((16, 6, 16, 31), fill=(40, 96, 40), width=2)
        case "flame":
            pen.polygon([(16, 1), (25, 14), (25, 24), (16, 31), (7, 24), (8, 15), (12, 18)], fill=(244, 124, 44))
            pen.polygon([(16, 14), (21, 23), (16, 30), (11, 23)], fill=(255, 222, 110))
        case "drop":
            pen.polygon([(16, 2), (25, 18), (22, 28), (10, 28), (7, 18)], fill=(78, 150, 244))
            pen.line((12, 18, 13, 24), fill=(200, 226, 255), width=2)
        case "blood":
            pen.polygon([(16, 2), (25, 18), (22, 28), (10, 28), (7, 18)], fill=(206, 30, 36))
            pen.line((12, 18, 13, 24), fill=(255, 168, 160), width=2)
        case "moon":
            pen.ellipse((4, 3, 28, 27), fill=(214, 214, 238))
            pen.ellipse((12, 0, 32, 22), fill=(0, 0, 0, 0))
        case "sun":
            for a, b in ((16, 1), (16, 31), (1, 16), (31, 16), (5, 5), (27, 27), (5, 27), (27, 5)):
                pen.line((16, 16, a, b), fill=(246, 196, 76), width=3)
            pen.ellipse((8, 8, 24, 24), fill=(255, 222, 110))
        case "skull":
            pen.rounded_rectangle((5, 3, 27, 22), 8, fill=(236, 230, 214))
            pen.rectangle((10, 20, 22, 29), fill=(236, 230, 214))
            for a in (9, 18):
                pen.ellipse((a, 10, a + 6, 17), fill=(34, 32, 38))
            for a in (13, 16, 19):
                pen.line((a, 24, a, 29), fill=(34, 32, 38))
        case "meat":
            pen.ellipse((2, 2, 22, 22), fill=(178, 104, 58), outline=(96, 52, 28), width=2)
            pen.ellipse((7, 6, 13, 11), fill=(222, 156, 96))
            pen.line((20, 20, 28, 28), fill=(240, 232, 214), width=5)
            pen.ellipse((25, 22, 31, 28), fill=(240, 232, 214))
            pen.ellipse((22, 25, 28, 31), fill=(240, 232, 214))
        case "lantern":
            pen.arc((10, 1, 22, 13), 180, 360, fill=(196, 176, 132), width=3)
            pen.rectangle((7, 8, 25, 11), fill=(196, 176, 132))
            pen.rectangle((9, 12, 23, 26), fill=(255, 206, 96))
            pen.rectangle((14, 15, 18, 24), fill=(255, 246, 200))
            pen.rectangle((7, 27, 25, 30), fill=(196, 176, 132))
        case "bubbles":
            for a, b, r in ((11, 20, 9), (23, 11, 7), (10, 5, 4)):
                pen.ellipse((a - r, b - r, a + r, b + r), fill=(120, 190, 230, 150), outline=(214, 240, 255), width=2)
        case "flake":
            for a, b, c, d in ((16, 1, 16, 31), (3, 8, 29, 24), (3, 24, 29, 8)):
                pen.line((a, b, c, d), fill=(190, 228, 255), width=3)
            for a, b in ((16, 6), (16, 26), (7, 11), (25, 21), (7, 21), (25, 11)):
                pen.ellipse((a - 3, b - 3, a + 3, b + 3), fill=(236, 248, 255))
        case "star":
            pen.polygon([(16, 1), (20, 12), (31, 12), (22, 19), (26, 30), (16, 23), (6, 30), (10, 19), (1, 12), (12, 12)], fill=(250, 214, 96), outline=(150, 110, 30))
        case _:
            pen.ellipse((6, 6, 26, 26), outline=(200, 200, 200), width=2)
    return page.resize((side, side), Image.Resampling.BOX if side < 32 else Image.Resampling.NEAREST)
