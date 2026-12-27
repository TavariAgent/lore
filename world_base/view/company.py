"""The guardians that walk with a player, as they are seen.

What a guardian does is settled in world/guardians.py. Where it walks is not part of the world, only of
the picture: each keeps its place around the player, runs when it falls behind, and is at their
side again if it was left too far.
"""

import math
from dataclasses import dataclass
from typing import Final


from ..world.beasts import BEASTS, Beast, Gait
from ..world.confirm import Person
from ..world.creatures import Mood
from ..world.guardians import Guardian, guardians
from ..world.planet import apart, home
from ..world.ring import STEPS_PER_M
from . import gl
from .bodies import Bodies, Pose, Turn, standing

M: Final = STEPS_PER_M
LOST: Final = 30.0  # metres behind at which it no longer walks but simply is there
LUNGE: Final = 0.5  # seconds there and back
LEAVING: Final = 1.6  # seconds a dead one takes to go
GREETS: Final = 2.2  # seconds a new one stands before its player
IDLE: Final = 3.0  # seconds of standing about after which they come round
ARRIVES: Final = (-0.5, 0.0, 0.5, 0.25)  # where each place's newcomer stands, from the way its player looks
_PLACES: Final = (1.45, -1.45, math.pi, 2.3)  # around the player, from the way they look: just out of the way
_RESTING: Final = (0.75, -0.75, 1.5, -1.5)

type Spot = tuple[int, int, int]


@dataclass(slots=True)
class Follower:
    who: Guardian
    x: int
    y: int
    z: float
    came: float
    heading: float = 0.0
    speed: float = 0.0
    stride: float = 0.0
    lunged: float = -9.0
    prey: Spot | None = None
    left: float = 0.0  # when it died, or 0
    rest: float | None = None  # the way its player looked when they stopped


class Company:
    def __init__(self, bodies: Bodies, me: Person) -> None:
        self._bodies, self._me = bodies, me
        self.followers: dict[int, Follower] = {}
        self._gone: list[Follower] = []
        self._pounced = me.life.pounced
        self._stood = me.body.x, me.body.y
        self._since = 0.0  # when the player last went anywhere, or fought

    def where(self, axis: int) -> Spot | None:
        each = self.followers.get(axis)
        return (each.x, each.y, round(each.z)) if each else None

    def update(self, time: float, passed: float, heading: float) -> None:
        """Move everyone. `heading` is the player's, by the grain underfoot."""
        me, body = self._me, self._me.body
        now = {each.axis: each for each in guardians(me.life)}
        for axis, follower in list(self.followers.items()):
            if axis not in now or now[axis][1:3] != follower.who[1:3]:
                follower.left = time
                self._gone.append(self.followers.pop(axis))
        self._gone = [each for each in self._gone if time - each.left < LEAVING]
        for axis, guardian in now.items():
            if axis not in self.followers:
                ahead = heading + ARRIVES[axis]
                x, y, _ = home(body.x + round(math.sin(ahead) * 4 * M), body.y + round(math.cos(ahead) * 4 * M))
                self.followers[axis] = Follower(guardian, x, y, body.z, time, heading + math.pi)
                self.followers[axis].z = self._floor(self.followers[axis])
            self.followers[axis].who = guardian
        if me.life.pounced != self._pounced:
            self._pounced = me.life.pounced
            self._go_for_it(time)
            self._since = time
        if (body.x, body.y) != self._stood or me.threats:
            self._stood, self._since = (body.x, body.y), time
        for follower in self.followers.values():
            if time - follower.came > GREETS or not self._resting(time):
                self._follow(follower, passed, heading, self._resting(time))

    def _resting(self, time: float) -> bool:
        return self._me.life.sitting > 0 or time - self._since > IDLE

    def _goal(self, follower: Follower, heading: float, resting: bool = False) -> tuple[int, int]:
        """Its place around the player: beside them while they walk, before them while they rest."""
        beast = _beast(follower.who)
        if resting:  # they do not circle with every look around
            heading = follower.rest if follower.rest is not None else heading
        follower.rest = heading if resting else None
        turn = heading + (_RESTING if resting else _PLACES)[follower.who.axis]
        far = (1.7 + beast.tall) * M
        x, y, _ = home(self._me.body.x + round(math.sin(turn) * far), self._me.body.y + round(math.cos(turn) * far))
        return x, y

    def _place(self, follower: Follower, heading: float) -> None:
        follower.x, follower.y = self._goal(follower, heading)
        follower.z, follower.speed = self._floor(follower), 0.0

    def _floor(self, follower: Follower) -> float:
        body = self._me.body
        floor = max(self._me.ground.footing(follower.x, follower.y, body.z + M), 0)
        # Over a hole or up a wall it would leave the player: there it floats, as spirits can.
        return min(max(floor, body.z - 2 * M), body.z + 2 * M)

    def _follow(self, follower: Follower, passed: float, heading: float, resting: bool) -> None:
        to = self._goal(follower, heading, resting)
        dx, dy = (part / M for part in apart(follower.x, follower.y, *to))
        far = math.hypot(dx, dy)
        if far > LOST:
            self._place(follower, heading)
            return
        # It sets off once it is left behind, and does not fuss over the last step.
        wanted = min((far - 0.2) * 2.6, 13.0) if far > (0.3 if follower.speed > 0.2 else 1.1) else 0.0
        follower.speed += (wanted - follower.speed) * min(1.0, passed * 6)
        if follower.speed > 0.05 and far > 0.05:
            step = min(follower.speed * passed, far) / far
            follower.x, follower.y, _ = home(follower.x + round(dx * step * M), follower.y + round(dy * step * M))
        facing = math.atan2(dx, dy) if wanted > 0.5 else heading
        if resting and wanted <= 0.5:
            facing = math.atan2(*apart(follower.x, follower.y, self._me.body.x, self._me.body.y))
        follower.heading += math.remainder(facing - follower.heading, math.tau) * min(1.0, passed * 7)
        follower.stride = (follower.stride + follower.speed * passed / 1.8) % 1.0
        follower.z += (self._floor(follower) - follower.z) * min(1.0, passed * 10)

    def _go_for_it(self, time: float) -> None:
        body = self._me.body
        near = [(math.hypot(*apart(body.x, body.y, each.x, each.y)), each) for each in self._me.sights.get(self._me.link.beat if self._me.link else 0, ())
                if each.mood != Mood.DOWN]
        if near:
            far, prey = min(near, key=lambda each: each[0])
            if far < 12 * M:
                for follower in self.followers.values():
                    follower.lunged, follower.prey = time, (prey.x, prey.y, prey.z)

    def draw(self, ctx: gl.Context, eye: Spot, time: float) -> None:
        """They shine by themselves, and are not quite solid. The caller has turned blending on."""
        ctx.enable(gl.BLEND)
        for follower in (*self.followers.values(), *self._gone):
            beast = _beast(follower.who)
            x, y, z = follower.x, follower.y, follower.z
            if follower.prey is not None and time - follower.lunged < LUNGE:
                there = math.sin(math.pi * (time - follower.lunged) / LUNGE)
                dx, dy = apart(x, y, *follower.prey[:2])
                x, y, z = x + round(dx * there), y + round(dy * there), z + (follower.prey[2] - z) * there + there * M / 4
            body = self._me.body
            dx, dy = apart(body.x, body.y, x, y)
            east, north = (dx - eye[0] + body.x) / M, (dy - eye[1] + body.y) / M
            up, clear, size = 0.0, 0.92, 1 - (1 - min((time - follower.came) / 0.8, 1.0)) ** 3
            if beast.gait != Gait.WALKS:
                up = 0.55 + 0.12 * math.sin(time * 2 + follower.who.axis)
            if follower.left:  # it rises, and is less and less there
                gone = (time - follower.left) / LEAVING
                up, clear = up + gone * 2.5, clear * (1 - gone)
            figure = beast.figure
            self._bodies.draw(figure, _pose(beast, follower, time), standing(
                figure, east, north, (z - eye[2]) / M + up, follower.heading, size=max(size, 0.02)), (1.0, 0.0), flash=-0.95, clear=clear)
        ctx.disable(gl.BLEND)


