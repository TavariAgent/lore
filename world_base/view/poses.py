"""How bodies move. Each function turns a moment into a pose; none of them keeps anything."""

import math
from dataclasses import replace
from typing import Final

from ..world.blade import SWEEP
from ..world.body import TICKS
from .bodies import Pose, Turn


def _swing(phase: float, far: float) -> float:
    return math.sin(phase * math.tau) * far


def rabbit(mood: str, time: float, stride: float, part: float = 0.0) -> tuple[Pose, float]:
    """A pose and how far off the ground, in metres. `part` is how far along the mood is."""
    if mood == "run":
        hop = abs(math.sin(stride * math.pi))
        reach = math.cos(stride * math.tau)
        return {
            "body": Turn(pitch=8 * reach), "head": Turn(pitch=-8 * reach),
            "hind_left": Turn(pitch=-45 * reach), "hind_right": Turn(pitch=-45 * reach),
            "fore_left": Turn(pitch=40 * reach), "fore_right": Turn(pitch=40 * reach),
            "ear_left": Turn(pitch=-45), "ear_right": Turn(pitch=-45),
        }, 0.22 * hop
    if mood == "bay":  # low, trembling, horn first
        shake = math.sin(time * 60) * 1.5
        return {
            "body": Turn(pitch=6, roll=shake, push=(0, 0, -1)), "head": Turn(pitch=22, yaw=shake),
            "hind_left": Turn(push=(0, 0, 1)), "hind_right": Turn(push=(0, 0, 1)),
            "fore_left": Turn(pitch=-15, push=(0, 0, 1)), "fore_right": Turn(pitch=-15, push=(0, 0, 1)),
            "ear_left": Turn(pitch=-70), "ear_right": Turn(pitch=-70),
        }, 0.0
    if mood == "gather":  # drawing back before the leap
        back = min(1.0, part * 1.3)
        return {
            "body": Turn(pitch=-14 * back, push=(0, -4 * back, -1.5 * back)), "head": Turn(pitch=34 * back),
            "hind_left": Turn(pitch=30 * back, push=(0, 0, back)), "hind_right": Turn(pitch=30 * back, push=(0, 0, back)),
            "fore_left": Turn(pitch=-30 * back), "fore_right": Turn(pitch=-30 * back),
            "ear_left": Turn(pitch=-85 * back), "ear_right": Turn(pitch=-85 * back),
        }, 0.0
    if mood == "leap":
        return {
            "body": Turn(pitch=-18 + 40 * part), "head": Turn(pitch=20),
            "hind_left": Turn(pitch=70), "hind_right": Turn(pitch=70),
            "fore_left": Turn(pitch=-70), "fore_right": Turn(pitch=-70),
            "ear_left": Turn(pitch=-90), "ear_right": Turn(pitch=-90),
        }, 0.9 * math.sin(part * math.pi)
    if mood == "down":
        limp = min(1.0, part * 5)
        return {
            "head": Turn(pitch=-25 * limp), "hind_left": Turn(pitch=35 * limp), "hind_right": Turn(pitch=20 * limp),
            "fore_left": Turn(pitch=-30 * limp), "fore_right": Turn(pitch=-15 * limp),
        }, 0.5 * math.sin(min(1.0, part * 2.5) * math.pi)
    nibble = max(0.0, math.sin(time * 0.9)) * 24
    twitch = 10 * max(0.0, math.sin(time * 5.3)) ** 8
    return {"head": Turn(pitch=nibble + _swing(time * 3, 1.5)), "ear_left": Turn(pitch=-8 - twitch),
            "ear_right": Turn(pitch=-8 + twitch)}, 0.0


type Blade = tuple[float, float, float]  # degrees right and up of ahead, and how firmly it is held there

EYES_OUT: Final[Pose] = {"eyes": Turn(push=(0, 0.15, 0))}  # a slime's eyes stand a little proud of it


