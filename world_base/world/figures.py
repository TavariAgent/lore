"""Bodies, built of cells like the ground.

A figure is a set of parts, and a part is boxes of cells on a joint. That is all a
creature, a player, a helmet or a sword is, so one can be bolted onto another:

    knight = human.wearing(helmet, sword)

A cell carries no colour, only the number of a slot in a palette. Recolouring someone is
a new palette, changing their shape is other boxes, and neither touches how they move.

Cells are counted from between the feet: x to the right, y ahead, z up.
"""

from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Final

from .life import SPECIES
from .things import RANK, family_of, plain, tier_of

type Colour = tuple[float, float, float]
type Spot = tuple[float, float, float]

SKIN, PALE, HAIR, EYE, CLOTH, LEATHER, METAL, HORN, BLADE, PLATE, GEM = range(11)  # the last three are what gear is made of
EMPTY: Final = -1  # a box of this cuts cells away


@dataclass(frozen=True, slots=True)
class Box:
    """Cells from one corner up to, and not including, the other."""

    x0: int
    y0: int
    z0: int
    x1: int
    y1: int
    z1: int
    slot: int

    def mirrored(self) -> "Box":
        return replace(self, x0=-self.x1, x1=-self.x0)


@dataclass(frozen=True, slots=True)
class Part:
    """Boxes that move as one, about a joint. Later boxes lie over earlier ones."""

    name: str
    joint: Spot
    boxes: tuple[Box, ...]
    on: str = ""  # the part it hangs from

    def mirrored(self, name: str, on: str | None = None) -> "Part":
        x, y, z = self.joint
        return Part(name, (-x, y, z), tuple(box.mirrored() for box in self.boxes), self.on if on is None else on)


@dataclass(frozen=True, slots=True)
class Figure:
    cell: int  # steps
    parts: tuple[Part, ...]
    palette: tuple[Colour, ...]

    def wearing(self, *more: Part) -> "Figure":
        """The same body with parts added, or swapped for ones of the same name."""
        names = {part.name for part in more}
        return replace(self, parts=(*(p for p in self.parts if p.name not in names), *more))


def _rabbit() -> Figure:
    ear = Part("ear_left", (-1.5, 3.5, 11), (Box(-2, 3, 11, -1, 4, 16, HAIR), Box(-2, 4, 12, -1, 5, 15, PALE)), "head")
    hind = Part("hind_left", (-3, -2.5, 4), (Box(-4, -5, 1, -2, 0, 5, HAIR), Box(-4, -4, 0, -2, 1, 1, PALE)), "body")
    fore = Part("fore_left", (-2, 2, 4), (Box(-3, 1, 0, -1, 3, 4, HAIR),), "body")
    return Figure(41, (
        Part("body", (0, -1, 5), (
            Box(-3, -6, 2, 3, 3, 9, HAIR), Box(-3, -6, 8, -2, 3, 9, EMPTY), Box(2, -6, 8, 3, 3, 9, EMPTY),
            Box(-2, -5, 2, 2, 3, 3, PALE), Box(-1, -8, 6, 1, -6, 8, PALE))),
        Part("head", (0, 2.5, 8), (
            Box(-2, 2, 7, 2, 7, 11, HAIR), Box(-1, 7, 7, 1, 8, 9, PALE),
            Box(-2, 5, 9, -1, 6, 10, EYE), Box(1, 5, 9, 2, 6, 10, EYE),
            Box(-1, 6, 11, 1, 8, 12, HORN), Box(-1, 7, 12, 1, 10, 13, HORN), Box(0, 9, 13, 1, 13, 14, HORN)), "body"),
        ear, ear.mirrored("ear_right"), hind, hind.mirrored("hind_right"), fore, fore.mirrored("fore_right"),
    ), ((0.55, 0.42, 0.30), (0.90, 0.85, 0.76), (0.56, 0.42, 0.29), (0.05, 0.04, 0.04),
        (0.4, 0.4, 0.4), (0.3, 0.2, 0.1), (0.7, 0.7, 0.7), (0.93, 0.83, 0.55)))


