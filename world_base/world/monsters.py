"""What the creatures look like, by kind: rabbits and slimes from figures.py, and here whatever hunts people.

Each is drawn at the size its `Kind` has, and stretched for one that is larger. A guardian looks like the beast of its spirit: see beasts.py.
"""

from dataclasses import replace
from functools import lru_cache
from random import Random
from typing import Final

from .figures import CLOTH, CREATURES, EMPTY, EYE, HAIR, HORN, LEATHER, METAL, PALE, SKIN, Box, Figure, Part, armed
from .mods import MODS


def _both(part: Part) -> tuple[Part, Part]:
    return part, part.mirrored(part.name.replace("left", "right"))


def _skeleton() -> Figure:
    """As tall as a person, and there is a good deal of nothing in it."""
    leg = Part("leg_left", (-2, 0, 13), (Box(-3, -1, 0, -1, 0, 13, SKIN), Box(-3, -1, 6, -1, 1, 8, PALE), Box(-3, -1, 0, -1, 3, 1, PALE)), "body")
    arm = Part("arm_left", (-5, 0, 21), (Box(-6, -1, 11, -5, 0, 22, SKIN), Box(-7, -1, 16, -5, 1, 17, PALE), Box(-6, -1, 10, -4, 1, 12, PALE)), "body")
    ribs = tuple(box for z in (15, 17, 19) for box in (Box(-4, -2, z, 4, 2, z + 1, SKIN), Box(-3, -1, z, 3, 2, z + 1, EMPTY), Box(-1, 1, z, 1, 2, z + 1, PALE)))
    return Figure(66, (
        Part("body", (0, 0, 13), (*ribs, Box(-1, -2, 13, 1, -1, 22, PALE), Box(-3, -2, 12, 3, 1, 14, SKIN), Box(-5, -1, 21, 5, 1, 22, SKIN),
                                  Box(-3, 1, 10, 0, 2, 13, CLOTH), Box(1, 1, 9, 2, 2, 13, CLOTH))),
        Part("head", (0, 0, 22), (
            Box(-3, -3, 24, 3, 3, 29, SKIN), Box(-2, -2, 22, 2, 3, 24, PALE), Box(-2, 2, 23, 2, 3, 24, EYE),
            Box(-2, 2, 25, -1, 3, 27, EYE), Box(1, 2, 25, 2, 3, 27, EYE), Box(0, 2, 24, 1, 3, 25, EYE)), "body"),
        *_both(arm), *_both(leg),
        Part("sword", (5.5, 0, 12), (Box(5, -2, 11, 6, 2, 12, LEATHER), Box(4, 2, 11, 7, 3, 12, HORN), Box(5, 3, 10, 6, 13, 12, METAL), Box(5, 13, 11, 6, 16, 12, METAL),
                                     Box(5, 7, 10, 6, 8, 11, EMPTY)), "arm_right"),
    ), ((0.80, 0.76, 0.64), (0.62, 0.57, 0.46), (0.5, 0.45, 0.4), (0.04, 0.03, 0.05), (0.24, 0.16, 0.15), (0.26, 0.18, 0.12), (0.50, 0.38, 0.30), (0.42, 0.33, 0.20)))


@lru_cache(maxsize=256)
def fencer(named: bool, kin: int, held: int, tier: int, shield: int, worn: tuple[int, ...]) -> Figure:
    """A skeleton with what it holds and wears, and with knees: it moves as people do."""
    bones = (NAMED if named else KINDRED[kin - 1] if 0 < kin < 3 else FIGURES)[2]
    thigh = Part("leg_left", (-2, 0, 13), (Box(-3, -1, 6, -1, 0, 13, SKIN), Box(-3, -1, 6, -1, 1, 8, PALE)), "body")
    shin = Part("shin_left", (-2, 0, 6), (Box(-3, -1, 0, -1, 0, 6, SKIN), Box(-3, -1, 0, -1, 3, 1, PALE)), "leg_left")
    whole = replace(bones, cell=64).wearing(thigh, thigh.mirrored("leg_right"), shin, shin.mirrored("shin_right", "leg_right"))
    return armed(whole, held, tier, shield, worn)


