"""How fluid moves: whole numbers in cells of half a metre, in three dimensions.

A full cell holds `FULL`. Each step it falls, then it levels out with its neighbours, two cells at a time. Whatever
leaves one cell arrives in another in the same breath, so nothing is ever made or lost by moving. Because cells are taken
in pairs that never overlap, every pair can be worked out at once, on as many cores as there are, and the answer is the
same: `step` in NumPy and the kernels in `flow_warp.py` agree to the last unit.

Fluid in a cell is of one kind, and flows only to where there is none or more of its own.

It carries its heat along, in whole numbers too: whatever share of a cell's mass moves takes the same share of its heat, and what does
not divide stays behind. So heat is never made or lost by moving either. What takes it away is in fluids.py.
"""

from typing import Final, Protocol

import numpy as np
import numpy.typing as npt

type Mass = npt.NDArray[np.int32]  # [x, y, z]
type Heat = npt.NDArray[np.int32]
type Kinds = npt.NDArray[np.uint8]
type Walls = npt.NDArray[np.bool_]

FULL: Final = 256
HOT: Final = 64  # heat in one unit of fresh magma
NONE, WATER, MAGMA, SAP = range(4)
THICK: Final = (1, 1, 3, 3)  # by kind: out of every so many steps it flows sideways in one
CREEP: Final = (6, 6, 56, 28)  # by kind: how much more there has to be than next door before it spreads. Magma heaps up


class Stepper(Protocol):
    def __call__(self, mass: Mass, heat: Heat, kind: Kinds, wall: Walls, beat: int) -> None: ...


def _give(mass: Mass, heat: Heat, kind: Kinds, a: tuple[slice | int, ...], b: tuple[slice | int, ...], much: npt.NDArray[np.int32]) -> None:
    """Move so much from the cells of `a` to those of `b`. Below nothing is the other way."""
    if heat.any():
        there, back = np.maximum(much, 0), np.maximum(-much, 0)
        warm = heat[a] * there // np.maximum(mass[a], 1) - heat[b] * back // np.maximum(mass[b], 1)
        heat[a] -= warm
        heat[b] += warm
    mass[a] -= much
    mass[b] += much
    kind_a, kind_b = kind[a], kind[b]
    kind[b] = np.where((much > 0) & (kind_b == NONE), kind_a, kind_b)
    kind[a] = np.where((much < 0) & (kind_a == NONE), kind_b, kind_a)


def step(mass: Mass, heat: Heat, kind: Kinds, wall: Walls, beat: int) -> None:
    """One step, in place."""
    deep = mass.shape[2]
    for z in range(1, deep):  # from the floor up, so that a column falls as one
        here = mass[:, :, z]
        if not here.any():
            continue
        under = kind[:, :, z - 1]
        may = ~wall[:, :, z - 1] & ((under == NONE) | (under == kind[:, :, z]))
        _give(mass, heat, kind, (slice(None), slice(None), z), (slice(None), slice(None), z - 1),
              np.where(may, np.minimum(here, FULL - mass[:, :, z - 1]), 0).astype(np.int32))
    kind[mass == 0] = NONE
    held = np.ones_like(wall)  # what has a floor, or its own kind filling the cell below
    held[:, :, 1:] = wall[:, :, :-1] | (mass[:, :, :-1] >= FULL) | ((kind[:, :, :-1] != NONE) & (kind[:, :, :-1] != kind[:, :, 1:]))
    for axis in (0, 1) if beat & 1 else (1, 0):
        for odd in (beat >> 1 & 1, 1 - (beat >> 1 & 1)):
            many = (mass.shape[axis] - odd) // 2 * 2
            first, second = slice(odd, odd + many, 2), slice(odd + 1, odd + many + 1, 2)
            a: tuple[slice | int, ...] = (first, slice(None), slice(None)) if axis == 0 else (slice(None), first, slice(None))
            b: tuple[slice | int, ...] = (second, slice(None), slice(None)) if axis == 0 else (slice(None), second, slice(None))
            differ = mass[a] - mass[b]
            source = np.where(differ > 0, kind[a], kind[b])
            may = ~wall[a] & ~wall[b] & ((kind[a] == kind[b]) | (kind[a] == NONE) | (kind[b] == NONE)) & np.where(differ > 0, held[a], held[b])
            may &= (np.abs(differ) >= np.array(CREEP, dtype=np.int32)[source]) & (beat % np.array(THICK, dtype=np.int32)[source] == 0)
            half = np.sign(differ) * (np.abs(differ) // 2)
            _give(mass, heat, kind, a, b, np.where(may, half, 0).astype(np.int32))
    kind[mass == 0] = NONE
