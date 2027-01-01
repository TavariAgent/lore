"""Everyone on stage: where each body stands this frame, and how it is held.

Creatures are shown a moment late, between two glimpses, so they move smoothly. A lunge is
the exception: it is drawn on the player's own clock, the one it will be judged by.
"""

import math
from collections.abc import Mapping
from functools import lru_cache
from dataclasses import dataclass, field, replace
from typing import Final, NamedTuple

from ..world.things import ARMOUR, FISTS, WAR_HAMMER, family_of, in_arms, pairs
from ..world import duelists
from ..world.blade import SWEEP
from ..world.body import TICKS
from ..world.combat import BOW, CASTERS, DAGGERS, ONE_HANDED, BEADS, IN_HAND, SWORDS, Threat, aim_of, gone
from ..world.confirm import Link, Person
from ..world.creatures import BEATS, KIN_NAMES, KINDS, LARGEST, Glimpse, Kind, Mood, glimpsed
from ..world.beasts import BEASTS, DEER as DEERS, SHEEP as FLOCKS, WOLF
from ..world.herds import CALLED, DEER, SHEEP
from ..world.elites import name_of, traits
from ..world.figures import CREATURES, SLIMES, dressed, Figure
from ..world.monsters import BONES, FIGURES, KINDRED, NAMED, RIBS, fencer
from ..world.wards import PILE, stage
from ..world.works import Work
from ..world.ground import Ground
from ..world.planet import apart, face_of, home, seen_from
from ..world.ring import STEPS_PER_M
from . import poses
from .bodies import Bodies, Turn, standing
from .company import posed
from .sparks import LASTS, Bolt, Spark

M: Final = STEPS_PER_M
BODIES_M: Final = 90  # how far off a body can be seen
READ: Final = 45.0  # metres at which the name of an elite can be read
WARDENS: Final = (0xB98A68, 0xD9B493, 0x3A2A1E, 0x141418, 0x2F5D3A, 0x3E2C1C, 0x8A8F96, 0xC9A84A)  # what they wear, all alike: green, and a brass clasp
LATE: Final = 1.6  # beats behind the newest glimpse
_WAYS_UP: Final = ((0, 0, 2), (1, 0, 2), (-1, 0, 2), (0, 1, 2), (0, -1, 2), (2, 1, 1), (-1, 2, 1), (-2, -1, 1), (1, -2, 1))

type Place = tuple[float, float, float]  # metres from the camera


def around[T](kept: Mapping[int, tuple[T, ...]], beat: float) -> tuple[tuple[T, ...], tuple[T, ...], float]:
    """The pictures before and after a moment, and how far it is from the one to the other. A server that is late leaves some out. Past the newest there is only
    the newest: everybody stands still until there is news, and nobody is gone because a line is slow."""
    before = max((each for each in kept if each <= beat), default=None)
    after = min((each for each in kept if each > beat), default=before)
    if after is None:
        return (), (), 0.0
    if before is None or before == after:
        return kept[after], kept[after], 0.0
    return kept[before], kept[after], (beat - before) / (after - before)


def light_at(ground: Ground, x: int, y: int, z: int) -> tuple[float, float]:
    """How much sky and how much sun reaches a body: all of it, unless it is in a hole that we know of."""
    if z >= ground.height(x, y) - M // 4 or not ground.known(x, y, 27 * M) or not ground.broken(x, y):
        return 1.0, 1.0
    clear = 0
    for dx, dy, dz in _WAYS_UP:
        for part in range(1, 40):
            at = x + dx * part * M // 3, y + dy * part * M // 3, z + M // 2 + dz * part * M // 3
            if ground.solid(*at):
                break
            if at[2] > ground.height(at[0], at[1]):
                clear += 1
                break
    sky = clear / len(_WAYS_UP)
    return math.sqrt(sky), float(sky > 0.7)


@dataclass(slots=True)
class Actor:
    """What the screen remembers about one creature between frames."""

    stride: float = 0.0
    speed: float = 0.0  # metres a second, of an animal
    x: int = 0
    y: int = 0
    light: tuple[float, float] = (1.0, 1.0)
    checked: float = -1.0  # when its light was last worked out
    floored: float = -1.0  # when we saw our own counter fell it, ahead of the server's word
    struck: float = -9.0
    landed: float = -9.0
    pace: poses.Pace = field(default_factory=poses.Pace)  # and of one that fences: how it walks
    guard: float = 0.0  # how far its shield is up
    drawn: float = 0.0  # and its bow bent
    began: float = -9.0  # when it went for something that is not us
    went: bool = False