def slime(mood: str, time: float, stride: float, part: float = 0.0) -> tuple[float, float]:
    """How tall it is of its usual self, and how far off the ground, by its own size. It keeps
    its volume, so what it loses in height it gains in width."""
    if mood == "run":
        return 0.82 + 0.36 * abs(math.sin(stride * math.pi)), 0.35 * abs(math.sin(stride * math.pi))
    if mood == "gather":  # pressed down like a spring
        return 1 - 0.45 * min(1.0, part * 1.5) + 0.02 * math.sin(time * 50), 0.0
    if mood == "leap":
        return 1.25 - 0.35 * part, 0.0
    if mood == "land":
        return 1 - 0.4 * math.exp(-part * 4) * math.cos(part * 14), 0.0
    if mood == "down":  # a splash
        return max(0.18, 1 - part * 5), 0.0
    return 1 + 0.05 * math.sin(time * 2.6), 0.0


def toward(now: float, wanted: float, part: float) -> float:
    """Part of the way there. It arrives: only ever a part of what is left would leave a trace of the old pose for good."""
    now += (wanted - now) * min(1.0, part)
    return wanted if abs(wanted - now) < 1e-3 else now


def between(a: Turn, b: Turn, much: float) -> Turn:
    """`a` at 0, `b` at 1."""
    if not 0 < much < 1:
        return b if much else a
    mix = [x + (y - x) * much for x, y in ((a.pitch, b.pitch), (a.roll, b.roll), (a.yaw, b.yaw), *zip(a.push, b.push, strict=True))]
    return Turn(mix[0], mix[1], mix[2], (mix[3], mix[4], mix[5]))


def flown(start: tuple[float, float], end: tuple[float, float], since: float) -> Blade | None:
    """Where a blade is that was thrown from one look to another so many seconds ago: along its arc, and then home. In degrees, by the same angles as those are."""
    part = max(since, 0.0) / (SWEEP / TICKS)  # a root of less than nothing is no number to turn by
    if part > 3:
        return None
    on = min(1.0, part) ** 0.7
    round_ = math.remainder(end[0] - start[0], math.tau)
    return math.degrees(start[0] + round_ * on), math.degrees(start[1] + (end[1] - start[1]) * on), min(1.0, (3 - part) / 1.5)


def reached(blade: Blade) -> Blade:
    """As far as an arm goes."""
    yaw, pitch, firm = blade
    return min(max(math.remainder(yaw, 360.0), -80.0), 80.0), min(max(pitch, -55.0), 65.0), firm


def arm_with(blade: Blade, arm: Turn, sword: Turn) -> tuple[Turn, Turn]:
    """The arm and sword that point a blade somewhere, blended with how they were."""
    yaw, pitch, held = blade
    rest = 1 - held
    return (Turn(pitch=(-62 - pitch * 0.8) * held + arm.pitch * rest, yaw=yaw * 0.9 * held + arm.yaw * rest,
                 roll=yaw * 0.35 * held + arm.roll * rest),
            Turn(pitch=(42 - pitch * 0.2) * held + sword.pitch * rest, yaw=yaw * 0.1 * held + sword.yaw * rest))


def ward_with(held: int, up: float, thrown: float, arm: Turn, sword: Turn) -> tuple[Turn, Turn]:
    """The arm and what is in it as a counter goes up, `up` from 0 to 1, and as it lands, `thrown` from 0 to 1."""
    out = math.sin(min(thrown, 1.0) * math.pi) if thrown < 1 else 0.0
    if held == 0:  # the blade laid across, then thrown wide
        block, across = Turn(pitch=-92 + 2 * out, yaw=-6 + 36 * out), Turn(pitch=2, yaw=-66 + 46 * out)
    elif held in (4, 8, 9, 21):  # blades crossed, a broad one flat, a haft, or bare hands
        block, across = Turn(pitch=-88 - 14 * out, yaw=-22 + 50 * out), Turn(pitch=2, yaw=-78 + 60 * out)
    elif held == 3:  # a bow, straight at it
        block, across = Turn(pitch=-88, yaw=-2 + 8 * out), Turn(pitch=2)
    elif held in (1, 5, 6, 7):  # held up, for the bubble to hang from
        block, across = Turn(pitch=-80 - 10 * out, yaw=10), Turn(pitch=20 * out)
    else:  # beads let go of, over an open hand
        block, across = Turn(pitch=-74 - 10 * out, yaw=2), Turn(pitch=-105 - 30 * out)
    much = max(up, out)
    return between(arm, block, much), between(sword, across, much)


THIGH: Final = 7  # cells
SHIN: Final = 6