def _beast(who: Guardian) -> Beast:
    return BEASTS[who.kind][who.rank]


def _pose(beast: Beast, follower: Follower, time: float) -> Pose:
    return posed(beast, follower.speed, follower.stride, time, follower.who.kind, follower.who.axis)


def posed(beast: Beast, speed: float, stride: float, time: float, kind: int, axis: int = 0) -> Pose:
    """One pose for every build: a part it does not have is not asked for."""
    going = min(speed / 5, 1.0)
    turn, breath = stride * math.tau, math.sin(time * 1.8 + kind)
    step = 38 * going * math.sin(turn)
    pose = {
        "fore_left": Turn(pitch=step), "fore_right": Turn(pitch=-step), "hind_left": Turn(pitch=-step), "hind_right": Turn(pitch=step),
        "leg_left": Turn(pitch=step), "leg_right": Turn(pitch=-step), "mid_left": Turn(pitch=step), "mid_right": Turn(pitch=-step),
        "head": Turn(pitch=2 * breath - 4 * going, yaw=9 * math.sin(time * 0.7 + axis * 2) * (1 - going)),
        "head_left": Turn(yaw=-14 + 8 * math.sin(time * 0.9), pitch=3 * breath), "head_right": Turn(yaw=14 + 8 * math.sin(time * 1.1), pitch=-3 * breath),
        "tail": Turn(yaw=14 * math.sin(time * 2.4), pitch=-6 * breath),
        "tail_left": Turn(yaw=8 * math.sin(time * 1.9)), "tail_right": Turn(yaw=8 * math.sin(time * 2.2)),
    }
    flap = (34 * math.sin(time * (5 + 5 * going)) - 8) if beast.gait == Gait.FLIES else -58 + 3 * breath
    pose["wing_left"], pose["wing_right"] = Turn(roll=flap), Turn(roll=-flap)
    if beast.gait == Gait.SWIMS:  # a wave runs down it
        for i in range(7):
            pose["tail" if not i else f"tail_{i}"] = Turn(yaw=11 * math.sin(time * 3.2 - i * 0.8))
        pose["fore_left"], pose["fore_right"] = Turn(roll=12 * breath), Turn(roll=-12 * breath)
        pose["body"] = Turn(yaw=-7 * math.sin(time * 3.2 + 0.8))
    return pose
