"""Impacts: energy in, a hole out.

Breaking a cubic metre costs a fixed energy, more for rock than for soil. An impact
spends all it has on the half ball in front of it, so its size is not chosen, it is
paid for. Twice the radius costs eight times the energy. A pickaxe, a bomb and a spell
all go through here; they differ only in where their energy came from.
"""

from typing import Final

from .cells import Removal
from .field import SOIL
from .ring import STEPS_PER_M

# Joules to loosen one cubic metre.
SOIL_STRENGTH: Final = 400_000
ROCK_STRENGTH: Final = 3_000_000

LARGEST: Final = 200 * STEPS_PER_M


def _cost(radius: int, depth: int) -> int:
    """Joules to clear half a ball that starts `depth` steps under the surface."""
    whole = 2 * radius**3  # times pi/3, in cubic steps
    # The part of it below the soil is a cap of this height.
    cap = min(max(radius - max(SOIL - depth, 0), 0), radius)
    rock = cap * cap * (3 * radius - cap)
    joules = (whole - rock) * SOIL_STRENGTH + rock * ROCK_STRENGTH
    return joules * 355 // (113 * 3 * STEPS_PER_M**3)


def crater(x: int, y: int, z: int, depth: int, joules: int) -> Removal | None:
    """The removal an impact pays for, or nothing if it is too weak to dent the ground."""
    low, high = 0, LARGEST
    while low < high:
        middle = (low + high + 1) // 2
        if _cost(middle, depth) <= joules:
            low = middle
        else:
            high = middle - 1
    if low < STEPS_PER_M // 2:
        return None
    return Removal(x, y, z, low)