def _slime() -> Figure:
    """One cell, a metre across before it is stretched to the size of the slime it is for."""
    return Figure(128, (
        Part("core", (0, -1, 2), (Box(-1, -2, 1, 1, 0, 3, HORN),), "body"),
        Part("eyes", (0, 0, 4), (Box(-3, 3, 4, -1, 4, 6, EYE), Box(1, 3, 4, 3, 4, 6, EYE)), "body"),
        Part("body", (0, 0, 0), (Box(-4, -4, 0, 4, 4, 8, SKIN),)),
    ), ((0.20, 0.60, 0.56), (0.5, 0.8, 0.8), (0.2, 0.5, 0.5), (0.02, 0.05, 0.05),
        (0.3, 0.6, 0.6), (0.2, 0.4, 0.4), (0.7, 0.7, 0.7), (0.06, 0.28, 0.34)))


SWORD: Final = Part("sword", (5.5, 0, 12), (
    Box(5, -2, 12, 6, 2, 13, LEATHER), Box(4, 2, 12, 7, 3, 13, HORN), Box(5, 3, 12, 6, 16, 13, METAL),
    Box(5, 4, 11, 6, 14, 14, METAL)), "arm_right")
WAND: Final = Part("sword", (5.5, 0, 12), (  # it takes the sword's place in the hand, name and all
    Box(5, -1, 12, 6, 8, 13, LEATHER), Box(4, 8, 11, 7, 9, 14, HORN), Box(5, 9, 12, 6, 11, 13, HORN)), "arm_right")
BEADS: Final = Part("sword", (5.5, 0, 12), (  # a loop of them, with one that is not like the others
    *(Box(x, 0, z, x + 1, 1, z + 1, HORN) for x, z in ((5, 11), (7, 10), (8, 8), (7, 6), (3, 6), (2, 8), (3, 10))),
    Box(5, 0, 5, 6, 1, 6, METAL), Box(5, 0, 3, 6, 1, 4, METAL)), "arm_right")
SHIELD: Final = Part("shield", (-5.5, 0, 13), (
    Box(-10, 2, 8, -1, 3, 19, LEATHER), Box(-9, 2, 7, -2, 3, 20, LEATHER), Box(-10, 2, 8, -9, 4, 19, METAL),
    Box(-2, 2, 8, -1, 4, 19, METAL), Box(-7, 3, 12, -4, 4, 15, METAL)), "arm_left")


def _person(palette: tuple[Colour, ...], legs: int = CLOTH, feet: int = LEATHER, sleeves: int = CLOTH) -> Figure:
    """The build all species share, so that what fits one fits all."""
    leg = Part("leg_left", (-2, 0, 13), (Box(-4, -2, 6, 0, 2, 13, legs),), "body")
    shin = Part("shin_left", (-2, 2, 6), (Box(-4, -2, 0, 0, 2, 6, legs), Box(-4, -2, 0, 0, 3, 3, feet)), "leg_left")  # it hinges at the front, so a bent knee has no gap
    arm = Part("arm_left", (-5.5, 0, 21), (Box(-7, -2, 11, -4, 1, 22, sleeves), Box(-7, -2, 11, -4, 1, 14, SKIN)), "body")
    return Figure(64, (
        Part("body", (0, 0, 13), (Box(-4, -2, 13, 4, 2, 22, CLOTH), Box(-4, -2, 13, 4, 2, 14, LEATHER))),
        Part("head", (0, 0, 22), (
            Box(-3, -3, 22, 3, 3, 29, SKIN), Box(-3, -3, 27, 3, 3, 29, HAIR), Box(-3, -3, 23, 3, -2, 29, HAIR),
            Box(-2, 2, 25, -1, 3, 26, EYE), Box(1, 2, 25, 2, 3, 26, EYE)), "body"),
        arm, arm.mirrored("arm_right"), leg, leg.mirrored("leg_right"), shin, shin.mirrored("shin_right", "leg_right"), SWORD, SHIELD,
    ), palette)


