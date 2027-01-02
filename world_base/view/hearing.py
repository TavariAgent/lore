"""Where a sound comes from: how loud it still is from there, how dull, how late, and which speakers it comes out of.

Nothing here makes a sound. `sound.py` and `site/sound.js` do, with what this says.
"""

import math
from dataclasses import dataclass
from typing import Final

HEARD: Final = 45.0  # metres until there is nothing left to hear, for all that has no number of its own
CARRIES: Final[dict[str, float]] = {  # and for those that have. The server tells of bursts up to 384 m off, and of creatures up to 120 m
    "swing": 25.0, "stab": 25.0, "wield": 20.0, "grass": 20.0, "stone": 30.0, "land": 30.0, "jump": 20.0,
    "burst": 60.0, "emerge": 70.0, "alert": 60.0, "throw": 70.0, "countered": 90.0, "blocked": 110.0,
    "rumble": 300.0, "overflow": 380.0, "explode": 380.0, "blast": 380.0, "thunder": 12_000.0}
DEEP: Final = frozenset({"rumble", "overflow", "explode", "blast", "thunder"})  # the deep speaker, the .1, has a share of these
SOUND_M: Final = 343.0  # metres in a second
CLEAR_M: Final = 15.0  # nearer than this, air takes nothing away

LEFT, RIGHT, MIDDLE, BOOM = range(4)  # the first four are the same in 5.1 and 7.1
ROUND: Final[dict[int, tuple[tuple[int, float], ...]]] = {  # by how many speakers: which, and how far to the right it stands, in the order one meets them
    6: ((4, -110.0), (LEFT, -30.0), (MIDDLE, 0.0), (RIGHT, 30.0), (5, 110.0)),
    8: ((4, -150.0), (6, -90.0), (LEFT, -30.0), (MIDDLE, 0.0), (RIGHT, 30.0), (7, 90.0), (5, 150.0))}


@dataclass(slots=True, frozen=True)
class Place:
    """Somewhere, as it is for who listens."""
    far: float  # metres
    turn: float  # radians to the right of where one looks
    plain: float  # how clearly it is on one side: 1 level with us, 0 right above, or in our own hands


def place(east: float, north: float, up: float, yaw: float) -> Place:
    """From where it is, in metres from us, and the way we face."""
    level = math.hypot(east, north)
    far = math.hypot(level, up)
    return Place(far, math.atan2(east, north) - yaw, level / max(far, 2.0))


def near(name: str, far: float) -> float:
    """How much of its loudness is left. Each fades in the same way, over a way of its own."""
    part = far / CARRIES.get(name, HEARD)
    return (1 - part) / (1 + 8 * part) if part < 1 else 0.0


def dull(far: float) -> float:
    """Above how many waves a second air has taken most away. 0: nothing."""
    return 20_000 / (1 + far / 40) if far > CLEAR_M else 0.0


def late(far: float) -> float:
    """Seconds until it is here."""
    return far / SOUND_M


def gains(at: Place | None, ways: int) -> list[float]:
    """How loud in each speaker. However many there are, it is as loud altogether. Without a place it is in our own head: in front, on both sides."""
    if at is None:
        return [1.0, 1.0] + [0.0] * (ways - 2)
    if ways == 2:
        aside = math.sin(at.turn) * at.plain * 0.8  # never in one ear alone
        return [math.sqrt(1 - aside), math.sqrt(1 + aside)]
    ring = ROUND[ways]
    power = [0.0] * ways
    for which, _ in ring:
        power[which] = (1 - at.plain) / len(ring)
    turn = math.degrees(at.turn)
    for (one, here), (other, there) in zip(ring, (*ring[1:], ring[0]), strict=True):
        wide, past = (there - here) % 360, (turn - here) % 360
        if past < wide:  # between these two
            part = math.sin(past / wide * math.pi / 2) ** 2
            power[one] += at.plain * (1 - part)
            power[other] += at.plain * part
            break
    return [math.sqrt(2 * each) for each in power]