def _reach(speed: float) -> float:
    """How far the legs swing, 1 at a run. Slow people take shorter steps, but steps still: behind a loaded cart one would seem to glide otherwise."""
    return float(min(speed / 5, 1.0) ** 0.6)


def gait(stride: float, speed: float, way: float = 0.0) -> tuple[Pose, float]:
    """The legs of somebody who walks, and how far their body comes down, in cells, for their feet to stay on the ground.

    One leg goes back, straight, while the other comes forward with its knee bent. `way` is where they are going, against where they look: 0 is ahead, half a turn is backwards.
    """
    quick, turn = _reach(speed) + max(min(speed / 5, 1.8) - 1, 0) * 0.35, stride * math.tau
    along, aside, reach = math.cos(way), math.sin(way), 34 * quick
    held: dict[str, Turn] = {}
    low = 0.0
    for name, side in (("left", 1), ("right", -1)):
        thigh, knee = -side * math.sin(turn) * reach, (max(0.0, side * math.cos(turn)) ** 1.5 * 58 + 5) * quick
        # The one in the air is carried a little further forward, so that its foot clears the ground.
        lifted = thigh * along - max(0.0, side * math.cos(turn)) * 14 * quick
        held[f"leg_{name}"], held[f"shin_{name}"] = Turn(pitch=lifted, roll=-thigh * aside * 0.6), Turn(pitch=knee)
        low = max(low, (THIGH * math.cos(math.radians(lifted)) + SHIN * math.cos(math.radians(lifted + knee))) * math.cos(math.radians(thigh * aside * 0.6)))
    return held, max(THIGH + SHIN - low, 0.0)


def upright(legs: Pose, more: float) -> dict[str, Turn]:
    """The same legs, turned that much further at the hips."""
    return {name: replace(turn, pitch=turn.pitch + more) if name in ("leg_left", "leg_right") else turn for name, turn in legs.items()}


class Pace:
    """How fast somebody goes and which way, out of where they are drawn in each frame. It is the same at any number of frames a second."""

    __slots__ = ("east", "north", "stride")

    def __init__(self) -> None:
        self.east = self.north = self.stride = 0.0

    def go(self, east: float, north: float, passed: float) -> None:
        """So many metres since the last frame."""
        if math.hypot(east, north) > 5:  # nobody walks that far in a moment
            east = north = 0.0
        soon, passed = min(1.0, passed * 8), max(passed, 1e-4)
        self.east += (east / passed - self.east) * soon
        self.north += (north / passed - self.north) * soon
        self.stride = (self.stride + min(self.speed, 12.0) * passed / (2.4 * max(_reach(self.speed), 0.2))) % 1.0  # shorter ones are more of them

    @property
    def speed(self) -> float:
        return math.hypot(self.east, self.north)

    def way(self, heading: float) -> float:
        """Where they go, against where they look."""
        return math.atan2(self.east, self.north) - heading if self.speed > 0.05 else 0.0


HOLDS: Final = (26.0, -16.0, -36.0, -16.0)  # how far back the arms reach for what is pulled: a body, and the shafts of each wagon, by `Piece.rolls`


