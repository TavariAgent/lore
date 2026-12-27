"""How warm the air is, and how much water it can hold.

Everything that gives off heat or takes it compares itself with this: water that was poured, steam, the fog over a lake. Warmth is
counted in quarters of a degree Celsius, in whole numbers. A place has its own warmth, from how wet it is and how high it lies. Days are
warmer than nights, most of all where it is dry, and patches of warmer and colder air some kilometres wide pass over it within minutes.
"""

from bisect import bisect_right
from functools import lru_cache
from typing import Final

import numpy as np

from .heavens import swing
from .noise import lattice
from .ring import STEPS_PER_M

M: Final = STEPS_PER_M
DEGREE: Final = 4
FREEZES: Final = 0
LAKES_KEEP_ICE: Final = 3 * DEGREE  # where it is this cold most of the time, the ice of a lake outlasts a mild spell
BOILS: Final = 100 * DEGREE

# How humid a land is, of 255, and how warm it is there at the level of the sea, in degrees.
_LANDS: Final = ((0, 37), (60, 34), (90, 28), (125, 18), (165, 14), (200, 26), (255, 28))
_LAPSE: Final = 72  # quarters of a degree colder for each kilometre up
_COLDEST: Final = -60 * DEGREE
_DAILY_DRY, _DAILY_WET = 11 * DEGREE, 4 * DEGREE  # how much warmer the afternoon is than usual, and the end of the night colder
_PATCH: Final = 6000 * M
_SPELL: Final = 8 * 240  # beats a patch of weather takes to become another
SWING: Final = 7 * DEGREE  # the most it makes a place warmer or colder

# What a cubic metre of still air takes up, in grams, every ten degrees from -40. Warm air holds far more: that is why breath shows in winter.
_HOLDS: Final = (0.12, 0.34, 0.9, 2.1, 4.8, 9.4, 17.3, 30.4, 51, 83, 130, 198, 293, 423, 598)
GRAIN: Final = 1024  # units of vapour in one unit of water: about half a gram


POLAR: Final = -34 * DEGREE  # how warm it is at a pole, on average


def mean(clime: int, z: int) -> int:
    """How warm a place is on average. `clime` is how humid it is, and 256 times how much of a pole: see `Ground.clime`."""
    polar, humidity = divmod(clime, 256)
    n = min(bisect_right(_LANDS, humidity, key=lambda each: each[0]), len(_LANDS) - 1)
    (low, cold), (high, warm) = _LANDS[n - 1], _LANDS[n]
    level = DEGREE * cold + DEGREE * (warm - cold) * (humidity - low) // (high - low)
    level = (level * (31 - polar) + POLAR * polar) // 31
    return max(level - max(z, 0) * _LAPSE // (1000 * M), _COLDEST)


@lru_cache(maxsize=4096)
def _luck(seed: int, i: int, j: int, spell: int) -> int:
    """Of a patch of weather: -SWING to SWING."""
    return int(lattice(seed, 97 + spell % 1009, np.array([i]), np.array([j]))[0] >> np.uint64(40)) % (2 * SWING + 1) - SWING


def weather(seed: int, x: int, y: int, beat: int) -> int:
    """How much warmer than usual it is here now."""
    i, u = divmod(x, _PATCH)
    j, v = divmod(y, _PATCH)
    spell, w = divmod(beat, _SPELL)
    total = 0
    for a, b, c in ((a, b, c) for a in (0, 1) for b in (0, 1) for c in (0, 1)):
        share = (u if a else _PATCH - u) * (v if b else _PATCH - v) // (_PATCH >> 10) * (w if c else _SPELL - w) // _SPELL
        total += _luck(seed, i + a, j + b, spell + c) * share
    return total // (_PATCH << 10)


def warmth(seed: int, clime: int, x: int, y: int, z: int, beat: int) -> int:
    daily = _DAILY_DRY - (_DAILY_DRY - _DAILY_WET) * min(clime & 255, 150) // 150
    return max(mean(clime, z) + weather(seed, x, y, beat) + (swing(beat, x, y) * daily >> 8), _COLDEST)


def holds(warm: int) -> int:
    """How much vapour a cubic metre of air this warm takes up, in units, before the rest of it shows. About half of what it could: it is never dry."""
    at = min(max(warm + 40 * DEGREE, 0), 10 * DEGREE * (len(_HOLDS) - 1) - 1)
    n, part = divmod(at, 10 * DEGREE)
    return max(round((_HOLDS[n] + (_HOLDS[n + 1] - _HOLDS[n]) * part / (10 * DEGREE)) * 1.05), 1)