class Famed(NamedTuple):
    """One with a name, to be written over its head."""

    name: str
    level: int
    health: float
    place: Place
    at: tuple[int, int, int]  # its middle
    size: int
    traits: str
    glows: bool = True
    tame: bool = False  # it means nobody any harm
    rated: str = ""  # what it says instead of its level, if it fences


class Cast:
    def __init__(self, bodies: Bodies, me: Person, link: Link) -> None:
        self.colours: tuple[int, ...] = ()  # our own, if we chose any
        self.bodies, self._me, self._link = bodies, me, link
        self._beat = 0.0
        self._actors: dict[int, Actor] = {}
        self._own = Actor()
        self._lying: dict[int, tuple[int, int, float]] = {}  # where bodies are drawn, on their way to where they are
        self._pace, self._was = poses.Pace(), (0, 0, 0, 0)
        self.burning: list[tuple[int, int, int, int]] = []  # what is on fire, and how large it is
        self.famed: list[Famed] = []  # those with a name, this frame
        self.sparks: list[Spark] = []  # sprites, which are drawn last: see sparks.py
        self.bolts: list[Bolt] = []
        self.swings: list[tuple[tuple[int, int, int], float]] = []  # by those that fence, since somebody last listened: where, and how hard

    def fell(self, creature: int, time: float) -> None:
        """Show a creature going down at once. If the server disagrees it gets up again."""
        self._actors.setdefault(creature, Actor()).floored = time

    def fended(self, creature: int) -> bool:
        """Would a blow of ours meet its shield, by what we see?"""
        body = self._me.body
        for g in self._me.sights.get(self._link.beat, ()):
            if g.creature == creature and g.kit and g.kit[4] == duelists.UP:
                return abs(math.remainder(math.atan2(*apart(g.x, g.y, body.x, body.y)) - g.heading / 65536 * math.tau, math.tau)) <= duelists.FRONT
        return False

    def struck(self, creature: int, time: float) -> None:
        self._actors.setdefault(creature, Actor()).struck = time

    def _between(self) -> tuple[Mapping[int, Glimpse], Mapping[int, Glimpse], float]:
        old, new, part = around(self._me.sights, self._beat)
        return {g.creature: g for g in old}, {g.creature: g for g in new}, part

    def draw(self, eye: tuple[int, int, int], time: float, passed: float, owed: float) -> None:
        """Draw every creature near. `eye` is named from the face the player's body is on."""
        wanted = self._link.beat - LATE
        self._beat += passed * BEATS
        self._beat = wanted if abs(wanted - self._beat) > 6 else self._beat + (wanted - self._beat) * min(1.0, passed * 3)
        old, new, part = self._between()
        tick, lunges = self._me.tick, dict[int, Threat]()
        for t in sorted(self._me.threats.values(), key=lambda t: -t.at):  # of several blows by one that fences, the last it has begun
            if not gone(self._me, t) and not (t.arm and t.creature in lunges and lunges[t.creature].at - tick <= lunges[t.creature].windup):
                lunges[t.creature] = t
        # Slimes last and far to near, since one shows through another.
        body = self._me.body
        order = sorted(new.items(), key=lambda each: (glimpsed(each[1]).hunts, -math.hypot(
            *apart(body.x, body.y, each[1].x, each[1].y))))
        self.famed, self.sparks = [], []
        self.bolts = [each for each in self.bolts if time - each.born < LASTS]
        self.burning = [(now.x, now.y, now.z, now.size) for _, now in order if now.burning]
        for number, now in order:
            was = old.get(number, now)
            dx, dy = apart(was.x, was.y, now.x, now.y)
            x, y, _ = home(was.x + round(dx * part), was.y + round(dy * part))
            z = was.z + (now.z - was.z) * part
            self._creature(now, x, y, z, eye, time, passed, owed, lunges.get(number))
        self._actors = {number: actor for number, actor in self._actors.items() if number in new or number in old}

    def _creature(self, g: Glimpse, x: int, y: int, z: float, eye: tuple[int, int, int], time: float, passed: float,
                  owed: float, lunge: Threat | None) -> None:
        me, body = self._me, self._me.body
        actor = self._actors.setdefault(g.creature, Actor(x=x, y=y))
        dx, dy = apart(actor.x, actor.y, x, y)
        moved = math.hypot(dx, dy) / M
        if g.kit:
            actor.pace.go(dx / M, dy / M, passed)
        actor.x, actor.y = x, y
        slime = glimpsed(g).hunts
        still = moved > 3 or (slime and moved < passed * 0.4)
        actor.stride = 0.0 if still else (actor.stride + moved / (2.0 if slime else 1.5)) % 1.0
        mood, part, size = {Mood.FLEE: "run", Mood.BAY: "bay", Mood.LUNGE: "bay"}.get(Mood(g.mood), "graze"), 0.0, 1.0
        if mood == "graze" and moved > passed * 0.4:
            mood = "run"

        heading = g.heading / 65536 * math.tau
        blade: poses.Blade | None = None
        if g.kit:  # it stands where it stands, and only its weapon comes
            if lunge is not None and lunge.arm:
                left = lunge.at - me.tick - owed
                blade = poses.fences(lunge.at + g.creature, left, lunge.windup)
                if blade and left <= SWEEP and actor.landed < time - 0.3:
                    actor.landed = time
                    self.swings.append(((x, y, round(z) + M), 0.6))
            goes = g.mood == Mood.LUNGE and lunge is None
            if goes and not actor.went:
                actor.began = time
            actor.went, since = goes, (time - actor.began) * TICKS
            if goes and not glimpsed(g).friend:  # at another player, again and again, or at whatever bit it
                blade = poses.fences(g.creature + int(since // 52), 40 - since % 52, 30)
            elif glimpsed(g).friend and since < 40:
                blade = poses.fences(g.creature + int(actor.began), 20 - since, 24)
            lunge = None
        if lunge is not None:
            left = lunge.at - me.tick - owed
            on, aim_x, aim_y, aim_z = aim_of(me.life, lunge.at)
            to_x, to_y = apart(lunge.x, lunge.y, *((aim_x, aim_y) if on and left <= lunge.leap else (body.x, body.y)))
            far = math.hypot(to_x, to_y) or 1.0
            x, y, z = lunge.x, lunge.y, lunge.z
            flies = glimpsed(g).manner in ("flies", "swims")
            heading = math.atan2(to_x, to_y)
            if lunge.stuns:  # it does not come. It gathers, and then it is over at once
                mood, part = ("gather", min(max((lunge.windup - left) / lunge.windup, 0.0), 1.0)) if left > 0 else ("bay", 0.0)
                if left <= 0 and time - actor.landed > 0.5:
                    actor.landed = time
                    aim = (aim_x, aim_y, aim_z + M) if aim_x else (body.x, body.y, body.z + M)
                    self.bolts.append(Bolt((x, y, round(z) + g.size // 2), aim, g.kin, time))
            elif left <= lunge.leap and on or left <= 0:
                done = min(1.0, 1 - left / lunge.leap)
                along = done * max(far - (g.size // 2 + 3 * M // 4), 0) / far
                x, y, _ = home(x + round(to_x * along), y + round(to_y * along))
                z = z + ((body.z + M - g.size // 2 if flies else max(me.ground.seems(x, y, body.z + M // 2), 0)) - z) * done
                if slime:
                    z += math.sin(done * math.pi) * (M + g.size // 2)
                mood, part = ("leap", max(0.0, done)) if left > 0 else ("bay", 0.0)
                if left <= 0 and time - actor.landed > 0.5:
                    actor.landed = time
            elif left <= lunge.windup:
                mood, part = "gather", (lunge.windup - left) / (lunge.windup - lunge.leap)
        fallen = time - actor.floored
        if g.mood == Mood.DOWN and not 0 <= fallen < 3:
            actor.floored, fallen = time, 0.0
        lean = 0.0
        if 0 <= fallen < (2.2 if g.mood == Mood.DOWN else 0.8):
            mood, part = "down", fallen
            lean, size = min(1.0, fallen * 5) * 1.5, max(0.02, min(1.0, (2.0 - fallen) * 2.5))
            if slime:  # it soaks away
                size = max(0.02, 1 - fallen / 1.2)
        elif g.mood == Mood.DOWN:
            return

        if time - actor.checked > 0.25:
            actor.checked, actor.light = time, light_at(me.ground, x, y, round(z))
        east, north, turn = self._from_eye(x, y, eye)
        if glimpsed(g).manner == "roams" and not g.kit:
            self._animal(g, mood, part, fallen, time, moved / max(passed, 1e-3) if moved < 3 else 0.0, actor, (east, north, (z - eye[2]) / M), heading + turn, size)
            return
        if glimpsed(g).manner:
            if g.kit:
                self._fencer(g, mood, part, time, passed, actor, blade, (east, north, (z - eye[2]) / M), heading, turn, size)
                return
            self._fiend(g, glimpsed(g), mood, part, fallen, time, moved > passed * 0.25, actor, (east, north, (z - eye[2]) / M), heading + turn, size)
            return
        if slime:
            if mood in ("graze", "bay") and time - actor.landed < 1:
                mood, part = "land", time - actor.landed
            tall, up = poses.slime(mood, time + g.creature, actor.stride, part)
            shape = SLIMES[g.kind]
            self.bodies.draw(shape, poses.EYES_OUT, standing(shape, east, north, (z + up * g.size - eye[2]) / M,
                                                             heading + turn, size=g.size / M * size, tall=tall),
                             actor.light, max(0.0, 1 - (time - actor.struck) * 5) - (0.75 + 0.12 * math.sin(time * 3 + g.creature) if g.kind != 1 else 0.0), clear=0.7 if g.kind == 1 else 1.0)
            if g.level and mood != "down":
                self.famed.append(Famed(glimpsed(g).name, g.level, min(g.size / LARGEST, 1.0), (east, north, (z + g.size * 1.15 - eye[2]) / M + 0.2), (g.x, g.y, g.z + g.size // 2), g.size,
                                        "", False))
            return
        pose, up = poses.rabbit(mood, time + g.creature, actor.stride, part)
        self.bodies.draw(CREATURES[g.kind], pose,
                          standing(CREATURES[g.kind], east, north, (z - eye[2]) / M + up + (0.12 if lean else 0),
                                   heading + turn, lean=lean, size=size),
                          actor.light, max(0.0, 1 - (time - actor.struck) * 5))

    def _animal(self, g: Glimpse, mood: str, part: float, fallen: float, time: float, speed: float, actor: Actor, place: Place, heading: float, size: float) -> None:
        """A deer, a sheep or a wolf."""
        kind, moment, struck, large = glimpsed(g), time + g.creature % 97, max(0.0, 1 - (time - actor.struck) * 5), g.size / glimpsed(g).size
        deer = g.kind in (DEER, SHEEP)  # they go about it alike
        beast = DEERS[g.kin, g.creature % 2 == 0] if g.kind == DEER else FLOCKS[g.bare, g.creature % 12 == 0] if deer else WOLF
        actor.speed += (speed - actor.speed) * 0.2
        pose: dict[str, Turn] = dict(posed(beast, min(actor.speed, 9.0) * (0.8 if deer else 0.7), actor.stride, moment, 0))
        up, lean = 0.0, 1.5 * min(1.0, fallen * 4) if mood == "down" else 0.0
        if deer and mood == "graze" and actor.speed < 0.5 and math.sin(moment * 0.35) > -0.3:  # eating, and now and then a look round
            pose["head"] = Turn(pitch=62 + 4 * math.sin(moment * 4.0))
        elif deer and actor.speed > 4:
            up = 0.3 * abs(math.sin(actor.stride * math.pi))
        elif not deer and (Mood(g.mood) == Mood.LUNGE or mood in ("leap", "gather")):
            pose["head"], pose["body"] = Turn(pitch=-18 + 40 * math.sin(moment * 14)), Turn(pitch=8)
        elif not deer and Mood(g.mood) == Mood.HUNT:
            pose["head"] = Turn(pitch=14)
        shine = {6: -0.9, 1: -0.5}.get(g.kin, 0.0) if deer else 0.0
        self.bodies.draw(beast.figure, pose, standing(beast.figure, place[0], place[1], place[2] + up + (0.15 if lean else 0.0), heading, lean=lean, size=large * size),
                         (1.0, 0.2) if g.kin == 6 else actor.light, struck or shine, aura=0.35 if g.kin == 6 else 0.0)
        if mood != "down":
            self.famed.append(Famed(CALLED[g.kin] if g.kind == DEER else kind.name, g.level, g.health / 256, (place[0], place[1], place[2] + beast.tall * large + 0.15), (g.x, g.y, g.z + g.size // 2), g.size, "", False, True))

    def _fiend(self, g: Glimpse, kind: Kind, mood: str, part: float, fallen: float, time: float, going: bool, actor: Actor, place: Place,
               heading: float, size: float) -> None:
        """One of those that hunt people. `size` is how much of it there still is, once it is down."""
        moment, struck, large = time + g.creature % 97, max(0.0, 1 - (time - actor.struck) * 5), g.size / kind.size
        east, north, up = place
        lean, down = 0.0, mood == "down"
        if kind.manner == "guards":
            beast = BEASTS[(g.named - 1) // 4][(g.named - 1) % 4]
            reach = math.sin(part * math.pi) * 0.4 if mood == "leap" else 0.0
            pose = posed(beast, 5.0 if going else 0.0, actor.stride, moment, (g.named - 1) // 4)
            self.bodies.draw(beast.figure, pose, standing(beast.figure, east, north, up + reach + 0.3 * down * fallen, heading, size=2.2 / max(beast.tall, 1.0) * size),
                             (1.0, 0.0), flash=struck or -1.0, aura=0.25)
            return
        if kind.stuns:
            here = east, north, up + g.size / M * 0.5 + 0.12 * math.sin(time * 1.9 + g.creature) - down * min(fallen, 1.0) * 0.4
            if not down or fallen < 0.5:
                self.sparks.append(Spark(here, g.size / M * (1 + 2 * fallen if down else 1.0) * size, g.kin, g.creature % 97 / 97, part if mood == "gather" else 0.0, struck + down, g.level > 0))
            if g.level and not down:
                self.famed.append(Famed(name_of(kind.name, g.named), g.level, g.health / 256, (here[0], here[1], here[2] + g.size / M * 0.75 + 0.2), (g.x, g.y, g.z + g.size // 2), g.size,
                                        ", ".join([*([KIN_NAMES[g.kin]] if g.kin else []), *(each.name for each in traits(g.named, g.level))])))
            return
        figure = (NAMED if g.level else KINDRED[g.kin - 1] if 0 < g.kin < 3 else FIGURES)[g.kind]
        if kind.manner == "flies":
            pose = poses.bat(mood, moment, part, g.size / M)
            up -= down * min(fallen * fallen * 5, 3.0)
        elif kind.manner == "swims":
            pose, lean = poses.shark(mood, moment, part), 2.6 * min(1.0, fallen) if down else 0.0
        elif kind.name == "Skeleton":
            pose = poses.skeleton(mood, moment, actor.stride if going else 0.0, part)
        else:
            pose, lean = poses.ghoul(mood, moment, actor.stride if going else 0.0, part), 1.5 * min(1.0, fallen * 4) if down else 0.0
        self.bodies.draw(figure, pose, standing(figure, east, north, up, heading, lean=lean, size=large * size), actor.light, struck,
                         aura=(0.75 + 0.25 * math.sin(time * 2.2)) if g.level else 0.0)
        if g.level and not down:
            self.famed.append(Famed(name_of(kind.name, g.named), g.level, g.health / 256, (east, north, up + g.size / M * (0.8 if kind.manner == "swims" else 1.05) + 0.2),
                                    (g.x, g.y, g.z + g.size // 2), g.size, "" if kind.manner == "guards" else ", ".join(each.name for each in traits(g.named, g.level))))

    def _fencer(self, g: Glimpse, mood: str, part: float, time: float, passed: float, actor: Actor, blade: poses.Blade | None, place: Place, heading: float, turn: float,
                size: float) -> None:
        """A skeleton with a weapon. It moves as a person does, by what it is said to be doing."""
        held, tier, shield, rating, doing, *worn = g.kit
        moment, struck = time + g.creature % 97, max(0.0, 1 - (time - actor.struck) * 5)
        actor.guard, actor.drawn = poses.toward(actor.guard, float(doing == duelists.UP), passed * 12), poses.toward(actor.drawn, float(doing == duelists.DRAWN), passed * 6)
        friend = glimpsed(g).friend
        figure = dressed(g.creature, held, tier, shield, tuple(worn), WARDENS) if friend else fencer(g.level > 0, g.kin, held, tier, shield, tuple(worn))
        if mood == "down":
            pose = poses.skeleton("down", moment, 0.0, part)
        else:
            blade = (0.0, 4.0, actor.drawn) if actor.drawn else blade
            braced = shield >= 0
            pose = dict(poses.person(actor.pace.stride, actor.pace.speed, moment, actor.guard if braced else 0.0, blade, held=held, ward=(0.0 if braced else actor.guard, 1.0),
                                     way=actor.pace.way(heading)))
            rattle = 0.0 if friend else math.sin(moment * 23) * 1.2
            pose["head"] = Turn(pitch=pose["head"].pitch + rattle + 30 * (doing == duelists.SPENT), roll=rattle)
            if doing == duelists.SPENT:  # bent over, with its arms hanging
                pose["arm_left"] = pose["arm_right"] = Turn(pitch=8 + 3 * math.sin(moment * 7))
        large = g.size / glimpsed(g).size
        self.bodies.draw(figure, pose, standing(figure, *place, heading + turn, size=large * size), actor.light, struck, aura=(0.75 + 0.25 * math.sin(time * 2.2)) if g.level else 0.0)
        if mood != "down":
            rank, style = duelists.RANKS[rating - 1].name, next((each.name for each in duelists.STYLES if each.held == held), IN_HAND[held])
            what = "goes about by night" if friend else f"{f'Level {g.level}, ' if g.level else ''}{style}, rated {rating}"
            self.famed.append(Famed(name_of(glimpsed(g).name, g.named) if g.level else glimpsed(g).name if friend else rank, g.level, g.health / 256, (*place[:2], place[2] + g.size / M * 1.05 + 0.2),
                                    (g.x, g.y, g.z + g.size // 2), g.size, ", ".join(each.name for each in traits(g.named, g.level)), g.level > 0, False, what))

    def draw_bodies(self, eye: tuple[int, int, int], passed: float) -> None:
        """Those who fell, in whatever state they are by now."""
        body, near = self._me.body, dict[int, tuple[int, int, float]]()
        for work in self._me.ground.works.near(body.x, body.y, BODIES_M * M):
            if work.kind != PILE or not work.look:
                continue
            x, y, z = self._lying.get(work.number, (work.x, work.y, float(work.z)))
            dx, dy = apart(x, y, work.x, work.y)
            part = min(1.0, passed * 7) if math.hypot(dx, dy) < 4 * M else 1.0  # somebody pulls it
            x, y, _ = home(x + round(dx * part), y + round(dy * part))
            near[work.number] = x, y, z + (work.z - z) * part
            self._lie(work, x, y, near[work.number][2], eye)
        self._lying = near

    def _lie(self, work: Work, x: int, y: int, z: float, eye: tuple[int, int, int]) -> None:
        old = stage(work, self._link.age)
        east, north, turn = self._from_eye(x, y, eye)
        up, heading = (z - eye[2]) / M - (0.14 if old == 3 else 0.0), work.turn * math.pi / 2 + turn
        light, limp = light_at(self._me.ground, x, y, work.z), {
            "arm_left": Turn(roll=70), "arm_right": Turn(roll=-115, pitch=-10), "leg_left": Turn(roll=24), "leg_right": Turn(roll=-30), "shin_right": Turn(pitch=35), "head": Turn(yaw=30)}  # all out to the sides
        if work.look < 100:  # on their back, feet the way they look
            worn = tuple({family_of(thing): thing for thing, _ in pairs(work.bag) if family_of(thing) in ARMOUR}.values())
            figure = BONES if old >= 2 else _pale(dressed(work.look - 1, FISTS, 0, -1, worn), old)
            long = 0.9
            self.bodies.draw(figure, limp, standing(figure, east - math.sin(heading) * -long, north - math.cos(heading) * -long, up + 0.13, heading, tilt=-math.pi / 2), light)
            return
        kind = KINDS[work.look - 100] if work.look - 100 < len(KINDS) else KINDS[0]
        large = max(work.size, M // 2) / kind.size
        if old >= 2:
            self.bodies.draw(RIBS, {}, standing(RIBS, east, north, up, heading, size=max(work.size / M, 0.6)), light)
            return
        figure, lean = _pale(NAMED[work.look - 100], old), 0.0 if kind.manner == "flies" else math.pi / 2
        self.bodies.draw(figure, limp, standing(figure, east, north, up + (0.15 if lean else -0.45 * work.size / M), heading, lean=lean, size=large), light)

    def draw_spirit(self, at: tuple[int, int, int], eye: tuple[int, int, int], figure: Figure, size: float, time: float,
                    laugh: float) -> None:
        """One of those that come to people who sit still. It shines by itself, and looks at us. `laugh` is how hard
        it is laughing."""
        east, north, _ = self._from_eye(at[0], at[1], eye)
        flap, shake = 24 * math.sin(time * 9), laugh * math.sin(time * 38)
        self.bodies.draw(figure, {
            "left": Turn(roll=flap), "right": Turn(roll=-flap), "top": Turn(yaw=10 * math.sin(time * 3)),
            "body": Turn(yaw=8 * math.sin(time * 2), roll=16 * shake, pitch=-14 * laugh, push=(0, 0, 1.2 * abs(shake))),
            "mouth": Turn(push=(0, 0.3 * laugh, -0.8 * laugh * abs(math.sin(time * 19))))},
            standing(figure, east, north, (at[2] - eye[2]) / M + 0.03 * math.sin(time * 3), math.atan2(-east, -north),
                     size=size), (1.0, 0.0), flash=-1.25)

    def light_on(self, x: int, y: int, z: int) -> tuple[float, float]:
        return light_at(self._me.ground, x, y, z)

    def from_eye(self, x: int, y: int, eye: tuple[int, int, int]) -> tuple[float, float, float]:
        return self._from_eye(x, y, eye)

    def _from_eye(self, x: int, y: int, eye: tuple[int, int, int]) -> tuple[float, float, float]:
        """Metres east and north of the camera, and the angle from that place's grain to ours."""
        body = self._me.body
        dx, dy = apart(body.x, body.y, x, y)
        seen = seen_from(face_of(body.x), x, y)
        return ((dx - eye[0] + body.x) / M, (dy - eye[1] + body.y) / M, -(seen[2] if seen else 0) * math.pi / 2)

    def draw_me(self, eye: tuple[int, int, int], feet: Place, heading: float, pitch: float, time: float, passed: float, moves: "Moves",
                within: bool) -> None:
        """The player: whole from outside. From `within` there are the arms, and whoever looks down sees the rest of themselves. `eye` is our own, wherever the camera is."""
        me, own = self._me, self._own
        body, life = me.body, me.life
        pulls = self._pulled() if self._hands_rest(moves, time) else None
        figure = dressed(life.species, life.held, *in_arms(life), life.worn, self.colours, life.light) if pulls is None else dressed(life.species, FISTS, 0, -1, life.worn, self.colours, life.light)
        # Not from the body: that moves 64 times a second, and most frames of a fast screen would see it stand still.
        now, was = (body.x, body.y, eye[0] - body.x, eye[1] - body.y), self._was
        east, north = apart(*was[:2], *now[:2])
        self._pace.go((east + now[2] - was[2]) / M, (north + now[3] - was[3]) / M, passed)
        self._was = now
        stride, speed = self._pace.stride, self._pace.speed
        if time - own.checked > 0.25:
            own.checked, own.light = time, light_at(me.ground, body.x, body.y, body.z)
        walking = speed if body.grounded and not life.riding else 0.0
        blade = moves.blade
        if blade is not None and not within and life.held not in (*CASTERS, BOW):  # from outside a body stands upright, wherever it looks
            blade = poses.reached((blade[0], blade[1] + math.degrees(pitch), blade[2]))
        pose = poses.person(stride, walking, time, moves.guard, blade, moves.asking(time),
                            not body.grounded, me.tick < me.life.gliding, moves.sitting, me.life.held, moves.ward(time), self._pace.way(heading), pulls)
        if not within:
            self.bodies.draw(figure, pose, standing(figure, *feet, heading), own.light, moves.flash(time))
            return
        if not life.down:
            # Upright, however fast we go, and a little behind the eye, or our own chest would be in the way.
            below, back = _below(figure, pulls is not None), 0.17 + 0.05 * moves.sitting
            root = standing(below, feet[0] - math.sin(heading) * back, feet[1] - math.cos(heading) * back, feet[2] - 0.04, heading)
            self.bodies.draw(below, {**poses.upright(pose, pose["body"].pitch), "body": Turn(push=pose["body"].push)}, root, own.light, moves.flash(time))
        if pulls is not None:
            return  # both hands are down there
        arms = _arms(figure)
        held = dict(pose)
        sway = math.sin(stride * math.tau) * min(walking, 9) * 0.5
        held["arm_right"] = Turn(pitch=-60 + sway, yaw=6)
        held["sword"] = Turn(pitch=2, yaw=10)
        if life.held == SWORDS:  # low, or it stands in the middle of what one looks at
            held["arm_right"], held["sword"] = Turn(pitch=-53 + sway, yaw=6), Turn(pitch=6, yaw=10)
        elif life.held == WAR_HAMMER:  # its head is as large as one's own, so it hangs out to the side
            held["arm_right"], held["sword"] = Turn(pitch=-44 + sway, yaw=16), Turn(pitch=20, yaw=22)
        if moves.blade is not None:
            held["arm_right"], held["sword"] = poses.arm_with(moves.blade, held["arm_right"], held["sword"])
        if me.life.held == BEADS:  # they float over the hand, and rise when something is asked of them
            lift = 16 * math.sin(math.pi * moves.asking(time))
            held["arm_right"] = Turn(pitch=-60 - lift + sway, yaw=6)
            held["sword"] = Turn(pitch=-120 + lift + 5 * math.sin(time * 1.7), roll=6 * math.sin(time * 1.3))
        if moves.ward(time) != (0.0, 1.0):
            held["arm_right"], held["sword"] = poses.ward_with(me.life.held, *moves.ward(time), held["arm_right"], held["sword"])
        if life.held in ONE_HANDED:
            held["arm_left"] = Turn(pitch=-28 - 52 * moves.guard - sway, yaw=6 + 32 * moves.guard)
            held["shield"] = Turn(pitch=30 + 48 * moves.guard)
        elif life.held == DAGGERS:  # the other one, a little behind the first
            held["arm_left"], held["shield"] = Turn(pitch=held["arm_right"].pitch, yaw=-held["arm_right"].yaw), held["sword"]
        else:  # the other hand is on it too
            held["arm_left"], held["shield"] = Turn(pitch=held["arm_right"].pitch, yaw=held["arm_right"].yaw + 34), Turn(pitch=20)
        root = standing(arms, 0, 0, 0, heading, tilt=-pitch, size=0.62)
        # The shoulders sit a little below the eye and turn with it.
        root[:3, 3] = root[:3, :3] @ (0.0, 3.5, -27.5 - 26 * moves.sitting)  # hands rest while we sit
        self.bodies.draw(arms, held, root, own.light)


    def _pulled(self) -> float | None:
        """How the arms hold what we pull along, or None if that is nothing."""
        work = self._me.ground.works.all.get(self._me.life.dragging) if self._me.life.dragging else None
        return poses.HOLDS[work.piece.rolls] if work is not None else None

    def _hands_rest(self, moves: "Moves", time: float) -> bool:
        """Whoever strikes, blocks or casts lets go of the shafts for as long as that takes."""
        return moves.blade is None and moves.guard < 0.05 and moves.asking(time) >= 1 and moves.ward(time) == (0.0, 1.0) and self._me.life.cocked < 0


@dataclass(slots=True)
class Moves:
    """When the player's own moves began, for the body to follow."""

    blade: poses.Blade | None = None
    asked: float = -9.0  # a rite
    counter: float = -9.0
    lasts: float = 0.25  # how long that one stays up, in seconds
    met: float = -9.0  # and when it turned something back
    wound: float = -9.0
    guard: float = 0.0
    sitting: float = 0.0

    def asking(self, time: float) -> float:
        return min(1.0, max(0.0, time - self.asked) / 0.34)

    def ward(self, time: float) -> tuple[float, float]:
        """How far a counter is up, and how far it is thrown, which ends at 1."""
        since = time - self.counter
        thrown = min(1.0, max(0.0, time - self.met) / 0.35)
        if thrown < 1:
            return 1 - thrown, thrown
        if since < self.lasts:
            return min(1.0, max(0.0, since) / 0.06), 1.0
        return max(0.0, 1 - (since - self.lasts) / 0.18), 1.0

    def flash(self, time: float) -> float:
        return max(0.0, 1 - (time - self.wound) * 4)


@lru_cache(maxsize=256)
def _pale(figure: Figure, old: int) -> Figure:
    """How a body looks after a while."""
    keep = (0.8, 0.45)[min(old, 1)]
    return replace(figure, palette=tuple((r * keep + 0.30 * (1 - keep), g * keep + 0.33 * (1 - keep), b * keep + 0.24 * (1 - keep)) for r, g, b in figure.palette))


def _below(figure: Figure, arms: bool = False) -> Figure:
    """What one sees of oneself: everything but the head, wings, the `arms` unless they are down there too, and what hangs from those."""
    gone, kept = {"head", "torch", "wing_left", "wing_right", *(() if arms else ("arm_left", "arm_right"))}, figure.parts
    while any(part.on in gone and part.name not in gone for part in kept):
        gone |= {part.name for part in kept if part.on in gone}
    return replace(figure, parts=tuple(part for part in kept if part.name not in gone))


def _arms(figure: Figure) -> Figure:
    kept = tuple(replace(part, on="") if part.name in ("arm_left", "arm_right") else part for part in figure.parts
                 if part.name in ("arm_left", "arm_right", "sword", "shield"))
    return replace(figure, parts=kept)
