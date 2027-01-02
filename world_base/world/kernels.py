"""The dearest sums of the land as compiled loops, where Numba is installed.

They say the very same as the NumPy they stand in for, to the last bit, for people walk on what comes out of it and everybody has to
have the same rock. So nothing here may be reordered for speed: no `fastmath`. In a browser, or without Numba, the NumPy does it all.

Compiled, a loop goes straight from a tile to its cells. NumPy needs a large array for each step between, and while the system hands
out memory for those, threads wait for each other.
"""

# mypy: disable-error-code="untyped-decorator,no-any-return"
# pyright: basic

import hashlib
import sys
from collections.abc import Callable
from threading import Thread, current_thread
from types import CodeType
from typing import Any, Final, override

import numpy as np
import numpy.typing as npt

from .ring import I64, QUAD_BITS, STEPS_PER_M

type Bools = npt.NDArray[np.bool_]
type F64 = npt.NDArray[np.float64]

M: Final = STEPS_PER_M
QUAD: Final = 1 << QUAD_BITS
ONE: Final = 1 << 16
KX, KY, KM = np.uint64(0x9E3779B97F4A7C15), np.uint64(0xC2B2AE3D27D4EB4F), np.uint64(0xBF58476D1CE4E5B9)  # what a hash multiplies by
FAR, NEAR = np.uint64(32), np.uint64(29)  # and shifts by

numba: Any = None
if sys.platform != "emscripten":
    try:
        numba = __import__("numba")
    except ImportError:
        pass
there: Final = numba is not None
_BEGUN: Final = list[Thread]()


class _On(list[bool]):
    """Whether what is compiled is used. While `warm` is at it only that thread does, and everybody else has the NumPy, for both say the same: nobody has to wait."""

    @override
    def __getitem__(self, at: Any) -> Any:
        return super().__getitem__(at) or bool(_BEGUN) and there and current_thread() is _BEGUN[0]


on: Final[list[bool]] = _On([there])  # tests turn it off, to look at the other way


def _mark(rule: Any) -> str:
    """Changes with anything of other files that goes into a kernel: every number it reads, and every kernel it calls."""
    found, codes = hashlib.sha256(), [rule.__code__]
    for code in codes:
        codes += [each for each in code.co_consts if isinstance(each, CodeType)]
        found.update(code.co_code + repr([each for each in code.co_consts if not isinstance(each, CodeType)]).encode())
        for name in code.co_names:
            value = rule.__globals__.get(name)
            if isinstance(value, np.ndarray):
                found.update(name.encode() + str((value.dtype, value.shape)).encode() + value.tobytes())
            elif isinstance(value, (int, float, tuple, np.generic)):
                found.update(f"{name}={value!r}".encode())
            elif hasattr(value, "py_func"):
                found.update(value.__qualname__.encode())
    return found.hexdigest()[:12]


def _compiled[F: Callable[..., Any]](small: bool = False) -> Callable[[F], F]:
    """`small`: it goes into whoever calls it. The rest is kept on disk, so only the first start has to wait for it.

    Numba looks there by name, and only at the one file a kernel stands in. Somebody with a new version of the game would go on with the old numbers of terrain.py, and
    stand on other land than everybody else. So the name says what went into it."""
    if not there:
        return lambda rule: rule
    made = numba.njit(inline="always") if small else numba.njit(nogil=True, cache=True)

    def named(rule: F) -> F:
        rule.__qualname__ = f"{rule.__qualname__}_{_mark(rule)}"
        return made(rule)
    return named


@_compiled(small=True)
def _luck(key: np.uint64, ix: int, iy: int) -> Any:
    """`lattice` of noise.py, for one."""
    h = (np.uint64(ix) * KX) ^ (np.uint64(iy) * KY) ^ key
    h = (h ^ (h >> FAR)) * KM
    h = (h ^ (h >> NEAR)) * KX
    return np.int64(h ^ (h >> FAR))


# ---- the noise of the land, as in noise.py. Whoever calls these gives whole arrays in one piece that may be written to: for any other kind
# of array Numba would compile another version, in the middle of play.

