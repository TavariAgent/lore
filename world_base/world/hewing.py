"""The walls of caves and of whatever is dug, as compiled loops: what `cut` of field.py and shade.py work out with NumPy, where Numba is installed.

Where a wall stands comes out the very same, to the step. How light it is there is for the eye alone, and may differ in the last places of a fraction.

A dozen columns are made at once. NumPy needs large arrays for it, a hundred of them for each column, and Windows hands those out to one thread at a time:
four fifths of the time they stood in line. So there are as few arrays in here as there can be.
"""

# mypy: disable-error-code="untyped-decorator,no-any-return"
# pyright: basic

from typing import Any, Final

import numpy as np

from .kernels import _compiled, _high, _luck
from .ring import QUAD_BITS

F4 = np.float32
FAR: Final = 10_000.0
HOLE, WALL, AIR = 0, 1, 2  # what a cell is: dug out of the ground, ground, or above it


@_compiled(small=True)
def _across(at: Any, n: int) -> Any:
    """Which way a triangle faces, as long as it is large: twice its area."""
    ux, uy, uz = at[n, 1, 0] - at[n, 0, 0], at[n, 1, 1] - at[n, 0, 1], at[n, 1, 2] - at[n, 0, 2]
    vx, vy, vz = at[n, 2, 0] - at[n, 0, 0], at[n, 2, 1] - at[n, 0, 1], at[n, 2, 2] - at[n, 0, 2]
    return uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx


@_compiled()
def hollowed(gone: Any, top: Any, base: int, cell: int, crust: int, wide: int, side: int, rim: int, quads: int) -> Any:
    """Let fall in what is too thin to stand over a hole. Changes `gone`. Says what is ground with one cell round the column, where the surface is
    broken, its highest and lowest over each cell, and which quads the land must not draw."""
    nx, ny, nz = gone.shape
    high, low, holed = np.empty((nx, ny), np.int64), np.empty((nx, ny), np.int64), np.zeros((nx, ny), np.bool_)
    for i in range(nx):
        for j in range(ny):
            a, b, c, d = top[i, j], top[i + 1, j], top[i, j + 1], top[i + 1, j + 1]
            most, least = max(a, b, c, d), min(a, b, c, d)
            high[i, j], low[i, j] = most, least
            for k in range(nz - 1, 0, -1):  # from above, so that each looks at what was there before
                floor = base + (k - 1) * cell
                if floor < most and floor + crust > least and gone[i, j, k - 1]:
                    gone[i, j, k] = True
            for k in range(nz):
                floor = base + (k - 1) * cell
                if gone[i, j, k] and floor < most and floor + cell >= least:
                    holed[i, j] = True
                    break
    from_ = wide - 1
    solid = np.empty((side + 2, side + 2, nz), np.bool_)
    for i in range(side + 2):
        for j in range(side + 2):
            for k in range(nz):
                solid[i, j, k] = base + (k - 1) * cell < high[from_ + i, from_ + j] and not gone[from_ + i, from_ + j, k]
    each = side // quads
    open_ = np.zeros((quads, quads), np.bool_)
    for i in range(quads):
        for j in range(quads):
            for a in range(wide + i * each - rim, wide + (i + 1) * each + rim):
                for b in range(wide + j * each - rim, wide + (j + 1) * each + rim):
                    if holed[a, b]:
                        open_[i, j] = True
    return solid, holed, high, low, open_