def _human() -> Figure:
    return _person(((0.80, 0.60, 0.46), (0.9, 0.75, 0.62), (0.26, 0.16, 0.10), (0.08, 0.08, 0.10),
                    (0.22, 0.34, 0.44), (0.32, 0.21, 0.13), (0.72, 0.75, 0.80), (0.80, 0.64, 0.28)))


def _shelled() -> Figure:
    base = _person(((0.36, 0.50, 0.30), (0.78, 0.72, 0.48), (0.30, 0.24, 0.14), (0.95, 0.75, 0.15),
                    (0.36, 0.50, 0.30), (0.24, 0.30, 0.18), (0.72, 0.75, 0.80), (0.62, 0.52, 0.32)))
    return base.wearing(
        Part("head", (0, 0, 22), (
            Box(-3, -3, 22, 3, 3, 28, SKIN), Box(-2, 3, 23, 2, 5, 25, PALE), Box(-3, -1, 28, 3, 1, 29, HAIR),
            Box(-3, 2, 25, -2, 3, 27, EYE), Box(2, 2, 25, 3, 3, 27, EYE)), "body"),
        Part("shell", (0, -2, 18), (
            Box(-5, -4, 13, 5, -2, 23, HAIR), Box(-4, -6, 14, 4, -4, 22, HAIR), Box(-2, -7, 15, 2, -6, 21, HORN),
            Box(-4, -7, 17, -3, -6, 19, HORN), Box(3, -7, 17, 4, -6, 19, HORN)), "body"),
        Part("plate", (0, 2, 18), (Box(-3, 2, 14, 3, 3, 21, PALE),), "body"),
        Part("tail", (0, -2, 13), (Box(-1, -5, 11, 1, -2, 14, SKIN), Box(-1, -8, 10, 1, -5, 12, SKIN)), "body"))


def _avian() -> Figure:
    base = _person(((0.86, 0.84, 0.80), (0.95, 0.93, 0.88), (0.20, 0.26, 0.42), (0.95, 0.55, 0.10),
                    (0.55, 0.20, 0.18), (0.88, 0.62, 0.18), (0.72, 0.75, 0.80), (0.92, 0.66, 0.18)), sleeves=HAIR)
    wing = Part("wing_left", (-2, -2, 21), (
        Box(-6, -3, 12, -1, -2, 22, HAIR), Box(-9, -3, 9, -6, -2, 21, HAIR), Box(-12, -3, 7, -9, -2, 18, HAIR),
        Box(-12, -3, 7, -11, -2, 10, PALE), Box(-9, -3, 9, -8, -2, 11, PALE)), "body")
    return base.wearing(
        Part("head", (0, 0, 22), (
            Box(-3, -3, 22, 3, 3, 28, SKIN), Box(-1, 3, 24, 1, 6, 26, HORN), Box(-1, 5, 23, 1, 6, 24, HORN),
            Box(-1, -4, 27, 1, 2, 30, HAIR), Box(-1, -6, 28, 1, -4, 31, HAIR),
            Box(-3, 2, 25, -2, 3, 27, EYE), Box(2, 2, 25, 3, 3, 27, EYE)), "body"),
        wing, wing.mirrored("wing_right"),
        Part("tail", (0, -2, 14), (Box(-2, -7, 11, 2, -2, 13, HAIR), Box(-3, -9, 10, 3, -7, 12, PALE)), "body"))


BODIES: Final = (_human(), _shelled(), _avian())  # by species

_HAND: Final = (5.5, 0, 12)
_STAFF: Final = Part("sword", _HAND, (  # as tall as whoever holds it
    Box(5, -9, 12, 6, 12, 13, LEATHER), Box(4, 12, 11, 7, 13, 14, BLADE), Box(4, 14, 11, 7, 17, 14, GEM), Box(5, 13, 12, 6, 18, 13, GEM)), "arm_right")
_AXE: Final = Part("sword", _HAND, (Box(5, -2, 12, 6, 12, 13, LEATHER), Box(5, 8, 13, 6, 13, 17, BLADE), Box(5, 9, 10, 6, 12, 12, BLADE)), "arm_right")
_PICK: Final = Part("sword", _HAND, (Box(5, -2, 12, 6, 12, 13, LEATHER), Box(5, 11, 7, 6, 13, 18, BLADE), Box(5, 10, 5, 6, 11, 8, BLADE),
                                     Box(5, 10, 17, 6, 11, 20, BLADE)), "arm_right")