def _ghoul() -> Figure:
    """Bent, long in the arm, and grey, but for what it had last."""
    arm = Part("arm_left", (-5, 1, 20), (Box(-7, -1, 7, -4, 2, 21, SKIN), Box(-7, -1, 7, -4, 2, 9, PALE), Box(-7, 2, 4, -6, 3, 8, HORN), Box(-6, 2, 3, -5, 3, 8, HORN),
                                         Box(-5, 2, 4, -4, 3, 8, HORN)), "body")
    leg = Part("leg_left", (-2, -1, 12), (Box(-4, -3, 5, -1, 1, 13, CLOTH), Box(-4, -3, 0, -1, 0, 6, SKIN), Box(-4, -3, 0, -1, 3, 1, SKIN)), "body")
    return Figure(62, (
        Part("body", (0, -1, 12), (Box(-4, -3, 12, 4, 2, 21, SKIN), Box(-3, 1, 14, 3, 2, 15, EMPTY), Box(-3, 1, 16, 3, 2, 17, EMPTY), Box(-1, -4, 13, 1, -3, 22, PALE),
                                   Box(-4, -3, 12, 4, 2, 14, CLOTH), Box(-3, 1, 18, 2, 3, 20, LEATHER))),
        Part("head", (0, 1, 21), (
            Box(-3, -2, 21, 3, 5, 26, SKIN), Box(-3, -2, 26, 3, 2, 27, HAIR), Box(-2, 5, 21, 2, 6, 23, LEATHER), Box(-2, 6, 21, -1, 7, 24, HORN), Box(1, 6, 21, 2, 7, 24, HORN),
            Box(-2, 4, 24, -1, 6, 25, EYE), Box(1, 4, 24, 2, 6, 25, EYE), Box(-5, -1, 23, -3, 1, 27, PALE), Box(3, -1, 23, 5, 1, 27, PALE)), "body"),
        *_both(arm), *_both(leg),
    ), ((0.44, 0.45, 0.47), (0.56, 0.50, 0.52), (0.12, 0.10, 0.12), (1.0, 0.78, 0.25), (0.20, 0.15, 0.17), (0.48, 0.05, 0.06), (0.5, 0.5, 0.5), (0.80, 0.76, 0.62)))


def _bat() -> Figure:
    """Mostly wing. It hangs in the middle of its own size."""
    inner = Part("wing_left", (-2, 0, 11), (Box(-9, -5, 11, -2, 3, 12, CLOTH), Box(-9, 2, 11, -2, 4, 12, HAIR), Box(-6, -6, 11, -5, -4, 12, CLOTH), Box(-9, -7, 11, -8, -4, 12, CLOTH)), "body")
    outer = Part("tip_left", (-9, 0, 11), (Box(-16, -3, 11, -9, 2, 12, CLOTH), Box(-16, 1, 11, -9, 3, 12, HAIR), Box(-13, -5, 11, -12, -3, 12, CLOTH), Box(-19, -2, 11, -16, 1, 12, CLOTH)), "wing_left")
    return Figure(56, (
        Part("body", (0, 0, 11), (Box(-2, -4, 8, 2, 3, 13, HAIR), Box(-1, -6, 9, 1, -4, 11, SKIN), Box(-2, 1, 8, 2, 3, 10, PALE))),
        Part("head", (0, 3, 11), (Box(-2, 3, 9, 2, 7, 13, HAIR), Box(-1, 7, 9, 1, 8, 11, PALE), Box(-1, 7, 8, 0, 8, 9, HORN), Box(0, 7, 8, 1, 8, 9, HORN),
                                  Box(-2, 6, 11, -1, 8, 12, EYE), Box(1, 6, 11, 2, 8, 12, EYE), Box(-3, 3, 12, -1, 4, 17, SKIN), Box(1, 3, 12, 3, 4, 17, SKIN)), "body"),
        *_both(inner), Part(outer.name, outer.joint, outer.boxes, "wing_left"), outer.mirrored("tip_right", "wing_right"),
    ), ((0.34, 0.20, 0.20), (0.50, 0.36, 0.32), (0.17, 0.12, 0.13), (1.0, 0.25, 0.12), (0.27, 0.13, 0.15), (0.2, 0.1, 0.1), (0.5, 0.5, 0.5), (0.90, 0.88, 0.80)))


def _shark() -> Figure:
    """Some five metres of it, along y. Its middle is as high as half its size."""
    fin = Part("fin_left", (-4, 3, 16), (Box(-7, 0, 15, -4, 5, 16, HAIR), Box(-10, -2, 15, -7, 2, 16, HAIR), Box(-12, -4, 15, -10, -1, 16, HAIR)), "body")
    return Figure(128, (
        Part("body", (0, 0, 18), (Box(-4, -8, 14, 4, 8, 22, HAIR), Box(-3, -8, 13, 3, 9, 15, PALE), Box(-4, -8, 14, 4, 8, 16, PALE), Box(-3, -6, 22, 3, 6, 23, HAIR),
                                  Box(-1, -3, 23, 1, 3, 25, HAIR), Box(-1, -4, 25, 1, 1, 27, HAIR), Box(-1, -5, 27, 1, -1, 29, HAIR),
                                  *(Box(x, y, 16, x + 1, y + 1, 20, EYE) for x in (-4, 3) for y in (3, 5, 7)))),
        Part("head", (0, 8, 18), (Box(-3, 8, 16, 3, 14, 22, HAIR), Box(-2, 14, 17, 2, 18, 21, HAIR), Box(-3, 8, 15, 3, 14, 17, PALE), Box(-2, 14, 16, 2, 17, 17, LEATHER),
                                  *(Box(x, 16, 15, x + 1, 17, 17, HORN) for x in (-2, 0, 1)), Box(-3, 11, 19, -2, 12, 20, EYE), Box(2, 11, 19, 3, 12, 20, EYE)), "body"),
        Part("jaw", (0, 9, 15), (Box(-2, 9, 13, 2, 15, 14, PALE), Box(-2, 10, 14, 2, 15, 15, LEATHER), *(Box(x, 14, 14, x + 1, 15, 16, HORN) for x in (-2, 0, 1))), "head"),
        Part("tail", (0, -8, 18), (Box(-3, -14, 15, 3, -8, 21, HAIR), Box(-2, -14, 14, 2, -8, 16, PALE)), "body"),
        Part("tail_1", (0, -14, 18), (Box(-2, -19, 16, 2, -14, 20, HAIR),), "tail"),
        Part("tail_2", (0, -19, 18), (Box(-1, -22, 16, 1, -19, 21, HAIR), Box(-1, -24, 20, 1, -20, 25, HAIR), Box(-1, -25, 24, 1, -22, 28, HAIR), Box(-1, -24, 13, 1, -21, 17, HAIR)), "tail_1"),
        *_both(fin),
    ), ((0.4, 0.45, 0.5), (0.82, 0.84, 0.84), (0.33, 0.40, 0.46), (0.02, 0.02, 0.03), (0.3, 0.3, 0.3), (0.42, 0.10, 0.12), (0.5, 0.5, 0.5), (0.95, 0.94, 0.90)))


