"""Draws wagons, see world/wagons.py: two that roll, and one that hangs from a sail wound round its mast, as Leonardo drew them."""

import math
from functools import lru_cache
from typing import Final

from ..world.confirm import Person
from ..world.figures import CLOTH, HORN, LEATHER, METAL, PALE, Box, Figure, Part
from ..world.planet import apart, home
from ..world.ring import STEPS_PER_M as M
from ..world.wagons import HITCH, weight
from ..world.works import Work
from .bodies import Turn, standing
from .cast import Cast

SEEN: Final = 160 * M
_COLOURS: Final = ((0.42, 0.29, 0.18), (0.86, 0.80, 0.66), (0.30, 0.20, 0.13), (0.1, 0.1, 0.1), (0.62, 0.45, 0.27), (0.50, 0.35, 0.21), (0.66, 0.50, 0.30), (0.78, 0.58, 0.28))


def _wheel(name: str, x: int, y: int, wide: int) -> Part:
    """In a plane with the way it goes. Its hub is as high as it is large, so it stands on the ground."""
    boxes: list[Box] = []
    for k in range(-wide, wide):
        boxes += [Box(x, y + i, wide + k, x + 1, y + i + 1, wide + k + 1, HORN) for i in range(-wide, wide) if wide - 1.55 < math.hypot(i + 0.5, k + 0.5) < wide]
    boxes += [Box(x, y - wide + 1, wide - 1, x + 1, y + wide - 1, wide + 1, LEATHER), Box(x, y - 1, 1, x + 1, y + 1, 2 * wide - 1, LEATHER),
              Box(x, y - 1, wide - 1, x + 1, y + 1, wide + 1, METAL)]
    return Part(name, (x + 0.5, y, wide), tuple(boxes))


def _load(full: int, x: int, y0: int, y1: int, z: int) -> tuple[Box, ...]:
    """What one sees of what is in it, in three heaps."""
    third = (y1 - y0) // 3
    crates = ((y0, 4, CLOTH), (y0 + third, 6, LEATHER), (y0 + 2 * third, 3, PALE))
    return tuple(Box(-x + i, at, z, x - 1 + i % 2, at + third - 1, z + high, slot) for i, (at, high, slot) in enumerate(crates[:full]))


@lru_cache
def _hand_cart(full: int) -> Figure:
    return Figure(128, (
        Part("bed", (0, 0, 0), (Box(-5, -8, 5, 5, 8, 6, LEATHER), Box(-5, -8, 6, -4, 8, 10, CLOTH), Box(4, -8, 6, 5, 8, 10, CLOTH), Box(-5, -8, 6, 5, -7, 10, CLOTH),
                                Box(-5, 7, 6, 5, 8, 9, CLOTH), Box(-4, 8, 5, -3, 18, 6, HORN), Box(3, 8, 5, 4, 18, 6, HORN), Box(-4, 17, 5, 4, 18, 6, HORN),
                                Box(-6, -1, 4, 6, 0, 5, HORN), *_load(full, 4, -7, 7, 6))),
        _wheel("left", -7, 0, 5), _wheel("right", 6, 0, 5)), _COLOURS)


def _gear(name: str, x: int, y: int, z: int) -> Part:
    """One of the two toothed wheels that lie flat over the springs."""
    boxes = [Box(x - wide, y + k, z, x + wide, y + k + 1, z + 1, CLOTH) for k in range(-4, 4) if (wide := round(math.sqrt(16 - (k + 0.5) ** 2)))]
    teeth = [Box(x + a, y + b, z, x + a + 1, y + b + 1, z + 1, HORN) for a, b in ((-5, -1), (4, 0), (0, 4), (-1, -5), (3, 3), (-4, 2), (2, -4), (-4, -4))]
    return Part(name, (x, y, z), (*boxes, *teeth, Box(x - 1, y - 1, z, x + 1, y + 1, z + 2, METAL)))


@lru_cache
def _spring_cart(full: int) -> Figure:
    return Figure(128, (
        Part("bed", (0, 0, 0), (
            Box(-7, -13, 5, 7, 12, 6, LEATHER), Box(-7, -13, 6, -6, 1, 12, CLOTH), Box(6, -13, 6, 7, 1, 12, CLOTH), Box(-7, -13, 6, 7, -12, 12, CLOTH), Box(-7, 0, 6, 7, 1, 11, CLOTH),
            Box(-7, 11, 6, 7, 12, 8, HORN), Box(-7, 1, 6, -6, 12, 7, HORN), Box(6, 1, 6, 7, 12, 7, HORN), Box(-1, 12, 5, 1, 20, 6, HORN), Box(-3, 19, 5, 3, 20, 6, HORN),
            Box(-1, 10, 6, 0, 11, 11, METAL), Box(-7, 5, 11, 7, 6, 12, HORN), Box(-7, 5, 7, -6, 6, 11, HORN), Box(6, 5, 7, 7, 6, 11, HORN),
            Box(-8, -8, 4, 8, -7, 5, HORN), Box(-8, 8, 3, 8, 9, 4, HORN), *_load(full, 6, -12, 0, 6))),
        _gear("gear_left", -3, 6, 8), _gear("gear_right", 3, 6, 9),
        _wheel("left", -9, -7, 6), _wheel("right", 8, -7, 6), _wheel("fore_left", -9, 8, 4), _wheel("fore_right", 8, 8, 4)), _COLOURS)


