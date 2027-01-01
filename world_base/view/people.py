"""The other players: their bodies, a beat late so that they move smoothly, and the names over their heads."""

import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Final, NamedTuple

import numpy as np

from ..world.confirm import COUNTERS_NOW, DRIVES, FLOATS, GLIDES, GUARDS, HANGS, PULLS, SAILS, SITS, SLEEPS, WINGS, Intro, Link, Passer, Person
from ..world.combat import BOW, CASTERS
from ..world.figures import dressed
from ..world.lights import bright
from ..world.metals import glimmer
from ..world.things import FISTS
from ..world.planet import apart, home
from ..world.rides import ON_ENGINE, ridden
from ..world.ring import STEPS_PER_M as M
from ..world.wards import near_heaps
from . import poses
from .bodies import Turn, standing
from ..world.creatures import BEATS
from .cast import LATE, READ, Cast, around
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


def gathered(tags: list[Tag]) -> list[Tag]:
    """Where several of the same name are behind each other, one tag for all of them: the nearest's, with how many there are."""
    kept: list[tuple[Tag, int]] = []
    for tag in sorted(tags, key=lambda each: -each.size):
        for i, (near, many) in enumerate(kept):
            if tag.name == near.name and tag.tame == near.tame and abs(tag.x - near.x) < 70 * (tag.size + near.size) and abs(tag.y - near.y) < 24 * (tag.size + near.size):
                kept[i] = near, many + 1
                break
        else:
            kept.append((tag, 1))
    return [replace(tag, name=f"{tag.name}  \u00d7{many}") if many > 1 else tag for tag, many in kept]


