"""The broad land, worked out by the graphics card: surface, humidity, mountains, giants and seas, for hundreds of segments at one stroke.

It is world/terrain.py's `base` once more, in the words of a shader, and it has to give the same whole numbers to the bit: `Bedrock.agrees` and the tests
hold one against the other. What NumPy says is what counts. Bodies, digging and the server never ask a card.

A shader in a browser has whole numbers of 32 bits, and the land is made with 64. So a hash is two halves here, a product that is shifted back is worked out in
full (`times`), and a place is a quad and the steps within it (`Spot`). Nothing is ever a fraction, for no two cards round alike.
Every number that says what the land is like is taken from terrain.py, so there is one place to change it.
"""

import re
from collections.abc import Sequence
from typing import Final

import numpy as np
import numpy.typing as npt

from ..world import terrain as T
from ..world.noise import ONE
from ..world.planet import FACES
from ..world.ring import FACE_QUADS, QUAD_BITS
from ..world.segments import QUADS, STRIDES
from . import gl

STORED: Final = QUADS + 3  # corners to a side, with one extra all round
CORNERS: Final = STORED * STORED
ACROSS: Final = 4  # segments side by side on a sheet, as in scene.py
SQUARES: Final = FACE_QUADS // T.GIANTS + 3  # of giants along a face, and one more on either side
_MASK: Final = (1 << 64) - 1

type Key = tuple[int, int, int]
type Sheets = npt.NDArray[np.int32]

BEDROCK_VERTEX: Final = """
#version 330 core
in ivec2 in_slot;       // across and down on the sheet
in ivec4 in_tile;       // its first corner, in quads from the corner of the face; stride, face
uniform ivec2 sheet;
flat out ivec4 v_tile;
flat out int v_first;

void main() {
    ivec2 at = ivec2(gl_VertexID & 1, gl_VertexID >> 1);
    v_tile = in_tile;
    v_first = in_slot.x * CORNERS;
    gl_Position = vec4(vec2((in_slot.x + at.x) * CORNERS, in_slot.y + at.y) / vec2(sheet) * 2.0 - 1.0, 0.0, 1.0);
}
""".replace("CORNERS", str(CORNERS))


def _numbers(rows: Sequence[tuple[int, int]]) -> str:
    return f"ivec2[{len(rows)}](" + ", ".join(f"ivec2({a}, {b})" for a, b in rows) + ")"


def _half(value: int) -> str:
    return f"uvec2({value & 0xFFFFFFFF}u, {value >> 32 & 0xFFFFFFFF}u)"


_SMOOTH: Final = ((19, T.REALM), (20, T.PLATE), (1, T.CONTINENT), (2, T.HIGHLAND), (3, T.HILLS), (12, T.CALM), (13, T.SHORT),
                  (25, T.FAULT), (21, T.PLATE), (22, T.CONTINENT), (26, T.HIGHLAND))