def _sail() -> tuple[Box, ...]:
    """A turn and a half of linen, narrower as it climbs."""
    boxes: list[Box] = []
    for x in range(-13, 13):
        for y in range(-13, 13):
            far, about = math.hypot(x + 0.5, y + 0.5), math.atan2(y + 0.5, x + 0.5) / math.tau % 1.0
            for turn in range(2):
                part = (turn + about) / 1.5
                if part < 1 and 1 < far < 13 - 5 * part:
                    z = 14 + round(15 * part)
                    boxes.append(Box(x, y, z, x + 1, y + 1, z + 1, HORN if far > 12 - 5 * part else PALE))
    return tuple(boxes)


@lru_cache
def _air_screw(full: int) -> Figure:
    rows = [(k, round(math.sqrt(64 - (k + 0.5) ** 2))) for k in range(-8, 8)]
    return Figure(128, (
        Part("deck", (0, 0, 0), (*(Box(-wide, k, 0, wide, k + 1, 1, LEATHER) for k, wide in rows), *(Box(a, b, 1, a + 1, b + 1, 5, HORN) for a, b in ((-7, -4), (-7, 3), (6, -4), (6, 3), (-4, 6), (3, 6), (-4, -7), (3, -7))),
                                 Box(-7, -4, 4, -6, 4, 5, HORN), Box(6, -4, 4, 7, 4, 5, HORN), Box(-4, 6, 4, 4, 7, 5, HORN), Box(-4, -7, 4, 4, -6, 5, HORN), *_load(full, 5, -6, 6, 1))),
        Part("sail", (0, 0, 0), (Box(-1, -1, 1, 1, 1, 32, HORN), Box(-3, -1, 7, 3, 1, 8, METAL), *_sail()))), _COLOURS)


_MADE: Final = (_hand_cart, _spring_cart, _air_screw)


class _Rolled:
    """What the screen remembers of one."""

    __slots__ = "x", "y", "z", "heading", "gone"

    def __init__(self, work: Work) -> None:
        self.x, self.y, self.z, self.heading, self.gone = work.x, work.y, float(work.z), work.turn * math.pi / 2, 0.0

    def roll(self, east: float, north: float, passed: float) -> None:
        """So far since the last frame. The wheels go round with it, and it turns that way, unless it only rolls back a little."""
        far = math.hypot(east, north)
        if far < 1:
            return
        off = (math.atan2(east, north) - self.heading + math.pi) % math.tau - math.pi
        if abs(off) > math.pi * 0.6 and far < passed * M:  # slower than a metre a second
            self.gone -= far / M
        else:
            self.heading += off * min(1.0, passed * 6)
            self.gone += far / M


def trail(was: _Rolled, x: int, y: int) -> tuple[int, int]:
    """Where a wagon rolls to that hangs on somebody who stands here: straight after them, and no further than it must."""
    dx, dy = apart(x, y, was.x, was.y)
    far = math.hypot(dx, dy)
    if far <= HITCH:
        return was.x, was.y
    return home(x + round(dx * HITCH / far), y + round(dy * HITCH / far))[:2]


class Carts:
    def __init__(self, me: Person, cast: Cast) -> None:
        self._me, self._cast = me, cast
        self._seen: dict[int, _Rolled] = {}

    def draw(self, eye: tuple[int, int, int], own: tuple[int, int, int], time: float, passed: float) -> None:
        """`own` is where our own eye is between two ticks. The rules move a wagon in steps of half a metre, and what hangs on us should come along as smoothly as we go."""
        body, works, near = self._me.body, self._me.ground.works, dict[int, _Rolled]()
        for work in list(works.rolling.values()):
            if not work.stands or work.aboard or max(map(abs, apart(body.x, body.y, work.x, work.y))) > SEEN:
                continue
            was = near[work.number] = self._seen.get(work.number) or _Rolled(work)
            x, y = work.x, work.y
            if work.number == self._me.life.dragging and math.hypot(*apart(was.x, was.y, x, y)) < 2 * M:
                x, y = trail(was, *own[:2])
                part = 1.0
            else:
                part = min(1.0, passed * 8) if math.hypot(*apart(was.x, was.y, x, y)) < 6 * M else 1.0  # its place comes in steps of half a metre
            dx, dy = apart(was.x, was.y, x, y)
            was.x, was.y, _ = home(was.x + round(dx * part), was.y + round(dy * part))
            was.z += (work.z - was.z) * min(1.0, passed * 8 if abs(work.z - was.z) < 6 * M else 1.0)
            was.roll(dx * part, dy * part, passed)
            self._one(work, was, eye, time)
        self._seen = near

    def _one(self, work: Work, was: _Rolled, eye: tuple[int, int, int], time: float) -> None:
        kind = work.piece.rolls - 1
        full = 0 if not work.bag else 1 + min(2, 3 * weight(work.bag) // (work.piece.bears * 10 + 1))
        up, pose = 0.0, dict[str, Turn]()
        if kind == 2:
            up, pose = 0.06 * math.sin(time * 1.3 + work.number % 7), {"sail": Turn(yaw=-time * 200 % 360)}
        else:
            pose = {name: Turn(pitch=math.degrees(was.gone / wide) % 360) for name, wide in (("left", 0.7), ("right", 0.7), ("fore_left", 0.5), ("fore_right", 0.5))}
            pose |= {"gear_left": Turn(yaw=was.gone * 40 % 360), "gear_right": Turn(yaw=-was.gone * 40 % 360)}
        east, north, turn = self._cast.from_eye(was.x, was.y, eye)
        figure = _MADE[kind](full)
        self._cast.bodies.draw(figure, pose, standing(figure, east, north, (was.z - eye[2]) / M + up, was.heading + turn), self._cast.light_on(was.x, was.y, round(was.z)))