@_compiled(small=True)
def _times(a: int, b: int) -> Any:
    return (a * b) >> 16


@_compiled(small=True)
def _ease(t: int) -> Any:
    """`smooth` of noise.py."""
    return _times(_times(_times(t, t), t), _times(t, 6 * t - 15 * ONE) + 10 * ONE)


@_compiled(small=True)
def _lean_to(h: int, dx: int, dy: int) -> Any:
    return (((h & 1023) - 512) * dx + ((h >> 10 & 1023) - 512) * dy) >> 9


@_compiled()
def _noise(key: np.uint64, x: int, y: int, quads: int, by: int) -> Any:
    """`perlin` for one place. `by`: 20 for the second of `perlins`."""
    size = quads << QUAD_BITS
    i, j = x // size, y // size
    u, v = ((x - i * size) << 16) // size, ((y - j * size) << 16) // size
    fu = _ease(u)
    west, north = _lean_to(_luck(key, i, j) >> by, u, v), _lean_to(_luck(key, i, j + 1) >> by, u, v - ONE)
    low = west + _times(_lean_to(_luck(key, i + 1, j) >> by, u - ONE, v) - west, fu)
    return low + _times(north + _times(_lean_to(_luck(key, i + 1, j + 1) >> by, u - ONE, v - ONE) - north, fu) - low, _ease(v))


@_compiled()
def gradients(key: np.uint64, x: I64, y: I64, quads: int, out: I64) -> None:
    """`perlin`, and `perlins` where `out` has two rows."""
    size = quads << QUAD_BITS
    for n in range(len(x)):
        i, j = x[n] // size, y[n] // size
        u, v = ((x[n] - i * size) << 16) // size, ((y[n] - j * size) << 16) // size
        fu, fv = _ease(u), _ease(v)
        a, b, c, d = _luck(key, i, j), _luck(key, i + 1, j), _luck(key, i, j + 1), _luck(key, i + 1, j + 1)
        for k in range(len(out)):
            by = 20 * k
            west, north = _lean_to(a >> by, u, v), _lean_to(c >> by, u, v - ONE)
            low = west + _times(_lean_to(b >> by, u - ONE, v) - west, fu)
            out[k, n] = low + _times(north + _times(_lean_to(d >> by, u - ONE, v - ONE) - north, fu) - low, fv)


