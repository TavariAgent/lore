"""What is written on the glass: health, stamina, the crosshair, quests and a passing word."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NamedTuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..world.combat import COUNTERS, IN_HAND
from ..world.quests import Quest, waiting
from ..world import skills
from ..world.bars import BARS
from ..world import spirits
from ..world.guardians import TOP, guardians, low, met, most, pull
from ..world.kinds import KINDS, RANKS, opposite
from ..world.things import family_of
from ..world.life import ATTRIBUTES, POINT, Life
from . import gl
from .board import Board, badge
from .keys import DOES, KEYS
from .kit import Kit
from .pictures import picture as painted
from .people import Tag
from .shaders import HUD_FRAGMENT, HUD_VERTEX, TEXT_FRAGMENT

MOST_BARS: Final = 6
WIDE: Final = 340  # of the quest panel, before scaling
INK: Final = (240, 236, 226, 255)
FAINT: Final = (190, 186, 176, 255)
WARN: Final = (255, 150, 128, 255)
GOLD: Final = (240, 200, 110, 255)
PURPLE: Final = (206, 150, 255, 255)  # of those with a name
DONE: Final = (130, 205, 130, 255)

type Line = tuple[str, int, tuple[int, int, int, int]]  # words, size, colour
HELD_TAGS: Final = 200


class Gauge(NamedTuple):
    full: float
    ghost: float  # a moment ago
    dim: bool  # worn out
    long: float  # in pixels, before scaling
    hue: tuple[float, float, float]


def longest(wide: int, tall: int, weapons: int) -> float:
    """How far a bar may go, before scaling, without running under the weapons in the middle."""
    return max((wide / max(tall / 900, 0.3) - weapons * 54) / 2 - 28 - 16, 120.0)


class Need(NamedTuple):
    """One of the small gauges in the corner: what a body needs, or has too much of."""

    mark: str  # see `badge` in board.py
    full: int  # of 24
    hue: tuple[int, int, int]
    bad: bool


@dataclass(slots=True)
class Glass:
    """Everything the screen needs to know this frame."""

    bars: tuple[Gauge, ...]  # from the bottom of the screen up
    horn: float = -1.0
    open_for: float = 0.0
    hurt: float = 0.0
    aim: bool = False
    stroke: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # the swipe: from here to here, in pixels
    force: float = 0.0  # what it is worth so far
    shown: float = 0.0  # and how clearly to draw it
    names: tuple[str, ...] = ()  # of the bars
    weapons: tuple[int, ...] = ()  # there are to take up, as things
    held: int = 0
    tags: tuple[Tag, ...] = ()  # names over heads
    chat: tuple[Line, ...] = ()
    needs: tuple[Need, ...] = ()
    air: tuple[tuple[str, bool], ...] = ()  # what is in it, and whether that is bad


type Font = ImageFont.FreeTypeFont | ImageFont.ImageFont

SAID: Final = {"left": "Click:", "right": "Right click:"}


def _pieces(words: str, kit: Kit, tall: int) -> list[str | Image.Image]:
    """A row of text with the pictures of its keys: "Press [c]" shows the key itself."""
    out: list[str | Image.Image] = []
    for i, part in enumerate(re.split(r"\[(\w+)\]", words)):
        name = KEYS.spell(part) if i % 2 and part in DOES else part
        picture = kit.icon(f"key {name.lower()}", tall) if i % 2 else None
        if part:
            out.append(picture or (SAID.get(part, f"[{name}]") if i % 2 else part))
    return out


def _long(font: Font, words: str, kit: Kit, tall: int) -> float:
    return sum(piece.width + 2 if isinstance(piece, Image.Image) else font.getlength(piece) for piece in _pieces(words, kit, tall))


def _wrapped(font: Font, words: str, wide: float, kit: Kit, tall: int) -> list[str]:
    lines = [""]
    for word in words.split():
        longer = f"{lines[-1]} {word}".strip()
        if lines[-1] and _long(font, longer, kit, tall) > wide:
            lines.append(word)
        else:
            lines[-1] = longer
    return lines


class Words:
    """A block of text that is only drawn again when it changes."""

    def __init__(self, ctx: gl.Context, wide: int, panel: bool, kit: Kit, shaded: bool = False) -> None:
        """On a panel, or else in the middle, where it may be `shaded`: grass and outlines make small letters hard to read."""
        self._ctx, self._wide, self._panel, self._kit, self._shaded = ctx, wide, panel, kit, shaded
        self._said: tuple[tuple[Line, ...], float] | None = None
        self.texture: gl.Texture | None = None

    def say(self, lines: tuple[Line, ...], scale: float) -> None:
        if (lines, scale) == self._said:
            return
        self._said = lines, scale
        if self.texture is not None:
            self.texture.release()
            self.texture = None
        if not lines:
            return
        margin, wide = round(12 * scale), round(self._wide * scale)
        rows: list[tuple[str, Font, tuple[int, int, int, int], int, int]] = []
        tall = margin
        for words, size, ink in lines:
            font = ImageFont.load_default(size * scale)
            key = round(size * scale * 1.45)
            for row in _wrapped(font, words, wide - 2 * margin, self._kit, key):
                rows.append((row, font, ink, tall, key))
                tall += round(size * scale * 1.38)
        image = Image.new("RGBA", (wide, tall + margin), (0, 0, 0, 0))
        pen = ImageDraw.Draw(image)
        if self._panel:
            pen.rounded_rectangle((0, 0, wide - 1, tall + margin - 1), 8 * scale, fill=(12, 12, 16, 165))
        elif self._shaded:
            half = max(_long(font, row, self._kit, key) for row, font, _, _, key in rows) / 2 + margin
            pen.rounded_rectangle((max(wide / 2 - half, 0), margin / 2, min(wide / 2 + half, wide - 1), tall + margin / 2), 8 * scale, fill=(12, 12, 16, 150))
        for row, font, ink, down, key in rows:
            left = margin if self._panel else (wide - _long(font, row, self._kit, key)) / 2
            for piece in _pieces(row, self._kit, key):
                if isinstance(piece, Image.Image):
                    image.alpha_composite(piece, (round(left), max(round(down - key * 0.08), 0)))
                    left += piece.width + 2
                    continue
                pen.text((left + scale, down + scale), piece, font=font, fill=(0, 0, 0, 200))
                pen.text((left, down), piece, font=font, fill=ink)
                left += font.getlength(piece)
        self.texture = self._ctx.texture(image.size, 4, image.tobytes())
        self.texture.looked_at(min_filter=gl.LINEAR, mag_filter=gl.LINEAR)


def sheet_lines(life: Life) -> tuple[Line, ...]:
    """Who you are and what you have learned."""
    lines: list[Line] = [(life.kind.name, 19, GOLD), (life.kind.about, 14, FAINT)]
    lines += [(f"{bar.name}  {getattr(life, bar.field) // POINT} of {bar.most(life) // POINT}", 15, INK)
              for bar in BARS if bar.most(life)]
    lines += [(f"{name.capitalize()}  {life.level(name)}" + (f" +{more}" if (more := life.able(name) - life.level(name)) else ""), 15, INK) for name in ATTRIBUTES]
    lines += [(f"[counter] with {IN_HAND[life.held]}", 15, GOLD), (COUNTERS[life.held].about, 14, FAINT)]
    walking = guardians(life)
    if walking:
        lines.append(("Guardians", 19, GOLD))
    for each in walking:
        kind = KINDS[each.kind]
        lines += [(f"{each.name}  {each.vigour // POINT} of {most(life, each.rank) // POINT}", 15, _ink(each.kind)),
                  (f"{RANKS[each.rank].capitalize()} of {kind.name}: {kind.gift}", 14, FAINT)]
    if life.back:
        left = max(life.back - life.lived, 0)
        lines.append((f"{KINDS[life.walks - 1].beasts[3]}  back in {left // 60}:{left % 60:02}", 15, FAINT))
    drawn = [kind for kind in range(len(KINDS)) if met(life, kind) or pull(life, kind) or life.bound >> kind & 1]
    if drawn:
        lines.append(("Drawn to you", 19, GOLD))
    for each_kind in drawn:
        lines += [(f"{KINDS[each_kind].name}  {pull(life, each_kind):,}", 15, _ink(each_kind)), (_legend(life, each_kind), 14, FAINT)]
    awake = [(skill, skills.level(life, skill)) for skill in skills.SKILLS]  # with all that raises them
    if any(level for _, level in awake):
        lines.append(("World skills", 19, GOLD))
    for skill, level in awake:
        if level:
            lines += [(f"{skill.name.capitalize()}  {level}", 15, INK), (skill.about, 14, FAINT)]
    return tuple(lines)


def _legend(life: Life, kind: int) -> str:
    """How things stand with the last one of a kind."""
    name, begins = KINDS[kind].beasts[3], low(life, kind)
    if life.bound >> kind & 1:
        return f"{name}: bound to you"
    if begins >= TOP:
        return f"{name}: has turned away"
    return f"{name}: {met(life, kind):,} clicks" + (f", waits past {begins:,}" if begins > 1 else "")


def _ink(kind: int) -> tuple[int, int, int, int]:
    """The colour of a kind of spirit, light enough to read."""
    red, green, blue = (round(255 * (0.5 + 0.5 * part)) for part in KINDS[kind].skin)
    return red, green, blue, 255


def trance_lines(life: Life) -> tuple[Line, ...]:
    """What someone among the spirits has to keep in mind."""
    if not life.leaning:
        return ()
    own = life.leaning - 1
    return ((f"{KINDS[own].name}  {life.streak} in a row", 19, _ink(own)),
            (f"Round {life.round}, {spirits.speed(life) / 256:.1f} times as fast", 15, INK),
            (f"Drawn to you: {pull(life, own):,}", 15, INK), (_legend(life, own), 14, FAINT),
            (f"It cannot bear {KINDS[opposite(own)].name}", 15, _ink(opposite(own))))


def quest_lines(quests: list[Quest], life: Life) -> tuple[Line, ...]:
    lines: list[Line] = [(f"{quest.name}: take what it brings, under Quests [menu]", 15, DONE) for quest in waiting(life)]
    for quest in quests:
        lines.append((quest.name, 19, GOLD))
        for step in quest.steps:
            have = min(step.have(life), step.need)
            count = f"  {have}/{step.need}" if step.need > 1 else ""
            lines.append((f"{'+' if step.done(life) else '-'} {step.text}{count}", 15, DONE if step.done(life) else INK))
    return tuple(lines)


class Picture:
    """A few icons side by side or stacked, only put together again when they change."""

    def __init__(self, ctx: gl.Context) -> None:
        self._ctx = ctx
        self._made: object = None
        self.texture: gl.Texture | None = None

    def show(self, key: object, make: Callable[[], Image.Image | None]) -> None:
        if key == self._made:
            return
        self._made = key
        if self.texture is not None:
            self.texture.release()
        image = make()
        self.texture = self._ctx.texture(image.size, 4, image.tobytes()) if image else None
        if self.texture is not None:
            self.texture.looked_at(min_filter=gl.NEAREST, mag_filter=gl.NEAREST)


def _slots(kit: Kit, weapons: tuple[int, ...], held: int, scale: float) -> Image.Image | None:
    """The weapons there are to take up, with the keys that do it, and the one in hand marked."""
    side, gap, key = round(46 * scale), round(8 * scale), round(20 * scale)
    image = Image.new("RGBA", (len(weapons) * (side + gap), side + key // 2), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    for i, thing in enumerate(weapons):
        left, family = i * (side + gap), family_of(thing)
        edge = GOLD if family == held else (90, 90, 96, 200)
        pen.rounded_rectangle((left, 0, left + side - 1, side - 1), 6 * scale, fill=(12, 12, 16, 165), outline=edge,
                              width=max(round((2 if family == held else 1) * scale), 1))
        image.alpha_composite(painted(thing, side - gap), (left + gap // 2, gap // 2))
        own = kit.icon(f"key {min(family + 1, 9)}", key)
        if own is not None:
            image.alpha_composite(own, (left + side // 2 - key // 2, side - key // 2))
        else:
            pen.text((left + side // 2, side + key // 5), str(min(family + 1, 9)), font=ImageFont.load_default(12 * scale), fill=INK, anchor="mm")
    return image


def _gauges(needs: tuple[Need, ...], air: tuple[tuple[str, bool], ...], scale: float) -> Image.Image | None:
    """Small boxes that fill from below, and over them what is in the air."""
    if not needs and not air:
        return None
    side, gap = round(34 * scale), round(6 * scale)
    font, row = ImageFont.load_default(15 * scale), round(20 * scale)
    wide = max(len(needs) * (side + gap), *(round(font.getlength(words)) + 4 for words, _ in air), 1)
    image = Image.new("RGBA", (wide, len(air) * row + side), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    for i, (words, bad) in enumerate(air):
        left = wide - font.getlength(words) - 2
        pen.text((left + 1, i * row + 1), words, font=font, fill=(0, 0, 0, 220))
        pen.text((left, i * row), words, font=font, fill=(255, 150, 120, 255) if bad else DONE)
    top = len(air) * row
    for i, need in enumerate(needs):
        left = wide - (len(needs) - i) * (side + gap) + gap
        pen.rounded_rectangle((left, top, left + side - 1, top + side - 1), 6 * scale, fill=(12, 12, 16, 175))
        high = round((side - 4) * need.full / 24)
        if high > 0:
            pen.rectangle((left + 2, top + side - 2 - high, left + side - 3, top + side - 3), fill=(*need.hue, 190))
        image.alpha_composite(badge(need.mark, round(side * 0.62)), (left + round(side * 0.19), top + round(side * 0.19)))
        pen.rounded_rectangle((left, top, left + side - 1, top + side - 1), 6 * scale, outline=(255, 110, 90, 255) if need.bad else (90, 90, 96, 200), width=max(round((2 if need.bad else 1) * scale), 1))
    return image


def _tag(kit: Kit, tag: Tag, scale: float) -> Image.Image:
    """An icon, a name, and under it the title they gave themselves."""
    font, small = ImageFont.load_default(20 * scale), ImageFont.load_default(14 * scale)
    side = round(24 * scale)
    icon = kit.icon(tag.icon, side) if tag.icon else None
    first, second = font.getlength(tag.name) + (side + 4 if tag.icon else 0), small.getlength(tag.title)
    image = Image.new("RGBA", (round(max(first, second)) + 8, round((46 if tag.title else 28) * scale)), (0, 0, 0, 0))
    pen, left = ImageDraw.Draw(image), (image.width - first) / 2
    if icon:
        image.alpha_composite(icon, (round(left), 0))
    elif tag.icon:  # without the pack, a mark of our own
        pen.text((left + side / 2, side / 2), tag.icon[:1].upper(), font=font, fill=GOLD, anchor="mm")
    left += side + 4 if tag.icon else 0
    for x, y, words, face, ink in ((left, 0, tag.name, font, PURPLE if tag.hostile else INK), ((image.width - second) / 2, 24 * scale, tag.title, small, GOLD)):
        pen.text((x + 1, y + 1), words, font=face, fill=(0, 0, 0, 220))
        pen.text((x, y), words, font=face, fill=ink)
    return image


def _marks(kit: Kit, names: tuple[str, ...], scale: float) -> Image.Image | None:
    """What each bar is, beside it, from the bottom up."""
    side, step = round(18 * scale), 19 * scale
    image = Image.new("RGBA", (side, round(step * len(names)) + side), (0, 0, 0, 0))
    for i, name in enumerate(names):
        picture = kit.icon(name, side)
        if picture is None:
            return None
        image.alpha_composite(picture.resize((side, side), Image.Resampling.NEAREST), (0, image.height - side - round(i * step)))
    return image


class Hud:
    def __init__(self, ctx: gl.Context, kit: Kit | None = None) -> None:
        self._kit = kit = Kit(Path()) if kit is None else kit
        self._slots, self._marks, self._needs = Picture(ctx), Picture(ctx), Picture(ctx)
        self._ctx = ctx
        self._glass = ctx.program(vertex_shader=HUD_VERTEX, fragment_shader=HUD_FRAGMENT)
        self._text = ctx.program(vertex_shader=HUD_VERTEX, fragment_shader=TEXT_FRAGMENT)
        self._glass_vao, self._text_vao = ctx.vertex_array(self._glass, []), ctx.vertex_array(self._text, [])
        self.quests, self.word, self.sheet = Words(ctx, WIDE, True, kit), Words(ctx, 700, False, kit), Words(ctx, WIDE, True, kit)
        self.typed, self.chat = Words(ctx, 620, True, kit), Words(ctx, 520, True, kit)
        self.hint = Words(ctx, 760, False, kit, shaded=True)
        self._board = Picture(ctx)
        self._tags: dict[tuple[str, str, str], Picture] = {}

    def draw(self, target: gl.Framebuffer, glass: Glass, quests: tuple[Line, ...], word: tuple[Line, ...],
             show_word: float, sheet: tuple[Line, ...] = (), typed: tuple[Line, ...] = (), hint: tuple[Line, ...] = ()) -> None:
        target.use()
        wide, tall = target.width, target.height
        scale = max(tall / 900, 0.3)
        self._ctx.disable(gl.DEPTH_TEST | gl.CULL_FACE)
        self._ctx.enable(gl.BLEND)
        self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        program = self._glass
        program["screen"], program["box"], program["scale"] = (wide, tall), (0, 0, wide, tall), scale
        rows, hues = np.zeros((MOST_BARS, 4), dtype=np.float32), np.zeros((MOST_BARS, 3), dtype=np.float32)
        for i, gauge in enumerate(glass.bars[:MOST_BARS]):
            rows[i], hues[i] = (gauge.full, gauge.ghost, gauge.dim, gauge.long), gauge.hue
        program["bars"] = rows.tobytes()
        program["hues"] = hues.tobytes()
        program["count"] = min(len(glass.bars), MOST_BARS)
        program["horn"], program["open_for"] = glass.horn, glass.open_for
        program["hurt"], program["aim"] = glass.hurt, float(glass.aim)
        program["stroke"], program["force"], program["shown"] = glass.stroke, glass.force, glass.shown
        self._glass_vao.render(gl.TRIANGLE_STRIP, vertices=4)

        self._name(glass.tags, scale)
        self.quests.say(quests, scale)
        self.chat.say(glass.chat, scale)
        self.sheet.say(sheet, scale)
        self.typed.say(typed, scale)
        self.hint.say(hint, scale)
        self.word.say(word if show_word > 0 else (), scale)
        self._text["screen"] = wide, tall
        for words, across, top, show in ((self.quests, 1.0, tall - 24 * scale, 1.0), (self.sheet, 0.0, tall - 24 * scale, 1.0),
                                         (self.word, 0.5, tall * 0.70, show_word), (self.typed, 0.5, tall * 0.40, 1.0), (self.hint, 0.5, tall * 0.455, 1.0),
                                         (self.chat, 0.0, 150 * scale + (self.chat.texture.height if self.chat.texture else 0), 1.0)):
            if words.texture is None:
                continue
            w, h = words.texture.width, words.texture.height
            left = round((wide - w) / 2 + (across - 0.5) * (wide - w - 48 * scale))
            self._text["box"] = left, round(top) - h, left + w, round(top)
            self._text["show"] = show
            words.texture.use(0)
            self._text_vao.render(gl.TRIANGLE_STRIP, vertices=4)
        if glass.weapons:
            self._slots.show((glass.weapons, glass.held, scale), lambda: _slots(self._kit, glass.weapons, glass.held, scale))
            self._put(self._slots.texture, lambda w: (wide - w) // 2, round(16 * scale))
        self._marks.show((glass.names, scale), lambda: _marks(self._kit, glass.names, scale))
        self._put(self._marks.texture, lambda _: round(6 * scale), round(22 * scale))
        self._needs.show((glass.needs, glass.air, scale), lambda: _gauges(glass.needs, glass.air, scale))
        self._put(self._needs.texture, lambda w: wide - w - round(16 * scale), round(16 * scale))
        self._ctx.disable(gl.BLEND)

    def plain(self, words: str) -> str:
        """The same words with the keys spelled out."""
        return re.sub(r"\[(\w+)\]", lambda each: KEYS.spell(each[1]) if each[1] in DOES else SAID.get(each[1], each[1].upper()).rstrip(":").lower(), words)

    def board(self, target: gl.Framebuffer, board: Board) -> None:
        """An open page, over everything."""
        target.use()
        self._ctx.disable(gl.DEPTH_TEST | gl.CULL_FACE)
        self._ctx.enable(gl.BLEND)
        self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        self._board.show(board.version, lambda: board.image)
        self._text["screen"] = target.width, target.height
        if board.image is not None:
            self._put(self._board.texture, lambda wide: (target.width - wide) // 2, target.height - (target.height - board.image.height) // 2 - board.image.height)
        self._ctx.disable(gl.BLEND)

    def _name(self, tags: tuple[Tag, ...], scale: float) -> None:
        """Names over heads, each painted once and then only moved."""
        if len(self._tags) > HELD_TAGS:
            self._tags.clear()
        self._text["screen"] = self._ctx.size
        for tag in tags:
            picture = self._tags.setdefault((tag.name, tag.title, tag.icon), Picture(self._ctx))
            picture.show(scale, lambda tag=tag: _tag(self._kit, tag, scale))  # type: ignore[misc]
            if picture.texture is None:
                continue
            wide, tall = picture.texture.width * tag.size, picture.texture.height * tag.size
            self._text["box"], self._text["show"] = (tag.x - wide / 2, tag.y, tag.x + wide / 2, tag.y + tall), 0.92
            picture.texture.use(0)
            self._text_vao.render(gl.TRIANGLE_STRIP, vertices=4)

    def _put(self, texture: gl.Texture | None, left: Callable[[int], int], low: int) -> None:
        if texture is None:
            return
        at = left(texture.width)
        self._text["box"], self._text["show"] = (at, low, at + texture.width, low + texture.height), 1.0
        texture.use(0)
        self._text_vao.render(gl.TRIANGLE_STRIP, vertices=4)
