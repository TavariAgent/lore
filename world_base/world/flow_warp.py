"""The same step as flow.py, as Warp kernels: on the graphics card if there is one, else on all cores.

It pays for itself once a lot of fluid is about, or where a card stands idle beside the server. For a few pools NumPy is
quicker, since nothing has to be carried to the card and back.
"""

# mypy: disable-error-code="valid-type,no-untyped-def,untyped-decorator"
# pyright: basic, reportInvalidTypeForm=false

from typing import Any

import numpy as np

from .flow import CREEP, FULL, THICK, Heat, Kinds, Mass, Walls

wp: Any = __import__("warp")
_THICK_2 = THICK[2]
_CREEP_1, _CREEP_2, _CREEP_3 = CREEP[1:]


@wp.kernel
def _fall(mass: wp.array3d(dtype=wp.int32), heat: wp.array3d(dtype=wp.int32), kind: wp.array3d(dtype=wp.uint8), wall: wp.array3d(dtype=wp.uint8),
          z: int):
    i, j = wp.tid()
    here = mass[i, j, z]
    if here > 0 and wall[i, j, z - 1] == wp.uint8(0):
        under = kind[i, j, z - 1]
        if under == wp.uint8(0) or under == kind[i, j, z]:
            much = wp.min(here, FULL - mass[i, j, z - 1])
            if much > 0:
                warm = heat[i, j, z] * much / here
                heat[i, j, z] = heat[i, j, z] - warm
                heat[i, j, z - 1] = heat[i, j, z - 1] + warm
                mass[i, j, z] = here - much
                mass[i, j, z - 1] = mass[i, j, z - 1] + much
                kind[i, j, z - 1] = kind[i, j, z]


@wp.kernel
def _hold(mass: wp.array3d(dtype=wp.int32), kind: wp.array3d(dtype=wp.uint8), wall: wp.array3d(dtype=wp.uint8),
          held: wp.array3d(dtype=wp.uint8)):
    i, j, k = wp.tid()
    if mass[i, j, k] == 0:
        kind[i, j, k] = wp.uint8(0)
    up = wp.uint8(0)
    if k == 0:
        up = wp.uint8(1)
    elif wall[i, j, k - 1] != wp.uint8(0) or mass[i, j, k - 1] >= FULL:
        up = wp.uint8(1)
    elif mass[i, j, k - 1] > 0 and mass[i, j, k] > 0 and kind[i, j, k - 1] != kind[i, j, k]:
        up = wp.uint8(1)
    elif mass[i, j, k - 1] > 0 and mass[i, j, k] == 0:
        up = wp.uint8(1)
    held[i, j, k] = up


@wp.kernel
def _level(mass: wp.array3d(dtype=wp.int32), heat: wp.array3d(dtype=wp.int32), kind: wp.array3d(dtype=wp.uint8),
           wall: wp.array3d(dtype=wp.uint8), held: wp.array3d(dtype=wp.uint8), axis: int, odd: int, beat: int):
    n, m, k = wp.tid()
    i, j, p, q = odd + 2 * n, m, odd + 2 * n + 1, m
    if axis == 1:
        i, j, p, q = m, odd + 2 * n, m, odd + 2 * n + 1
    differ = mass[i, j, k] - mass[p, q, k]
    if wall[i, j, k] != wp.uint8(0) or wall[p, q, k] != wp.uint8(0):
        return
    a, b = kind[i, j, k], kind[p, q, k]
    if a != b and a != wp.uint8(0) and b != wp.uint8(0):
        return
    source = wp.where(differ > 0, a, b)
    least = wp.where(source == wp.uint8(2), _CREEP_2, wp.where(source == wp.uint8(3), _CREEP_3, _CREEP_1))
    if wp.abs(differ) < least:
        return
    up = wp.where(differ > 0, held[i, j, k], held[p, q, k])
    if up == wp.uint8(0) or (source >= wp.uint8(2) and beat % _THICK_2 != 0):
        return
    much = wp.abs(differ) / 2
    warm = heat[i, j, k] * much / wp.max(mass[i, j, k], 1)
    if differ < 0:
        warm = -(heat[p, q, k] * much / wp.max(mass[p, q, k], 1))
        much = -much
    heat[i, j, k] = heat[i, j, k] - warm
    heat[p, q, k] = heat[p, q, k] + warm
    mass[i, j, k] = mass[i, j, k] - much
    mass[p, q, k] = mass[p, q, k] + much
    if a == wp.uint8(0):
        kind[i, j, k] = b
    if b == wp.uint8(0):
        kind[p, q, k] = a


@wp.kernel
def _tidy(mass: wp.array3d(dtype=wp.int32), kind: wp.array3d(dtype=wp.uint8)):
    i, j, k = wp.tid()
    if mass[i, j, k] == 0:
        kind[i, j, k] = wp.uint8(0)


def step(mass: Mass, heat: Heat, kind: Kinds, wall: Walls, beat: int) -> None:
    """One step, in place, wherever Warp likes best to do it."""
    wide, long, deep = mass.shape
    m, h, k = wp.array(mass, dtype=wp.int32), wp.array(heat, dtype=wp.int32), wp.array(kind, dtype=wp.uint8)
    w, held = wp.array(wall.astype(np.uint8), dtype=wp.uint8), wp.zeros(mass.shape, dtype=wp.uint8)
    for z in range(1, deep):
        wp.launch(_fall, dim=(wide, long), inputs=[m, h, k, w, z])
    wp.launch(_hold, dim=mass.shape, inputs=[m, k, w, held])
    for axis in (0, 1) if beat & 1 else (1, 0):
        for odd in (beat >> 1 & 1, 1 - (beat >> 1 & 1)):
            pairs, across = (mass.shape[axis] - odd) // 2, mass.shape[1 - axis]
            wp.launch(_level, dim=(pairs, across, deep), inputs=[m, h, k, w, held, axis, odd, beat])
    wp.launch(_tidy, dim=mass.shape, inputs=[m, k])
    mass[:], heat[:], kind[:] = m.numpy(), h.numpy(), k.numpy()
