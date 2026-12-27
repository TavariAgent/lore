"""Draws sprites and lightning. Neither has a body: a sprite is light and nothing else, all of it worked out for each dot by the shader below, so it never
looks the same twice and costs next to nothing. What is in one, sulfur or calcite or thermite, shows in its colour."""

import math
from typing import Final, NamedTuple

import numpy as np

from . import gl
from .shaders import DEPTH

HUES: Final = {0: (0.45, 0.70, 1.0), 3: (0.92, 0.95, 0.22), 4: (0.86, 0.92, 1.0), 5: (1.0, 0.42, 0.14)}  # by kin: see creatures.KIN_NAMES
LASTS: Final = 0.38  # seconds that a bolt can be seen


class Spark(NamedTuple):
    at: tuple[float, float, float]  # metres from the camera, its middle
    size: float
    kin: int
    seed: float
    charge: float  # how near it is to letting go, of 1
    struck: float
    named: bool


class Bolt(NamedTuple):
    start: tuple[int, int, int]
    end: tuple[int, int, int]
    kin: int
    born: float


_VERTEX: Final = """
#version 330 core
in vec4 in_from;        // metres from the camera, and how wide
in vec4 in_to;          // for a bolt where it ends, and 1 to say that it is one
in vec4 in_hue;         // and a number of its own
in vec4 in_state;       // charge, struck, named, how old
uniform mat3 view;
uniform vec2 lens;
out vec2 v_uv;
out float v_depth;
flat out vec4 v_hue;
flat out vec4 v_state;
flat out vec2 v_long;   // how long a bolt is, in its widths, or nothing
void main() {
    vec2 at = vec2[6](vec2(-1, -1), vec2(1, -1), vec2(-1, 1), vec2(-1, 1), vec2(1, -1), vec2(1, 1))[gl_VertexID];
    vec3 eye;
    v_long = vec2(0.0);
    if (in_to.w > 0.5) {
        vec3 a = view * in_from.xyz, b = view * in_to.xyz;
        vec3 along = b - a, aside = normalize(cross(along, a + b) + vec3(1e-4, 0.0, 0.0));
        eye = mix(a, b, at.y * 0.5 + 0.5) + aside * at.x * in_from.w;
        v_long = vec2(length(along) / in_from.w, 1.0);
    } else eye = view * in_from.xyz + vec3(at * in_from.w, 0.0);
    v_uv = at;
    v_depth = eye.z;
    v_hue = in_hue;
    v_state = in_state;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""
_FRAGMENT: Final = (
    """
#version 330 core
"""
    + DEPTH
    + """
uniform float time;
in vec2 v_uv;
in float v_depth;
flat in vec4 v_hue;
flat in vec4 v_state;
flat in vec2 v_long;
out vec4 colour;

float luck(float n) { return fract(sin(n * 91.3458) * 47453.5453); }
float wander(float at) { float cell = floor(at), part = fract(at); part = part * part * (3.0 - 2.0 * part); return mix(luck(cell), luck(cell + 1.0), part) * 2.0 - 1.0; }
float crooked(float at, float seed) { return wander(at * 3.0 + seed) * 0.55 + wander(at * 9.0 + seed * 1.7) * 0.28 + wander(at * 27.0 + seed * 2.3) * 0.14; }