_SHOVEL: Final = Part("sword", _HAND, (Box(5, -6, 12, 6, 12, 13, LEATHER), Box(4, -7, 12, 7, -6, 13, LEATHER), Box(5, 11, 11, 6, 18, 14, BLADE),
                                       Box(5, 12, 10, 6, 17, 15, BLADE)), "arm_right")
_EMPTY_LEFT: Final = Part("shield", (-5.5, 0, 13), (Box(-6, -1, 13, -5, 0, 14, SKIN),), "arm_left")
IN_HANDS: Final = {  # by family: what is in the right hand, and in the left if that is not a shield
    0: (Part("sword", _HAND, (Box(5, -2, 12, 6, 2, 13, LEATHER), Box(4, 2, 12, 7, 3, 13, HORN), Box(5, 3, 12, 6, 16, 13, BLADE),
                              Box(5, 4, 11, 6, 14, 14, BLADE)), "arm_right"), None),
    1: (WAND, None), 2: (BEADS, None),
    3: (Part("sword", _HAND, (  # a bow, upright in front of the hand
        Box(5, 1, 6, 6, 2, 19, LEATHER), Box(5, 0, 3, 6, 1, 7, LEATHER), Box(5, 0, 18, 6, 1, 22, LEATHER), Box(5, -1, 1, 6, 0, 4, BLADE),
        Box(5, -1, 21, 6, 0, 24, BLADE), Box(5, 1, 11, 6, 3, 14, HORN)), "arm_right"), _EMPTY_LEFT),
    4: (Part("sword", _HAND, (Box(5, -2, 12, 6, 1, 13, LEATHER), Box(4, 1, 12, 7, 2, 13, HORN), Box(5, 2, 12, 6, 9, 13, BLADE)), "arm_right"),
        Part("shield", (-5.5, 0, 12), (Box(-6, -2, 12, -5, 1, 13, LEATHER), Box(-7, 1, 12, -4, 2, 13, HORN), Box(-6, 2, 12, -5, 9, 13, BLADE)), "arm_left")),
    5: (_STAFF, _EMPTY_LEFT), 6: (_STAFF, _EMPTY_LEFT), 7: (_STAFF, _EMPTY_LEFT),
    10: (_AXE, None), 11: (_PICK, None), 17: (_SHOVEL, None),
    8: (Part("sword", _HAND, (Box(5, -4, 12, 6, 3, 13, LEATHER), Box(3, 3, 12, 8, 4, 13, HORN), Box(5, 4, 12, 6, 25, 13, BLADE),
                              Box(5, 5, 10, 6, 22, 15, BLADE), Box(5, -5, 11, 6, -4, 14, HORN)), "arm_right"), _EMPTY_LEFT),
    9: (Part("sword", _HAND, (Box(5, -1, 12, 6, 0, 13, SKIN),), "arm_right"), None),
    21: (Part("sword", _HAND, (Box(5, -6, 12, 6, 15, 13, LEATHER), Box(4, 14, 8, 7, 18, 17, BLADE), Box(4, 13, 7, 7, 19, 9, BLADE), Box(5, -7, 11, 6, -6, 14, HORN)), "arm_right"), _EMPTY_LEFT)}
SHIELD_PART: Final = Part("shield", (-5.5, 0, 13), (
    Box(-10, 3, 8, -1, 4, 19, LEATHER), Box(-9, 3, 7, -2, 4, 20, LEATHER), Box(-10, 3, 8, -9, 5, 19, PLATE),
    Box(-2, 3, 8, -1, 5, 19, PLATE), Box(-7, 4, 12, -4, 5, 15, PLATE)), "arm_left")  # before a coat, not in the plane of it
