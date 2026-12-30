"""What the spirits look like: six small faces, and the twenty-four beasts that may stay.

There are four builds, on legs, on two legs with wings, swimming through the air, and a crab, and
whatever makes one beast different from the next is a few parts added to its build. A new beast is a line in
`_ROWS` and a name in kinds.py. The colours are its kind's.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum
from typing import Final

from .figures import CLOTH, EYE, HAIR, HORN, LEATHER, METAL, PALE, SKIN, Box, Colour, Figure, Part
from .kinds import KINDS, Kind


class Gait(Enum):
    """How it gets about."""

    WALKS = 0
    FLIES = 1
    SWIMS = 2


@dataclass(frozen=True, slots=True)
class Beast:
    figure: Figure
    gait: Gait
    tall: float  # metres to the top of its back, to know how far off to keep it


def _hues(kind: Kind) -> tuple[Colour, ...]:
    dark = (kind.skin[0] * 0.55, kind.skin[1] * 0.55, kind.skin[2] * 0.6)
    deep = (kind.skin[0] * 0.3, kind.skin[1] * 0.3, kind.skin[2] * 0.36)
    by_slot = {SKIN: kind.skin, PALE: kind.pale, HAIR: dark, EYE: (0.03, 0.03, 0.06), CLOTH: deep,
               LEATHER: dark, METAL: (1.0, 1.0, 1.0), HORN: (1.0, 0.92, 0.62)}
    return tuple(by_slot[slot] for slot in range(8))


def _both(part: Part) -> tuple[Part, Part]:
    return part, part.mirrored(part.name.replace("left", "right"))


# On four legs.


@dataclass(frozen=True, slots=True)
class Build:
    """In cells of a sixteenth of a metre. The body is `wide` either side of the middle and `long` before and
    behind it, on legs of `leg`, and `deep` from belly to back."""

    wide: int = 3
    long: int = 7
    leg: int = 7
    deep: int = 7
    neck: int = 3  # how far the head is raised above the back
    head: int = 3  # half its width
    snout: int = 3
    limb: int = 2  # how thick the legs are

    @property
    def back(self) -> int:
        return self.leg + self.deep

    @property
    def brow(self) -> int:  # the top of the head
        return self.back + self.neck + self.head

    @property
    def face(self) -> int:  # the front of the head, without the snout
        return self.long + 2 * self.head


type Extra = Callable[[Build], tuple[Part, ...]]


def _legs(b: Build, *extras: Extra, tail: bool = True) -> tuple[Part, ...]:
    def leg(name: str, y: int) -> Part:
        x0, x1 = -b.wide - (1 if b.limb > 2 else 0), -b.wide - (1 if b.limb > 2 else 0) + b.limb
        return Part(name, (x0 + b.limb / 2, y + b.limb / 2, b.leg + 1), (
            Box(x0, y, 0, x1, y + b.limb, b.leg + 2, HAIR), Box(x0, y, 0, x1, y + b.limb + 1, 1, PALE)), "body")

    low = b.brow - 2 * b.head + 1
    parts = [
        Part("body", (0, 0, b.leg), (
            Box(-b.wide, -b.long, b.leg, b.wide, b.long, b.back, SKIN),
            Box(-b.wide + 1, -b.long + 1, b.leg - 1, b.wide - 1, b.long - 1, b.leg + 1, PALE))),
        Part("head", (0, b.long - 1, b.back - 1), (
            Box(-b.head + 1, b.long - 3, b.back - 3, b.head - 1, b.long + b.head, b.brow - 1, SKIN),
            Box(-b.head, b.long, low, b.head, b.face, b.brow, SKIN),
            Box(-b.head + 1, b.face, low, b.head - 1, b.face + b.snout, low + b.head, PALE),
            Box(-1, b.face + b.snout - 1, low + b.head - 1, 1, b.face + b.snout, low + b.head, EYE),
            Box(-b.head, b.face - 1, low + b.head, -b.head + 1, b.face, low + b.head + 2, EYE),
            Box(b.head - 1, b.face - 1, low + b.head, b.head, b.face, low + b.head + 2, EYE)), "body"),
        *_both(leg("fore_left", b.long - b.limb - 1)), *_both(leg("hind_left", -b.long + 1)),
    ]
    if tail:
        parts.append(Part("tail", (0, -b.long, b.back - 1), (
            Box(-1, -b.long - 6, b.back - 3, 1, -b.long, b.back - 1, HAIR), Box(-1, -b.long - 8, b.back - 3, 1, -b.long - 6, b.back - 1, PALE)),
            "body"))
    for extra in extras:
        parts += extra(b)
    return tuple(parts)


def _ears(tall: int = 2, slot: int = HAIR) -> Extra:
    return lambda b: _both(Part("ear_left", (-b.head + 1, b.long + 1, b.brow), (
        Box(-b.head, b.long + 1, b.brow, -b.head + 2, b.long + 2, b.brow + tall, slot),), "head"))


def _horns(back: int = 0) -> Extra:
    """Straight up, and then curving `back`."""
    def grow(b: Build) -> tuple[Part, ...]:
        x, y, z = -b.head + 1, b.long + b.head, b.brow
        return _both(Part("horn_left", (x, y, z), (
            Box(x - 1, y, z, x + 1, y + 1, z + 3, HORN), Box(x - 1, y - back, z + 2, x, y + 1, z + 4, HORN)), "head"))
    return grow


def _spike(tall: int = 8) -> Extra:
    return lambda b: (Part("horn", (0, b.face - 2, b.brow), (
        Box(-1, b.face - 3, b.brow, 1, b.face - 1, b.brow + 3, HORN), Box(-1, b.face - 2, b.brow + 3, 0, b.face - 1, b.brow + tall, HORN)), "head"),)


def _antlers(b: Build) -> tuple[Part, ...]:
    x, y, z = -b.head + 1, b.long + b.head - 1, b.brow
    return _both(Part("horn_left", (x, y, z), (
        Box(x - 1, y, z, x, y + 1, z + 7, HORN), Box(x - 4, y, z + 3, x, y + 1, z + 4, HORN),
        Box(x - 4, y, z + 3, x - 3, y + 1, z + 7, HORN), Box(x - 1, y - 3, z + 5, x, y + 1, z + 6, HORN)), "head"))


def _mane(slot: int = HAIR, full: bool = False) -> Extra:
    """Down the neck, or all round the face."""
    def grow(b: Build) -> tuple[Part, ...]:
        if full:
            r = b.head + 2
            return (Part("mane", (0, b.long, b.back), (
                Box(-r, b.long - 1, b.brow - 2 * b.head - 1, r, b.long + 2, b.brow + 2, slot),
                Box(-r + 1, b.long + 2, b.brow - 2 * b.head, r - 1, b.long + 3, b.brow + 1, slot)), "head"),)
        return (Part("mane", (0, b.long, b.back), (
            Box(-1, b.long - 5, b.back, 1, b.long - 2, b.back + 2, slot), Box(-1, b.long - 4, b.back, 1, b.long + 1, b.brow + 1, slot),
            Box(-1, b.long, b.brow, 1, b.long + 3, b.brow + 2, slot)), "head"),)
    return grow


def _wings(span: int = 12, slot: int = PALE) -> Extra:
    def grow(b: Build) -> tuple[Part, ...]:
        x, z, third = -b.wide + 1, b.back - 1, span // 3
        return _both(Part("wing_left", (x, 2, z), (
            Box(x - third, -4, z, x, 4, z + 1, SKIN), Box(x - 2 * third, -6, z, x - third, 4, z + 1, slot),
            Box(x - 3 * third, -8, z, x - 2 * third, 2, z + 1, slot), Box(x - third, 3, z - 1, x, 5, z + 1, HAIR)), "body"))
    return grow


def _brush(wide: int = 2) -> Extra:
    """A bushy tail, in place of the plain one."""
    def grow(b: Build) -> tuple[Part, ...]:
        y, z = -b.long, b.back
        return (Part("tail", (0, y, z - 2), (
            Box(-1, y - 2, z - 3, 1, y, z - 1, HAIR), Box(-wide, y - 8, z - 4, wide, y - 2, z, SKIN),
            Box(-wide + 1, y - 10, z - 3, wide - 1, y - 8, z - 1, PALE)), "body"),)
    return grow


def _nine(b: Build) -> tuple[Part, ...]:
    """Nine of them, fanned: three parts of three."""
    y, z = -b.long, b.back - 1

    def tails(name: str, x: int, up: int) -> Part:
        boxes: list[Box] = []
        for i in range(3):
            at, rise = x + (i - 1) * 3, up + (2 if i == 1 else 0)
            boxes += [Box(at - 1, y - 9, z + rise, at + 1, y, z + rise + 2, SKIN), Box(at - 1, y - 12, z + rise + 1, at + 1, y - 9, z + rise + 3, PALE)]
        return Part(name, (0, y, z), tuple(boxes), "body")
    return tails("tail", 0, 5), tails("tail_left", -7, 0), tails("tail_right", 7, 0)


def _shell(b: Build) -> tuple[Part, ...]:
    w, y, z = b.wide + 2, b.long + 1, b.back
    return (Part("shell", (0, 0, z), (
        Box(-w, -y, z - 3, w, y, z + 1, HAIR), Box(-w + 1, -y + 2, z + 1, w - 1, y - 2, z + 4, CLOTH), Box(-w + 3, -y + 4, z + 4, w - 3, y - 4, z + 6, HAIR),
        Box(-1, -2, z + 6, 1, 0, z + 11, LEATHER), Box(-4, -5, z + 9, 4, 3, z + 13, SKIN), Box(-2, -3, z + 13, 2, 1, z + 15, PALE)), "body"),)


def _three_heads(b: Build) -> tuple[Part, ...]:
    head = next(part for part in _legs(b) if part.name == "head")
    away = b.head * 2 + 1
    more = tuple(Part(f"head_{side}", (sign * (b.wide - 1), b.long - 1, b.back - 1), tuple(
        replace(box, x0=box.x0 + sign * away, x1=box.x1 + sign * away) for box in head.boxes), "body") for side, sign in (("left", -1), ("right", 1)))
    return more


def _spines(b: Build) -> tuple[Part, ...]:
    return (Part("spines", (0, 0, b.back), tuple(
        Box(-1, y, b.back, 1, y + 2, b.back + 2 + (abs(y) < b.long // 2), HORN) for y in range(-b.long + 1, b.long - 3, 4)), "body"),)


def _whip(b: Build) -> tuple[Part, ...]:
    y, z = -b.long, b.back
    return (Part("tail", (0, y, z - 2), (
        Box(-2, y - 5, z - 5, 2, y, z - 1, SKIN), Box(-1, y - 11, z - 5, 1, y - 5, z - 2, SKIN), Box(-1, y - 16, z - 4, 1, y - 11, z - 3, HAIR),
        Box(-2, y - 19, z - 5, 2, y - 16, z - 2, HORN)), "body"),)


def _beak(b: Build) -> tuple[Part, ...]:
    y, z = b.face + b.snout, b.brow - b.head
    return (Part("beak", (0, y, z), (Box(-1, y - 1, z - 1, 1, y + 2, z + 1, HORN), Box(-1, y + 1, z - 2, 1, y + 2, z, HORN)), "head"),)


def _long_ears(b: Build) -> tuple[Part, ...]:
    return _both(Part("ear_left", (-1.5, b.long + 2, b.brow), (
        Box(-2, b.long + 1, b.brow, -1, b.long + 3, b.brow + 7, HAIR), Box(-2, b.long + 2, b.brow + 1, -1, b.long + 3, b.brow + 6, PALE)), "head"))


# On two legs, with wings.


def _bird(neck: int = 2, span: int = 9, crest: int = 0, train: int = 5, hook: bool = False, comb: bool = False, size: int = 3) -> tuple[Part, ...]:
    s, top, front = size, 5 + 2 * size, 2 * size
    brow = top + neck + 4
    head = [Box(-1, front - 3, top - 2, 1, front, top + neck, SKIN), Box(-2, front - 3, top + neck, 2, front + 1, brow, SKIN),
            Box(-1, front + 1, top + neck + 1, 1, front + 4, top + neck + 2, HORN),
            Box(-2, front - 1, top + neck + 2, -1, front, top + neck + 3, EYE), Box(1, front - 1, top + neck + 2, 2, front, top + neck + 3, EYE)]
    if hook:
        head.append(Box(-1, front + 3, top + neck, 1, front + 4, top + neck + 2, HORN))
    if comb:
        head += [Box(-1, front - 2, brow, 1, front + 1, brow + 2, HORN), Box(-1, front, top + neck - 2, 1, front + 1, top + neck, HORN)]
    head += [Box(-1, front - 3 - i, brow + i, 1, front - 1 - i, brow + 2 + i, PALE) for i in range(crest)]
    x, z, third = -s + 1, top - 2, span // 3
    wing = Part("wing_left", (x, 1, z), (
        Box(x - third, -4, z, x, 4, z + 1, SKIN), Box(x - 2 * third, -5, z, x - third, 3, z + 1, HAIR), Box(x - 3 * third, -7, z, x - 2 * third, 2, z + 1, PALE)), "body")
    leg = Part("leg_left", (-1.5, 0, 5), (Box(-2, 0, 0, -1, 1, 5, HORN), Box(-3, 0, 0, 0, 2, 1, HORN)), "body")
    tail = Part("tail", (0, -front, top - 3), (
        Box(-2, -front - train, top - 4, 2, -front + 1, top - 3, HAIR), Box(-3, -front - train - 3, top - 4, -1, -front - train + 1, top - 3, PALE),
        Box(1, -front - train - 3, top - 4, 3, -front - train + 1, top - 3, PALE)), "body")
    return (Part("body", (0, 0, 5), (Box(-s, -front, 5, s, front - 1, top, SKIN), Box(-s + 1, front - 1, 6, s - 1, front, top - 1, PALE),
                                     Box(-s + 1, -front + 1, 4, s - 1, front - 2, 5, PALE))),
            Part("head", (0, front - 2, top - 1), tuple(head), "body"), *_both(wing), *_both(leg), tail)


# Through the air as through water. Each piece hangs from the one before, so a wave runs down it.


def _swimmer(pieces: int, long: int, wide: int, snout: int = 3, fins: int = 4, horse: bool = False, jaws: bool = False) -> tuple[Part, ...]:
    w, up = wide, 4
    top = up + 2 * w
    if horse:
        head = Part("head", (0, long // 2, top - 1), (
            Box(-2, long // 2 - 2, top - 3, 2, long // 2 + 3, top + 6, SKIN), Box(-2, long // 2, top + 4, 2, long // 2 + 6, top + 8, SKIN),
            Box(-1, long // 2 + 6, top + 4, 1, long // 2 + 9, top + 7, PALE), Box(-1, long // 2 - 4, top - 1, 1, long // 2, top + 9, PALE),
            Box(-2, long // 2 + 4, top + 6, -1, long // 2 + 5, top + 7, EYE), Box(1, long // 2 + 4, top + 6, 2, long // 2 + 5, top + 7, EYE)), "body")
        limbs = _both(Part("fore_left", (-w + 1, long // 2 - 2, up + 2), (
            Box(-w, long // 2 - 3, up - 4, -w + 2, long // 2 - 1, up + 2, HAIR), Box(-w - 2, long // 2 - 2, up - 6, -w + 2, long // 2 - 1, up - 3, PALE)), "body"))
    else:
        y = long // 2
        face = [Box(-w + 1, y, up + 1, w - 1, y + 4, top - 1, SKIN), Box(-w + 1, y, up, w - 1, y + 4, up + 1, PALE),
                Box(-1, y + 4, up + 1, 1, y + 4 + snout, up + 3, PALE),
                Box(-w, y + 1, up + w, -w + 1, y + 2, up + w + 1, EYE), Box(w - 1, y + 1, up + w, w, y + 2, up + w + 1, EYE)]
        if jaws:
            face += [Box(-w, y + 2, up - 1, w, y + 9, up + 1, HAIR), Box(-w, y + 2, up + 2, w, y + 10, top + 1, SKIN),
                     *(Box(x, y + 9, up + 1, x + 1, y + 10, up + 2, METAL) for x in range(-w, w, 2)),
                     Box(-w - 1, y, top - 1, -w + 1, y + 2, top + 5, HORN), Box(w - 1, y, top - 1, w + 1, y + 2, top + 5, HORN),
                     Box(-w, y + 5, top + 1, -w + 2, y + 6, top + 2, EYE), Box(w - 2, y + 5, top + 1, w, y + 6, top + 2, EYE)]
        head = Part("head", (0, y, up + w), tuple(face), "body")
        limbs = _both(Part("fore_left", (-w, 1, up + 2), (Box(-w - fins, -2, up + 1, -w, 2, up + 2, HAIR), Box(-w - fins - 1, -4, up + 1, -w - fins + 2, 0, up + 2, PALE)), "body"))
    parts = [Part("body", (0, 0, up), (Box(-w, -long // 2, up, w, long // 2, top, SKIN), Box(-w + 1, -long // 2, up - 1, w - 1, long // 2, up, PALE),
                                       Box(-1, -2, top, 1, 2, top + 3, HAIR))), head, *limbs]
    y, before = -long // 2, "body"
    for i in range(pieces):
        w = max(wide - (i + 1) * wide // (pieces + 1), 1)
        piece = Part("tail" if not i else f"tail_{i}", (0, y, up + wide), (
            Box(-w, y - long * 2 // 3, up + wide - w, w, y + 1, up + wide + w, SKIN if i % 2 else HAIR),
            Box(-1, y - long // 3, up + wide + w, 1, y - 1, up + wide + w + 2, PALE)), before)
        parts.append(piece)
        y, before = y - long * 2 // 3, piece.name
    parts.append(Part("fluke", (0, y, up + wide), (
        Box(-1, y - 2, up + wide, 1, y + 1, up + wide + 1, HAIR), Box(-6, y - 5, up + wide, -1, y - 1, up + wide + 1, PALE),
        Box(1, y - 5, up + wide, 6, y - 1, up + wide + 1, PALE)), before))
    return tuple(parts)


def _crab() -> tuple[Part, ...]:
    claw = Part("fore_left", (-6, 3, 5), (
        Box(-8, 2, 4, -5, 5, 6, HAIR), Box(-10, 4, 3, -6, 9, 8, SKIN), Box(-10, 8, 3, -8, 12, 5, SKIN), Box(-10, 8, 6, -8, 12, 8, PALE)), "body")
    parts = [Part("body", (0, 0, 3), (Box(-7, -4, 3, 7, 4, 7, SKIN), Box(-6, -5, 4, 6, 5, 6, SKIN), Box(-5, -3, 7, 5, 3, 8, HAIR), Box(-6, -4, 2, 6, 4, 3, PALE),
                                      Box(-3, 3, 7, -2, 4, 9, PALE), Box(2, 3, 7, 3, 4, 9, PALE), Box(-3, 3, 9, -2, 5, 10, EYE), Box(2, 3, 9, 3, 5, 10, EYE))),
             *_both(claw)]
    for i, y in enumerate((-4, -1, 2)):
        parts += _both(Part(f"{('hind', 'leg', 'mid')[i]}_left", (-7, y + 0.5, 4), (Box(-11, y, 3, -7, y + 1, 5, HAIR), Box(-12, y, 0, -11, y + 1, 4, PALE)), "body"))
    return tuple(parts)


_HORSE: Final = Build(wide=3, long=8, leg=11, deep=7, neck=6, head=2, snout=4, limb=2)
_WOLF: Final = Build(wide=3, long=7, leg=7, deep=6, neck=2, head=3, snout=4)
_FOX: Final = Build(wide=2, long=5, leg=5, deep=5, neck=2, head=3, snout=3)
_BEAR: Final = Build(wide=6, long=10, leg=7, deep=11, neck=0, head=4, snout=3, limb=4)

type Row = tuple[tuple[Part, ...], Gait, float]

_ROWS: Final[tuple[tuple[Row, Row, Row, Row], ...]] = (  # by kind, in the order of the names there; and how large
    ((_bird(comb=True, train=4), Gait.WALKS, 0.9),
     (_legs(Build(wide=4, long=8, leg=7, deep=7, neck=1, head=3, limb=3), _mane(full=True), _ears()), Gait.WALKS, 1.1),
     (_bird(neck=3, span=18, crest=4, train=14), Gait.FLIES, 1.2),
     (_legs(Build(wide=5, long=11, leg=7, deep=9, neck=6, head=3, snout=5, limb=3), _wings(24, HAIR), _horns(3), _spines, _whip, tail=False), Gait.FLIES, 1.3)),
    ((_crab(), Gait.WALKS, 0.8),
     (_swimmer(2, 12, 3, snout=4), Gait.SWIMS, 1.0),
     (_swimmer(4, 12, 4, horse=True), Gait.SWIMS, 1.2),
     (_swimmer(7, 14, 5, fins=7, jaws=True), Gait.SWIMS, 1.3)),
    ((_legs(Build(wide=3, long=6, leg=6, deep=6, neck=3, head=2, snout=3), _horns(4)), Gait.WALKS, 0.9),
     (_legs(_BEAR, _ears(), tail=False), Gait.WALKS, 1.1),
     (_legs(Build(wide=7, long=10, leg=5, deep=6, neck=0, head=3, snout=2, limb=4), _shell), Gait.WALKS, 1.2),
     (_legs(Build(wide=8, long=13, leg=8, deep=14, neck=-3, head=5, snout=4, limb=5), _horns(0), _spines, _whip, tail=False), Gait.WALKS, 1.3)),
    ((_legs(Build(wide=2, long=4, leg=3, deep=5, neck=1, head=2, snout=1), _long_ears, tail=False), Gait.WALKS, 0.9),
     (_bird(neck=1, span=15, hook=True, train=5), Gait.FLIES, 1.1),
     (_legs(Build(wide=4, long=8, leg=7, deep=7, neck=4, head=3, snout=1, limb=3), _wings(18), _beak, _ears()), Gait.FLIES, 1.2),
     (_legs(_HORSE, _wings(24), _mane(PALE), _ears(), _brush(), tail=False), Gait.FLIES, 1.2)),
    ((_legs(Build(wide=2, long=6, leg=6, deep=5, neck=2, head=2, snout=3), _ears(1)), Gait.WALKS, 0.9),
     (_bird(neck=8, span=15, train=4), Gait.FLIES, 1.1),
     (_legs(_HORSE, _spike(), _mane(PALE), _ears(), _brush(), tail=False), Gait.WALKS, 1.1),
     (_legs(replace(_HORSE, wide=4, deep=8), _antlers, _mane(HORN), _spines, _brush(3), tail=False), Gait.WALKS, 1.25)),
    ((_bird(neck=1, span=12, train=4), Gait.FLIES, 0.9),
     (_legs(_WOLF, _ears(3), _brush(), tail=False), Gait.WALKS, 1.1),
     (_legs(_FOX, _ears(3), _nine, tail=False), Gait.WALKS, 1.1),
     (_legs(Build(wide=5, long=8, leg=8, deep=8, neck=2, head=3, snout=4, limb=3), _three_heads, _spines, _whip, tail=False), Gait.WALKS, 1.3)),
)

BEASTS: Final = tuple(tuple(Beast(Figure(round(64 * size), parts, _hues(kind)), gait, max(box.z1 for part in parts for box in part.boxes) * size / 16)
                            for parts, gait, size in rows) for kind, rows in zip(KINDS, _ROWS, strict=True))  # by kind and rank


# The faces that come to those who sit still. Colour and shape both tell the kind, and only the shape never lies.


def _face(*more: Part) -> tuple[Part, ...]:
    return (Part("body", (0, 0, 0), (
        Box(-3, -2, -3, 3, 2, 3, SKIN), Box(-2, -3, -2, 2, 3, 2, SKIN), Box(-2, 2, 0, -1, 4, 2, EYE), Box(1, 2, 0, 2, 4, 2, EYE))),
        Part("mouth", (0, 3, -1), (Box(-1, 3, -2, 1, 4, -1, EYE),), "body"), *more)


def _side(*boxes: Box) -> tuple[Part, Part]:
    return _both(Part("left", (-3, 0, 0), boxes, "body"))


FACES: Final = (
    _face(Part("top", (0, 0, 3), (Box(-2, -1, 3, 2, 1, 5, PALE), Box(-1, -1, 5, 1, 1, 7, PALE), Box(0, -1, 7, 1, 0, 9, PALE)), "body")),  # a flame
    _face(*_side(Box(-6, -1, -1, -3, 1, 0, PALE), Box(-7, -1, 0, -5, 1, 3, PALE)), Part("top", (0, 0, 3), (Box(-1, -3, 3, 1, 2, 5, PALE),), "body")),  # fins
    _face(Part("top", (0, 0, 3), (Box(0, 0, 3, 1, 1, 5, PALE), Box(-4, -1, 5, 0, 1, 6, PALE), Box(1, -1, 5, 5, 1, 6, PALE)), "body")),  # two leaves
    _face(*_side(Box(-7, -1, 0, -3, 0, 3, PALE), Box(-9, -1, 2, -6, 0, 5, PALE))),  # wings
    _face(Part("top", (0, 0, 5), (Box(-4, -1, 5, 4, 1, 6, PALE), Box(-1, -1, 6, 1, 1, 8, PALE), Box(-4, -1, 6, -3, 1, 7, PALE), Box(3, -1, 6, 4, 1, 7, PALE)), "body")),  # a crown
    _face(*_side(Box(-4, -1, 2, -2, 1, 4, PALE), Box(-5, -1, 4, -3, 1, 7, PALE))),  # horns
)


def spirit(shape: int, colour: int) -> Figure:
    """The shape of one kind in the colour of another, or of the same."""
    return _SPIRITS[shape][colour]


_SPIRITS: Final = tuple(tuple(Figure(64, face, _hues(kind)) for kind in KINDS) for face in FACES)


# Animals of flesh and blood: see herds.py.


def _dyed(skin: Colour, pale: Colour, hair: Colour, horn: Colour, eye: Colour = (0.03, 0.03, 0.05)) -> tuple[Colour, ...]:
    by_slot = {SKIN: skin, PALE: pale, HAIR: hair, EYE: eye, CLOTH: hair, LEATHER: hair, METAL: horn, HORN: horn}
    return tuple(by_slot[slot] for slot in range(8))


def _scut(b: Build) -> tuple[Part, ...]:
    """Hardly a tail."""
    return (Part("tail", (0, -b.long, b.back - 1), (Box(-1, -b.long - 2, b.back - 4, 1, -b.long, b.back - 1, HAIR), Box(-1, -b.long - 3, b.back - 4, 1, -b.long - 2, b.back - 1, PALE)), "body"),)


def _crown(b: Build) -> tuple[Part, ...]:
    """Antlers that spread."""
    x, y, z = -b.head + 1, b.long + b.head - 1, b.brow
    return _both(Part("horn_left", (x, y, z), (
        Box(x - 1, y - 1, z, x, y, z + 3, HORN), Box(x - 3, y - 2, z + 3, x, y - 1, z + 4, HORN), Box(x - 4, y - 3, z + 4, x - 3, y - 2, z + 10, HORN),
        Box(x - 3, y - 1, z + 4, x - 2, y + 2, z + 5, HORN), Box(x - 3, y + 1, z + 5, x - 2, y + 2, z + 8, HORN), Box(x - 7, y - 3, z + 6, x - 4, y - 2, z + 7, HORN), Box(x - 7, y - 3, z + 7, x - 6, y - 2, z + 10, HORN)), "head"))


_DEER: Final = Build(wide=3, long=8, leg=10, deep=7, neck=6, head=2, snout=3)
_COATS: Final = {  # by kin
    0: _dyed((0.47, 0.31, 0.18), (0.86, 0.77, 0.62), (0.33, 0.21, 0.13), (0.74, 0.66, 0.52)), 1: _dyed((0.13, 0.09, 0.09), (1.0, 0.40, 0.07), (0.09, 0.06, 0.06), (1.0, 0.55, 0.12), (1.0, 0.8, 0.3)),
    2: _dyed((0.74, 0.85, 0.94), (0.96, 0.98, 1.0), (0.50, 0.66, 0.82), (0.62, 0.88, 1.0)), 6: _dyed((0.40, 0.38, 0.86), (0.72, 0.84, 1.0), (0.30, 0.26, 0.66), (0.80, 0.94, 1.0), (0.95, 0.98, 1.0))}


def _nosed(part: Part) -> Part:
    """The nose is dark, whatever the eyes are."""
    return replace(part, boxes=tuple(replace(box, slot=LEATHER) if i == 3 else box for i, box in enumerate(part.boxes))) if part.name == "head" else part


def _animal(parts: tuple[Part, ...], hues: tuple[Colour, ...]) -> Beast:
    parts = tuple(map(_nosed, parts))
    return Beast(Figure(64, parts, hues), Gait.WALKS, max(box.z1 for part in parts for box in part.boxes) / 16)


DEER: Final = {(kin, stag): _animal(_legs(_DEER, _ears(2), _scut, *((_crown,) if stag else ()), tail=False), hues) for kin, hues in _COATS.items() for stag in (False, True)}
_SHORN: Final = Build(wide=3, long=6, leg=6, deep=6, neck=1, head=2, snout=2)


def _fleece(b: Build) -> tuple[Part, ...]:
    """Wool, wherever it is of no use to the eyes."""
    return (Part("fleece", (0, 0, b.leg), (Box(-b.wide - 2, -b.long - 1, b.leg, b.wide + 2, b.long, b.back + 1, HAIR), Box(-b.wide - 1, -b.long - 2, b.leg + 1, b.wide + 1, b.long + 1, b.back + 2, HAIR)), "body"),
            Part("cap", (0, b.long, b.brow), (Box(-b.head, b.long - 1, b.brow - 1, b.head, b.face - 1, b.brow + 1, HAIR),), "head"))


_WOOLS: Final = _dyed((0.80, 0.70, 0.62), (0.20, 0.17, 0.16), (0.90, 0.87, 0.80), (0.74, 0.66, 0.52)), _dyed((0.30, 0.26, 0.24), (0.12, 0.10, 0.10), (0.17, 0.15, 0.15), (0.5, 0.45, 0.4))
SHEEP: Final = {(bare, black): _animal(_legs(_SHORN, _ears(1, PALE), _scut, *(() if bare else (_fleece,)), tail=False), _WOOLS[black]) for bare in (0, 1) for black in (False, True)}
WOLF: Final = _animal(_legs(_WOLF, _ears(3), _brush(), tail=False), _dyed((0.40, 0.41, 0.44), (0.78, 0.77, 0.74), (0.24, 0.25, 0.28), (0.7, 0.7, 0.7), (0.95, 0.68, 0.15)))
