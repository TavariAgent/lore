"""The dearest sums of the land as compiled loops, where Numba is installed.

They say the very same as the NumPy they stand in for, to the last bit, for people walk on what comes out of it and everybody has to
have the same rock. So nothing here may be reordered for speed: no `fastmath`. In a browser, or without Numba, the NumPy does it all.

Compiled, a loop goes straight from a tile to its cells. NumPy needs a large array for each step between, and while the system hands
out memory for those, threads wait for each other.
"""

# mypy: disable-error-code="untyped-decorator,no-any-return"
# pyright: basic

import sys
from collections.abc import Callable
from threading import Thread
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from .noise import hash_numbers, key_of
from .ring import I64, QUAD_BITS, STEPS_PER_M

type Bools = npt.NDArray[np.bool_]
type F64 = npt.NDArray[np.float64]

M: Final = STEPS_PER_M
QUAD: Final = 1 << QUAD_BITS
KX, KY, KM, FAR, NEAR = hash_numbers()

numba: Any = None
if sys.platform != "emscripten":
    try:
        numba = __import__("numba")
    except ImportError:
        pass
there: Final = numba is not None
on: Final = [there]  # tests turn it off, to look at the other way


def _compiled[F: Callable[..., Any]](small: bool = False) -> Callable[[F], F]:
    """`small`: it goes into whoever calls it. The rest is kept on disk, so only the first start has to wait for it."""
    if not there:
        return lambda rule: rule
    return numba.njit(inline="always") if small else numba.njit(nogil=True, cache=True)


@_compiled(small=True)
def _luck(key: np.uint64, ix: int, iy: int) -> Any:
    """`lattice` of noise.py, for one."""
    h = (np.uint64(ix) * KX) ^ (np.uint64(iy) * KY) ^ key
    h = (h ^ (h >> FAR)) * KM
    h = (h ^ (h >> NEAR)) * KX
    return np.int64(h ^ (h >> FAR))


@_compiled(small=True)
def _high(high: Any, left: int, below: int, x: int, y: int) -> Any:
    """How high the land is at a place. The tile begins at `left` and `below`, in quads."""
    a, b, u, v = (x >> QUAD_BITS) - left, (y >> QUAD_BITS) - below, x & QUAD - 1, y & QUAD - 1
    h00, h10, h01, h11 = high[a, b], high[a + 1, b], high[a, b + 1], high[a + 1, b + 1]
    rise = (h10 - h00) * u + (h11 - h10) * v if u >= v else (h01 - h00) * v + (h11 - h01) * u
    return h00 + (rise >> QUAD_BITS)


@_compiled(small=True)
def _lean(lean: Any, left: int, below: int, x: int, y: int, way: int) -> Any:
    """How much it climbs there, east or north."""
    a, b = (x >> QUAD_BITS) - left, (y >> QUAD_BITS) - below
    u, v = (x & QUAD - 1) / QUAD, (y & QUAD - 1) / QUAD
    return (lean[a, b, way] * (1 - u) + lean[a + 1, b, way] * u) * (1 - v) + (lean[a, b + 1, way] * (1 - u) + lean[a + 1, b + 1, way] * u) * v


@_compiled(small=True)
def _smooth(low: float, high: float, at: float) -> Any:
    part = min(max((at - low) / (high - low), 0.0), 1.0)
    return part * part * (3 - 2 * part)


@_compiled()
def cut(solid: Any, cuts: Any, cell: int, mark: bool) -> None:
    """Every cell of these pyramids."""
    for n in range(len(cuts)):
        many = cuts[n, 6] // cell - 1
        for a in range(many):
            x = cuts[n, 0] - (a + 1 if cuts[n, 3] > 0 else -a)
            if x < 0 or x >= solid.shape[0]:
                continue
            for b in range(many - a):
                y = cuts[n, 1] - (b + 1 if cuts[n, 4] > 0 else -b)
                if y < 0 or y >= solid.shape[1]:
                    continue
                for c in range(many - a - b):
                    z = cuts[n, 2] - (c + 1 if cuts[n, 5] > 0 else -c)
                    if 0 <= z < solid.shape[2]:
                        solid[x, y, z] = mark