def person(stride: float, speed: float, time: float, guard: float = 0.0, blade: Blade | None = None, asking: float = 1.0,
           aloft: bool = False, gliding: bool = False, sitting: float = 0.0, held: int = 0, ward: tuple[float, float] = (0.0, 1.0), way: float = 0.0,
           pulls: float | None = None) -> Pose:
    """`asking` runs from 0 to 1 over a rite, and rests at 1. `ward` is a counter: how far it is up, and how far
    thrown. `way` is where they walk, against where they look. `pulls` is one of `HOLDS`: the legs walk, and the hands keep hold."""
    legs, low = gait(stride, 0.0 if aloft else speed, way)
    step = _swing(stride, 38 * min(speed / 5, 1.3)) * math.cos(way)
    breath = math.sin(time * 1.8)
    right = Turn(pitch=-step * 0.7 - 12)
    left = Turn(pitch=step * 0.7)
    body = Turn(pitch=min(speed, 9) * 1.2 * math.cos(way))
    if pulls is not None:
        body = Turn(pitch=body.pitch + 2 * min(speed, 3) * math.cos(way))  # leaning into it
        left = right = Turn(pitch=pulls - body.pitch)
    sword = Turn(pitch=25)
    if blade is not None:
        right, sword = arm_with(blade, right, sword)
        body = Turn(pitch=body.pitch, yaw=min(max(blade[0] * 0.35, -30), 30) * blade[2])
    if asking < 1:
        right = Turn(pitch=right.pitch - 70 * math.sin(asking * math.pi))
    if ward != (0.0, 1.0):
        right, sword = ward_with(held, *ward, right, sword)
        body = Turn(pitch=body.pitch, yaw=-14 * ward[0])
    if held == 4:  # a blade in each hand
        left = Turn(pitch=right.pitch, yaw=-right.yaw) if blade is not None or ward != (0.0, 1.0) else left
    elif held in (3, 5, 6, 7, 8, 21) and (blade is not None or ward != (0.0, 1.0)):
        left = Turn(pitch=right.pitch, yaw=right.yaw + 30)
    if guard > 0:
        left = Turn(pitch=-70 * guard + left.pitch * (1 - guard), yaw=9 * guard)  # before the chest, for all to see
    wings = 78 if gliding else 8 + breath * 3
    if aloft:
        legs = {"leg_left": Turn(pitch=20), "shin_left": Turn(pitch=34), "leg_right": Turn(pitch=-30), "shin_right": Turn(pitch=48)}
    legs = upright(legs, -body.pitch)  # the hips stay where they are, however far the body leans
    stands: Pose = {
        **legs, "body": replace(body, push=(0, 0, -low)), "head": Turn(pitch=-body.pitch + breath),
        "arm_left": left, "arm_right": right, "sword": sword,
        "shield": sword if held == 4 else Turn(pitch=70 * guard),
        "wing_left": Turn(roll=-wings, yaw=0), "wing_right": Turn(roll=wings), "tail": Turn(yaw=_swing(time * 0.3, 8)),
    }
    if sitting <= 0:
        return stands
    # Legs crossed before them, hands on their knees, breathing slowly. On the way down and up again it is some of both, so that whoever walks off at once has their legs back.
    sits: Pose = {
        "body": Turn(pitch=3, push=(0, 0, -11)), "head": Turn(pitch=8 + 2 * breath), "arm_left": Turn(pitch=-38, yaw=-12), "arm_right": Turn(pitch=-38, yaw=12),
        "sword": Turn(pitch=95), "shield": Turn(pitch=30), "leg_left": Turn(pitch=-86, yaw=38), "leg_right": Turn(pitch=-86, yaw=-38),
        "wing_left": Turn(roll=-12 - breath * 2), "wing_right": Turn(roll=12 + breath * 2),
    }
    return {name: between(turn, sits.get(name, Turn()), sitting) for name, turn in stands.items()}


def skeleton(mood: str, time: float, stride: float, part: float = 0.0) -> Pose:
    """Stiff, with a rattle in it. The sword goes up as it gathers, and comes down with the leap."""
    step, rattle = _swing(stride, 32), math.sin(time * 23) * 1.2
    arm, body = Turn(pitch=-18 - step * 0.4), Turn(pitch=4, roll=rattle)
    if mood == "gather":
        arm, body = Turn(pitch=-18 - 150 * min(1.0, part * 1.4), yaw=10), Turn(pitch=-10 * part, yaw=16 * part)
    elif mood == "leap":
        arm, body = Turn(pitch=-168 + 130 * part), Turn(pitch=-10 + 34 * part, yaw=16 - 30 * part)
    elif mood == "bay":
        arm = Turn(pitch=-40 + rattle * 2)
    elif mood == "down":  # it comes apart
        fall = min(1.0, part * 2)
        return {"head": Turn(push=(0, 6 * fall, -10 * fall), roll=80 * fall), "arm_left": Turn(roll=-70 * fall), "arm_right": Turn(roll=60 * fall),
                "body": Turn(push=(0, 0, -5 * fall)), "leg_left": Turn(pitch=50 * fall), "leg_right": Turn(pitch=-40 * fall)}
    return {"body": body, "head": Turn(pitch=-body.pitch + rattle, yaw=10 * math.sin(time * 0.8)), "arm_left": Turn(pitch=step * 0.7 - 10, roll=-6), "arm_right": arm,
            "sword": Turn(pitch=20 if mood in ("run", "graze") else 40), "leg_left": Turn(pitch=-step), "leg_right": Turn(pitch=step)}