BEDROCK_FRAGMENT: Final = (
    f"""
#version 330 core
const int ONE = {ONE}, M = {T.M}, QUAD_BITS = {QUAD_BITS}, EDGE = {T.EDGE}, GIANTS = {T.GIANTS}, TALLEST = {T.GIANT_M[1]};
const int HILLS = {T.HILLS}, SHORT = {T.SHORT}, TORS = {T.TORS}, BEND = {T.BEND}, LAND_BIAS = {T.LAND_BIAS};
const int PEAK_MANY = {len(T.PEAKS)}, RIB_MANY = {len(T.RIBS)}, STORED = {STORED};
const ivec2 FOLDS[PEAK_MANY + RIB_MANY] = {_numbers(T.PEAKS + T.RIBS)};    // cells in quads, and how tall in metres
const int SMOOTH_MANY = {len(_SMOOTH)}, DRAGGED = 7;     // from the eighth on by where the corner was dragged to
const ivec2 SMOOTH[SMOOTH_MANY] = {_numbers(_SMOOTH)};    // terrain.py's salts, and cells in quads
const uvec2 KX = {_half(0x9E3779B97F4A7C15)}, KY = {_half(0xC2B2AE3D27D4EB4F)}, KM = {_half(0xBF58476D1CE4E5B9)}, KS = {_half(0xD6E8FEB86659FD93)};
"""
    + """
uniform uvec2 seeds[6];     // of each face, times what noise.py multiplies a seed with
uniform isampler2D tops;    // the giants, a dot for each square of a face: where, how wide, how tall
flat in ivec4 v_tile;
flat in int v_first;

layout(location = 0) out ivec4 corner_;    // height, climate, water, and the height once more: as scene.py keeps a corner
MORE 1) out ivec4 broad_;     // land, highland, hills, calm
MORE 2) out ivec4 close_;     // crest, bite, belt, humidity
MORE 3) out ivec4 raised_;    // how far the corner was dragged east and north, the surface alone, what the mountains add

// ---- numbers of 64 bits, as two halves: the low one first

uvec2 wide(uint a, uint b) {
    uint al = a & 65535u, ah = a >> 16, bl = b & 65535u, bh = b >> 16;
    uint ll = al * bl, lh = al * bh, hl = ah * bl;
    uint middle = (ll >> 16) + (lh & 65535u) + (hl & 65535u);
    return uvec2((ll & 65535u) | (middle << 16), ah * bh + (lh >> 16) + (hl >> 16) + (middle >> 16));
}

uvec2 mul(uvec2 a, uvec2 b) {
    uvec2 out_ = wide(a.x, b.x);
    out_.y += a.x * b.y + a.y * b.x;
    return out_;
}

uvec2 add(uvec2 a, uvec2 b) {
    uint low = a.x + b.x;
    return uvec2(low, a.y + b.y + (low < a.x ? 1u : 0u));
}

uvec2 whole(int a) {
    return uvec2(uint(a), a < 0 ? 0xffffffffu : 0u);
}

uvec2 product(int a, int b) {
    uvec2 out_ = wide(uint(a), uint(b));
    if (a < 0) out_.y -= uint(b);
    if (b < 0) out_.y -= uint(a);
    return out_;
}

int back(uvec2 a, int by) {     // shifted, and small enough by then
    return int((a.x >> by) | (a.y << (32 - by)));
}

int times(int a, int b) {
    return back(product(a, b), 16);
}

int length2(int x, int y) {     // the squares' sum, as a fixed-point product
    return back(add(product(x, x), product(y, y)), 16);
}

// ---- division goes down, as in Python, and not towards nothing

int down(int a, int by) {
    return a >= 0 ? int(uint(a) / uint(by)) : -int((uint(-a) + uint(by) - 1u) / uint(by));
}

int part(int a, int of_) {      // (a << 16) / of_, for 0 <= a <= of_ < 2^23
    uint n = uint(a) << 8, d = uint(of_), first = n / d;
    return int((first << 8) + ((n - first * d) << 8) / d);
}

int clamp01(int a) {
    return clamp(a, 0, ONE);
}

int ramp(int value, int start, int end) {
    int far = end > start ? value - start : start - value, all = abs(end - start);
    int t = far <= 0 ? 0 : far >= all ? ONE : part(far, all);
    return times(times(t, t), 3 * ONE - 2 * t);
}

int smooth_(int t) {
    return times(times(times(t, t), t), times(t, 6 * t - 15 * ONE) + 10 * ONE);
}

int sine(int turn) {
    int t = (turn & 0x7FFF) << 1, arch = times(t, ONE - t);
    int value = part(16 * arch, 5 * ONE - 4 * arch);
    return (turn & 0x8000) != 0 ? -value : value;
}

// ---- noise.py

struct Spot {
    ivec2 quad;
    ivec2 step;     // 0 to 4095 past it
};

Spot moved(Spot from, ivec2 by) {
    ivec2 all = from.step + by;
    return Spot(from.quad + (all >> QUAD_BITS), all & ((1 << QUAD_BITS) - 1));
}

ivec2 cell(int quad, int step_, int size) {     // which, and how far across it
    int which = down(quad, size), rest = quad - which * size;
    uint n = uint(rest) << 8, d = uint(size), first = n / d;
    uint left = (n - first * d) << 8, second = left / d;
    return ivec2(which, int((first << 8) + second + (left - second * d + (uint(step_) << (16 - QUAD_BITS))) / d));
}

uvec2 lattice(uvec2 seed, uint salt, int x, int y) {
    uvec2 h = mul(whole(x), KX) ^ mul(whole(y), KY) ^ seed ^ mul(uvec2(salt, 0u), KS);
    h = mul(uvec2(h.x ^ h.y, h.y), KM);
    h = mul(h ^ uvec2((h.x >> 29) | (h.y << 3), h.y >> 29), KX);
    return uvec2(h.x ^ h.y, h.y);
}

int leaning(uint h, int dx, int dy) {
    return ((int(h & 1023u) - 512) * dx + (int((h >> 10) & 1023u) - 512) * dy) >> 9;
}

int perlin(uvec2 seed, uint salt, Spot at, int size) {
    ivec2 a = cell(at.quad.x, at.step.x, size), b = cell(at.quad.y, at.step.y, size);
    ivec4 lean;
    for (int n = 0; n < 4; n++) {
        ivec2 over = ivec2(n & 1, n >> 1);
        lean[n] = leaning(lattice(seed, salt, a.x + over.x, b.x + over.y).x, a.y - over.x * ONE, b.y - over.y * ONE);
    }
    int fu = smooth_(a.y), low = lean.x + times(lean.y - lean.x, fu), high = lean.z + times(lean.w - lean.z, fu);
    return low + times(high - low, smooth_(b.y));
}

int bump(uvec2 seed, uint salt, int x, int y, int dx, int dy) {
    int near = max(3 * ONE / 4 - length2(dx, dy), 0);
    near = times(near, near);
    return times(times(near, near), leaning(lattice(seed, salt, x, y).x, dx, dy));
}

int simplex(uvec2 seed, uint salt, Spot at, int size) {     // `size` is even
    ivec2 row = cell(at.quad.y, at.step.y, size);
    int odd = row.x & 1, v = row.y;
    ivec2 slid = cell(at.quad.x - odd * (size / 2), at.step.x, size);
    int lean = slid.y - (v >> 1), step_ = lean >> 16, first = slid.x + step_, f = lean - step_ * ONE;
    bool upper = f + v >= ONE;
    int dx = f + (v >> 1);
    ivec4 corners[3];   // which point of the lattice, and how far from it
    corners[0] = ivec4(upper ? first + 1 : first, row.x, upper ? dx - ONE : dx, v);
    corners[1] = ivec4(first + odd, row.x + 1, dx - ONE / 2, v - ONE);
    corners[2] = ivec4(first + 1 + (upper ? odd : 0), upper ? row.x + 1 : row.x, upper ? dx - 3 * ONE / 2 : dx - ONE, upper ? v - ONE : v);
    int all = 0;
    for (int n = 0; n < 3; n++) all += bump(seed, salt, corners[n].x, corners[n].y, corners[n].z, corners[n].w);
    return all * 13;
}

ivec2 scatter(uvec2 seed, uint salt, Spot at, int size) {   // `size` is even
    ivec2 a = cell(at.quad.x + size / 2, at.step.x, size), b = cell(at.quad.y + size / 2, at.step.y, size), all = ivec2(0);
    for (int n = 0; n < 4; n++) {
        int ox = (n >> 1) - 1, oy = (n & 1) - 1;
        uvec2 h = lattice(seed, salt, a.x + ox, b.x + oy);
        int dx = a.y - (ox + 1) * ONE - (int(h.x & 0x7FFFu) - 0x4000), dy = b.y - (oy + 1) * ONE - (int((h.x >> 15) & 0x7FFFu) - 0x4000);
        int near = max(ONE - times(length2(dx, dy), 16 * ONE / 9), 0);
        near = times(near, near);
        all += ivec2(times(near, int(((h.x >> 30) | (h.y << 2)) & 0xFFFFu)), times(near, int((h.y >> 14) & 0xFFFFu)));
    }
    return all;
}

int sharp(uvec2 seed, uint salt, Spot at, int size) {       // the ridge of a fold
    int fold = abs(simplex(seed, salt, at, size));
    if (fold < EDGE) fold = (fold * fold / EDGE + EDGE) / 2;
    int ridge = clamp01(ONE - (fold * 5 >> 2));
    return times(ridge, ridge);
}

// ---- terrain.py

int root(uint square) {
    uint r = uint(sqrt(float(square)));
    for (int n = 0; n < 8 && r * r > square; n++) r--;
    for (int n = 0; n < 8 && (r + 1u) * (r + 1u) <= square; n++) r++;
    return int(r);
}

int scaled(int a, int by) {     // a * by / TALLEST, for 0 <= by <= TALLEST
    int k = down(a, TALLEST);
    uint r = uint(a - k * TALLEST), d = uint(TALLEST), high = r * (uint(by) >> 8), first = high / d;
    return k * by + int(first * 256u + ((high - first * d) * 256u + r * (uint(by) & 255u)) / d);
}

void main() {
    int n = int(gl_FragCoord.x) - v_first, stride = v_tile.z;
    uvec2 seed = seeds[v_tile.w];
    Spot at = Spot(v_tile.xy + ivec2(n % STORED, n / STORED) * stride, ivec2(0));

    // The surface. All the smooth noise comes out of one loop: a browser on Windows copies a function into every place that calls it, and took 8 seconds
    int noise[SMOOTH_MANY];
    int land, highland, hills, calm, long_wave, short_wave, surface;
    ivec2 dragged;
    for (int i = 0; i < SMOOTH_MANY; i++) {
        if (i == DRAGGED) {
            land = noise[0] + (noise[1] * 5 >> 3) + (noise[2] * 3 >> 3) + LAND_BIAS;
            highland = noise[3];
            hills = noise[4];
            calm = noise[5];
            int rise = clamp01(ONE / 2 + 2 * calm);
            long_wave = times(sine((cell(at.quad.x + at.quad.y, 0, HILLS).y + 6 * highland + 2 * hills) & 0xFFFF), rise);
            short_wave = times(sine((cell(at.quad.x - 2 * at.quad.y, 0, SHORT).y + 5 * hills + 4 * calm) & 0xFFFF), ONE - rise / 2);
            int relief = times(highland, 330 * M) + times(hills, 120 * M) + times(long_wave, 80 * M) + times(short_wave, 28 * M);
            surface = times(land, 1150 * M) + times(relief, ONE / 5 + 4 * ramp(abs(land), 0, ONE / 3) / 5);
            int drift = noise[6];
            dragged = ivec2(times(long_wave + drift, BEND * M), times((short_wave >> 1) - drift + hills, BEND * M));
            at = moved(at, dragged);
        }
        noise[i] = perlin(seed, uint(SMOOTH[i].x), at, SMOOTH[i].y);
    }
    int footing = ONE / 4 + 3 * ramp(land, -ONE / 8, ONE / 8) / 4, crest = clamp01((long_wave + hills + ONE) >> 1);
    ivec2 found[2];
    for (int i = 0; i < 2; i++) found[i] = scatter(seed, uint(6 + i), at, i == 0 ? HILLS : TORS);
    ivec2 points = found[0], small = found[1];
    surface += times(times(times(times(points.x, points.x), ONE / 4 + 3 * crest / 4), footing), 340 * M);
    surface += times(times(times(small.x, small.x), footing), 45 * M);
    int bite = points.y + small.y / 2;
    int fault = abs(noise[7] + down(highland, 6));
    int belt = times(ramp(fault, ONE * 24 / 100, ONE * 4 / 100), ramp(land, ONE / 40, ONE / 4));

    // Humidity
    int weather = noise[8] + (noise[9] * 3 >> 2);
    int humidity = clamp01(ONE * 46 / 100 + (weather * 3 >> 2) + ramp(land, ONE / 3, 0) / 9 - ramp(surface, 300 * M, 1800 * M) / 6
                           - down(highland, 10) - down(crest - ONE / 2, 12) + down(calm, 14));

    // Giants. By where the corner is, and not by where it was dragged to
    ivec2 quad = v_tile.xy + ivec2(n % STORED, n / STORED) * stride;
    ivec2 square = ivec2(down(quad.x, GIANTS), down(quad.y, GIANTS)) + 1;
    ivec4 top = texelFetch(tops, square + ivec2(0, v_tile.w * SQUARES), 0);
    ivec2 off = abs(quad - top.xy);
    bool giant = top.z > 0 && max(off.x, off.y) < top.z && uint(off.x * off.x) + uint(off.y * off.y) < uint(top.z) * uint(top.z);
    int up = giant ? clamp01(ONE - part(root(uint(off.x * off.x) + uint(off.y * off.y)), top.z)) : 0;

    // The ridges of mountains, where plates press, and then the ribs of a giant: out of one loop too
    int ranges = 0, ribs = 0, gate = belt;
    for (int i = 0; i < PEAK_MANY + RIB_MANY; i++) {
        bool rib = i >= PEAK_MANY;
        if (i == PEAK_MANY) gate = ramp(up, 0, ONE / 3);
        ivec2 fold = FOLDS[i];
        if ((stride > 1 && fold.x < 3 * stride) || (rib ? !giant : belt <= 0)) continue;
        int ridge = sharp(seed, uint(rib ? 61 + i - PEAK_MANY : 30 + i), at, fold.x);
        if (rib) ribs += times(gate, ridge - ONE / 4) * fold.y;
        else ranges += times(times(ridge, gate), fold.y * M);
        gate = times(gate, rib ? ONE / 3 + 2 * ridge / 3 : ONE / 5 + 4 * ridge / 5);
    }
    int mountain = belt > 0 ? ramp(ranges, 60 * M, 500 * M) : 0, height = surface + ranges;
    if (giant) {
        int steep = times(times(up, up), up), body = (up * 9 + steep * 23) >> 5;
        uvec2 tall = add(product(body, top.w), whole(scaled(ribs, top.w)));
        height += back(tall, 6);    // times M, and back by 16
        mountain = max(mountain, ramp(back(tall, 16), 60, 500));
    }

    // Seas: the surface again under a new hash, upside down
    if (height < 0) {
        int sunk = -height, deep = 160 * M, whole_ = sunk / deep;
        int power = whole_ >= 5 ? 5 * ONE : whole_ * ONE + part(sunk - whole_ * deep, deep), rest = power & 0xFFFF;
        int depth = times(((ONE + times(rest, 43033 + times(rest, 22503))) << (power >> 16)) - ONE, 200 * M);
        int swell = noise[10], both = at.step.x + at.step.y;
        int phase = cell(at.quad.x + at.quad.y + (both >> QUAD_BITS), both & ((1 << QUAD_BITS) - 1), HILLS).y;
        int trench = (sine((phase + 5 * swell + 2 * hills) & 0xFFFF) + ONE) >> 1;
        height = -(depth + times(depth, times(trench, trench) / 2 + down(swell, 5)));
    }

    corner_ = ivec4(height, (humidity * 255 >> 16) | (mountain * 255 >> 16) << 8, 0, height);
    broad_ = ivec4(land, highland, hills, calm);
    close_ = ivec4(crest, bite, belt, humidity);
    raised_ = ivec4(dragged, surface, ranges);
}
""".replace("SQUARES", str(SQUARES))
)