@_compiled()
def blocks(key: np.uint64, high: Any, lean: Any, left: int, below: int, cell: int, layer: tuple[int, int, int, int], low: tuple[int, int, int],
           patches: Any, corner: tuple[int, int], patch_bits: int, ores: Any, more: int, beyond: tuple[float, float], steep: tuple[float, float],
           ore: int, signs: Any, out: Any) -> Any:
    """`_blocks` of bluffs.py. Puts the blocks of one layer into `out` and gives back their cuts. Where it is not steep enough nothing is worked out at all."""
    wide, share, least, most = layer
    nx, ny, nz = out.shape
    fx, fy, fz = low[0] * cell // wide, low[1] * cell // wide, low[2] * cell // wide
    mx = (low[0] + nx - 1) * cell // wide - fx + 2 * more + 1
    my = (low[1] + ny - 1) * cell // wide - fy + 2 * more + 1
    mz = (low[2] + nz - 1) * cell // wide - fz + 2 * more + 1
    stands, lucks = np.zeros((mx, my, mz), np.bool_), np.zeros((mx, my, mz), np.uint16)
    half = 1 << patch_bits - 1
    for i in range(mx):
        bx = fx - more + i
        x = bx * wide + wide // 2
        for j in range(my):
            by = fy - more + j
            y = by * wide + wide // 2
            east, north = _lean(lean, left, below, x, y, 0), _lean(lean, left, below, x, y, 1)
            climb = np.sqrt(east * east + north * north)
            is_steep = _smooth(steep[0], steep[1], climb)
            if is_steep == 0:
                continue
            a = min(max((x >> patch_bits) - corner[0], 0), patches.shape[0] - 1)
            b = min(max((y >> patch_bits) - corner[1], 0), patches.shape[1] - 1)
            if patches[a, b] == 2:  # TAKEN
                continue
            away = beyond[1]
            for a in range(patches.shape[0]):
                for b in range(patches.shape[1]):
                    if patches[a, b] == 1:  # STANDS
                        dx = max(abs(x - ((corner[0] + a << patch_bits) + half)) - half, 0)
                        dy = max(abs(y - ((corner[1] + b << patch_bits) + half)) - half, 0)
                        away = min(away, np.sqrt(float(dx * dx + dy * dy)))
            here = (1.0 - _smooth(beyond[0], beyond[1], away)) * is_steep
            if wide > M // 2:
                for n in range(len(ores)):
                    dx, dy = x - ores[n, 0], y - ores[n, 1]
                    if np.sqrt(float(dx * dx + dy * dy)) < ore + wide // 2:
                        here = 0.0
            if here <= 0:
                continue
            if abs(east) >= abs(north):
                row, which = by, 2 * (bx * wide >> 14)
            else:
                row, which = bx, 2 * (by * wide >> 14) + 1
            name, land, slant = row * 0x10001 + which, _high(high, left, below, x, y), np.sqrt(1 + climb * climb)
            for k in range(mz):
                bz = fz - more + k
                luck = _luck(key, name, bz)
                lucks[i, j, k] = luck >> 16 & 0xFFFF
                far = least + (luck >> 8 & 0xFF) * (most - least) // 256
                top = land + slant * (far * here - (1.0 - here) * wide - wide / 2)
                stands[i, j, k] = bz * wide + wide // 2 < top and (luck & 0xFF) < share

    many, cells = 0, wide // cell
    cuts = np.zeros((64, 7), np.int64)
    cornered = wide >= M and cells >= 4
    for n in range(8 if cornered else 0):
        sx, sy, sz = signs[n]
        for i in range(1, mx - 1):
            for j in range(1, my - 1):
                ex, ey = fx - more + i + (sx > 0), fy - more + j + (sy > 0)
                land = _high(high, left, below, ex * wide, ey * wide)
                for k in range(1, mz - 1):
                    ez = fz - more + k + (sz > 0)
                    if not stands[i, j, k] or land >= ez * wide or stands[i + sx, j, k] or stands[i, j + sy, k] or stands[i, j, k + sz]:
                        continue
                    if many == len(cuts):
                        cuts = np.concatenate((cuts, np.zeros_like(cuts)))
                    cuts[many, 0], cuts[many, 1], cuts[many, 2] = ex * cells - low[0], ey * cells - low[1], ez * cells - low[2]
                    cuts[many, 3], cuts[many, 4], cuts[many, 5] = sx, sy, sz
                    cuts[many, 6] = max(wide * (8 - (lucks[i, j, k] >> 2 * n & 3)) // 16, M // 2)
                    many += 1

    own = np.zeros((nx, ny, nz), np.bool_)
    for i in range(nx):
        a = (low[0] + i) * cell // wide - fx + more
        for j in range(ny):
            b = (low[1] + j) * cell // wide - fy + more
            for k in range(nz):
                own[i, j, k] = stands[a, b, (low[2] + k) * cell // wide - fz + more]
    cut(own, cuts[:many], cell, False)
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                out[i, j, k] |= own[i, j, k]
    return cuts[:many]


@_compiled()
def bare(small: Any, cuts: Any, cell: int, beside: int, far: int, lean: Any) -> None:
    """Takes out of `small` what `_bare` of bluffs.py says."""
    nx, ny, nz = small.shape
    edge = beside + far
    there_ = np.zeros((nx + 2 * edge, ny + 2 * edge, nz), np.bool_)
    for n in range(len(cuts)):
        many = cuts[n, 6] // cell - 1
        if many <= 0:
            continue
        for a in range(-beside, many + 1):
            x = cuts[n, 0] - (a + 1 if cuts[n, 3] > 0 else -a) + edge
            if x < 0 or x >= there_.shape[0]:
                continue
            for b in range(-beside, many + 1):
                y = cuts[n, 1] - (b + 1 if cuts[n, 4] > 0 else -b) + edge
                if y < 0 or y >= there_.shape[1]:
                    continue
                for c in range(-beside, min(many + 1, many - a - b)):
                    z = cuts[n, 2] - (c + 1 if cuts[n, 5] > 0 else -c)
                    if 0 <= z < nz:
                        there_[x, y, z] = True
    for i in range(nx):
        for j in range(ny):
            east = abs(lean[i, j, 0]) >= abs(lean[i, j, 1])
            sign = 1 if lean[i, j, 0 if east else 1] < 0 else -1  # out of the cliff is down
            for k in range(far + 1):
                x, y = i + edge - (sign * k if east else 0), j + edge - (0 if east else sign * k)
                for z in range(nz):
                    if there_[x, y, z]:
                        small[i, j, z] = False


@_compiled()
def lumps(key: np.uint64, x: Any, y: Any, z: Any, wide: int, rough: int) -> Any:
    """`lumps` of field.py."""
    out = np.zeros((len(x), 3), np.int64)
    for n in range(len(x)):
        cx, cy, cz = x[n] // wide, y[n] // wide, z[n] // wide
        px, py, pz = (x[n] % wide << 8) // wide, (y[n] % wide << 8) // wide, (z[n] % wide << 8) // wide
        for corner in range(8):
            i, j, k = corner & 1, corner >> 1 & 1, corner >> 2 & 1
            weight = (px if i else 256 - px) * (py if j else 256 - py) * (pz if k else 256 - pz)
            luck = _luck(key, cx + i, (cy + j) * 0x100001 + cz + k)
            for axis in range(3):
                out[n, axis] += ((luck >> 8 * axis & 0xFF) - 128) * weight
        for axis in range(3):
            out[n, axis] = out[n, axis] * rough >> 31
    return out


_BEGUN: Final = list[Thread]()


def warm(rule: Callable[[], object]) -> Thread | None:
    """Have them compiled aside, once, by doing something that needs all of them. The first start ever takes some seconds over it, and later ones find it on disk."""
    if there and not _BEGUN:
        _BEGUN.append(Thread(target=rule, daemon=True, name="compiles"))
        _BEGUN[0].start()
    return _BEGUN[0] if _BEGUN else None