STROKES: Final = (((-72.0, 12.0), (58.0, -16.0)), ((72.0, 12.0), (-58.0, -16.0)), ((-20.0, 62.0), (8.0, -38.0)), ((-60.0, -30.0), (50.0, 34.0)), ((66.0, 34.0), (-50.0, -26.0)))


def fences(which: int, left: float, windup: int) -> Blade | None:
    """Where the weapon of one that fences is, so many ticks before its blow lands: held back, for all to see, and then through. Which of the ways it goes follows from the
    blow's own number, so everybody sees the same."""
    start, end = STROKES[which * 7 % len(STROKES)]
    if left > SWEEP:
        up = min(max((windup - left) / 8, 0.0), 1.0)
        return (*start, up) if up else None
    a, b = ((math.radians(yaw), math.radians(pitch)) for yaw, pitch in (start, end))
    blade = flown(a, b, (SWEEP - left) / TICKS)
    return blade and reached(blade)


def ghoul(mood: str, time: float, stride: float, part: float = 0.0) -> Pose:
    """Bent forward, arms hanging, and then all at once reaching."""
    step, breath = _swing(stride, 46), math.sin(time * 2.6)
    bend, left, right = 30 + 2 * breath, Turn(pitch=-24 + step * 0.6), Turn(pitch=-24 - step * 0.6)
    if mood == "gather":
        bend, left, right = 30 + 22 * part, Turn(pitch=30 * part, roll=-30 * part), Turn(pitch=30 * part, roll=30 * part)
    elif mood == "leap":
        bend, left, right = 52 - 30 * part, Turn(pitch=-115, yaw=14), Turn(pitch=-115, yaw=-14)
    elif mood == "bay":
        left, right = Turn(pitch=-60 + 5 * breath, yaw=-12), Turn(pitch=-60 - 5 * breath, yaw=12)
    elif mood == "down":
        bend, left, right = 10, Turn(pitch=-90, roll=-30), Turn(pitch=-80, roll=30)
    lean = Turn(pitch=bend)
    # The hips stay where they are, so the legs are turned back by as much as the body is bent.
    return {"body": lean, "head": Turn(pitch=-bend * 0.8 + 3 * breath, yaw=14 * math.sin(time * 1.1), roll=8 * math.sin(time * 0.7)),
            "arm_left": left, "arm_right": right, "leg_left": Turn(pitch=-step - bend), "leg_right": Turn(pitch=step - bend)}


def bat(mood: str, time: float, part: float = 0.0, size: float = 1.0) -> Pose:
    """A small one beats its wings much faster than a large one."""
    beat = time * 15 / math.sqrt(max(size, 0.2))
    flap, tip = 34 * math.sin(beat) - 6, 26 * math.sin(beat - 1.0)
    if mood == "leap":
        flap, tip = -48 + 60 * part, -20.0
    elif mood == "gather":
        flap, tip = 34.0 + 5 * math.sin(time * 40), 22.0
    elif mood == "down":
        flap, tip = -70.0, -30.0
    return {"wing_left": Turn(roll=flap), "wing_right": Turn(roll=-flap), "tip_left": Turn(roll=tip), "tip_right": Turn(roll=-tip),
            "body": Turn(pitch=(34 * part if mood == "leap" else -8), push=(0, 0, 0 if mood == "leap" else -1.2 * math.sin(beat))), "head": Turn(pitch=6)}


def shark(mood: str, time: float, part: float = 0.0) -> Pose:
    pace = 3.0 if mood == "graze" else 6.0
    wave = [math.sin(time * pace - i * 0.9) for i in range(4)]
    gape = {"gather": 34 * part, "leap": 38 * (1 - part) + 4, "bay": 8.0, "down": 20.0}.get(mood, 3.0)
    return {"body": Turn(yaw=-5 * wave[0]), "head": Turn(yaw=5 * wave[0], pitch=-gape * 0.4), "jaw": Turn(pitch=gape), "tail": Turn(yaw=9 * wave[1]),
            "tail_1": Turn(yaw=13 * wave[2]), "tail_2": Turn(yaw=17 * wave[3]), "fin_left": Turn(roll=-16 + 4 * wave[1]), "fin_right": Turn(roll=16 - 4 * wave[1])}
