"""Integer noise. No floats, no tables: every machine gets the same land.

Positions are in steps. Values are 16.16 fixed point, so ONE means 1.0. Cell sizes are
in quads. Every layer runs on for ever in all directions; terrain.py joins the faces.
"""

from collections.abc import Callable
from typing import Final

import numpy as np
import numpy.typing as npt

from . import kernels
from .kernels import FAR, KM, KX, KY, NEAR
from .ring import I64, QUAD_BITS

type U64 = npt.NDArray[np.uint64]

ONE: Final = kernels.ONE
_MASK: Final = (1 << 64) - 1


def times(a: I64, b: I64 | int) -> I64:
    """Fixed-point product."""
    return (a * b) >> 16


def clamp01(value: I64) -> I64:
    out: I64 = np.clip(value, 0, ONE)
    return out


def ramp(value: I64, start: int, end: int) -> I64:
    """0 at start, ONE at end, eased at both ends. Start may be the larger."""
    t = clamp01((value - start) * ONE // (end - start))
    return times(times(t, t), 3 * ONE - 2 * t)


def exp2(value: I64) -> I64:
    """Two to the power of a fixed-point value from 0 up. Within 0.3%."""
    whole, part = value >> 16, value & 0xFFFF
    curve = ONE + times(part, 43033 + times(part, 22503))  # 1 + 0.6566 t + 0.3434 t^2
    out: I64 = np.left_shift(curve, whole)
    return out


def smooth(t: I64) -> I64:
    """6t^5 - 15t^4 + 10t^3: no crease in the slope where cells meet."""
    cube = times(times(t, t), t)
    return times(cube, times(t, 6 * t - 15 * ONE) + 10 * ONE)


def sine(turn: I64) -> I64:
    """Sine of a fraction of a turn. Bhaskara's ratio, within 0.2% of the real one."""
    t = (turn & 0x7FFF) << 1
    arch = times(t, ONE - t)
    value = 16 * arch * ONE // (5 * ONE - 4 * arch)
    return np.where(turn & 0x8000, -value, value)


def key_of(seed: int, salt: int) -> np.uint64:
    return np.uint64(((seed * 0x94D049BB133111EB) ^ (salt * 0xD6E8FEB86659FD93)) & _MASK)


def _laid(rule: Callable[..., None], rows: int, seed: int, salt: int, x: I64, y: I64, quads: int) -> I64:
    """One of the compiled noises, for arrays of any shape. All of them are handed over as the one kind that it is compiled for."""
    flat = [each if each.flags.writeable else each.copy() for each in (np.ascontiguousarray(at, dtype=np.int64).reshape(-1) for at in np.broadcast_arrays(x, y))]
    out = np.empty((rows, flat[0].size), dtype=np.int64)
    rule(key_of(seed, salt), *flat, quads, out)
    return out.reshape(rows, *np.broadcast_shapes(x.shape, y.shape))


def lattice(seed: int, salt: int, ix: I64, iy: I64) -> U64:
    """64 random bits for a lattice point."""
    key = key_of(seed, salt)
    h = (ix.astype(np.uint64) * KX) ^ (iy.astype(np.uint64) * KY) ^ key
    h = (h ^ (h >> FAR)) * KM
    h = (h ^ (h >> NEAR)) * KX
    bits: U64 = h ^ (h >> FAR)
    return bits


def _cell(p: I64, quads: int) -> tuple[I64, I64, I64]:
    """Cell, the next one, and how far across (16.16)."""
    size = quads << QUAD_BITS
    cell = p // size
    return cell, cell + 1, ((p - cell * size) << 16) // size


def perlin(seed: int, salt: int, x: I64, y: I64, quads: int) -> I64:
    """Gradient noise, roughly -ONE to ONE."""
    return _gradients(seed, salt, x, y, quads, 1)[0]


def perlins(seed: int, salt: int, x: I64, y: I64, quads: int) -> tuple[I64, I64]:
    """Two of them at once, out of the same hashes, for little more than the price of one."""
    one, two = _gradients(seed, salt, x, y, quads, 2)
    return one, two


def _gradients(seed: int, salt: int, x: I64, y: I64, quads: int, many: int) -> list[I64]:
    if kernels.on[0]:
        return list(_laid(kernels.gradients, many, seed, salt, x, y, quads))
    x0, x1, u = _cell(x, quads)
    y0, y1, v = _cell(y, quads)
    fu, fv = smooth(u), smooth(v)
    a, b, c, d = (lattice(seed, salt, ix, iy).view(np.int64) for ix, iy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)))

    def corner(h: I64, dx: I64, dy: I64) -> I64:
        gx: I64 = (h & 1023) - 512
        gy: I64 = ((h >> 10) & 1023) - 512
        dot: I64 = gx * dx + gy * dy
        return dot >> 9

    found: list[I64] = []
    for n in range(0, 20 * many, 20):
        west, north = corner(a >> n, u, v), corner(c >> n, u, v - ONE)
        low = west + times(corner(b >> n, u - ONE, v) - west, fu)
        found.append(low + times(north + times(corner(d >> n, u - ONE, v - ONE) - north, fu) - low, fv))
    return found