def _fragment(more: bool) -> str:
    """With all four sheets, or the first alone. A browser on Windows compiles a program with several twice, which is another second."""
    return BEDROCK_FRAGMENT.replace("MORE", "layout(location =") if more else re.sub(r"MORE \d\) out ", "", BEDROCK_FRAGMENT)


_SPOTS: Final = ((0, 7944392, 9279159), (1, 7918151, 9303137), (2, 7937309, 9302973), (3, 8022141, 9307904), (4, 8028625, 9293666), (5, 8049821, 9268970),
                 (6, 8100971, 9333610), (4, 8077871, 9199671), (5, 7962066, 9202469))  # size, and where, in quads


def ahead() -> tuple[str, str]:
    """The very texts that a browser will be asked to compile, so that the page may do it beforehand, on the side. With as much as a space changed it would be done twice."""
    return gl.texts(BEDROCK_VERTEX, _fragment(False))[:2]


def own(key: Key) -> tuple[int, int, int, int]:
    """Where a segment's first stored corner is, in quads from the corner of its face, its stride, and the face."""
    level, sx, sy = key
    stride = STRIDES[level]
    x, y = (sx * QUADS - 1) * stride, (sy * QUADS - 1) * stride
    face = (x + stride + FACE_QUADS // 2) // (2 * FACE_QUADS)
    return x - 2 * FACE_QUADS * face, y, stride, face


def expected(seed: int, key: Key) -> tuple[Sheets, Sheets, Sheets, Sheets]:
    """What the card should say, by NumPy: four sheets of `STORED` x `STORED` corners with four numbers each."""
    x, y, stride, face = own(key)
    along = np.arange(STORED, dtype=np.int64) * stride
    gx, gy = np.broadcast_to(x + along, (STORED, STORED)).ravel(), np.broadcast_to((y + along)[:, None], (STORED, STORED)).ravel()
    b = T.base(seed, face, gx, gy, stride)
    f = b.fields
    climate = (b.humidity * 255 >> 16) | (b.mountain * 255 >> 16) << 8
    rows = ((b.height, climate, np.zeros_like(climate), b.height), (f.land, f.highland, f.hills, f.calm), (f.crest, f.bite, f.belt, b.humidity),
            (f.x - (gx << QUAD_BITS), f.y - (gy << QUAD_BITS), f.height, b.ranges))
    first, second, third, fourth = (np.stack(each, axis=-1).reshape(STORED, STORED, 4).astype(np.int32) for each in rows)
    return first, second, third, fourth


class Bedrock:
    """Lays segments on sheets of whole numbers, as many at once as one likes: one sheet that can be drawn as it is, or with `more` also the three
    the processor needs to go on from there."""

    def __init__(self, ctx: gl.Context, seed: int, more: bool = False) -> None:
        self._ctx, self._seed, self._many = ctx, seed, 4 if more else 1
        self._program = ctx.program(vertex_shader=BEDROCK_VERTEX, fragment_shader=_fragment(more))
        faces = [T.seed_of(seed, face) * 0x94D049BB133111EB & _MASK for face in range(FACES)]
        self._program["seeds"] = tuple((each & 0xFFFFFFFF, each >> 32) for each in faces)
        self._tops = ctx.texture((SQUARES, SQUARES * FACES), 4, bytes(16 * SQUARES * SQUARES * FACES), dtype="i4")
        self._known: set[tuple[int, int, int]] = set()  # squares whose giant, if there is one, stands in `_tops`
        self._tall: dict[tuple[int, int, int], int] = {}  # of those that have one
        self._room = 0
        self._places: gl.Buffer
        self._vao: gl.VertexArray

    def _look_up(self, tiles: list[tuple[int, int, int, int]]) -> None:
        """A card cannot ask for the giants one by one, so they are looked up before: whichever squares these segments lie on."""
        for x, y, stride, face in tiles:
            wide = (STORED - 1) * stride
            for i in range(x // T.GIANTS, (x + wide) // T.GIANTS + 1):
                for j in range(y // T.GIANTS, (y + wide) // T.GIANTS + 1):
                    if (face, i, j) not in self._known:
                        self._known.add((face, i, j))
                        if each := T.giant_of(self._seed, face, i, j):
                            self._tall[face, i, j] = each.tall
                            row = np.array([each.x, each.y, each.wide, each.tall], dtype=np.int32)
                            self._tops.write(row.tobytes(), (i + 1, j + 1 + face * SQUARES, 1, 1))

    def tallest(self, key: Key) -> int:
        """How high the highest giant is that a segment may show, in metres, or 0. Only of one that has been laid."""
        x, y, stride, face = own(key)
        wide = (STORED - 1) * stride
        return max((self._tall.get((face, i, j), 0) for i in range(x // T.GIANTS, (x + wide) // T.GIANTS + 1) for j in range(y // T.GIANTS, (y + wide) // T.GIANTS + 1)), default=0)

    def lay(self, target: gl.Framebuffer, where: Sequence[tuple[int, Key]]) -> None:
        """Each segment into its slot. The first sheet of `target` is as scene.py's corners are."""
        tiles = [own(key) for _, key in where]
        if not tiles:
            return
        self._look_up(tiles)
        if len(tiles) > self._room:
            if self._room:
                self._vao.release()
                self._places.release()
            self._room = max(len(tiles), 2 * self._room, 64)
            self._places = self._ctx.buffer(reserve=self._room * 24, dynamic=True)
            self._vao = self._ctx.vertex_array(self._program, [(self._places, "2i 4i/i", "in_slot", "in_tile")])
        rows = np.array([(slot % ACROSS, slot // ACROSS, *tile) for (slot, _), tile in zip(where, tiles, strict=True)], dtype=np.int32)
        self._places.write(rows.tobytes())
        was = self._ctx.fbo
        target.use()
        self._ctx.disable(gl.DEPTH_TEST | gl.CULL_FACE | gl.BLEND)
        self._program["sheet"] = target.size
        self._tops.use(gl.UNITS["tops"])
        self._vao.render(gl.TRIANGLE_STRIP, vertices=4, instances=len(tiles))
        if was:
            was.use()

    def sheets(self, slots: int) -> tuple[gl.Framebuffer, tuple[gl.Texture, ...]]:
        """What to lay on, with room for so many segments."""
        pages = tuple(self._ctx.texture((ACROSS * CORNERS, -(-slots // ACROSS)), 4, dtype="i4") for _ in range(self._many))
        return self._ctx.framebuffer(pages), pages

    def agrees(self, keys: Sequence[Key]) -> bool:
        """Does this card count as we do? It takes a few milliseconds for each, so a handful is enough: the tests ask about thousands."""
        target, pages = self.sheets(len(keys))
        self.lay(target, list(enumerate(keys)))
        got = [read(page) for page in pages]
        target.release()
        for page in pages:
            page.release()
        return all(np.array_equal(sheet[slot], right) for slot, key in enumerate(keys) for sheet, right in zip(got, expected(self._seed, key), strict=False))

    def trusted(self) -> bool:
        """`agrees`, about a few segments of every size. In our own world they have all there is between them: seas, plains, mountains and a giant."""
        return self.agrees([(level, x // (QUADS * STRIDES[level]), y // (QUADS * STRIDES[level])) for level, x, y in _SPOTS])

    def release(self) -> None:
        if self._room:
            self._vao.release()
            self._places.release()
        self._tops.release()
        self._program.release()


def read(page: gl.Texture) -> Sheets:
    """A sheet by slot: `STORED` x `STORED` corners, four numbers each."""
    return np.frombuffer(page.read(), dtype=np.int32).reshape(-1, STORED, STORED, 4)