void main() {
    float glow = 0.0, white = 0.0;
    if (v_long.y > 0.5) {       // lightning: one crooked line, that jumps to another way forty times a second, and lesser ones off it
        float along = v_uv.y * 0.5 + 0.5, jump = floor(time * 40.0) + v_hue.w * 50.0;
        float held = smoothstep(0.0, 0.08, along) * smoothstep(1.0, 0.92, along), fades = 1.0 - v_state.w;
        for (int i = 0; i < 4; i++) {
            float off = crooked(along * v_long.x * 0.16, jump + float(i) * 17.0) * held * (i == 0 ? 0.55 : 0.95);
            float far = abs(v_uv.x - off) * (i == 0 ? 1.0 : 1.6);
            float part = i == 0 ? 1.0 : 0.35 * step(0.4, luck(jump + float(i) * 3.0));
            glow += part * (0.030 / (far + 0.02) - 0.028) * fades;
            white += part * smoothstep(0.05, 0.0, far) * fades;
        }
    } else {
        float far = length(v_uv), about = atan(v_uv.y, v_uv.x);
        if (far > 1.0) discard;
        float charge = v_state.x, quick = 1.0 + 3.0 * charge, seed = v_hue.w * 40.0, rim = 1.0 - smoothstep(0.75, 1.0, far);
        // Threads of it that run round and in and out, and never close.
        for (int i = 0; i < 6; i++) {
            float n = float(i), way = i % 2 == 0 ? 1.0 : -1.0;
            float turn = about / 6.2831853 * (2.0 + n * 0.5) + way * time * (0.35 + 0.13 * n) * quick;
            float at = 0.28 + 0.09 * n + 0.17 * wander(turn * 2.0 + seed + n * 7.0) + 0.05 * wander(turn * 9.0 + time * 5.0 * quick);
            at *= 1.0 - 0.30 * charge;
            float line = abs(far - at), broken = smoothstep(-0.2, 0.4, wander(turn * 3.0 + time * 1.7 + n * 11.0));
            glow += (0.012 / (line + 0.012) - 0.02) * broken * rim;
            white += smoothstep(0.018, 0.0, line) * broken * (0.35 + 0.65 * charge);
        }
        float heart = exp(-far * far * (26.0 - 18.0 * charge)) * (0.75 + 0.25 * sin(time * 23.0 + seed));
        glow += heart * (1.1 + 1.6 * charge) + 0.16 * exp(-far * 3.0) * rim;
        white += heart * heart * 0.8;
        // Two places in it that look back.
        vec2 eye = vec2(abs(v_uv.x) - 0.115, v_uv.y - 0.04 - 0.012 * sin(time * 2.0 + seed));
        float dark = smoothstep(0.060, 0.045, length(eye * vec2(1.0, 0.75)));
        glow *= 1.0 - 0.9 * dark;
        white = white * (1.0 - dark) + dark * smoothstep(0.026, 0.012, length(eye));
        glow += v_state.y * exp(-far * 2.0) * 2.0;
    }
    vec3 hue = mix(v_hue.rgb, vec3(0.70, 0.25, 1.0), 0.22 * v_state.z);
    colour = vec4(hue * max(glow, 0.0) + vec3(1.0, 0.98, 0.95) * clamp(white, 0.0, 1.0), 1.0);
    if (max(colour.r, max(colour.g, colour.b)) < 0.01) discard;
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)


class Sparks:
    def __init__(self, ctx: gl.Context) -> None:
        self._ctx = ctx
        self.program = ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        self._rows = ctx.buffer(reserve=256 * 64, dynamic=True)
        self._vao = ctx.vertex_array(self.program, [(self._rows, "4f 4f 4f 4f/i", "in_from", "in_to", "in_hue", "in_state")])

    def draw(self, sparks: list[Spark], bolts: list[tuple[Bolt, tuple[float, float, float], tuple[float, float, float]]], time: float) -> None:
        """The caller has aimed the camera. It is light, so it adds to whatever is behind it, in any order."""
        rows = [(*each.at, each.size * 1.15, 0.0, 0.0, 0.0, 0.0, *HUES.get(each.kin, HUES[0]), each.seed, each.charge, each.struck, float(each.named), 0.0) for each in sparks]
        rows += [(*start, 1.1, *end, 1.0, *HUES.get(bolt.kin, HUES[0]), bolt.born % 7.0, 1.0, 0.0, 0.0, min((time - bolt.born) / LASTS, 1.0)) for bolt, start, end in bolts]
        rows = rows[:256]
        if not rows:
            return
        self._rows.write(np.array(rows, dtype=np.float32).tobytes())
        self.program["time"] = math.fmod(time, 3600.0)
        self._ctx.enable(gl.DEPTH_TEST | gl.BLEND)
        self._ctx.disable(gl.CULL_FACE)
        self._ctx.blend_func = gl.ONE, gl.ONE
        self._ctx.depth_mask = False
        self._vao.render(gl.TRIANGLES, vertices=6, instances=len(rows))
        self._ctx.depth_mask = True
        self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        self._ctx.disable(gl.BLEND)