@_compiled(small=True)
def _spread(h: int, dx: int, dy: int) -> Any:
    near = max(3 * ONE // 4 - ((dx * dx + dy * dy) >> 16), 0)
    near = _times(near, near)
    return _times(_times(near, near), _lean_to(h, dx, dy))


@_compiled()
def _fold(key: np.uint64, x: int, y: int, quads: int) -> Any:
    """`simplex` for one place."""
    size = quads << QUAD_BITS
    row = y // size
    v, odd = ((y - row * size) << 16) // size, row & 1
    slid = x - odd * (size // 2)
    cell = slid // size
    lean = ((slid - cell * size) << 16) // size - (v >> 1)
    step = lean >> 16
    cell += step
    f = lean - (step << 16)
    dx = f + (v >> 1)
    total = _spread(_luck(key, cell + odd, row + 1), dx - ONE // 2, v - ONE)
    if f + v >= ONE:
        total += _spread(_luck(key, cell + 1, row), dx - ONE, v) + _spread(_luck(key, cell + 1 + odd, row + 1), dx - 3 * ONE // 2, v - ONE)
    else:
        total += _spread(_luck(key, cell, row), dx, v) + _spread(_luck(key, cell + 1, row), dx - ONE, v)
    return total * 13


@_compiled()
def triangles(key: np.uint64, x: I64, y: I64, quads: int, out: I64) -> None:
    """`simplex`."""
    for n in range(len(x)):
        out[0, n] = _fold(key, x[n], y[n], quads)


@_compiled()
def _point(key: np.uint64, x: int, y: int, quads: int) -> Any:
    """`scatter` for one place."""
    size = quads << QUAD_BITS
    sx, sy = x + size // 2, y + size // 2
    i, j = sx // size, sy // size
    u, v = ((sx - i * size) << 16) // size, ((sy - j * size) << 16) // size
    lift, bite = 0, 0
    for ox in range(-1, 1):
        for oy in range(-1, 1):
            h = _luck(key, i + ox, j + oy)
            dx, dy = u - (ox + 1) * ONE - ((h & 0x7FFF) - 0x4000), v - (oy + 1) * ONE - ((h >> 15 & 0x7FFF) - 0x4000)
            near = max(ONE - _times((dx * dx + dy * dy) >> 16, 16 * ONE // 9), 0)
            near = _times(near, near)
            lift += _times(near, h >> 30 & 0xFFFF)
            bite += _times(near, h >> 46 & 0xFFFF)
    return lift, bite


@_compiled()
def points(key: np.uint64, x: I64, y: I64, quads: int, out: I64) -> None:
    """`scatter`."""
    for n in range(len(x)):
        out[0, n], out[1, n] = _point(key, x[n], y[n], quads)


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


# ---- bevels and triangles, as in `stitched` of edges.py. How a corner is cut comes in as tables, by which of its eight cells are solid:
# one kernel for cliffs, the walls of caves, and whatever is dug.

@_compiled()
def join(solid: Any, planes: Any, many: Any, joined: Any, pulls: Any, guests: Any, links: Any, flips: Any, rims: Any) -> Any:
    """Every corner with rock and air round it, which cells those are, the triangles at corners and edges, and the rim of every face with which way it
    looks. A point is named by 27 times its corner and the way it is pulled."""
    nx, ny, nz = solid.shape[0] - 2, solid.shape[1] - 2, solid.shape[2] - 2
    number = np.full((nx + 1, ny + 1, nz + 1), -1, np.int32)
    size = np.array([nx, ny, nz])
    cases = np.zeros((nx + 1, ny + 1, nz + 1), np.uint8)
    count = 0
    for i in range(nx + 1):
        for j in range(ny + 1):
            for k in range(nz + 1):
                case = 0
                for octant in range(8):
                    case |= int(solid[i + (octant & 1), j + (octant >> 1 & 1), k + (octant >> 2 & 1)]) << octant
                cases[i, j, k] = case
                count += 0 < case < 255
    mixed, case_of, ours = np.empty((count, 3), np.int64), np.empty(count, np.int64), np.empty((count, 3), np.bool_)
    n = 0
    for i in range(nx + 1):
        for j in range(ny + 1):
            for k in range(nz + 1):
                if 0 < cases[i, j, k] < 255:
                    mixed[n, 0], mixed[n, 1], mixed[n, 2] = i, j, k
                    case_of[n], number[i, j, k] = cases[i, j, k], n
                    for a in range(3):
                        ours[n, a] = planes[a, 0] <= mixed[n, a] < planes[a, 1]
                    n += 1

    triangles_, faces = 0, 0
    for n in range(count):
        if ours[n, 0] and ours[n, 1] and ours[n, 2]:
            triangles_ += many[case_of[n]]
        for a in range(3):
            if ours[n, (a + 1) % 3] and ours[n, (a + 2) % 3] and mixed[n, a] < size[a]:
                triangles_ += 2 * (int(links[case_of[n], a, 0, 0] >= 0) + int(links[case_of[n], a, 1, 0] >= 0))
    out, t = np.empty((triangles_, 3), np.int64), 0
    for n in range(count):
        if ours[n, 0] and ours[n, 1] and ours[n, 2]:
            for k in range(many[case_of[n]]):
                for c in range(3):
                    out[t, c] = 27 * n + pulls[case_of[n], joined[case_of[n], k, c]]
                t += 1
    for a in range(3):
        for slot in range(2):
            for turn in range(2):  # all of the first triangles, and then all of the second: as NumPy lays them
                for n in range(count):
                    if not (ours[n, (a + 1) % 3] and ours[n, (a + 2) % 3] and mixed[n, a] < size[a]):
                        continue
                    f, g = links[case_of[n], a, slot, 0], links[case_of[n], a, slot, 1]
                    if f < 0:
                        continue
                    far = number[mixed[n, 0] + (a == 0), mixed[n, 1] + (a == 1), mixed[n, 2] + (a == 2)]
                    near_g, far_f = 27 * n + pulls[case_of[n], g], 27 * far + pulls[case_of[far], flips[a, f]]
                    out[t, 0] = near_g
                    if turn == 0:
                        out[t, 1], out[t, 2] = 27 * n + pulls[case_of[n], f], far_f
                    else:
                        out[t, 1], out[t, 2] = far_f, 27 * far + pulls[case_of[far], flips[a, g]]
                    t += 1

    for turn in range(2):  # counted first
        if turn:
            round_, up = np.empty((faces, 12), np.int64), np.empty(faces, np.bool_)
            faces = 0
        for a in range(3):
            b, c = (a + 1) % 3, (a + 2) % 3
            for i in range(planes[0, 0] if a == 0 else 0, planes[0, 1] if a == 0 else nx):
                for j in range(planes[1, 0] if a == 1 else 0, planes[1, 1] if a == 1 else ny):
                    for k in range(planes[2, 0] if a == 2 else 0, planes[2, 1] if a == 2 else nz):
                        below = solid[i + (a != 0), j + (a != 1), k + (a != 2)]
                        if solid[i + 1, j + 1, k + 1] == below:
                            continue
                        if turn:
                            up[faces] = below
                            for r in range(12):
                                at_b, at_c, quarter, side = rims[a, r, 0], rims[a, r, 1], rims[a, r, 2], rims[a, r, 3]
                                corner = number[i + at_b * (b == 0) + at_c * (c == 0), j + at_b * (b == 1) + at_c * (c == 1), k + at_b * (b == 2) + at_c * (c == 2)]
                                here = case_of[corner]
                                round_[faces, r] = 27 * corner + (pulls[here, quarter] if side < 0 else guests[here, quarter, side])
                        faces += 1
    return mixed, out, round_, up


@_compiled()
def place(at: Any, wide: Any, ways: Any, joined: Any, round_: Any, up: Any) -> Any:
    """Where each of those points is, each once, and the triangles by them. `at` and `wide` are where a corner is and how far it is cut back."""
    which = np.zeros(27 * len(at), np.int64)
    for n in range(len(joined)):
        for c in range(3):
            which[joined[n, c]] = 1
    for n in range(len(round_)):
        for r in range(12):
            which[round_[n, r]] = 1
    count = 0
    for name in range(len(which)):
        if which[name]:
            which[name] = count
            count += 1
        else:
            which[name] = -1
    points_, faces = np.empty((count + len(round_), 3), np.int64), np.empty((len(joined) + 12 * len(round_), 3), np.int64)
    for name in range(len(which)):
        if which[name] >= 0:
            for a in range(3):
                points_[which[name], a] = at[name // 27, a] + ways[name % 27, a] * wide[name // 27]
    for n in range(len(joined)):
        for c in range(3):
            faces[n, c] = which[joined[n, c]]
    t = len(joined)
    for n in range(len(round_)):
        for a in range(3):
            points_[count + n, a] = (points_[which[round_[n, 1]], a] + points_[which[round_[n, 4]], a] + points_[which[round_[n, 7]], a] + points_[which[round_[n, 10]], a]) // 4
        for r in range(12):
            one, other = which[round_[n, r]], which[round_[n, (r + 1) % 12]]
            faces[t, 0], faces[t, 1], faces[t, 2] = count + n, one if up[n] else other, other if up[n] else one
            t += 1
    return points_, faces


def warm(rule: Callable[[], object]) -> Thread | None:
    """Have them compiled aside, once, by doing something that needs all of them. The first start ever takes some 20 seconds over it, and later ones find it on disk.
    Should it fail, they stay off."""
    def once() -> None:
        rule()
        on[0] = True
    if there and not _BEGUN:
        on[0] = False
        _BEGUN.append(Thread(target=once, daemon=True, name="compiles"))
        _BEGUN[0].start()
    return _BEGUN[0] if _BEGUN else None