def simplex(seed: int, salt: int, x: I64, y: I64, quads: int) -> I64:
    """Simplex noise, roughly -ONE to ONE: three corners of a triangle, not four of a square.

    The usual skew is irrational. Here every other row of points is shifted half a cell
    instead: the same triangles, exact in integers.
    """
    if kernels.on[0]:
        out: I64 = _laid(kernels.triangles, 1, seed, salt, x, y, quads)[0]
        return out
    row, row_up, v = _cell(y, quads)
    odd = row & 1
    size = quads << QUAD_BITS
    # Slide so the lower row's points sit on whole numbers, then shear the strip.
    slid = x - odd * (size // 2)
    across = ((slid % size) << 16) // size
    lean = across - (v >> 1)
    step = lean >> 16  # -1 or 0
    cell = slid // size + step
    f = lean - (step << 16)
    upper = f + v >= ONE

    def corner(ix: I64, iy: I64, dx: I64, dy: I64) -> I64:
        h: I64 = lattice(seed, salt, ix, iy).view(np.int64)
        gx: I64 = (h & 1023) - 512
        gy: I64 = ((h >> 10) & 1023) - 512
        near: I64 = np.maximum(3 * ONE // 4 - ((dx * dx + dy * dy) >> 16), 0)
        near = times(near, near)
        slope: I64 = (gx * dx + gy * dy) >> 9
        return times(times(near, near), slope)

    # Lower row: points at 0, 1. Upper row: points at 0.5, 1.5, named one on if odd.
    dx = f + (v >> 1)  # distance east of the lower-left point
    first = np.where(upper, cell + 1, cell)
    total = corner(first, row, np.where(upper, dx - ONE, dx), v)
    total += corner(cell + odd, row_up, dx - ONE // 2, v - ONE)
    third_x = np.where(upper, dx - 3 * ONE // 2, dx - ONE)
    third_y = np.where(upper, v - ONE, v)
    total += corner(cell + 1 + np.where(upper, odd, 0), np.where(upper, row_up, row), third_x, third_y)
    return total * 13


def scatter(seed: int, salt: int, x: I64, y: I64, quads: int) -> tuple[I64, I64]:
    """Scattered points, each spreading two values from its own hash: (raise, bite).

    One point per cell, thrown up to a quarter cell off centre, reaching three
    quarters of a cell. So the four nearest cells are always enough.
    """
    if kernels.on[0]:
        lift, bite = _laid(kernels.points, 2, seed, salt, x, y, quads)
        return lift, bite
    size = quads << QUAD_BITS
    # Shift half a cell, so we sit between the centres of cells -1 and 0.
    sx, sy = x + size // 2, y + size // 2
    cx, cy = sx // size, sy // size
    u, v = ((sx - cx * size) << 16) // size, ((sy - cy * size) << 16) // size
    lift, bite = np.zeros_like(x), np.zeros_like(x)
    for ox in (-1, 0):
        for oy in (-1, 0):
            h = lattice(seed, salt, cx + ox, cy + oy).view(np.int64)
            dx = u - (ox + 1) * ONE - ((h & 0x7FFF) - 0x4000)
            dy = v - (oy + 1) * ONE - (((h >> 15) & 0x7FFF) - 0x4000)
            near = np.maximum(ONE - times(dx * dx + dy * dy >> 16, 16 * ONE // 9), 0)
            near = times(near, near)
            lift += times(near, (h >> 30) & 0xFFFF)
            bite += times(near, (h >> 46) & 0xFFFF)
    return lift, bite
