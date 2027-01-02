"""Forests where it is always spring, autumn or winter. There is no year that turns: each of them is a place.

A lattice is laid over the land, 8 km from one point to the next, and each point is of a season or of none. Between points they fade into each other,
and smaller luck frays the edge. Nothing of it is kept or sent: the screen works it out from the same hash, so `SEASONS` in view/shaders.py says the
same in its own language, and a test compares the two. Deserts, savannas and jungles have none, and neither have the poles.
"""

from functools import lru_cache
from typing import Final

import numpy as np
import numpy.typing as npt

from .ring import FACE_QUADS, I64, QUAD_BITS
from .terrain import DRY, FROZEN, WET

type Shares = npt.NDArray[np.float64]

SPRING, AUTUMN, WINTER = range(3)
NAMES: Final = ("Spring Forest", "Autumn Forest", "Winter Forest")
WIDE: Final = 2048  # quads from one point to the next
LUCK: Final = (28, 78, 112)  # of 256: below the first it is spring, then autumn, then winter, and the rest has none
FINE_BITS: Final = 16  # whoever asks for one spot gets what it is in the middle of its 64 m
CHILL: Final = 11  # how much of a pole a winter is, of 31: enough for snow on most days
_LAID: Final = 5010146  # any number would do. With this one every start of world 2026 stays in the open, and an autumn is 5 km from the first
_BITS: Final = 0xFFFFFFFF


def salt(seed: int) -> int:
    """What the seed does to the hash, in 31 bits, so that the card can take it as a whole number."""
    return (seed * 0x9E3779B1 ^ _LAID) & 0x7FFFFFFF


def _hash(x: I64, y: I64, more: int) -> npt.NDArray[np.uint64]:
    """`hash` of view/shaders.py: 32 bits."""
    a, b = ((each + more & _BITS).astype(np.uint64) for each in (x, y))
    h: npt.NDArray[np.uint64] = np.bitwise_and(a * np.uint64(0x9E3779B1) ^ b * np.uint64(0x85EBCA77), np.uint64(_BITS))
    for down, times in ((15, 0x2C1B3C6D), (12, 0x297A2D39)):
        h = np.bitwise_and((h ^ h >> np.uint64(down)) * np.uint64(times), np.uint64(_BITS))
    out: npt.NDArray[np.uint64] = h ^ h >> np.uint64(15)
    return out


def _corners(x: I64, y: I64, size: int, more: int) -> list[tuple[npt.NDArray[np.uint64], Shares]]:
    """The four points round each spot: their luck, and how much each counts there."""
    i, j = x // size, y // size
    u, v = ((each % size + 0.5) / size for each in (x, y))
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    return [(_hash(i + a, j + b, more), (u if a else 1 - u) * (v if b else 1 - v)) for a in (0, 1) for b in (0, 1)]


def _step(low: float, high: float, at: Shares) -> Shares:
    part = np.clip((at - low) / (high - low), 0, 1)
    return np.asarray(part * part * (3 - 2 * part))


def shares(seed: int, x: I64, y: I64, humidity: I64) -> Shares:
    """How much spring, autumn and winter each quad has, of 1. `humidity` is of ONE, as in `Land`."""
    x = x % (2 * FACE_QUADS)  # along its own face, as the screen counts
    more = salt(seed)
    frayed = np.zeros(x.shape)
    for size, much in ((WIDE // 4, 0.5), (WIDE // 32, 0.14)):
        frayed += much * (sum((luck >> np.uint64(8)) / 16777215.0 * part for luck, part in _corners(x, y, size, more + size)) - 0.5)
    out = np.zeros((*x.shape, 3))
    for luck, part in _corners(x, y, WIDE, more):
        roll = (luck >> np.uint64(24)).astype(np.int64)
        for which, (low, high) in enumerate(zip((0, *LUCK), LUCK, strict=False)):
            out[..., which] += np.where((roll >= low) & (roll < high), part, 0)
    wet = humidity / 65536
    edge = np.minimum(np.minimum(x, FACE_QUADS - 1 - x), np.minimum(y, FACE_QUADS - 1 - y))
    bears = _step(DRY / 65536 - 0.04, DRY / 65536 + 0.02, wet) * (1 - _step(WET / 65536 - 0.02, WET / 65536 + 0.04, wet)) * _step(0, WIDE / 4, edge.astype(np.float64))
    out = _step(0.42, 0.58, out + frayed[..., None])
    return np.asarray(out / np.maximum(out.sum(axis=-1, keepdims=True), 1) * bears[..., None])  # where two meet they share it


@lru_cache(maxsize=1 << 15)
def _spot(seed: int, i: int, j: int, humid: int) -> tuple[int, int]:
    middle = 1 << FINE_BITS - QUAD_BITS - 1
    x, y = ((np.array([each]) << FINE_BITS - QUAD_BITS) + middle for each in (i, j))
    each = shares(seed, x, y, np.array([humid << 8]))[0]
    which = int(each.argmax())
    return which, round(float(each[which]) * 256)


def season(seed: int, x: int, y: int, climate: int) -> tuple[int, int]:
    """Which season a spot is most of, in steps, and how much of 256. `climate` as biomes.py packs it."""
    if climate >> 26 >= FROZEN // 2:
        return SPRING, 0
    return _spot(seed, x >> FINE_BITS, y >> FINE_BITS, climate & 0xFF)