@_compiled()
def cut_back(mixed: Any, key: np.uint64, left: int, below: int, floor: int, size: int, gone: Any, high: Any, top: Any, cell: int, wide: int) -> Any:
    """How far each of these corners is cut back. Nothing on the surface, but for the rim of a hole."""
    out, base = np.empty(len(mixed), np.int64), floor * cell
    for n in range(len(mixed)):
        i, j, k = mixed[n, 0], mixed[n, 1], mixed[n, 2]
        x, y, z = left + i, below + j, floor + k
        if z * cell >= top[wide + i, wide + j]:
            rim = False
            for a in range(2):
                for b in range(2):
                    for c in range(2):
                        rim |= gone[wide - 1 + i + a, wide - 1 + j + b, k + c] and base + (k + c - 1) * cell < high[wide - 1 + i + a, wide - 1 + j + b]
            if not rim:
                out[n] = 0
                continue
        luck = _luck(key, x, y * 0x100001 + z) & 0xFF
        if x % (2 * size) == 0 or x % (2 * size) == size or y == 0 or y == size:  # both faces of the planet have to choose alike
            luck = 128
        out[n] = cell * (150 + luck * 106 // 256) // 512
    return out


@_compiled()
def real(points: Any, faces: Any) -> Any:
    """These triangles by their corners, without those that are none."""
    out, count = np.empty((len(faces), 3, 3), np.int64), 0
    for n in range(len(faces)):
        for c in range(3):
            for axis in range(3):
                out[count, c, axis] = points[faces[n, c], axis]
        x, y, z = _across(out, count)
        count += x != 0 or y != 0 or z != 0
    return out[:count]


@_compiled()
def pressed(tris: Any, key: np.uint64, base: int, height: Any, edge: int, open_: Any, corner: Any, lump: int, rough: int, cell: int, size: int, holes: bool,
            slide: Any, wide: int) -> Any:
    """Push the walls about a little, and press down what sticks out of the ground. Keeps what is to be drawn: where it is, and whether it is surface."""
    quads, half, bits = len(open_), size // 2, 0
    while 1 << bits < cell:
        bits += 1
    out, on_top, count = np.empty(tris.shape, np.int64), np.empty(len(tris), np.bool_), 0
    under = np.empty((len(tris), 3), np.int64)
    for n in range(len(tris)):
        flat = True
        for c in range(3):
            if tris[n, c, 2] + base < _high(height, -edge, -edge, tris[n, c, 0], tris[n, c, 1]):
                flat = False
        if flat:
            a = min(max((tris[n, 0, 0] + tris[n, 1, 0] + tris[n, 2, 0]) // 3 >> QUAD_BITS, 0), quads - 1)
            b = min(max((tris[n, 0, 1] + tris[n, 1, 1] + tris[n, 2, 1]) // 3 >> QUAD_BITS, 0), quads - 1)
            if not open_[a, b]:
                continue
        for c in range(3):
            x, y, z = tris[n, c, 0], tris[n, c, 1], tris[n, c, 2] + base
            deep = max(_high(height, -edge, -edge, x, y) - z, 0)
            grip, px, py, pz = min(deep, cell), 0, 0, 0
            far_x, far_y = x + corner[0], y + corner[1]
            if grip:
                i, j, k = far_x // lump, far_y // lump, z // lump
                u, v, w = (far_x % lump << 8) // lump, (far_y % lump << 8) // lump, (z % lump << 8) // lump
                for at in range(8):
                    a, b, d = at & 1, at >> 1 & 1, at >> 2 & 1
                    weight = (u if a else 256 - u) * (v if b else 256 - v) * (w if d else 256 - w)
                    luck = _luck(key, i + a, (j + b) * 0x100001 + k + d)
                    px += ((luck & 0xFF) - 128) * weight
                    py += ((luck >> 8 & 0xFF) - 128) * weight
                    pz += ((luck >> 16 & 0xFF) - 128) * weight
                # Nothing by an edge of the planet, where both faces have to agree.
                along = (far_x + half) % (2 * size) - half
                inland = min(max(min(abs(along), abs(along - size), abs(far_y), abs(far_y - size)) - cell, 0), lump)
                px, py, pz = (px * rough >> 31) * grip // cell * inland // lump, (py * rough >> 31) * grip // cell * inland // lump, (pz * rough >> 31) * grip // cell * inland // lump
            if holes:
                sway = min(max(1.0 - deep / (3 * cell), 0.0), 1.0)
                cx, cy, s, t = (x >> bits) + wide, (y >> bits) + wide, (x & cell - 1) / cell, (y & cell - 1) / cell
                east = (slide[cx, cy, 0] * (1 - s) + slide[cx + 1, cy, 0] * s) * (1 - t) + (slide[cx, cy + 1, 0] * (1 - s) + slide[cx + 1, cy + 1, 0] * s) * t
                north = (slide[cx, cy, 1] * (1 - s) + slide[cx + 1, cy, 1] * s) * (1 - t) + (slide[cx, cy + 1, 1] * (1 - s) + slide[cx + 1, cy + 1, 1] * s) * t
                px += int(np.rint(east * sway * cell))
                py += int(np.rint(north * sway * cell))
            x, y, z = x + px, y + py, z + pz
            surface = _high(height, -edge, -edge, x, y)
            z = surface if deep == 0 else min(z, surface)
            out[count, c, 0], out[count, c, 1], out[count, c, 2], under[count, c] = x, y, z - base, surface - z
        ox, oy, oz = _across(out, count)
        if ox != 0 or oy != 0 or oz != 0:
            on_top[count] = flat
            count += 1
    return out[:count], on_top[:count], under[:count]


@_compiled()
def light(gone: Any, high: Any, base: int, cell: int, ways: Any, sun: Any) -> Any:
    """`reach` of shade.py, for the layers that have a hole in them: the lowest of those, what each cell is, and how much sky and sun it gets."""
    nx, ny, nz = gone.shape
    low, top = nz, -1
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                if gone[i, j, k] and base + (k - 1) * cell < high[i, j]:
                    low, top = min(low, k), max(top, k)
    if top < 0:
        low, top = 0, -1
    many = top - low + 1
    what = np.empty((many + 1, nx, ny), np.uint8)  # and the layer over them, which has none
    for k in range(many + 1):
        floor = base + (low + k - 1) * cell
        for i in range(nx):
            for j in range(ny):
                what[k, i, j] = AIR if floor >= high[i, j] else HOLE if gone[i, j, low + k] else WALL
    sky, lit = np.zeros((many, nx, ny), F4), np.empty((many, nx, ny), F4)
    steps, here = np.empty((nx, ny), F4), np.empty((nx, ny), F4)
    total = ways[:, 3].sum()
    none, one, far = F4(0), F4(1), F4(FAR)
    for w in range(len(ways)):
        east, north, every, longest = int(ways[w, 0]), int(ways[w, 1]), int(ways[w, 2]), F4(ways[w, 4])
        slope, share = F4(1.0 / (0.6 * ways[w, 4])), F4(ways[w, 3] / total)
        for i in range(nx):
            for j in range(ny):
                steps[i, j] = none if what[many, i, j] == AIR else far
        for k in range(many - 1, -1, -1):
            across = (low + k) % every == 0
            dx, dy = east if across else 0, north if across else 0
            first, last = max(-dy, 0), ny - max(dy, 0)
            for i in range(nx):
                row, before = what[k, i], here[i]
                if 0 <= i + dx < nx:
                    was = steps[i + dx]
                    for j in range(first, last):
                        before[j] = was[j + dy]
                    for j in range(first):
                        before[j] = none if row[j] == AIR else far
                    for j in range(last, ny):
                        before[j] = none if row[j] == AIR else far
                else:
                    for j in range(ny):
                        before[j] = none if row[j] == AIR else far
                sum_ = sky[k, i]
                for j in range(ny):
                    at = before[j] + one
                    at = far if row[j] == WALL else at
                    at = none if row[j] == AIR else at
                    before[j] = at
                    sum_[j] += min(max((longest - at) * slope, none), one) * share
            steps, here = here, steps

    # The sun comes from one side, so its rays fall between cells: blend the four nearest.
    east, north = abs(sun[0]) / sun[2], abs(sun[1]) / sun[2]
    ex, ny_ = 1 if sun[0] > 0 else -1, 1 if sun[1] > 0 else -1
    shares = (F4((1 - east) * (1 - north)), F4(east * (1 - north)), F4((1 - east) * north), F4(east * north))
    for k in range(many - 1, -1, -1):
        for i in range(nx):
            for j in range(ny):
                if what[k, i, j] != HOLE:
                    lit[k, i, j] = one if what[k, i, j] == AIR else none
                    continue
                sum__ = none
                for w in range(4):
                    a, b = i + (ex if w & 1 else 0), j + (ny_ if w & 2 else 0)
                    if 0 <= a < nx and 0 <= b < ny:  # what lies past the edge of the view is as this cell is: no air
                        sum__ += (lit[k + 1, a, b] if k + 1 < many else one if what[many, a, b] == AIR else none) * shares[w]
                lit[k, i, j] = sum__
    return low, what, sky, lit


@_compiled()
def crowded(gone: Any, high: Any, base: int, cell: int, start: int, many: int) -> Any:
    """`crowding` of shade.py, as a count: how many of the 5 x 5 x 5 cells round each are open. For a square of `many` cells from `start`."""
    nz = gone.shape[2]
    one, other = np.empty((many, many, nz), np.int16), np.empty((many, many, nz), np.int16)
    for i in range(many):
        for j in range(many):
            for k in range(nz):
                one[i, j, k] = gone[start + i, start + j, k] or base + (k - 1) * cell >= high[start + i, start + j]
    for i in range(many):
        for j in range(many):
            for k in range(nz):
                other[i, j, k] = one[i, j, max(k - 2, 0)] + one[i, j, max(k - 1, 0)] + one[i, j, k] + one[i, j, min(k + 1, nz - 1)] + one[i, j, min(k + 2, nz - 1)]
    for i in range(many):
        for j in range(many):
            a, b, c, d = max(j - 2, 0), max(j - 1, 0), min(j + 1, many - 1), min(j + 2, many - 1)
            for k in range(nz):
                one[i, j, k] = other[i, a, k] + other[i, b, k] + other[i, j, k] + other[i, c, k] + other[i, d, k]
    for i in range(many):
        a, b, c, d = max(i - 2, 0), max(i - 1, 0), min(i + 1, many - 1), min(i + 2, many - 1)
        for j in range(many):
            for k in range(nz):
                other[i, j, k] = one[a, j, k] + one[b, j, k] + one[i, j, k] + one[c, j, k] + one[d, j, k]
    return other


@_compiled(small=True)
def _open(gone: Any, high: Any, base: int, cell: int, x: float, y: float, z: float) -> Any:
    """`sample` of what is open, 1, and what is ground, 0. In cells."""
    nx, ny, nz = gone.shape
    x, y, z = x - 0.5, y - 0.5, z - 0.5
    i, j, k = int(np.floor(x)), int(np.floor(y)), int(np.floor(z))
    u, v, w, out = x - i, y - j, z - k, 0.0
    for at in range(8):
        a, b, c = at & 1, at >> 1 & 1, at >> 2 & 1
        p, q, r = min(max(i + a, 0), nx - 1), min(max(j + b, 0), ny - 1), min(max(k + c, 0), nz - 1)
        if gone[p, q, r] or base + (r - 1) * cell >= high[p, q]:
            out += (u if a else 1 - u) * (v if b else 1 - v) * (w if c else 1 - w)
    return out


@_compiled()
def dressed(at: Any, on_top: Any, under: Any, layers: Any, edge: int, gone: Any, high: Any, base: int, cell: int, step: int, wide: int,
            low: int, sky: Any, lit: Any, crowd: Any, start: int) -> Any:
    """Every corner as it goes to the card: place, normal, humidity, mountain, ravine, how far below ground, and its shade."""
    out = np.empty((3 * len(at), 13), F4)
    nx, ny, nz = gone.shape
    look = np.empty(5)
    for n in range(len(at)):
        wx, wy, wz = _across(at, n)
        ox, oy, oz = float(wx), float(wy), float(wz)
        long = np.sqrt(ox * ox + oy * oy + oz * oz)
        ox, oy, oz = ox / long, oy / long, oz / long
        if not on_top[n]:  # where many ledges meet, a small stitch can fold over and face into the ground
            mx, my = (at[n, 0, 0] + at[n, 1, 0] + at[n, 2, 0]) / 3 / cell + wide, (at[n, 0, 1] + at[n, 1, 1] + at[n, 2, 1]) / 3 / cell + wide
            mz = (at[n, 0, 2] + at[n, 1, 2] + at[n, 2, 2]) / 3 / cell + 1
            if (_open(gone, high, base, cell, mx - ox * 0.6, my - oy * 0.6, mz - oz * 0.6)
                    > _open(gone, high, base, cell, mx + ox * 0.6, my + oy * 0.6, mz + oz * 0.6) + 0.1):
                ox, oy, oz = -ox, -oy, -oz
        for c in range(3):
            x, y, z = at[n, c, 0], at[n, c, 1], at[n, c, 2]
            row = out[3 * n + c]
            a, b, s, t = (x >> QUAD_BITS) + edge, (y >> QUAD_BITS) + edge, (x & (1 << QUAD_BITS) - 1) / (1 << QUAD_BITS), (y & (1 << QUAD_BITS) - 1) / (1 << QUAD_BITS)
            for part in range(5):
                look[part] = ((layers[a, b, part] * (1 - s) + layers[a + 1, b, part] * s) * (1 - t)
                              + (layers[a, b + 1, part] * (1 - s) + layers[a + 1, b + 1, part] * s) * t)
            row[0], row[1], row[2] = x / step, y / step, z / step
            row[6], row[7], row[8] = look[2], look[3], look[4]
            if on_top[n]:
                long = np.sqrt(look[0] * look[0] + look[1] * look[1] + 1.0)
                row[3], row[4], row[5] = -look[0] / long, -look[1] / long, 1.0 / long
                row[9], row[10], row[11], row[12] = -1.0, 1.0, 1.0, 1.0
                continue
            row[3], row[4], row[5], row[9] = ox, oy, oz, under[n, c] / step

            # Shade is read a little way off the wall, in the open air it faces.
            px, py, pz = x / cell + wide, y / cell + wide, z / cell + 1
            fx, fy, fz = px + ox * 0.9 - 0.5, py + oy * 0.9 - 0.5, pz + oz * 0.9 - 0.5
            i, j, k = int(np.floor(fx)), int(np.floor(fy)), int(np.floor(fz))
            u, v, w = fx - i, fy - j, fz - k
            air, up, sun = 0.0, 0.0, 0.0
            for corner in range(8):
                e, f, g = corner & 1, corner >> 1 & 1, corner >> 2 & 1
                p, q, r = min(max(i + e, 0), nx - 1), min(max(j + f, 0), ny - 1), min(max(k + g, 0), nz - 1)
                weight = (u if e else 1 - u) * (v if f else 1 - v) * (w if g else 1 - w)
                above = base + (r - 1) * cell >= high[p, q]
                if above or gone[p, q, r]:
                    air += weight
                if low <= r < low + len(sky):
                    up += weight * sky[r - low, p, q]
                    sun += weight * lit[r - low, p, q]
                elif above:
                    up += weight
                    sun += weight
            air = max(air, 0.2)  # only the open cells of a blend have light to give; the solid ones must not dim it

            fx, fy, fz = px + ox - start - 0.5, py + oy - start - 0.5, pz + oz - 0.5
            i, j, k = int(np.floor(fx)), int(np.floor(fy)), int(np.floor(fz))
            u, v, w, room = fx - i, fy - j, fz - k, 0.0
            for corner in range(8):
                e, f, g = corner & 1, corner >> 1 & 1, corner >> 2 & 1
                p, q, r = min(max(i + e, 0), len(crowd) - 1), min(max(j + f, 0), len(crowd) - 1), min(max(k + g, 0), nz - 1)
                room += (u if e else 1 - u) * (v if f else 1 - v) * (w if g else 1 - w) * crowd[p, q, r]
            row[10] = np.sqrt(min(up / air, 1.0))  # the root stands in for bounced light: a little sky goes a long way, none stays none
            row[11] = min(sun / air, 1.0)
            row[12] = min(max(room / 125 / 0.6, 0.0), 1.15) ** 1.2  # a flat wall leaves three fifths of its surroundings open. Less is a corner
    return out
