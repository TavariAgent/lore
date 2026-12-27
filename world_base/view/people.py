"""The other players: their bodies, a beat late so that they move smoothly, and the names over their heads."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, NamedTuple

import numpy as np

from ..world.confirm import COUNTERS_NOW, DRIVES, FLOATS, GLIDES, GUARDS, HANGS, SAILS, SITS, SLEEPS, WINGS, Intro, Link, Passer, Person
from ..world.figures import dressed
from ..world.planet import apart, home
from ..world.rides import ON_ENGINE, ridden
from ..world.ring import STEPS_PER_M as M
from ..world.wards import near_heaps
from . import poses
from .bodies import Turn, standing
from ..world.creatures import BEATS
from .cast import LATE, READ, Cast
from .scene import FOV, view_rows
from .company import posed
from .wings import Wings
from ..world.beasts import BEASTS, Gait

NAMED_M: Final = 60.0  # how far off a name can be read
WORN_FROM: Final = 4  # the slots of a palette that clothes use: cloth, leather, metal, trim


@dataclass(frozen=True, slots=True)
class Tag:
    """A name to write, where on the screen, and how large."""

    name: str
    title: str
    icon: str
    x: float
    y: float
    size: float
    health: float
    hostile: bool = False
    tame: bool = False


@dataclass(slots=True)
class _Actor:
    x: int = 0
    y: int = 0
    stride: float = 0.0
    speed: float = 0.0
    checked: float = -9.0
    light: tuple[float, float] = (1.0, 1.0)
    sitting: float = 0.0


class _Spot(NamedTuple):
    """Somebody between two beats."""

    now: Passer
    x: int
    y: int
    z: float
    heading: float
    way: float


def _between(was: Passer, now: Passer, part: float) -> _Spot:
    dx, dy = apart(was.x, was.y, now.x, now.y)
    if math.hypot(dx, dy) > 40 * M:  # they did not walk there
        part = 1.0
    x, y, _ = home(was.x + round(dx * part), was.y + round(dy * part))
    heading, way = ((a + ((b - a + 32768) % 65536 - 32768) * part) / 65536 * math.tau for a, b in ((was.heading, now.heading), (was.way, now.way)))
    return _Spot(now, x, y, was.z + (now.z - was.z) * part, heading, way)


class People:
    def __init__(self, cast: Cast, me: Person, link: Link) -> None:
        self._cast, self._me, self._link = cast, me, link
        self._beat = 0.0
        self._actors: dict[int, _Actor] = {}
        self.wings: Wings | None = None  # to show theirs with
        self.tags: list[Tag] = []
        self.signs: list[tuple[str, str, tuple[float, float, float]]] = []  # what else to write in the air
        self._now: dict[int, _Spot] = {}
        self.seats: Callable[[int, int], tuple[tuple[int, int, int], float] | None] = lambda _number, _seat: None  # where one sits in a ride
        self.riders: list[tuple[int, int, tuple[int, int, int], float, float]] = []  # who, what on, where, which way they look, and it points

    def advance(self, passed: float) -> None:
        """Work out where everyone is this frame, before anything is drawn: whoever rides with one of them needs to know."""
        wanted = self._link.beat - LATE
        self._beat += passed * BEATS
        self._beat = wanted if abs(wanted - self._beat) > 6 else self._beat + (wanted - self._beat) * min(1.0, passed * 3)
        low = math.floor(self._beat)
        old, new = (self._me.crowds.get(beat) for beat in (low, low + 1))
        before, after = {each.number: each for each in old or new or ()}, {each.number: each for each in new or old or ()}
        self._now = {number: _between(before.get(number, now), now, self._beat - low) for number, now in after.items()}
        self.riders = [(number, ridden(each.now), (each.x, each.y, round(each.z)), each.heading, each.way)
                       for number, each in self._now.items() if each.now.doing & (SAILS | DRIVES | HANGS)]

    def draw(self, eye: tuple[int, int, int], time: float, passed: float, yaw: float, pitch: float, size: tuple[int, int]) -> None:
        self.tags = []
        rows, focal = view_rows(yaw, pitch), 1 / math.tan(FOV / 2)
        for number, spot in self._now.items():
            now = spot.now
            place = self._person(spot, eye, time, passed)
            right, up, ahead = rows @ np.array((place[0], place[1], place[2] + 2.15))
            who = self._link.known.get(number)
            if who and 0.5 < ahead < NAMED_M:
                self.tags.append(Tag(who.name, "asleep" if who.asleep else who.title, who.icon, size[0] / 2 + right / ahead * focal * size[1] / 2,
                                     size[1] / 2 + up / ahead * focal * size[1] / 2, min(1.0, 9 / ahead) * 0.55 + 0.45, now.health / 256))
        for famed in self._cast.famed:
            right, up, ahead = rows @ np.array(famed.place)
            if 0.5 < ahead < READ:
                self.tags.append(Tag(famed.name, f"Level {famed.level}   {famed.traits}   " + "|" * math.ceil(famed.health * 12), "", size[0] / 2 + right / ahead * focal * size[1] / 2,
                                     size[1] / 2 + up / ahead * focal * size[1] / 2, min(1.0, 9 / ahead) * 0.55 + 0.45, famed.health, not famed.tame, famed.tame))
        for name, title, at in self.signs:
            right, up, ahead = rows @ np.array(at)
            if ahead > 0.5:
                self.tags.append(Tag(name, title, "", size[0] / 2 + right / ahead * focal * size[1] / 2, size[1] / 2 + up / ahead * focal * size[1] / 2, 0.75, 1.0))
        body = self._me.body
        for heap in near_heaps(self._me):  # the way back to what we lost
            east, north, _ = self._cast.from_eye(heap.x, heap.y, eye)
            right, up, ahead = rows @ np.array((east, north, (heap.z - eye[2]) / M + 1.0))
            far = math.hypot(*apart(body.x, body.y, heap.x, heap.y)) / M
            if ahead > 0.5:
                self.tags.append(Tag("Your things", f"{round(far / 5) * 5} m" if far < 100 else f"{far / 10:.0f}0 m", "", size[0] / 2 + right / ahead * focal * size[1] / 2,
                                     size[1] / 2 + up / ahead * focal * size[1] / 2, 0.85, 1.0))
        self._actors = {number: actor for number, actor in self._actors.items() if number in self._now}

    def _person(self, spot: "_Spot", eye: tuple[int, int, int], time: float, passed: float) -> tuple[float, float, float]:
        now, x, y, z, heading = spot.now, spot.x, spot.y, spot.z, spot.heading
        sits = bool(now.doing & (SITS | SAILS))
        if now.host:
            seat = self.seats(0 if now.host == self._link.number else now.host, now.seat)
            if seat is not None:
                (x, y, z), _ = seat
                mine = self._now.get(now.host)
                sits = (ridden(mine.now) if mine else self._me.life.riding) == ON_ENGINE
        actor = self._actors.setdefault(now.number, _Actor(x=x, y=y))
        moved = math.hypot(*apart(actor.x, actor.y, x, y)) / M
        actor.x, actor.y = x, y
        actor.speed += ((min(moved / max(passed, 1e-3), 12.0) if moved < 5 else 0.0) - actor.speed) * min(1.0, passed * 8)
        actor.stride = (actor.stride + actor.speed * passed / 2.4) % 1.0
        actor.sitting += (float(sits) - actor.sitting) * min(1.0, passed * 6)
        if time - actor.checked > 0.25:
            actor.checked, actor.light = time, self._cast.light_on(x, y, round(z))
        who: Intro | None = self._link.known.get(now.number)
        figure = dressed(who.species if who else 0, now.held, now.tier, now.shield, now.worn, who.colours if who else ())
        up = now.doing & COUNTERS_NOW
        pose = poses.person(actor.stride, 0.0 if now.host or now.doing & (FLOATS | SAILS | DRIVES | HANGS) else actor.speed, time + now.number, float(bool(now.doing & GUARDS)), None, 1.0,
                            bool(now.doing & FLOATS), bool(now.doing & GLIDES), actor.sitting, now.held, (1.0, 1.0) if up else (0.0, 1.0))
        east, north, turn = self._cast.from_eye(x, y, eye)
        place = east, north, (z - eye[2]) / M
        if now.doing & SLEEPS and not now.host and not now.doing & (SAILS | DRIVES | HANGS):  # on their back, breathing
            limp = {"arm_left": Turn(roll=-16), "arm_right": Turn(roll=16), "head": Turn(yaw=14 * math.sin(time * 0.07 + now.number))}
            self._cast.bodies.draw(figure, limp, standing(figure, east + math.sin(heading + turn) * 0.9, north + math.cos(heading + turn) * 0.9, place[2] + 0.14 + 0.01 * math.sin(time * 1.4),
                                                          heading + turn, tilt=-math.pi / 2), actor.light)
            for i, which in enumerate(now.beasts):  # they stand round the bed, and look out
                beast, way = BEASTS[(which - 1) // 4][(which - 1) % 4], heading + (0.8, 2.6, -1.4, 3.9)[i % 4]
                far, floats = 1.6 + beast.tall, 0.0 if beast.gait == Gait.WALKS else 0.55 + 0.1 * math.sin(time * 2 + i)
                self._cast.bodies.draw(beast.figure, posed(beast, 0.0, 0.0, time + i * 3, (which - 1) // 4, i), standing(
                    beast.figure, east + math.sin(way + turn) * far, north + math.cos(way + turn) * far, place[2] + floats, way + turn), (1.0, 0.0), flash=-0.95)
            return east, north, place[2] - 1.4
        self._cast.bodies.draw(figure, pose, standing(figure, *place, heading + turn), actor.light)
        if self.wings is not None:
            self.wings.see(now.number, bool(now.doing & WINGS), (east, north, place[2] + 1.35), z / M, heading + turn, time)
        return place
