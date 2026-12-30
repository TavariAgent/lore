"""What time it is, and where the sun, the two moons and the stars stand.

The beat of the server is the only clock there is. A world keeps its own count of them from the day it was made, and everyone who plays
in it hears it, so nothing about the sky ever has to be sent: it is the same sum everywhere.

The planet turns once in a `DAY`. It is noon where the sun is highest, and on the far side it is midnight, so friends who began
at different places may see different skies.
"""

import math
from functools import lru_cache
from typing import Final, NamedTuple

from .planet import frame_at, latitude_longitude

type Way = tuple[float, float, float]  # by the grain of the land: east, north, up

DAY: Final = 1800 * 16  # beats: half an hour of real time
MORNING: Final = 0.33  # the hour a new world begins, of a day from midnight to midnight
_LONGER: Final = 0.10  # how much higher the sun goes than a ball would have it, so that days are longer than nights
_FAR_NORTH: Final = 46.0  # and how far from the middle its path tilts at most: nowhere is it always dusk


class Moon(NamedTuple):
    name: str
    month: float  # days from full to full
    begins: float  # where in its month it is when a world begins. 0.5 is full
    tilt: float  # how far its path lies from the sun's, in radians
    wide: float  # half as wide as it looks, in radians
    light: float  # how much it gives when it is full, of what the sun does
    hue: tuple[float, float, float]


# One is large and slow, the other small and quick. Now and then both are dark, and the night belongs to the stars.
MOONS: Final = (Moon("the Old Moon", 9.0, 0.42, 0.10, 0.034, 0.20, (0.80, 0.88, 1.0)),
                Moon("the Ember Moon", 5.0, 0.80, -0.22, 0.018, 0.10, (1.0, 0.74, 0.52)))


@lru_cache(maxsize=512)
def _place(across: int, along: int) -> tuple[float, float]:
    """How far round the planet a place is, of 1, and how far north, in radians. The same for a few kilometres."""
    north, east = latitude_longitude(across << 22, along << 22)
    return east / 360, math.radians(max(-_FAR_NORTH, min(north, _FAR_NORTH)))


def hour(beat: int, x: int, y: int) -> float:
    """What time it is at a place: 0 at midnight, a half at noon."""
    return (beat % DAY / DAY + _place(x >> 22, y >> 22)[0]) % 1.0


def nights(beat: int, x: int, y: int) -> tuple[int, float]:
    """How many nights there have been at a place, and how far it is from the last noon to the next: 0.5 is midnight."""
    whole, part = divmod(beat / DAY + _place(x >> 22, y >> 22)[0] + 0.5, 1.0)
    return int(whole), part


def until(beat: int, x: int, y: int, wanted: float) -> int:
    """Beats from now until it is that hour at a place."""
    return round((wanted - hour(beat, x, y)) % 1.0 * DAY)


def clock(part: float) -> str:
    """As one would say it."""
    minutes = round(part * 24 * 60) % (24 * 60)
    return f"{minutes // 60}:{minutes % 60:02d}"


def _overhead(turn: float, north: float, tilt: float = 0.0) -> Way:
    """Where something stands that is highest when `turn` is 0: east, true north and up."""
    lean = north - tilt
    way = -math.sin(turn), -math.sin(lean) * math.cos(turn), math.cos(lean) * math.cos(turn) + _LONGER
    long = math.hypot(*way)
    return way[0] / long, way[1] / long, way[2] / long


def _by_the_grain(way: Way, x: int, y: int) -> Way:
    """From true north to the grain of the land, which on this planet is not the same."""
    _, east, north = frame_at(x, y)
    off = math.atan2(east[2], north[2])
    c, s = math.cos(off), math.sin(off)
    return way[0] * c + way[1] * s, way[1] * c - way[0] * s, way[2]


def sun(beat: int, x: int, y: int) -> Way:
    """Toward the sun."""
    turn = (hour(beat, x, y) - 0.5) * math.tau
    return _by_the_grain(_overhead(turn, _place(x >> 22, y >> 22)[1]), x, y)


def phase(moon: Moon, beat: int) -> float:
    """0 when it is dark, a half when it is full."""
    return (moon.begins + beat / DAY / moon.month) % 1.0


def moon_at(moon: Moon, beat: int, x: int, y: int) -> Way:
    """Toward it. It falls behind the sun a little every day, until the sun comes round to it again."""
    turn = (hour(beat, x, y) - 0.5 - phase(moon, beat)) * math.tau
    return _by_the_grain(_overhead(turn, _place(x >> 22, y >> 22)[1], moon.tilt), x, y)


def full(moon: Moon, beat: int) -> float:
    """How much of its face is lit."""
    return 0.5 - 0.5 * math.cos(phase(moon, beat) * math.tau)


def stars(beat: int, x: int, y: int) -> tuple[Way, Way, Way]:
    """The three axes the stars hang by, the last through the pole they turn round."""
    turn, north = (hour(beat, x, y) + beat // DAY / 40) * math.tau, _place(x >> 22, y >> 22)[1]
    c, s = math.cos(turn), math.sin(turn)
    out, pole = (0.0, -math.sin(north), math.cos(north)), (0.0, math.cos(north), math.sin(north))
    one, two = (c, out[1] * s, out[2] * s), (-s, out[1] * c, out[2] * c)
    return _by_the_grain(one, x, y), _by_the_grain(two, x, y), _by_the_grain(pole, x, y)


def swing(beat: int, x: int, y: int) -> int:
    """How much warmer than usual the hour makes it, of 256 either way. It is warmest in the afternoon."""
    return round(256 * math.cos((hour(beat, x, y) - 0.60) * math.tau))