_SLEEVE: Final = Part("plate_left", (-5.5, 0, 21), (Box(-8, -3, 18, -3, 2, 23, PLATE),), "arm_left")
_SHOE: Final = Part("boot_left", (-2, 0, 13), (Box(-5, -3, 0, 0, 4, 4, PLATE),), "shin_left")
WORN_PARTS: Final = {  # by family, over whatever body there is
    13: (Part("helm", (0, 0, 22), (Box(-4, -4, 26, 4, 4, 30, PLATE), Box(-4, -4, 23, 4, -3, 27, PLATE), Box(-1, 3, 24, 1, 4, 27, PLATE)), "head"),),
    14: (Part("coat", (0, 0, 13), (Box(-5, -3, 14, 5, 3, 23, PLATE),), "body"), _SLEEVE, _SLEEVE.mirrored("plate_right", "arm_right")),
    15: (Part("skirt", (0, 0, 13), (Box(-5, -3, 10, 5, 3, 14, PLATE),), "body"),),
    16: (_SHOE, _SHOE.mirrored("boot_right", "shin_right"))}
_WIDE: Final = Part("plate_left", (-5.5, 0, 21), (Box(-8, -3, 16, -3, 2, 23, CLOTH), Box(-9, -4, 12, -3, 3, 17, CLOTH), Box(-9, -4, 12, -3, 3, 13, HORN)), "arm_left")
_HEM: Final = Part("skirt_left", (-2, 0, 13), (Box(-5, -3, 4, 0, 3, 10, CLOTH), Box(-6, -4, 3, 0, 4, 7, CLOTH), Box(-6, -4, 3, 0, 4, 4, HORN)), "leg_left")
_SOFT: Final = Part("boot_left", (-2, 0, 13), (Box(-5, -3, 0, 0, 4, 2, LEATHER), Box(-5, -3, 2, 0, 1, 4, LEATHER)), "shin_left")
ROBES: Final = {  # the same of cloth, in the colours of whoever wears it
    13: (Part("helm", (0, 0, 22), (Box(-4, -4, 21, 4, -3, 30, CLOTH), Box(-4, -4, 29, 4, 3, 30, CLOTH), Box(-4, -4, 21, -3, 2, 30, CLOTH), Box(3, -4, 21, 4, 2, 30, CLOTH),
                                   Box(-2, -6, 27, 2, -4, 30, CLOTH), Box(-4, 2, 29, 4, 3, 30, HORN)), "head"),),
    14: (Part("coat", (0, 0, 13), (Box(-5, -3, 13, 5, 3, 23, CLOTH), Box(-1, 3, 13, 1, 4, 23, HORN), Box(-5, -3, 14, 5, 3, 16, LEATHER)), "body"), _WIDE, _WIDE.mirrored("plate_right", "arm_right")),
    15: (Part("skirt", (0, 0, 13), (Box(-5, -3, 10, 5, 3, 13, CLOTH),), "body"), _HEM, _HEM.mirrored("skirt_right", "leg_right")),
    16: (_SOFT, _SOFT.mirrored("boot_right", "shin_right"))}
STUFFS: Final[tuple[Colour, ...]] = (  # wood, stone or leather, bronze, iron, steel, mithril,
    # and orthralite, instral, mistral, orichalcum, resonium, astral-steel, darksteel
    (0.55, 0.38, 0.22), (0.48, 0.47, 0.46), (0.78, 0.52, 0.26), (0.60, 0.60, 0.63), (0.78, 0.82, 0.88), (0.52, 0.86, 0.94),
    (0.42, 0.72, 0.42), (0.26, 0.34, 0.74), (0.40, 0.60, 0.98), (0.94, 0.40, 0.34), (0.74, 0.38, 0.92), (0.99, 0.94, 0.74), (0.34, 0.30, 0.45))
_LANTERN: Final = Part("light", (3.5, 3, 14), (  # on the belt, before the hip
    Box(2, 3, 10, 5, 6, 11, LEATHER), Box(2, 3, 11, 5, 6, 14, GEM), Box(2, 3, 14, 5, 6, 15, LEATHER)), "body")