FIGURES: Final = (*CREATURES, _skeleton(), _ghoul(), _bat(), _shark())  # by kind


def tinted(figure: Figure) -> Figure:
    """The same with purple in its colours, for one with a name."""
    return replace(figure, palette=tuple((r * 0.75 + 0.05, g * 0.62 + 0.01, b * 0.8 + 0.12) for r, g, b in figure.palette))


NAMED: Final = tuple(map(tinted, FIGURES))
_KIN: Final = ((0.62, 0.20, 0.04), (0.42, 0.66, 0.86))  # those of the embers, and of the frost


def kindred(figure: Figure, kin: int) -> Figure:
    """The same, half in the colour of its kin."""
    hue = _KIN[kin - 1]
    return replace(figure, palette=tuple((r * 0.5 + hue[0] * 0.5, g * 0.5 + hue[1] * 0.5, b * 0.5 + hue[2] * 0.5) for r, g, b in figure.palette))


KINDRED: Final = tuple(tuple(kindred(figure, kin) for figure in FIGURES) for kin in (1, 2))


def _bones() -> Figure:
    """What is left of a person: the same bones, and nothing in their hand."""
    whole = FIGURES[2]
    return replace(whole, parts=tuple(part for part in whole.parts if part.name != "sword"))


def _ribs() -> Figure:
    """And of anything else."""
    rib = tuple(box for y in (-6, -3, 0, 3) for box in (Box(-4, y, 0, -3, y + 1, 5, SKIN), Box(3, y, 0, 4, y + 1, 5, SKIN), Box(-3, y, 5, 3, y + 1, 6, SKIN)))
    return Figure(64, (Part("body", (0, 0, 0), (*rib, Box(-1, -10, 5, 1, 7, 6, PALE), Box(-2, 7, 1, 2, 12, 5, SKIN), Box(-2, 10, 3, -1, 12, 4, EYE), Box(1, 10, 3, 2, 12, 4, EYE))),),
                  FIGURES[2].palette)


BONES, RIBS = _bones(), _ribs()


# The signs of runes, over an anvil and in the bag.

HUES: Final = {"fire": (1.0, 0.45, 0.12), "cold": (0.35, 0.70, 1.0), "force": (0.90, 0.90, 0.95), "guard": (0.95, 0.78, 0.35), "blood": (1.0, 0.22, 0.25), "speed": (0.35, 1.0, 0.75),
               "mind": (0.75, 0.45, 1.0), "craft": (0.95, 0.62, 0.30), "keen": (1.0, 1.0, 0.72), "power": (1.0, 0.70, 0.10), "shock": (0.55, 0.62, 1.0), "void": (0.45, 0.20, 0.90)}
TALL: Final = 9


@lru_cache(maxsize=128)
def sign(which: int) -> Figure:
    """A stave with branches, as runes are cut. The same modifier always has the same one."""
    dice, cells = Random(which * 7919), {(0, z) for z in range(TALL)}
    for _ in range(2 + which % 2):
        side, start, way, long = dice.choice((-1, 1)), dice.randrange(1, TALL - 1), dice.choice((-1, 0, 1)), dice.randint(2, 3)
        cells |= {(side * i, start + way * i) for i in range(1, long + 1) if 0 <= start + way * i < TALL}
        if dice.randrange(3) == 0:
            cells |= {(-side * i, start + way * i) for i in range(1, long + 1) if 0 <= start + way * i < TALL}
    hue = HUES[MODS[which - 1].tags[0]]
    return Figure(40, (Part("body", (0, 0, 0), tuple(Box(x, 0, z, x + 1, 1, z + 1, 0) for x, z in sorted(cells))),), (hue,) * 8)