@dataclass(slots=True)
class _Actor:
    x: int = 0
    y: int = 0
    pace: poses.Pace = field(default_factory=poses.Pace)
    checked: float = -9.0
    light: tuple[float, float] = (1.0, 1.0)
    sitting: float = 0.0
    thrown: tuple[int, ...] = ()  # their last swing, and when we first saw it
    when: float = -9.0
    lifted: float = -9.0  # and when they held their weapon back, or below nothing

    def wields(self, now: Passer, heading: float, time: float) -> poses.Blade | None:
        """Where their weapon points, by what the server says of it: held back, on its way, or neither. Theirs is the very arc that hits."""
        if now.stroke and now.stroke != self.thrown:
            self.thrown, self.when = now.stroke, time
        self.lifted = -9.0 if not now.held_at else time if self.lifted < 0 else self.lifted
        if now.held_at:
            yaw, pitch = (each / 65536 * math.tau for each in now.held_at)
            firm = min(1.0, (time - self.lifted) / 0.15)
            return (0.0, 4.0, firm) if now.held in (*CASTERS, BOW) else poses.reached((math.degrees(yaw - heading), math.degrees(pitch), firm))
        if not self.thrown:
            return None
        _, *ways, _ = self.thrown
        from_yaw, from_pitch, to_yaw, to_pitch = (each / 65536 * math.tau for each in ways)
        flown = poses.flown((from_yaw, from_pitch), (to_yaw, to_pitch), time - self.when)
        return flown and poses.reached((flown[0] - math.degrees(heading), flown[1], flown[2]))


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
        self.swings: list[tuple[tuple[int, int, int], float]] = []  # what was swung since somebody last listened: where, and how hard
        self.signs: list[tuple[str, str, tuple[float, float, float]]] = []  # what else to write in the air
        self._now: dict[int, _Spot] = {}
        self.seats: Callable[[int, int], tuple[tuple[int, int, int], float] | None] = lambda _number, _seat: None  # where one sits in a ride
        self.riders: list[tuple[int, int, tuple[int, int, int], float, float]] = []  # who, what on, where, which way they look, and it points

    def carrying(self) -> list[tuple[tuple[int, int, int], float]]:
        """Where the lights are that the others carry, and how bright."""
        return [((each.x, each.y, round(each.z) + M), bright(each.now.light)) for each in self._now.values() if each.now.light]

    def shining(self) -> list[tuple[tuple[int, int, int], float]]:
        """Who of them gives off light by what they wear, where, and how bright."""
        return [((each.x, each.y, round(each.z) + M), faint) for each in self._now.values() if (faint := glimmer(each.now.worn))]

    def advance(self, passed: float) -> None:
        """Work out where everyone is this frame, before anything is drawn: whoever rides with one of them needs to know."""
        wanted = self._link.beat - LATE
        self._beat += passed * BEATS
        self._beat = wanted if abs(wanted - self._beat) > 6 else self._beat + (wanted - self._beat) * min(1.0, passed * 3)
        old, new, part = around(self._me.crowds, self._beat)
        before, after = {each.number: each for each in old}, {each.number: each for each in new}
        self._now = {number: _between(before.get(number, now), now, part) for number, now in after.items()}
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
                self.tags.append(Tag(who.name, ("at rest" if now.doing & SITS else "asleep") if who.asleep else who.title, who.icon, size[0] / 2 + right / ahead * focal * size[1] / 2,
                                     size[1] / 2 + up / ahead * focal * size[1] / 2, min(1.0, 9 / ahead) * 0.55 + 0.45, now.health / 256))
        beasts: list[Tag] = []
        for famed in self._cast.famed:
            right, up, ahead = rows @ np.array(famed.place)
            if 0.5 < ahead < READ:
                beasts.append(Tag(famed.name, f"{famed.rated or f'Level {famed.level}'}   {famed.traits}   " + "|" * math.ceil(famed.health * 12), "", size[0] / 2 + right / ahead * focal * size[1] / 2,
                                     size[1] / 2 + up / ahead * focal * size[1] / 2, min(1.0, 9 / ahead) * 0.55 + 0.45, famed.health, not famed.tame, famed.tame))
        self.tags += gathered(beasts)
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
        dx, dy = apart(actor.x, actor.y, x, y)
        actor.pace.go(dx / M, dy / M, passed)
        actor.x, actor.y = x, y
        actor.sitting = poses.toward(actor.sitting, float(sits), passed * 6)
        if time - actor.checked > 0.25:
            actor.checked, actor.light = time, self._cast.light_on(x, y, round(z))
        who: Intro | None = self._link.known.get(now.number)
        up = now.doing & COUNTERS_NOW
        pulls = bool(now.doing & PULLS) and not now.doing & (COUNTERS_NOW | GUARDS)
        in_hand = (FISTS, 0, -1) if pulls else (now.held, now.tier, now.shield)
        figure = dressed(who.species if who else 0, *in_hand, now.worn, who.colours if who else (), now.light)
        had, blade = actor.thrown, None if pulls or now.host else actor.wields(now, heading, time)
        if actor.thrown != had:
            self.swings.append(((x, y, round(z) + M), actor.thrown[-1] / 256))
        pose = poses.person(actor.pace.stride, 0.0 if now.host or now.doing & (FLOATS | SAILS | DRIVES | HANGS) else actor.pace.speed, time + now.number, float(bool(now.doing & GUARDS)), blade, 1.0,
                            bool(now.doing & FLOATS), bool(now.doing & GLIDES), actor.sitting, now.held, (1.0, 1.0) if up else (0.0, 1.0), actor.pace.way(heading),
                            poses.HOLDS[1] if pulls else None)
        east, north, turn = self._cast.from_eye(x, y, eye)
        place = east, north, (z - eye[2]) / M
        if now.doing & SLEEPS and not now.host and not now.doing & (SAILS | DRIVES | HANGS):  # on their back, breathing, or still sitting there
            limp = {"arm_left": Turn(roll=16), "arm_right": Turn(roll=-16), "head": Turn(yaw=14 * math.sin(time * 0.07 + now.number))}
            if sits:
                self._cast.bodies.draw(figure, pose, standing(figure, *place, heading + turn), actor.light)
            else:
                self._cast.bodies.draw(figure, limp, standing(figure, east + math.sin(heading + turn) * 0.9, north + math.cos(heading + turn) * 0.9, place[2] + 0.14 + 0.01 * math.sin(time * 1.4),
                                                              heading + turn, tilt=-math.pi / 2), actor.light)
            for i, which in enumerate(now.beasts):  # they stand round the bed, and look out
                beast, way = BEASTS[(which - 1) // 4][(which - 1) % 4], heading + (0.8, 2.6, -1.4, 3.9)[i % 4]
                far, floats = 1.6 + beast.tall, 0.0 if beast.gait == Gait.WALKS else 0.55 + 0.1 * math.sin(time * 2 + i)
                self._cast.bodies.draw(beast.figure, posed(beast, 0.0, 0.0, time + i * 3, (which - 1) // 4, i), standing(
                    beast.figure, east + math.sin(way + turn) * far, north + math.cos(way + turn) * far, place[2] + floats, way + turn), (1.0, 0.0), flash=-0.95)
            return east, north, place[2] - (0.9 if sits else 1.4)
        self._cast.bodies.draw(figure, pose, standing(figure, *place, heading + turn), actor.light)
        if self.wings is not None:
            self.wings.see(now.number, bool(now.doing & WINGS), (east, north, place[2] + 1.35), z / M, heading + turn, time)
        return place