_TORCH: Final = Part("shield", (-5.5, 0, 12), (Box(-6, -3, 12, -5, 7, 13, LEATHER), Box(-7, 7, 11, -4, 10, 14, GEM)), "arm_left")
_BEHIND: Final = Part("torch", (5, -4, 18), (Box(5, -5, 13, 6, -4, 27, LEATHER), Box(4, -6, 27, 7, -3, 30, GEM)), "body")  # where it goes while both hands are full
_BURNS: Final[dict[int, Colour]] = {1: (1.0, 0.70, 0.28), 2: (0.52, 1.0, 0.72), 3: (1.0, 0.50, 0.18)}  # by what burns: see lights.py
GEMS: Final[dict[int, Colour]] = {5: (1.0, 0.42, 0.12), 6: (0.25, 0.60, 1.0), 7: (0.45, 0.95, 0.35)}


@lru_cache(maxsize=512)
def dressed(species: int, held: int, tier: int, shield: int, worn: tuple[int, ...], colours: tuple[int, ...] = (), light: int = 0) -> Figure:
    """Somebody with what they hold and wear. `tier` is how good the weapon is, `shield` how good that is, or -1 for none, `light` what burns on them.
    Colours are eight of 0xRRGGBB, or none for the species' own."""
    return armed(BODIES[species % len(BODIES)], held, tier, shield, worn, colours, light)


def armed(body: Figure, held: int, tier: int, shield: int, worn: tuple[int, ...], colours: tuple[int, ...] = (), light: int = 0) -> Figure:
    """The same for any body with the joints of a person."""
    right, left = IN_HANDS.get(held, IN_HANDS[9])
    worn = tuple(plain(thing) for thing in worn)
    parts = [right, left or (SHIELD_PART if shield >= 0 else _EMPTY_LEFT)]
    if light > 1:
        parts.append(_LANTERN)
    elif light:
        if left is None and shield < 0:
            parts[1] = _TORCH
        else:
            parts.append(_BEHIND)
    for thing in worn:
        parts += (WORN_PARTS if tier_of(thing) else ROBES).get(family_of(thing), ())
    best = max([shield, *(tier_of(thing) for thing in worn)], key=lambda each: RANK[each] if each >= 0 else -1)
    own = [((c >> 16) / 255, (c >> 8 & 255) / 255, (c & 255) / 255) for c in colours[:8]] or list(body.palette[:8])
    own += list(body.palette[len(own):8])
    palette = (*own, STUFFS[max(tier, 0)], STUFFS[max(best, 0)], GEMS.get(held, _BURNS.get(light, (0.9, 0.9, 0.9))))
    clad = body.wearing(*parts)
    if any(part.name == "coat" for part in parts):  # it hides the plate of a belly, and lies in the same plane, where both would flicker
        clad = replace(clad, parts=tuple(part for part in clad.parts if part.name != "plate"))
    return replace(clad, palette=palette)


def _volcanic(figure: Figure) -> Figure:
    """The same, of something hotter: a crust, and what is under it."""
    crust = tuple(Box(*box, EYE) for box in ((-4, -4, 7, -1, 1, 9), (1, -3, 7, 4, 2, 9), (-3, 2, 7, 2, 4, 9), (-5, -3, 2, -3, 2, 5), (3, -1, 4, 5, 3, 7), (-2, -5, 3, 3, -3, 6)))
    eyes = Part("eyes", (0, 0, 4), (Box(-3, 3, 5, -1, 5, 6, PALE), Box(1, 3, 5, 3, 5, 6, PALE), Box(-3, 3, 6, 3, 6, 7, EYE), Box(-2, 3, 2, 2, 5, 3, PALE)), "body")
    return Figure(figure.cell, (figure.parts[0], eyes, Part("crust", (0, 0, 0), crust, "body"), figure.parts[2]),
                  ((1.0, 0.36, 0.06), (1.0, 0.92, 0.55), (0.9, 0.2, 0.05), (0.09, 0.07, 0.07), (0.8, 0.3, 0.1), (0.3, 0.1, 0.06), (0.7, 0.7, 0.7), (1.0, 0.75, 0.25)))


CREATURES: Final = (_rabbit(), _slime())  # by kind
SLIMES: Final = {1: CREATURES[1], 7: _volcanic(CREATURES[1])}  # and all of that sort, by theirs

assert len(BODIES) == len(SPECIES)
