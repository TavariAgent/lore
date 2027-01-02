"""GLSL. Units are metres and the camera is always at the origin."""

import re
from typing import Final

from ..world.seasons import LUCK, WIDE
from ..world.terrain import DRY, WET

DAYLIGHT: Final[dict[str, object]] = {}  # what `Heaven` last made of the hour and the weather, for whichever program asks

_DAY: Final = """
#ifndef DAY
#define DAY
// The light of this hour, as parts of what a clear noon gives: see view/heaven.py.
uniform vec3 key = vec3(1.0);       // of the sun, or of a moon
uniform vec3 dome = vec3(1.0);      // of the whole sky
#endif
"""

_AIR: Final = _DAY + """
uniform vec3 airlight = vec3(1.0);  // and what it makes of the air far off
uniform float murky = 0.0;          // rain and snow in the air, for each metre of it
uniform float planet_radius;
uniform float altitude;     // camera, above sea level
uniform vec3 sun;

// Twice as deep an air as Earth's and clearer: a giant stands in it, and shows from a thousand km away.
const float AIR_SCALE = 16000.0;    // the air thins by e every 16 km
const float AIR_CLEAR = 110000.0;   // haze length at sea level
const float AIR_DARK = 70000.0;     // and the sky darkens this slowly

uniform float fresh = 0.0;  // 1 in a lake or a river: there it gets dark on the way down, and one sees less far
const vec3 MURK = vec3(0.02, 0.17, 0.23);     // below the sea, water is the air

vec3 haze_colour() {
    if (altitude < 0.0) return MURK * mix(1.0, 0.2 + 0.8 * exp(altitude / 90.0), fresh);
    float thin = exp(-altitude / AIR_DARK);
    return mix(vec3(0.10, 0.20, 0.42), vec3(0.66, 0.77, 0.86), thin) * airlight;
}

vec3 blue() { return vec3(0.24, 0.45, 0.74) * airlight; }       // straight up, for whatever mirrors it

// How much of a straight line of sight the air swallows.
float haze(float dist, float height_here, float height_there) {
    if (height_here < 0.0) return 1.0 - exp(-dist / mix(40.0, max(40.0 * exp(height_here / 110.0), 7.0), fresh));
    float a = exp(-max(height_here, 0.0) / AIR_SCALE);
    float b = exp(-max(height_there, 0.0) / AIR_SCALE);
    float climb = (height_there - height_here) / AIR_SCALE;
    float mean = abs(climb) < 0.01 ? 0.5 * (a + b) : (a - b) / climb;
    return 1.0 - exp(-dist * mean * (1.0 / AIR_CLEAR + murky));
}
"""

BEND: Final = """
// Wraps flat land over the ball: height is kept, distance becomes arc.
//
// No sin or cos in here, on purpose. The planet is so wide that ground at your feet sits
// at an angle of a few hundred-millionths, and graphics cards only get sin right to a few
// ten-millionths. That error is metres. These series are the same curves, but near zero
// they lean on `flat_place` itself, which is exact.
vec3 bend(vec3 flat_place, float height, float radius) {
    float along = length(flat_place.xy);
    float a = along / radius;
    float aa = a * a;
    float tall = 1.0 + height / radius;
    float reach = tall * (1.0 - aa / 6.0 * (1.0 - aa / 20.0 * (1.0 - aa / 42.0)));
    float drop = 0.5 * along * a * tall * (1.0 - aa / 12.0 * (1.0 - aa / 30.0));
    return vec3(flat_place.xy * reach, flat_place.z - drop);
}
"""

TURN: Final = """
// Neighbouring faces of the planet may lie at quarter turns to each other.
vec2 quarter(vec2 way, int turn) {
    return turn == 0 ? way : turn == 1 ? vec2(-way.y, way.x) : turn == 2 ? -way : vec2(way.y, -way.x);
}
"""

DEPTH: Final = """
// The same depth everywhere, even from boots to horizon.
//
// Depth is carried `centroid`, and held to at least `least`. Without that, a far triangle
// seen edge-on has its depth guessed outside its own edges, the guess can come out near,
// and the horizon shows through walls as a thin line that follows the screen.
float depth_at(float depth, float least) {
    return log2(1.0 + max(depth, least)) / 24.0;
}
"""

GAO: Final = _DAY + """
// Global ambient occlusion. Start from black; light only ever adds.
uniform float lantern;      // strength of the lamp the player holds
uniform vec4 fires[8];      // where fire is, from the camera, and how strong

struct Shade {
    float sky;      // how much sky this spot can see
    float sun;      // whether the sun reaches it
    float corner;   // how open it is close by
};

vec3 lamp(vec3 to_lamp, vec3 normal, vec3 hue, float strength) {
    float far = length(to_lamp);
    float face = 0.25 + 0.75 * max(dot(to_lamp / max(far, 0.01), normal), 0.0);
    return hue * strength * face / (1.0 + 0.10 * far + 0.035 * far * far);
}

vec3 flame(vec3 to_fire, vec3 normal, float strength) {    // bright close by, and soon lost. 100 and over is purple, 200 red, 300 white
    float far = length(to_fire);
    float face = 0.30 + 0.70 * max(dot(to_fire / max(far, 0.01), normal), 0.0);
    vec3 hue = strength > 0.0 ? vec3(1.0, 0.52, 0.20) : vec3(0.30, 0.95, 0.80);     // below nothing is spirit fire
    if (strength > 50.0) {
        int which = int(strength / 100.0);
        hue = which == 1 ? vec3(0.62, 0.16, 1.0) : which == 2 ? vec3(1.0, 0.10, 0.05) : vec3(0.95, 0.97, 1.0);
        strength -= 100.0 * float(which);
    }
    return hue * abs(strength) * face / (1.0 + 0.22 * far + 0.11 * far * far);
}

uniform sampler2D canopy;       // the shade of the trees round here, from above, in cells of half a metre
uniform vec3 canopy_at;         // where it begins, from the camera, and 1 if there is any

vec3 gathered(Shade shade, vec3 normal, vec3 toward_sun, vec3 place) {
    if (canopy_at.z > 0.0) {
        vec2 at = (place.xy - canopy_at.xy) / 256.0;
        float edge = smoothstep(0.5, 0.42, max(abs(at.x - 0.5), abs(at.y - 0.5)));
        float under = textureLod(canopy, at, 0.0).r * edge;
        shade.sun *= 1.0 - under;
        shade.sky *= 1.0 - 0.45 * under;
    }
    vec3 light = vec3(0.0);
    light += dome * vec3(0.40, 0.43, 0.47) * (0.72 + 0.28 * normal.z) * shade.sky * shade.corner;
    light += key * vec3(0.80, 0.75, 0.67) * max(dot(normal, toward_sun), 0.0) * shade.sun;
    // Lamps are not held back by the sky's occlusion. Bringing one is how a corner clears.
    if (lantern > 0.0) light += lamp(-place, normal, vec3(1.0, 0.74, 0.45), lantern);
    for (int i = 0; i < 8 && fires[i].w != 0.0; i++)
        light += flame(fires[i].xyz - place, normal, fires[i].w);
    return light;
}
"""

EMBER_VERTEX: Final = """
#version 330 core
in vec4 in_spot;        // metres from the camera, and how large
in float in_heat;       // 1 fresh, 0 gone cold
in float in_blue;       // mana, not fire
uniform mat3 view;
uniform vec2 lens;
out float v_depth;
flat out vec3 v_hue;
void main() {
    // A cube, from nothing but the number of the corner.
    int face = gl_VertexID / 6, corner = int[6](0, 1, 2, 2, 1, 3)[gl_VertexID % 6];
    vec2 flat_ = vec2(corner & 1, corner >> 1) - 0.5;
    float side = (face & 1) == 0 ? 0.5 : -0.5;
    vec3 at = face < 2 ? vec3(side, flat_) : face < 4 ? vec3(flat_.x, side, flat_.y) : vec3(flat_, side);
    vec3 eye = view * (in_spot.xyz + at * in_spot.w);
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
    float shine = 0.80 + 0.10 * float(face % 3);
    vec3 fire = in_heat > 0.7 ? mix(vec3(1.0, 0.70, 0.18), vec3(1.0, 0.96, 0.72), (in_heat - 0.7) / 0.3)
              : in_heat > 0.3 ? mix(vec3(0.85, 0.20, 0.04), vec3(1.0, 0.70, 0.18), (in_heat - 0.3) / 0.4)
              : mix(vec3(0.07, 0.06, 0.06), vec3(0.85, 0.20, 0.04), in_heat / 0.3);
    vec3 cold = in_blue > 1.5 ? mix(vec3(0.06, 0.22, 0.06), vec3(0.62, 1.0, 0.42), in_heat) : mix(vec3(0.10, 0.18, 0.55), vec3(0.65, 0.85, 1.0), in_heat);
    if (in_blue > 3.5) cold = mix(vec3(0.14, 0.03, 0.24), vec3(0.72, 0.36, 1.0), in_heat);
    if (in_blue > 4.5) cold = in_blue > 5.5 ? vec3(0.95, 0.97, 1.0) : mix(vec3(0.35, 0.02, 0.01), vec3(1.0, 0.16, 0.08), in_heat);
    v_hue = shine * (in_blue > 2.5 && in_blue < 3.5 ? vec3(0.55, 0.42, 0.28) : mix(fire, cold, min(in_blue, 1.0)));     // 0 fire, 1 water, 2 leaves, 3 splinters, 4 those with a name, 5 a warning, 6 none
}
"""

SPRITE_VERTEX: Final = """
#version 330 core
in vec4 in_spot;        // metres from the camera, and how tall
in vec4 in_look;        // picture, spin, how lit
uniform mat3 view;
uniform vec2 lens;
out float v_depth;
out vec2 v_uv;
flat out float v_page;
flat out float v_lit;
void main() {
    vec2 at = vec2[6](vec2(0, 0), vec2(1, 0), vec2(0, 1), vec2(0, 1), vec2(1, 0), vec2(1, 1))[gl_VertexID];
    v_uv = at;
    v_page = in_look.x;
    v_lit = in_look.z;
    float c = cos(in_look.y), s = sin(in_look.y);
    vec2 off = mat2(c, s, -s, c) * (at - 0.5) * in_spot.w;
    vec3 eye = view * in_spot.xyz + vec3(off, 0.0);     // flat to the screen
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""

SPRITE_FRAGMENT: Final = (
    """
#version 330 core
"""
    + DEPTH
    + """
uniform sampler2DArray pages;
in float v_depth;
in vec2 v_uv;
flat in float v_page;
flat in float v_lit;
out vec4 colour;
void main() {
    vec4 paint = texture(pages, vec3(v_uv, v_page));
    if (paint.a < 0.5) discard;
    colour = vec4(paint.rgb * v_lit, 1.0);
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

CELLS: Final = """
// Cells that crowd each other, as drying mud, foam and cooling rock do: how far to the nearest middle, how far to the
// line between it and the next, and a number of its own for each.
vec2 scatter(vec2 cell) {
    return fract(sin(vec2(dot(cell, vec2(127.1, 311.7)), dot(cell, vec2(269.5, 183.3)))) * 43758.5453);
}

vec3 crowd(vec2 at, float stir) {
    vec2 cell = floor(at), part = fract(at), best = vec2(0.0), mine = vec2(0.0);
    float near = 8.0;
    for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
        vec2 step = vec2(i, j), luck = scatter(cell + step);
        vec2 way = step + 0.5 + 0.42 * sin(stir + 6.2831 * luck) - part;
        float far = dot(way, way);
        if (far < near) { near = far; best = way; mine = luck; }
    }
    float line = 8.0;
    for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) {
        vec2 step = vec2(i, j), luck = scatter(cell + step);
        vec2 way = step + 0.5 + 0.42 * sin(stir + 6.2831 * luck) - part;
        if (dot(way - best, way - best) > 1e-4) line = min(line, dot(0.5 * (best + way), normalize(way - best)));
    }
    return vec3(sqrt(near), line, mine.x);
}

// What something this hot sends out by itself, 0 to 1 of the way from black rock to fresh magma. Brightness goes with the
// fourth power of the heat, and the hue from a dull red over orange to nearly white.
vec3 ember(float heat) {
    float t = 0.35 + 0.65 * clamp(heat, 0.0, 1.0);
    vec3 hue = mix(mix(vec3(0.75, 0.06, 0.01), vec3(1.0, 0.33, 0.04), smoothstep(0.35, 0.68, t)), vec3(1.0, 0.86, 0.42), smoothstep(0.68, 1.0, t));
    return hue * (0.05 + 1.5 * t * t * t * t);
}
"""

MOLTEN: Final = """
// Magma that stands: plates of rock that swim on it and grind along each other, with the heat between them. `at` in metres.
vec3 molten_at(vec2 at, float time, vec3 light) {
    float sway = 0.5 * sin(at.x * 0.31 + time * 0.13) + 0.5 * sin(at.y * 0.27 - time * 0.11);
    vec3 plate = crowd(at * 0.42 + sway * 0.3 + vec2(time * 0.012, 0.0), time * 0.10 + 2.0);
    vec3 small = crowd(at * 1.6 + sway, time * 0.16 + 7.0);
    float open_ = 1.0 - smoothstep(0.03, 0.12, plate.y), crack = exp(-7.0 * plate.y);
    vec3 rock = mix(vec3(0.07, 0.055, 0.058), vec3(0.14, 0.105, 0.10), plate.z) * (0.65 + 0.5 * smoothstep(0.0, 0.2, small.y)) * light;
    rock += ember(0.32) * (1.0 - smoothstep(0.0, 0.05, small.y)) * 0.7;
    return mix(rock + ember(0.55) * crack, ember(0.86 + 0.12 * sin(time * 0.7 + plate.z * 20.0)), open_) ;
}
"""

POOL_VERTEX: Final = """
#version 330 core
uniform vec4 spot;      // metres from the camera, and from the middle to the edge
uniform mat3 view;
uniform vec2 lens;
out vec3 v_flat;
out vec2 v_place;
out float v_depth;
void main() {
    float turn = 6.2831853 * float(gl_VertexID / 3 + (gl_VertexID % 3 == 2 ? 1 : 0)) / 48.0;
    v_place = gl_VertexID % 3 == 0 ? vec2(0.0) : vec2(sin(turn), cos(turn)) * spot.w * 1.15;
    v_flat = spot.xyz + vec3(v_place, 0.0);
    vec3 eye = view * v_flat;
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""

POOL_FRAGMENT: Final = (
    """
#version 330 core
"""
    + DEPTH
    + GAO
    + CELLS
    + MOLTEN
    + """
uniform bool magma;
uniform float part;     // how near its time is, 0 to 1
uniform float time;
uniform vec2 light;
uniform vec3 sun;
uniform vec4 spot;
in vec3 v_flat;
in vec2 v_place;
in float v_depth;
out vec4 colour;

float height(vec2 at) {
    float stir = 1.0 + 3.0 * part * part, far = length(at);
    return 0.5 * sin(far * 4.0 - time * 2.4 * stir) * exp(-far * 0.25) * (0.4 + part)
         + 0.3 * sin(at.x * 1.7 + time * 1.1) + 0.3 * sin(at.y * 2.1 - time * 0.9 + at.x * 0.6);
}

void main() {
    vec2 at = (floor(v_place * 5.0) + 0.5) / 5.0;       // water in cells, like everything else
    float here = height(at);
    vec3 normal = normalize(vec3(here - height(at + vec2(0.2, 0.0)), here - height(at + vec2(0.0, 0.2)), 1.6));
    // Clear at first. It darkens and sickens as its time comes.
    vec3 calm = mix(vec3(0.05, 0.22, 0.26), vec3(0.16, 0.46, 0.46), 0.5 + 0.5 * here);
    vec3 sick = mix(vec3(0.10, 0.02, 0.14), vec3(0.52, 0.10, 0.44), 0.5 + 0.5 * here);
    vec3 base = mix(calm, sick, smoothstep(0.35, 0.95, part));
    vec3 lit = base * gathered(Shade(light.x, light.y, 1.0), normal, sun, v_flat);
    float shine = pow(max(dot(reflect(normalize(v_flat), normal), sun), 0.0), 40.0) * light.y;
    lit += key * vec3(0.9, 0.95, 1.0) * shine * 0.6 + sick * 0.35 * smoothstep(0.5, 1.0, part) * (0.6 + 0.4 * sin(time * 3.0));
    float edge = smoothstep(0.75, 1.0, length(at) / spot.w);
    if (magma) {
        colour = vec4(molten_at(v_place * (1.6 + part), time * (2.0 + 5.0 * part), vec3(0.5 + 0.5 * light.x)) * (1.0 + 0.5 * part * sin(time * 3.0)), 1.0);
        gl_FragDepth = depth_at(v_depth, 0.0);
        return;
    }
    colour = vec4(lit + vec3(0.12, 0.16, 0.16) * edge * light.x, 0.86);
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)


FLOOD_VERTEX: Final = """
#version 330 core
in vec3 in_place;       // metres from the first cell of its basin
in float in_kind;       // 1 water, 2 magma, 3 sap
in vec2 in_deep;        // how deep, and how hot: for magma of what it had, for water of the boil
uniform vec3 shift;
uniform mat3 view;
uniform vec2 lens;
out vec3 v_flat;
out vec3 v_place;
out float v_depth;
out float v_deep;
out float v_hot;
flat out int v_kind;
void main() {
    v_place = in_place;
    v_flat = in_place + shift;
    v_kind = int(in_kind + 0.5);
    v_deep = in_deep.x;
    v_hot = in_deep.y;
    vec3 eye = view * v_flat;
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""

FLOOD_FRAGMENT: Final = (
    """
#version 330 core
"""
    + DEPTH
    + GAO
    + CELLS
    + """
uniform float time;
uniform vec2 light;
uniform vec3 sun;
in vec3 v_flat;
in vec3 v_place;
in float v_depth;
in float v_deep;
in float v_hot;
flat in int v_kind;
out vec4 colour;

float stir(vec2 at, float pace) {
    return 0.5 * sin(at.x * 2.3 + time * pace) * sin(at.y * 1.9 - time * pace * 0.8) + 0.3 * sin(at.x * 4.1 - at.y * 3.3 + time * pace * 1.7);
}

void main() {
    vec3 flat_normal = normalize(cross(dFdx(v_flat), dFdy(v_flat)));
    if (dot(flat_normal, v_flat) > 0.0) flat_normal = -flat_normal;
    vec3 at = (floor(v_place * 10.0) + 0.5) / 10.0;     // in cells, like everything else
    bool top = abs(flat_normal.z) > 0.5;
    vec2 on = top ? at.xy : vec2(at.x + at.y, at.z * 1.4 + time * (v_kind == 1 ? 2.2 : 0.25 * v_hot));    // it runs down its sides
    if (v_kind == 2) {
        // Plates of rock swim on it. They close up as it cools, and what shows between them dims as the heat behind it does.
        float sway = 0.22 * stir(on * 0.6, 0.30);
        vec3 plate = crowd(on * 1.5 + sway + vec2(time * 0.045, 0.0) * v_hot, time * 0.22 * v_hot + 2.0);
        float cold = 1.0 - v_hot, wide = mix(0.02, 0.32, v_hot * v_hot);
        float heat = clamp(v_hot + 0.18 * (plate.z - 0.5), 0.0, 1.0);
        float open_ = 1.0 - smoothstep(wide * 0.45, wide * 0.45 + 0.09, plate.y);
        float crack = exp(-9.0 * plate.y) * v_hot;          // and its light licks over their edges
        vec3 rock = mix(vec3(0.085, 0.066, 0.070), vec3(0.15, 0.115, 0.11), plate.z) * (0.7 + 0.5 * smoothstep(0.0, 0.25, plate.y));
        rock *= 0.35 + 0.65 * gathered(Shade(light.x, light.y, 1.0), flat_normal, sun, v_flat);
        vec3 fire = ember(heat + 0.10 * sin(time * 1.3 + plate.z * 20.0));
        colour = vec4(mix(rock + ember(0.45 * heat) * crack, fire, open_), 1.0);
    } else {
        float boils = v_kind == 1 ? smoothstep(0.72, 0.98, v_hot) : 0.0, pace = v_kind == 1 ? 1.6 : 0.35;
        float here = stir(on, pace);
        vec3 normal = normalize(flat_normal + 0.16 * vec3(here - stir(on + vec2(0.17, 0.0), pace), here - stir(on + vec2(0.0, 0.17), pace), 0.0));
        vec3 web = crowd(on * 1.9 + 0.35 * here, time * 0.9), fine = crowd(on * 3.4 - 0.5 * here + 7.0, time * 1.3);
        vec3 base = v_kind == 1 ? mix(vec3(0.16, 0.50, 0.56), vec3(0.03, 0.20, 0.34), clamp(v_deep, 0.0, 1.0))
                                : mix(vec3(0.42, 0.26, 0.05), vec3(0.78, 0.55, 0.16), 0.5 + 0.5 * here);
        base += (v_kind == 1 ? vec3(0.22, 0.36, 0.34) : vec3(0.25, 0.18, 0.06)) * (0.55 * exp(-14.0 * web.y) + 0.30 * exp(-16.0 * fine.y)) * light.y;    // light caught in it
        // Near the boil it seethes: bubbles that swell and burst, each in its own time, until it is all white.
        vec3 seethe = crowd(on * 4.5 + 0.2 * here, time * 5.0);
        float burst = fract(time * (1.2 + seethe.z) + seethe.z * 7.0);
        float bubble = smoothstep(0.10, 0.02, abs(seethe.x - 0.42 * burst)) * (1.0 - burst);
        base = mix(base, vec3(0.90, 0.96, 0.97), boils * clamp(0.28 + bubble + 0.4 * (1.0 - smoothstep(0.0, 0.12, seethe.y)), 0.0, 1.0));
        vec3 lit = base * gathered(Shade(light.x, light.y, 1.0), normal, sun, v_flat);
        lit += key * vec3(0.9, 0.95, 1.0) * pow(max(dot(reflect(normalize(v_flat), normal), sun), 0.0), 40.0) * light.y * 0.6;
        colour = vec4(lit, v_kind == 1 ? min(0.55 + 0.33 * clamp(v_deep, 0.0, 1.0) + 0.35 * boils, 1.0) : 0.92);
    }
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

MIST_VERTEX: Final = (
    """
#version 330 core
"""
    + GAO
    + """
uniform vec3 sun;
in vec4 in_spot;        // metres from the camera, and how wide
in vec3 in_look;        // how solid, a number of its own, and how much light gets to it
uniform mat3 view;
uniform vec2 lens;
out vec2 v_at;
out float v_over;       // the water, in metres, for fog
out float v_depth;
flat out float v_solid;
flat out float v_own;
flat out float v_wide;
flat out vec3 v_lit;
void main() {
    vec2 at = vec2[6](vec2(-1, -1), vec2(1, -1), vec2(-1, 1), vec2(-1, 1), vec2(1, -1), vec2(1, 1))[gl_VertexID];
    v_solid = in_look.x;
    v_own = in_look.y;
    vec3 eye = view * in_spot.xyz + vec3(at * 0.5 * in_spot.w * vec2(1.0, in_spot.w > 6.0 ? mix(0.42, 1.0, abs(view[2][2])) : 1.0), 0.0);  // fog lies flat
    v_wide = in_spot.w;
    v_over = in_spot.w > 6.0 ? 1.3 + (transpose(view) * eye).z - in_spot.z : 9.0;
    // Lit once for all of it: there are many, and they lie over each other.
    float open_ = abs(in_look.z);
    v_lit = 0.35 * mix(vec3(1.0), dome, 0.8) + 0.65 * gathered(Shade(open_, 0.8 * open_, 1.0), vec3(0.0, 0.0, 1.0), sun, in_spot.xyz);
    if (in_look.z < 0.0) v_lit = (v_lit + 0.12) * vec3(0.86, 0.80, 0.28);      // the bad air of a mine
    v_at = at;
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""
)

MIST_FRAGMENT: Final = (
    """
#version 330 core
"""
    + DEPTH
    + """
uniform float time;
in vec2 v_at;
in float v_over;
in float v_depth;
flat in float v_solid;
flat in float v_own;
flat in float v_wide;
flat in vec3 v_lit;
out vec4 colour;

float lump(vec2 at) {
    vec2 cell = floor(at), f = fract(at);
    f = f * f * (3.0 - 2.0 * f);
    vec4 c;
    for (int i = 0; i < 4; i++) c[i] = fract(sin(dot(cell + vec2(i & 1, i >> 1), vec2(12.9898, 78.233)) + v_own) * 43758.5453);
    return mix(mix(c.x, c.y, f.x), mix(c.z, c.w, f.x), f.y);
}

void main() {
    if (v_depth < 0.1) discard;
    float far = length(v_at);
    if (far > 1.0) discard;
    vec2 at = (floor(v_at * v_wide * 6.0) + 0.5) / (v_wide * 6.0);     // in cells, like everything else
    float body = lump(at * 1.7 + vec2(time * 0.11, -time * 0.23)) * 0.65 + lump(at * 3.9 - vec2(time * 0.17, time * 0.31)) * 0.35;
    float solid = v_solid * smoothstep(1.0, 0.25, length(at) + 0.55 * (0.5 - body)) * (0.55 + 0.45 * body);
    solid *= smoothstep(0.1 * v_wide, v_wide, v_depth);         // it does not slap one in the face
    solid *= smoothstep(0.0, 1.6, v_over);          // and thins out toward the water, with no edge there
    if (solid < 0.004) discard;
    vec3 normal = normalize(vec3(v_at.x, v_at.y, 0.9));
    vec3 lit = vec3(0.93, 0.95, 0.98) * v_lit;
    lit *= 0.80 + 0.16 * normal.y + 0.24 * body;
    colour = vec4(lit, solid);
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

GLASS_VERTEX: Final = """
#version 330 core
in vec3 in_place;       // metres, in the piece's own directions
in vec3 in_normal;
in vec3 in_low;         // the pane it is on
in vec3 in_high;
in vec4 in_spot;        // where the piece stands, and its quarter turns
uniform vec3 shift;
uniform mat3 view;
uniform vec2 lens;
out vec3 v_flat;
out vec3 v_place;
out vec3 v_way;         // the line of sight, in the piece's own directions
flat out vec3 v_normal;
flat out vec3 v_side;
flat out vec3 v_low;
flat out vec3 v_high;
out float v_depth;
vec2 turned(vec2 at, int turn) {
    return turn == 0 ? at : turn == 1 ? vec2(-at.y, at.x) : turn == 2 ? -at : vec2(at.y, -at.x);
}
void main() {
    int turn = int(in_spot.w + 0.5);
    v_flat = in_spot.xyz + shift + vec3(turned(in_place.xy, turn), in_place.z);
    v_way = vec3(turned(v_flat.xy, (4 - turn) % 4), v_flat.z);
    v_place = in_place;
    v_side = in_normal;
    v_normal = vec3(turned(in_normal.xy, turn), in_normal.z);
    v_low = in_low;
    v_high = in_high;
    vec3 eye = view * v_flat;
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""

GLASS_FRAGMENT: Final = (
    """
#version 330 core
"""
    + _AIR
    + DEPTH
    + GAO
    + """
uniform bool adds;      // first what gets through, then what is thrown back
uniform bool icy;       // ice is glass that is blue, cloudy, and full of cracks
uniform bool ghostly;   // and what spirits hold up is hardly there, and glows
uniform float time;
in vec3 v_flat;
in vec3 v_place;
in vec3 v_way;
flat in vec3 v_normal;
flat in vec3 v_side;
flat in vec3 v_low;
flat in vec3 v_high;
in float v_depth;
out vec4 colour;
void main() {
    // Bent on the way in, as light is: the way through is a little steeper than the line of sight.
    vec3 way = refract(normalize(v_way), v_side, 1.0 / 1.45);
    vec3 far = (mix(v_low, v_high, step(0.0, way)) - v_place) / (abs(way) + 1e-5) * sign(way);
    float deep = max(min(far.x, min(far.y, far.z)), 0.0);
    vec3 out_at = v_place + way * deep;
    float face = max(dot(normalize(-v_flat), v_normal), 0.0);
    float mirror = 0.04 + 0.96 * pow(1.0 - face, 5.0);
    if (!adds) {
        vec3 through = ghostly ? vec3(0.62, 0.74, 0.86) : icy ? 0.62 * exp(-deep * vec3(1.9, 0.75, 0.50)) : exp(-deep * vec3(0.95, 0.26, 0.42));
        colour = vec4(mix(through * (1.0 - mirror), vec3(1.0), haze(length(v_flat), altitude, altitude + v_flat.z)), 1.0);
    } else {
        vec3 back = reflect(normalize(v_flat), v_normal);
        float open = gathered(Shade(1.0, 0.0, 1.0), vec3(0.0, 0.0, 1.0), sun, v_flat).b;     // the sky it could throw back, or the lamps
        vec3 sky = mix(haze_colour(), vec3(0.18, 0.34, 0.66) * airlight, clamp(back.z * 1.4, 0.0, 1.0));
        vec3 shine = sky * mirror * min(open * 2.0, 1.2) + key * vec3(1.0, 0.95, 0.85) * pow(max(dot(back, sun), 0.0), 220.0) * 1.4;
        // The edges catch the light, on this side and faintly on the far one.
        vec3 near_rim = min(v_place - v_low, v_high - v_place), far_rim = min(out_at - v_low, v_high - out_at);
        near_rim += abs(v_side) * 9.0;
        float rim = 1.0 - smoothstep(0.006, 0.030, min(near_rim.x, min(near_rim.y, near_rim.z)));
        float second = far_rim.x + far_rim.y + far_rim.z - min(far_rim.x, min(far_rim.y, far_rim.z)) - max(far_rim.x, max(far_rim.y, far_rim.z));
        float inner = 1.0 - smoothstep(0.006, 0.030, second);
        // A little of its own green, where there is much of it.
        vec3 body = vec3(0.05, 0.16, 0.12) * (1.0 - exp(-deep * 0.9)) * open;
        if (icy) {
            vec3 at = floor(v_place * 8.0 + 0.01);
            float grain = fract(sin(dot(at, vec3(12.9898, 78.233, 37.719))) * 43758.5453);
            body = mix(vec3(0.24, 0.40, 0.50), vec3(0.46, 0.60, 0.68), grain * grain) * open * (0.55 + 0.45 * v_normal.z);
            rim = 0.0; inner = 0.0;     // one piece grows into the next, and what is between them hardly shows
            float shown = smoothstep(0.3, 0.8, abs(v_normal.z)) * 0.8 + 0.2;
            shine *= shown; body *= shown;
        }
        if (ghostly) {      // rings run out from the middle of it, where a foot was
            float ring = sin(length(v_place.xy) * 16.0 - time * 5.0);
            body = vec3(0.10, 0.30, 0.62) * (0.35 + 0.45 * ring * ring * ring * ring) * (0.35 + 0.65 * abs(v_normal.z));
            shine = vec3(0.45, 0.75, 1.0) * (0.8 * rim + 0.2 * inner);
        }
        colour = vec4(shine + body + vec3(0.30, 0.42, 0.40) * open * (0.75 * rim + 0.22 * inner * exp(-deep)), 1.0);
        colour.rgb *= 1.0 - haze(length(v_flat), altitude, altitude + v_flat.z);
    }
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

EMBER_FRAGMENT: Final = (
    """
#version 330 core
"""
    + DEPTH
    + """
in float v_depth;
flat in vec3 v_hue;
out vec4 colour;
void main() {
    colour = vec4(v_hue, 1.0);
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

# Where it is always spring, autumn or winter: world/seasons.py says the same, and what it means. For a program that has `hash`, `v_first` and the rest.
SEASONS: Final = """
uniform int seasoned;       // what the seed does to the hash
float frayed(ivec2 first, vec2 on, int size) {
    vec2 f = (vec2(first % size) + on + 0.5) / float(size);
    ivec2 cell = first / size + ivec2(floor(f));
    f = fract(f);
    f = f * f * (3.0 - 2.0 * f);
    float sum = 0.0;
    for (int i = 0; i < 4; i++) {
        float luck = float(hash(uvec2(cell + ivec2(i & 1, i >> 1)) + uint(seasoned + size)) >> 8) / 16777215.0;
        sum += luck * ((i & 1) == 1 ? f.x : 1.0 - f.x) * (i >> 1 == 1 ? f.y : 1.0 - f.y);
    }
    return sum - 0.5;
}
vec3 seasons(ivec2 first, vec2 on, float humid) {       // how much spring, autumn and winter
    const int size = WIDE;
    float bears = smoothstep(DRY - 0.04, DRY + 0.02, humid) * (1.0 - smoothstep(WET - 0.02, WET + 0.04, humid));
    vec2 inland = min(vec2(first) + on, vec2(FACE - 1 - first) - on);
    bears *= smoothstep(0.0, float(size / 4), min(inland.x, inland.y));
    if (bears <= 0.0) return vec3(0.0);
    vec2 f = (vec2(first % size) + on + 0.5) / float(size);
    ivec2 cell = first / size + ivec2(floor(f));
    f = fract(f);
    f = f * f * (3.0 - 2.0 * f);
    vec3 sum = vec3(0.0);
    for (int i = 0; i < 4; i++) {
        int roll = int(hash(uvec2(cell + ivec2(i & 1, i >> 1)) + uint(seasoned)) >> 24);
        float part = ((i & 1) == 1 ? f.x : 1.0 - f.x) * (i >> 1 == 1 ? f.y : 1.0 - f.y);
        if (roll < LUCK0) sum.x += part; else if (roll < LUCK1) sum.y += part; else if (roll < LUCK2) sum.z += part;
    }
    if (max(sum.x, max(sum.y, sum.z)) < 0.09) return vec3(0.0);     // the edge is not frayed farther than that
    sum += 0.5 * frayed(first, on, size / 4) + 0.14 * frayed(first, on, size / 32);
    sum = smoothstep(0.42, 0.58, sum);
    return sum / max(sum.x + sum.y + sum.z, 1.0) * bears;
}
""".replace("WIDE", str(WIDE)).replace("DRY", f"{DRY / 65536:.6f}").replace("WET", f"{WET / 65536:.6f}").replace("LUCK0", str(LUCK[0])).replace("LUCK1", str(LUCK[1])).replace("LUCK2", str(LUCK[2]))
HASH: Final = """
const int FACE = 16777200;      // quads across a face of the planet
uint hash(uvec2 p) {
    uint h = p.x * 0x9E3779B1u ^ p.y * 0x85EBCA77u;
    h ^= h >> 15; h *= 0x2C1B3C6Du;
    h ^= h >> 12; h *= 0x297A2D39u;
    return h ^ (h >> 15);
}
"""

GROUND_VERTEX: Final = (
    """
#version 330 core
"""
    + BEND
    + """
uniform isampler2D corners;   // height, climate, water: three to a corner

in vec3 in_place;       // metres east and north of the camera, metres per quad
in ivec4 in_segment;    // slot, level | turn << 8, first quad x, first quad y
in vec3 in_glide;       // the slot it comes from or -1, how far along it is, and how many metres deeper its skirt hangs

uniform mat3 view;      // rows: right, up, forward
uniform vec2 lens;      // focal length over aspect, focal length
uniform int camera_z;   // steps
uniform float planet_radius;
uniform bool water;     // draw the water over this ground instead

centroid out vec3 v_bent;        // position on the ball, camera at the origin
centroid out vec3 v_climate;     // humidity, mountain, ravine
centroid out float v_height;     // ground, metres above the sea
centroid out float v_shore;      // and above whatever water stands here, as a shore of the sea would count it
centroid out vec3 v_flat;        // position before the planet bends it
centroid out vec3 v_normal;
centroid out vec2 v_quad;        // 4 m quads from the segment's first quad
centroid out float v_depth;
flat out ivec2 v_first;
flat out int v_level;
flat out int v_slot;
flat out int v_cut;     // 1 on the walls of a hole
flat out int v_turn;    // from the grain of the ground to the camera's
out vec3 v_even;        // where in the pictures and how high: not centroid, so what it changes by from dot to dot is right at edges too
flat out float v_least; // no part of this segment is nearer than this
centroid out vec3 v_shade;       // sky, sun, corner
centroid out float v_under;      // metres below the untouched surface
centroid out float v_ice;        // whether the water here is frozen
centroid out float v_fresh;      // and whether it is no sea
centroid out float v_polar;      // how much of a pole this is

const int SIDE = 32;
const int STORED = 34;      // one extra corner all round, for slopes

ivec3 stored_in(int slot, ivec2 corner) {
    ivec2 at = ivec2(slot % 4 * STORED * STORED + (corner.y + 1) * STORED + corner.x + 1, slot / 4);
    return texelFetch(corners, at, 0).xyz;
}

ivec3 stored(ivec2 corner) {
    return stored_in(in_segment.x, corner);
}

// Land that has just been finished rises or sinks there from its base.
int glided(int height, ivec2 corner) {
    if (in_glide.x < 0.0) return height;
    int was = stored_in(int(in_glide.x), corner).x;
    return was + int(float(height - was) * in_glide.y);
}

int height_at(ivec2 corner) {
    return glided(stored(corner).x, corner);
}
"""
    + TURN
    + HASH
    + SEASONS
    + """
// Where a corner of the segment stands inside its square, by the camera's grain.
ivec2 seat(ivec2 at, int turn) {
    const int far = SIDE - 1;
    return turn == 0 ? at : turn == 1 ? ivec2(far - at.y, at.x)
         : turn == 2 ? far - at : ivec2(at.y, far - at.x);
}

void main() {
    ivec2 corner = ivec2(gl_VertexID % SIDE, gl_VertexID / SIDE);
    bool skirt = gl_VertexID >= SIDE * SIDE;
    if (skirt) {            // a second copy of the rim, one edge after another
        int side = (gl_VertexID - SIDE * SIDE) / SIDE;
        corner = side == 0 ? ivec2(corner.x, 0) : side == 1 ? ivec2(corner.x, SIDE - 1)
               : side == 2 ? ivec2(0, corner.x) : ivec2(SIDE - 1, corner.x);
    }
    int level = in_segment.y & 255, turn = in_segment.y >> 8;
    vec2 seated = vec2(seat(corner, turn));
    ivec3 here = stored(corner);
    int height = glided(here.x, corner);
    v_ice = float(here.y >> 25 & 1);
    v_polar = float(here.y >> 26 & 31) / 31.0;
    v_height = float(height) / 1024.0;
    v_climate = vec3(here.y & 255, here.y >> 8 & 255, here.y >> 16 & 255) / 255.0;
    if (in_glide.x >= 0.0) {
        int was = stored_in(int(in_glide.x), corner).y;
        v_climate = mix(vec3(was & 255, was >> 8 & 255, was >> 16 & 255) / 255.0, v_climate, in_glide.y);
    }
    // A lake has a narrow beach, and a pool in a ravine has bare rock.
    v_shore = here.z == 0 ? v_height : float(height - here.z) / 1024.0 * 6.0 + 60.0 * smoothstep(0.1, 0.3, v_climate.z);
    vec2 slope = vec2(height_at(corner + ivec2(1, 0)) - height_at(corner - ivec2(1, 0)),
                      height_at(corner + ivec2(0, 1)) - height_at(corner - ivec2(0, 1)));
    v_normal = normalize(vec3(quarter(-slope, turn) / 1024.0, 2.0 * in_place.z));
    // Open land shades itself a little: hollows see less sky than crests.
    float ring = 0.25 * float(height_at(corner + ivec2(1, 0)) + height_at(corner - ivec2(1, 0))
                            + height_at(corner + ivec2(0, 1)) + height_at(corner - ivec2(0, 1)));
    float hollow = (ring - float(height)) / 1024.0 / in_place.z;
    v_shade = vec3(clamp(1.0 - 2.2 * hollow, 0.45, 1.12), 1.0, 1.0);
    vec2 aside = max(max(in_place.xy, -in_place.xy - 31.0 * in_place.z), 0.0);
    v_least = max(0.3 * length(aside), 0.0);
    // Skirts hang below the rim and hide the gap where two LODs meet. They keep the
    // rim's normal, so they shade like the ground they patch.
    v_under = 0.0;
    if (skirt) {
        // The finest land only meets coarser land far off. Nearer, a hand's depth covers
        // the hairline joins, and a full skirt would hang into caves.
        vec2 away = in_place.xy + seated * in_place.z;
        height -= (level == 0 && length(away) < 900.0 ? 150 : int(in_place.z * 1024.0)) + int(in_glide.z * 1024.0);
    }
    if (water) {
        height = here.z;
        v_height = float(glided(here.x, corner) - here.z) / 1024.0;     // of the bed, from the water
    }
    // Subtract as integers, then convert: no jitter at any altitude.
    v_flat = vec3(in_place.xy + seated * in_place.z, float(height - camera_z) / 1024.0);
    v_quad = vec2(corner) * in_place.z / 4.0;
    v_first = in_segment.zw;
    v_level = level;
    v_fresh = here.z > 0 ? 1.0 : 0.0;
    if (water && here.z > 0 && (here.z & 1) == 0 && v_polar < 0.25 && seasons(v_first, v_quad, v_climate.x).z >= 0.5) v_ice = 1.0;      // lakes of an everlasting winter
    v_slot = in_segment.x;
    v_cut = 0;
    v_turn = turn;
    v_even = vec3(v_quad, v_height);
    if (skirt) v_even.z -= in_glide.z;  // by which the other shader knows it

    v_bent = bend(v_flat, float(height) / 1024.0, planet_radius);
    vec3 eye = view * v_bent;
    v_depth = eye.z;
    // Depth is written per pixel, so clip z only has to cut what is behind us.
    gl_Position = vec4(eye.xy * lens, eye.z - 0.1, eye.z);
}
"""
)

CUT_VERTEX: Final = (
    """
#version 330 core
"""
    + BEND
    + TURN
    + """
in vec3 in_position;    // metres from the column's corner, height from its base
in vec3 in_normal;
in vec3 in_climate;
in float in_under;      // below zero marks the untouched surface
in vec3 in_shade;       // sky, sun, corner, from world/shade.py

uniform mat3 view;
uniform vec2 lens;
uniform float planet_radius;
uniform vec3 corner;    // metres from the camera to the column's corner and base
uniform float base;     // metres above the sea
uniform ivec2 first;    // the column's first quad
uniform int turn;       // from the column's grain to the camera's

centroid out vec3 v_flat;
centroid out vec3 v_normal;
centroid out vec3 v_climate;
centroid out float v_height;
centroid out float v_shore;
centroid out vec2 v_quad;
centroid out float v_depth;
centroid out float v_under;
flat out ivec2 v_first;
flat out int v_level;
flat out int v_slot;
flat out int v_cut;
flat out int v_turn;
out vec3 v_even;
flat out float v_least;
centroid out vec3 v_shade;
centroid out float v_polar;

void main() {
    v_shade = in_shade;
    v_least = 0.0;
    // Turned about the middle of its 16 m square.
    v_flat = vec3(quarter(in_position.xy - 8.0, turn) + 8.0, in_position.z) + corner;
    v_normal = vec3(quarter(in_normal.xy, turn), in_normal.z);
    v_polar = step(1.5, in_climate.x);  // told by adding two to how humid it is: see Sheet in field.py
    v_climate = vec3(in_climate.x - 2.0 * v_polar, in_climate.yz);
    v_height = v_shore = in_position.z + base;
    v_quad = in_position.xy / 4.0;
    v_under = max(in_under, 0.0);
    v_cut = in_under < 0.0 ? 0 : 1;
    v_turn = turn;
    v_even = vec3(v_quad, v_height);
    v_first = first;
    v_level = 0;
    v_slot = -1;
    vec3 eye = view * bend(v_flat, v_height, planet_radius);     // as the land does, so they meet
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.1, eye.z);
}
"""
)

# The rock of cliffs, which stands on the land and is painted as it is: see bluffs.py.
BLUFF_VERTEX: Final = (
    """
#version 330 core
"""
    + BEND
    + """
in vec3 in_position;    // metres from the corner of its square, and from its base
in float in_above;      // how far that is above the land
in float in_climate;    // of the land: three parts of 8 bits
in float in_look;       // how the land leans, east and north, and how open it is here

uniform mat3 view;
uniform vec2 lens;
uniform float planet_radius;
uniform vec3 corner;    // metres from the camera to the corner and the base
uniform float base;     // metres above the sea
uniform ivec2 first;    // the first quad

centroid out vec3 v_flat;
centroid out vec3 v_normal;
centroid out vec3 v_climate;
centroid out float v_height;
centroid out float v_shore;
centroid out vec2 v_quad;
centroid out float v_depth;
centroid out float v_under;
flat out ivec2 v_first;
flat out int v_level;
flat out int v_slot;
flat out int v_cut;
flat out int v_turn;
out vec3 v_even;
flat out float v_least;
centroid out vec3 v_shade;
centroid out float v_polar;

void main() {
    int climate = int(in_climate), look = int(in_look);
    v_flat = in_position + corner;
    float down = (in_above + 0.25) * smoothstep(215.0, 255.0, length(v_flat.xy));     // the farthest of it rises out of the land
    v_flat.z -= down;
    vec2 lean = (vec2(look & 255, look >> 8 & 255) - 128.0) / 127.0;
    v_normal = vec3(lean, sqrt(max(1.0 - dot(lean, lean), 0.01)));
    v_climate = vec3(climate & 255, climate >> 8 & 255, climate >> 16 & 255) / 255.0;
    v_polar = v_least = 0.0;
    v_shade = vec3(1.0, 1.0, float(look >> 16 & 255) / 170.0);
    v_height = v_shore = in_position.z - down + base;
    v_quad = in_position.xy / 4.0;
    v_under = in_above - down;
    v_cut = 2;
    v_turn = v_level = 0;
    v_slot = -1;
    v_even = vec3(v_quad, v_height);
    v_first = first;
    vec3 eye = view * bend(v_flat, v_height, planet_radius);
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.1, eye.z);
}
"""
)

SEA_FRAGMENT: Final = (
    """
#version 330 core
"""
    + _AIR
    + DEPTH
    + CELLS
    + MOLTEN
    + """
uniform vec4 crater;    // of the volcano: metres east and north of the camera, how far its slopes go, and how far its lake
uniform float time;
uniform vec2 afloat;    // the camera, in quads, within one round of the waves
centroid in vec3 v_bent;
centroid in vec3 v_flat;
centroid in vec2 v_quad;
centroid in float v_depth;
centroid in float v_height;      // of the bed, from the water
flat in float v_least;
flat in ivec2 v_first;
centroid in float v_ice;
centroid in float v_fresh;
out vec4 colour;

// Ice, seen from above: lines where it cracked, and how much snow lies on it. By the metre.
vec2 spot_in(vec2 cell) {
    return fract(sin(vec2(dot(cell, vec2(127.1, 311.7)), dot(cell, vec2(269.5, 183.3)))) * 43758.5453);
}
float cracks(vec2 at) {
    vec2 cell = floor(at), f = fract(at);
    float first = 9.0, second = 9.0;
    for (int i = 0; i < 9; i++) {
        vec2 to = vec2(i % 3 - 1, i / 3 - 1);
        vec2 off = to + spot_in(cell + to) - f;
        float far = dot(off, off);
        if (far < first) { second = first; first = far; } else second = min(second, far);
    }
    return sqrt(second) - sqrt(first);
}

// Waves whose lengths divide 480 quads, so they can be counted from the camera.
vec2 wave(vec2 at, vec2 turns, float speed, float tall) {
    float phase = 6.2831853 * dot(at, turns) / 480.0 + time * speed;
    return turns * (cos(phase) * tall);
}

void main() {
    if (v_height > 1.0) discard;
    float depth = max(-v_height, 0.0);
    float to_crater = length(v_flat.xy - crater.xy);
    if (to_crater < crater.w) {
        vec2 metres = mod(vec2(v_first % 1024) + v_quad, 1024.0) * 4.0;
        float air = haze(length(v_flat), altitude, 0.0);
        float dots = max(length(dFdx(v_quad)), length(dFdy(v_quad))) * 4.0;      // metres to a dot: farther off the plates are larger, or they would only flicker
        float larger = log2(max(dots * 3.0, 1.0)), step_ = floor(larger);
        vec3 light = 0.5 * dome + 0.5 * key;
        vec3 fire = mix(molten_at(metres * 0.35 / exp2(step_), time / exp2(step_), light), molten_at(metres * 0.35 / exp2(step_ + 1.0), time / exp2(step_ + 1.0), light), larger - step_);
        colour = vec4(mix(fire + ember(0.6) * 0.16, haze_colour(), air), 1.0);
        gl_FragDepth = depth_at(v_depth, v_least);
        return;
    }
    vec3 look = normalize(v_bent);
    vec2 at = afloat + v_flat.xy / 4.0;
    float calm = 1.0 - smoothstep(0.05, 0.6, max(fwidth(v_quad.x), fwidth(v_quad.y)));
    vec2 tilt = wave(at, vec2(97, 41), 1.1, 0.00045) + wave(at, vec2(-53, 122), 1.4, 0.0004)
              + wave(at, vec2(211, -160), 2.1, 0.00025) + wave(at, vec2(-307, -251), 2.9, 0.00018);
    vec3 normal = normalize(vec3(-tilt * calm, 1.0));

    vec3 body = mix(vec3(0.16, 0.52, 0.54), vec3(0.02, 0.13, 0.27), 1.0 - exp(-depth / 45.0));
    body = mix(body, vec3(0.006, 0.028, 0.060), v_fresh * (1.0 - exp(-max(depth - 25.0, 0.0) / 90.0)));       // a great lake is black over its deeps
    body *= 0.55 * dome + 0.5 * key * max(sun.z, 0.0);
    float glance = 0.03 + 0.97 * pow(1.0 - clamp(abs(dot(look, normal)), 0.0, 1.0), 5.0);
    glance *= 0.75;
    vec3 mirror = reflect(look, normal);
    vec3 sky = mix(haze_colour(), blue(), clamp(mirror.z * 1.6, 0.0, 1.0));
    vec3 lit = mix(body, sky, glance);
    lit += key * vec3(1.0, 0.9, 0.7) * pow(max(dot(mirror, sun), 0.0), 220.0) * 0.9 * calm;
    if (v_ice > 0.5 && to_crater > crater.z) {
        vec2 metres = mod(vec2(v_first % 256) + v_quad, 256.0) * 4.0;
        float fine = 1.0 - smoothstep(0.05, 0.5, max(fwidth(v_quad.x), fwidth(v_quad.y)) * 4.0);
        float wide = 1.0 - smoothstep(0.02, 0.09, cracks(metres / 7.0)), thin = 1.0 - smoothstep(0.02, 0.10, cracks(metres / 1.9 + 3.7));
        float snow = 0.5 + 0.25 * sin(metres.x / 5.3 + 2.0 * sin(metres.y / 9.1)) + 0.25 * sin(metres.y / 4.1 + 1.7 * sin(metres.x / 7.7));
        vec3 ice = mix(vec3(0.58, 0.78, 0.86), vec3(0.38, 0.60, 0.74), 1.0 - exp(-depth / 6.0));
        ice = mix(ice, vec3(0.86, 0.94, 0.98), fine * (0.55 * wide + 0.25 * thin));
        ice = mix(ice, vec3(0.93, 0.95, 0.98), smoothstep(0.55, 0.80, snow) * 0.85);
        ice *= 0.42 * dome + 0.62 * key * max(sun.z, 0.0);
        float shiny = 0.02 + 0.5 * pow(1.0 - clamp(-look.z, 0.0, 1.0), 5.0);
        ice = mix(ice, mix(haze_colour(), blue(), 0.5), shiny);
        ice += key * vec3(1.0, 0.95, 0.85) * pow(max(dot(reflect(look, vec3(0.0, 0.0, 1.0)), sun), 0.0), 90.0) * 0.6;
        float through = haze(length(v_flat), altitude, 0.0);
        colour = vec4(mix(ice, haze_colour(), through), max(0.93, through));
        gl_FragDepth = depth_at(v_depth, v_least);
        return;
    }
    float foam = smoothstep(0.55 + 0.25 * sin(time * 0.9 + 0.02 * dot(at, vec2(97, 41))), 0.0, depth) * calm;
    lit = mix(lit, vec3(0.92) * (0.5 * dome + 0.5 * key), foam * 0.7);
    vec3 lies = normalize(cross(dFdx(v_flat), dFdy(v_flat)));       // and white where it falls
    float falls = v_fresh * smoothstep(0.03, 0.35, length(lies.xy)) * (0.75 + 0.25 * sin(time * 5.0 + dot(at, vec2(1.9, 2.3))));
    lit = mix(lit, vec3(0.92) * (0.5 * dome + 0.5 * key), falls * 0.85);
    foam = max(foam, falls);

    float solid = max(max(0.30 + 0.68 * (1.0 - exp(-depth / 7.0)), glance), foam);
    float air = haze(length(v_flat), altitude, 0.0);
    colour = vec4(mix(lit, haze_colour(), air), max(solid, air));
    gl_FragDepth = depth_at(v_depth, v_least);
}
"""
)

# Is the land here drawn by the cube-field instead?
_BROKEN: Final = """
bool broken(vec2 quad_, int slot) {
    // Beside an unbroken quad the land runs on a hand's width, to cover the join.
    // Edge pixels can be sampled just outside the segment, so come back in first.
    vec2 at = clamp(quad_, 0.0, 31.0);
    int all_ = 1;
    for (int i = 0; i < 4; i++) {
        ivec2 quad = ivec2(floor(at + 0.06 * vec2(i & 1, i >> 1) - 0.03));
        all_ &= texelFetch(corners, ivec2(slot % 4 * 1156 + (quad.y + 1) * 34 + quad.x + 1, slot / 4), 0).y >> 24;
    }
    return (all_ & 1) == 1;
}
"""

_GROUND: Final = (
    """
#version 330 core
"""
    + _AIR
    + DEPTH
    + GAO
    + TURN
    + CELLS
    + """
uniform vec4 crater;            // of the volcano: metres east and north of the camera, how far its slopes go, and how far its lake
uniform sampler2DArray ground;  // grass, dry grass, dirt, rock, sand, snow, rock in beds
uniform sampler2DArray relief;  // and of each, how it leans east and north, how high it stands, how it shines
uniform bool deep;              // whether what is near has depth
uniform vec4 scorches[24]; // where fire has been, from the camera, and how wide
uniform vec2 laid = vec2(0.0);  // how wet it is, and how much snow lies
uniform bool show_levels;

centroid in vec3 v_flat;
centroid in vec3 v_normal;
centroid in vec3 v_climate;
centroid in float v_height;
centroid in float v_polar;
centroid in float v_shore;
centroid in vec2 v_quad;
centroid in float v_depth;
centroid in float v_under;
flat in ivec2 v_first;
flat in int v_level;
flat in int v_slot;
flat in int v_cut;
flat in int v_turn;
in vec3 v_even;
flat in float v_least;
centroid in vec3 v_shade;
uniform isampler2D corners;
out vec4 colour;

"""
    + _BROKEN
    + HASH
    + SEASONS
    + """

vec3 over_x, over_y;        // how much `v_even` changes to the next dot, across and up

// Smooth patches of colour, `size` quads wide. They fade out at the edges of a face, where
// the next one has patches of its own. Colour only: never height.
float patches(int size) {
    ivec2 first = v_first / size;
    vec2 at = (vec2(v_first % size) + v_quad) / float(size);
    vec2 across = abs(over_x.xy) + abs(over_y.xy);
    float blur = max(across.x, across.y) / float(size);
    ivec2 cell = ivec2(floor(at));
    vec2 f = at - vec2(cell);
    f = f * f * (3.0 - 2.0 * f);
    vec4 c;
    for (int i = 0; i < 4; i++) {
        ivec2 q = first + cell + ivec2(i & 1, i >> 1);
        c[i] = float(hash(uvec2(q) + uint(size)) >> 8) / 16777215.0;
    }
    float value = mix(mix(c.x, c.y, f.x), mix(c.z, c.w, f.x), f.y);
    vec2 inland = min(vec2(v_first) + v_quad, vec2(FACE - v_first) - v_quad);
    float edge = 1.0 - smoothstep(0.0, float(size), min(inland.x, inland.y));
    return mix(value, 0.5, max(edge, smoothstep(0.3, 1.0, blur)));      // fade before it shimmers
}

// Metres from its lowest to its highest dot, and how often it repeats in a quad. From view/soil.py.
const float TALL[11] = float[11](0.10, 0.09, 0.02, 0.20, 0.12, 0.11, 0.22, 0.09, 0.08, 0.07, 0.05);
const float OFTEN[11] = float[11](1.0, 1.0, 1.0, 0.5, 0.5, 0.5, 0.5, 2.0, 2.0, 2.0, 2.0);
const int GRASS = 0, DRY = 1, DIRT = 2, ROCK = 3, SAND = 4, SNOW = 5, BEDS = 6, FALLEN = 7, MEADOW = 8, FLOOR = 9, THIN = 10;

vec2 uv, uv_x, uv_y;        // where in the pictures, in quads, and how that changes over the screen

float stretch = 0.0;        // the farther off, the larger the pictures: four times as wide for every one of this

struct Skin { vec3 colour; vec4 form; };

Skin skin_at(int which, float size) {
    float often = OFTEN[which] / size;
    vec3 at = vec3(uv * often + 0.37 * (size - 1.0), float(which));
    vec4 form = textureGrad(relief, at, uv_x * often, uv_y * often);
    form.xy = mix(vec2(0.5), form.xy, 1.0 / size);      // as tall as ever, and so not as steep
    return Skin(textureGrad(ground, at, uv_x * often, uv_y * often).rgb, form);
}

// One size melts into the next, so that nothing is ever seen to repeat, and nothing jumps.
Skin skin_of(int which) {
    float step_ = floor(stretch), part = stretch - step_;
    Skin skin = skin_at(which, exp2(2.0 * step_));
    if (part > 0.004) {
        Skin next = skin_at(which, exp2(2.0 * step_ + 2.0));
        float over = clamp(part + 1.2 * (next.form.z - skin.form.z) * part * (1.0 - part), 0.0, 1.0);
        skin = Skin(mix(skin.colour, next.colour, over), mix(skin.form, next.form, over));
    }
    return skin;
}

// So much of another kind over what is there. What stands high comes through first, so grass grows out of the dirt.
void lay(inout Skin under, int which, float share, vec3 tint) {
    if (share < 0.004) return;
    Skin over = skin_of(which);
    float part = clamp(share + 2.4 * (over.form.z - under.form.z) * share * (1.0 - share), 0.0, 1.0);
    under.colour = mix(under.colour, over.colour * tint, part);
    under.form = mix(under.form, over.form, part);
}

// The face of a cliff is broken into blocks: cells that crowd each other, in all three directions, so they neither stretch nor show a seam
// however the rock is turned. Each is worked out from the hash of where it is, and is the same for everybody. `size` in fifths of a quad. Their middles
// keep to the middle of their cells, so only eight have to be looked at and not twenty-seven. Changes how the rock leans and how much light
// gets there, and says by how much it is brighter or darker.
float blocks(int size, float share, inout vec3 normal, inout float corner) {
    vec3 scale = vec3(5.0, 5.0, 1.25) / float(size);
    float blur = max(length(over_x * scale), length(over_y * scale));
    share *= 1.0 - smoothstep(0.22, 0.60, blur);        // gone before it shimmers
    if (share < 0.004) return 1.0;
    vec3 at = vec3(vec2(v_first * 5 % size) + v_quad * 5.0, v_height * 1.25) / float(size) - 0.5;
    ivec3 cell = ivec3(floor(at)), whole = ivec3(v_first * 5 / size, size * 64) + cell;
    vec3 part = at - vec3(cell), way = vec3(0.0);
    float near = 9.0, next = 9.0;
    uint mine = 0u;
    uvec2 floors = uvec2(hash(uvec2(whole.z + 65536, 77)), hash(uvec2(whole.z + 65537, 77))) >> 8;
    for (int i = 0; i < 8; i++) {
        ivec3 step_ = ivec3(i & 1, i >> 1 & 1, i >> 2);
        uint luck = hash(uvec2(whole.xy + step_.xy) + floors[step_.z]);
        vec3 to = vec3(step_) + 0.35 * (vec3(luck & 1023u, luck >> 10 & 1023u, luck >> 20 & 1023u) / 511.5 - 1.0) - part;
        float far = dot(to, to);
        if (far < near) { next = near; near = far; way = to; mine = luck; }
        else next = min(next, far);
    }
    float gap = sqrt(next) - sqrt(near), rim = 1.0 - smoothstep(0.02, 0.20, gap);
    mine = hash(uvec2(mine, size + 5));
    vec3 lean = vec3(mine & 255u, mine >> 8 & 255u, mine >> 16 & 255u) / 127.5 - 1.0;
    lean = 0.19 * lean - 0.42 * rim * way;              // each is broken off at a slant of its own, and round at its edges
    lean = vec3(quarter(lean.xy, v_turn), lean.z);
    normal = normalize(normal + share * (lean - normal * dot(lean, normal)));
    corner *= mix(1.0, 0.62 + 0.38 * smoothstep(0.0, 0.13, gap), share);
    return mix(1.0, (0.91 + 0.18 * float(mine >> 24) / 255.0) * (0.72 + 0.28 * smoothstep(0.0, 0.07, gap)), share);
}

// What grows out of a cliff is slate: sheets that lie on each other, dip a little, and run on from one block to the next. Each is as thick as luck has
// it, stands out a little more or less than the one below, and is cracked across here and there. `size` in quarters of a metre. Like `blocks`, it
// changes how the rock leans and how much light gets there, and says by how much it is brighter or darker.
float sheets(int size, float share, float wave, inout vec3 normal, inout float corner) {
    const vec3 dip = vec3(2.0, 1.0, 4.0);       // for each quad east and north, and each metre up. Whole numbers, so nothing is lost far from the middle of a face
    float blur = max(abs(dot(over_x, dip)), abs(dot(over_y, dip))) / float(size);
    share *= 1.0 - smoothstep(0.25, 0.65, blur);        // gone before it shimmers
    if (share < 0.004) return 1.0;
    int first = v_first.x * 2 + v_first.y;
    float at = (float(first % size) + v_quad.x * 2.0 + v_quad.y + v_height * 4.0) / float(size) + wave;
    int whole = first / size + int(floor(at));
    at = fract(at);
    float low = 0.55 * float(hash(uvec2(whole + 65536, size)) & 255u) / 255.0, high = 1.0 + 0.55 * float(hash(uvec2(whole + 65537, size)) & 255u) / 255.0;
    if (at < low) { high = low; low = 0.55 * float(hash(uvec2(whole + 65535, size)) & 255u) / 255.0 - 1.0; whole--; }
    uint mine = hash(uvec2(whole + 65536, size + 9));
    // Across it is cracked every few metres, and never where the sheet below is.
    float often = 2.0 / float(size > 2 ? 4 : 1), along = float((v_first.x + v_first.y) % 4) * often + (v_quad.x + v_quad.y) * often + float(mine & 255u) / 255.0;
    int piece = (v_first.x + v_first.y) / 4 * int(often * 4.0) + int(floor(along));
    float crack = min(fract(along), 1.0 - fract(along)) / often * 4.0;      // in metres
    mine = hash(uvec2(uint(piece), mine));
    float thick = (high - low) * float(size) * 0.25, up = (high - at) * float(size) * 0.25, down = (at - low) * float(size) * 0.25;      // in metres too
    float edge = 0.022 * sqrt(float(size)), lit = 1.0 - smoothstep(0.0, 2.0 * edge, up), dark = 1.0 - smoothstep(0.0, 2.5 * edge, down);
    vec3 lean = vec3(mine & 255u, mine >> 8 & 255u, 128u) / 127.5 - 1.0;
    lean = vec3(quarter(0.16 * lean.xy, v_turn), 0.55 * lit - 0.45 * dark);
    normal = normalize(normal + share * (lean - normal * dot(lean, normal)));
    float split = min(smoothstep(0.0, edge, down), mix(0.45, 1.0, smoothstep(0.0, edge, crack)));
    corner *= mix(1.0, 0.64 + 0.36 * split, share);
    return mix(1.0, (0.84 + 0.30 * float(mine >> 24) / 255.0) * (0.74 + 0.26 * split), share);
}

// Follow the look into the relief until it meets something.
vec2 sunk(int which, vec3 look, float tall) {
    float often = OFTEN[which], steps = mix(20.0, 8.0, look.z);
    vec2 way = -look.xy / max(look.z, 0.22) * tall / 4.0 / steps;       // in quads, for each step down
    float level = 1.0, was = 1.0, high = 0.0, last = 0.0;
    vec2 at = uv;
    for (int i = 0; i < 20 && float(i) <= steps; i++) {
        high = textureGrad(relief, vec3(at * often, float(which)), uv_x * often, uv_y * often).z;
        if (high >= level) break;
        last = high; was = level;
        level -= 1.0 / steps;
        at += way;
    }
    float over = high - level, under = was - last;
    return at - way * clamp(over / max(over + under, 1e-4), 0.0, 1.0);
}

void main() {
    over_x = dFdx(v_even); over_y = dFdy(v_even);
    COLLAPSES
    // Broken quads are drawn by the cube-field instead. They are thrown away last: a dot beside one shares its look at the
    // pictures with it, and would see a blur if that one had given up already.
    bool gone = v_level == 0 && v_slot >= 0 && broken(v_quad, v_slot);
    vec3 normal = normalize(v_normal);
    bool wall = v_height - v_even.z > 1.0;      // a skirt that shows, for as long as the land beside it is not finished: it is to look like that land
    vec3 across = wall || v_cut == 2 ? normalize(cross(dFdx(v_flat), dFdy(v_flat))) : normal;
    if (v_cut == 2 && dot(across, v_flat) > 0.0) across = -across;
    bool top = v_cut == 2 && abs(across.z) > 0.62;      // of a block
    Shade shade = Shade(v_shade.x, v_shade.y, v_shade.z);

    float near = patches(16), wide = patches(240), region = patches(2640);
    float steep = 1.0 - normal.z + 0.05 * (near - 0.5);

    // A picture lies flat on open ground. Walls take theirs from the side they face.
    uv = vec2(v_first % 128) + v_quad;
    vec3 east = vec3(quarter(vec2(1.0, 0.0), v_turn), 0.0), north = vec3(quarter(vec2(0.0, 1.0), v_turn), 0.0);
    vec2 facing = abs(vec2(dot(across, east), dot(across, north)));
    uv_x = over_x.xy; uv_y = over_y.xy;
    vec2 side_x = vec2(0.0, over_x.z / 4.0), side_y = vec2(0.0, over_y.z / 4.0);
    if (wall || v_cut == 1 && abs(normal.z) < 0.6) {
        bool other = facing.x > facing.y;
        uv = vec2(other ? uv.y : uv.x, v_even.z / 4.0);
        uv_x = side_x + vec2(other ? uv_x.y : uv_x.x, 0.0);
        uv_y = side_y + vec2(other ? uv_y.y : uv_y.x, 0.0);
        if (other) east = north;
        north = vec3(0.0, 0.0, 1.0);
    }

    // How much of what lies here. Biomes go by the same humidity bands as world/biomes.py, frayed at the edges.
    float humid = v_climate.x + 0.06 * (near - 0.5) + 0.05 * (wide - 0.5);
    float desert = smoothstep(0.33, 0.25, humid), high = v_height + 260.0 * (wide - 0.5);
    float parched = smoothstep(0.52, 0.38, humid), tundra = 0.85 * smoothstep(750.0, 1100.0, high);
    float bare = 0.8 * max(0.6 * smoothstep(0.66, 0.76, 0.6 * near + 0.4 * wide), smoothstep(0.035, 0.075, steep));
    float beach = max(desert, smoothstep(6.0, 3.0, v_shore + 3.0 * (near - 0.5)));
    float rocky = smoothstep(0.08, 0.15, v_level == 4 ? steep * 1.5 : steep), dry_air = smoothstep(24000.0, 40000.0, high);
    // (quads of a kilometre lie flatter than what they stand for: with half as much again there is as much rock on them as there is nearer by)
    float snowy = smoothstep(2300.0, 2700.0, high) * smoothstep(0.42, 0.22, steep * (1.0 + dry_air)) * (1.0 - 0.5 * desert) * (1.0 - 0.9 * dry_air);
    snowy = max(snowy, smoothstep(0.3, 0.7, v_polar + 0.3 * (wide - 0.5)) * smoothstep(0.55, 0.28, steep));   // the poles are white, but for what is too steep
    vec3 always = v_cut == 1 || v_polar > 0.25 ? vec3(0.0) : seasons(v_first, v_quad, v_climate.x);      // spring, autumn, winter
    always.xy *= 1.0 - tundra;
    float flat_ = smoothstep(0.55, 0.28, steep) * smoothstep(0.2, 1.5, v_shore), thin = smoothstep(0.08, 0.40, always.z + 0.15 * (near - 0.5) * step(0.001, always.z)) * flat_;
    snowy = max(snowy, smoothstep(0.35, 0.65, always.z * (0.05 + 1.1 * (0.5 * near + 0.5 * patches(5)))) * flat_);      // with thinner places, where grass looks through
    float drifts = smoothstep(0.36, 0.58, 0.6 * patches(3) + 0.4 * near), fallen = always.y * drifts;
    float mossy = smoothstep(0.55, 0.62, humid) * smoothstep(0.80, 0.72, humid) * smoothstep(0.34, 0.52, 0.4 * near + 0.6 * patches(5)) * (1.0 - min(always.x + always.y + always.z, 1.0)) * (1.0 - tundra);
    float to_crater = length(v_flat.xy - crater.xy);
    float ashen = smoothstep(crater.z, crater.z * 0.82, to_crater + crater.z * 0.16 * (wide - 0.5));     // and but for the volcano, where it melts
    snowy *= 1.0 - ashen;
    vec2 inland = min(vec2(v_first) + v_quad, vec2(FACE - v_first) - v_quad);      // the next face of the planet has blocks of its own
    float bluff = v_cut == 1 ? 0.0 : smoothstep(0.305, 0.345, 1.0 - normal.z + 0.03 * (near - 0.5)) * smoothstep(0.0, 8.0, min(inland.x, inland.y));   // from about 47 degrees on
    if (v_cut == 2) bluff = max(bluff, smoothstep(0.05, 0.35, v_under));     // what stands on gentler land is rock all the same
    snowy *= 1.0 - 0.85 * bluff;
    float ravine = v_climate.z * (0.35 + 0.6 * smoothstep(0.01, 0.06, steep));
    float edge = v_under + 0.35 * (near - 0.5), stony = smoothstep(1.7, 2.3, edge);

    // Close by, one looks into it: the relief of whatever there is most of. Where two are even it lies flat, so there is no jump.
    float far = length(v_flat);
    stretch = clamp(0.5 * log2(max(far, 1.0) / 26.0), 0.0, 3.0);
    float sharp = deep ? 1.0 - smoothstep(20.0, 34.0, far) : 0.0;
    vec3 toward = -v_flat / max(far, 1e-3);
    if (sharp > 0.0) {
        int most = GRASS;
        float even = 1.0;
        float shares[11] = float[11](parched, mossy, always.x, fallen, tundra, bare, beach, rocky, 0.0, thin, snowy);
        int whose[11] = int[11](DRY, FLOOR, MEADOW, FALLEN, DRY, DIRT, SAND, ROCK, BEDS, THIN, SNOW);
        if (v_cut == 1) { shares = float[11](0.0, 0.0, 0.0, 0.0, 0.0, 1.0, desert, 0.0, stony, 0.0, 0.0); }
        for (int i = 0; i < 11; i++) {
            if (shares[i] > 0.5) { most = whose[i]; even = 1.0; }
            even = min(even, abs(2.0 * shares[i] - 1.0));
        }
        float tall = TALL[most] * sharp * smoothstep(0.0, 0.5, even) * (1.0 - bluff);
        vec3 look = vec3(dot(toward, east), dot(toward, north), dot(toward, normal));
        if (tall > 0.004 && look.z > 0.02) uv = sunk(most, look, tall);
    }

    // Rock takes the colour of its biome: red in deserts, mossy in jungles.
    vec3 stain = mix(vec3(1.22, 0.93, 0.70), vec3(1.0), smoothstep(0.25, 0.45, humid));
    stain = mix(stain, vec3(0.74, 0.88, 0.68), smoothstep(0.60, 0.80, humid));
    Skin skin;
    if (v_cut != 1) {
        float open_ = bluff > 0.996 ? 0.0 : 1.0;    // what a cliff hides altogether is not looked up
        if (open_ > 0.0) skin = skin_of(GRASS); else skin = Skin(vec3(0.0), vec4(0.5));
        lay(skin, DRY, parched * open_, vec3(1.0));
        skin.colour *= mix(vec3(1.0), vec3(0.72, 0.88, 0.64), smoothstep(0.54, 0.64, humid));      // forest
        skin.colour *= mix(vec3(1.0), vec3(0.62, 0.95, 0.72), smoothstep(0.68, 0.78, humid));      // jungle
        skin.colour *= mix(vec3(1.0), vec3(0.58, 0.62, 0.50), smoothstep(0.55, 0.60, humid) * smoothstep(24.0, 16.0, v_height));  // swamp
        if (always.x + always.y > 0.004) {      // what has fallen from the trees lies in drifts, and from afar one sees the trees themselves
            float crowns = smoothstep(350.0, 900.0, length(v_flat)) * 0.6;
            float one = float(hash(uvec2(v_first * 32 + ivec2(floor(v_quad * 32.0)))) >> 24) / 255.0;       // and single ones, a hand wide
            float near_ = 1.0 - smoothstep(25.0, 70.0, length(v_flat)), strewn = mix(0.12, step(0.88, one), near_);
            float light_ = dot(skin.colour, vec3(0.3, 0.6, 0.1)) * 3.0;
            skin.colour = mix(skin.colour, skin.colour * vec3(1.45, 1.00, 0.55), always.y * 0.8);
            skin.colour = mix(skin.colour, light_ * vec3(0.62, 0.27, 0.07), always.y * max(0.5 * strewn, crowns));
            lay(skin, FALLEN, fallen * (1.0 - crowns) * open_, vec3(1.0));
            lay(skin, MEADOW, always.x * open_, vec3(1.0));
            skin.colour = mix(skin.colour, light_ * mix(vec3(0.95, 0.50, 0.66), vec3(0.62, 0.52, 0.50), crowns), always.x * max(0.7 * strewn * drifts, crowns * 0.7));
        }
        lay(skin, FLOOR, mossy * open_, vec3(1.0));
        lay(skin, DRY, tundra * open_, vec3(0.86, 0.92, 0.94));
        lay(skin, DIRT, bare * open_, vec3(1.0));
        lay(skin, SAND, beach * open_, vec3(1.0));
        lay(skin, ROCK, rocky * open_, stain);
        if (bluff > 0.004) {        // its picture stands upright, or it would be drawn out from top to bottom
            vec2 flat_uv = uv, flat_x = uv_x, flat_y = uv_y;
            bool other = facing.x > facing.y;
            if (!top) {
                uv = vec2(other ? uv.y : uv.x, v_height / 4.0);
                uv_x = side_x + vec2(other ? uv_x.y : uv_x.x, 0.0);
                uv_y = side_y + vec2(other ? uv_y.y : uv_y.x, 0.0);
            }
            Skin face = skin_of(ROCK);
            uv = flat_uv; uv_x = flat_x; uv_y = flat_y;
            skin.colour = mix(skin.colour, face.colour * stain, bluff);
            skin.form = mix(skin.form, vec4(0.5, 0.5, face.form.zw), bluff);
        }
        if (ravine > 0.004) {       // ravines show their beds, seen from the side
            float bands = 0.5 + 0.5 * sin(v_height * 0.8 + 5.0 * near) * (1.0 - smoothstep(0.8, 3.0, abs(over_x.z) + abs(over_y.z)));
            vec2 flat_uv = uv, flat_x = uv_x, flat_y = uv_y;
            float aside = facing.x / max(facing.x + facing.y, 1e-3);
            aside = smoothstep(0.35, 0.65, aside);
            uv = vec2(mix(flat_uv.x, flat_uv.y, step(0.5, aside)), v_height / 4.0);
            uv_x = side_x + vec2(mix(flat_x.x, flat_x.y, step(0.5, aside)), 0.0);
            uv_y = side_y + vec2(mix(flat_y.x, flat_y.y, step(0.5, aside)), 0.0);
            Skin beds = skin_of(BEDS);
            uv = flat_uv; uv_x = flat_x; uv_y = flat_y;
            float upright = smoothstep(0.10, 0.45, steep);
            vec3 strata = mix(vec3(0.45, 0.36, 0.27), beds.colour, upright) * vec3(1.14, 0.90, 0.73) * (0.80 + 0.40 * bands);
            skin.colour = mix(skin.colour, strata, ravine);
            skin.form.xy = mix(skin.form.xy, vec2(0.5), ravine * upright);
        }
        // Snow needs weather. A giant wears a wide white collar, and above it only bare dark rock.
        skin.colour *= mix(vec3(1.0), vec3(0.52, 0.50, 0.62), dry_air);
        lay(skin, THIN, thin * (1.0 - bluff), vec3(1.0));
        lay(skin, SNOW, snowy, vec3(1.0));
        skin.colour *= 0.86 + 0.28 * region;
        skin.colour *= mix(1.0, 0.35, smoothstep(0.0, -60.0, v_shore));
    } else {                // the inside of the ground: turf, soil, then rock in beds
        skin = skin_of(DIRT);
        skin.colour *= vec3(1.12, 1.04, 0.96);
        lay(skin, SAND, desert, vec3(0.9));
        lay(skin, BEDS, stony, stain * 0.92 * (0.86 + 0.14 * sin(v_height * 1.7 + 4.0 * near)));
        skin.colour *= mix(1.0, 0.72, smoothstep(0.40, 0.15, v_under) * (1.0 - desert));
        skin.colour *= 0.86 + 0.28 * region;
    }
    vec3 base = skin.colour;
    float shine = skin.form.w;
    if (v_cut == 2) normal = normalize(across + 1.1 * normal);      // light falls on the block, and a little as on the slope it is part of
    // Dots that lean catch the light on one side, and what lies low between them gets less of it.
    float fine = 1.0 - smoothstep(60.0, 160.0, far);
    if (fine > 0.0) {
        vec2 lean = (skin.form.xy * 2.0 - 1.0) * fine;
        normal = normalize(normal + (east * lean.x + north * lean.y));
        shade.corner *= mix(1.0, 0.62 + 0.46 * skin.form.z, fine);
    }
    if (v_cut == 2) {
        float wave = 0.5 * (near - 0.5), seen = sheets(1, 0.9, 2.0 * wave, normal, shade.corner);
        base *= seen * sheets(5, 0.8, wave, normal, shade.corner);
    } else if (bluff > 0.004) {    // and the blocks it is broken into: small and jagged all over, and the larger the fainter
        float seen = blocks(3, bluff * 0.8, normal, shade.corner);
        seen *= blocks(9, bluff * 0.5, normal, shade.corner);
        seen *= blocks(36, bluff * 0.5, normal, shade.corner);
        base *= seen;
    }
    if (v_cut != 1) {       // a shore is wet: darker, and it shines
        float wet = smoothstep(2.2, 0.4, v_shore) * smoothstep(-1.0, 0.0, v_shore);
        base *= 1.0 - 0.30 * wet;
        shine = mix(shine, 0.85, wet);
    }

    for (int i = 0; i < 24 && scorches[i].w > 0.0; i++) {  // burnt ground, blackest in the middle and ragged at the rim
        vec3 from = v_flat - scorches[i].xyz;
        vec2 cell = floor(from.xy * 5.0);
        float ragged = fract(sin(dot(cell, vec2(12.9898, 78.233))) * 43758.5453);
        // Cells of it burnt through, scorched or spared, fewer and fewer toward the rim.
        float away = length(vec3((cell + 0.5) / 5.0, from.z)) / scorches[i].w + 0.55 * (ragged - 0.5);
        vec3 burnt = mix(vec3(0.05, 0.045, 0.04), base * 0.45, smoothstep(0.15, 0.55, away));
        base = away < 0.95 ? mix(burnt, base * 0.85, smoothstep(0.6, 0.95, away)) : base;
    }

    if (ashen > 0.0) {      // ash and old lava, darker the higher, and closer to the lake it glows in its cracks
        float up = clamp(1.0 - to_crater / crater.z, 0.0, 1.0);
        vec3 ash = mix(vec3(0.17, 0.155, 0.15), vec3(0.075, 0.066, 0.068), smoothstep(0.05, 0.6, up + 0.3 * (near - 0.5)));
        float grey = dot(base, vec3(0.33));
        base = mix(base, ash * (0.45 + 1.1 * grey / 0.30), ashen);
        shine = mix(shine, 0.30, ashen * rocky);
    }

    if (show_levels) {
        vec3 tint[7] = vec3[7](vec3(0.25, 0.70, 0.75), vec3(0.30, 0.55, 0.90), vec3(0.30, 0.75, 0.35), vec3(0.95, 0.80, 0.25),
                               vec3(0.95, 0.50, 0.20), vec3(0.80, 0.25, 0.35), vec3(0.45, 0.35, 0.80));
        float stride[7] = float[7](1.0, 4.0, 16.0, 48.0, 240.0, 1200.0, 13200.0);
        vec2 q = v_quad / stride[v_level];
        vec2 w = max(fwidth(q), vec2(1e-6));
        vec2 to_line = abs(fract(q + 0.5) - 0.5) / w;
        vec2 to_edge = abs(fract(q / 31.0 + 0.5) - 0.5) * 31.0 / w;
        float thin = (1.0 - smoothstep(0.6, 1.4, min(to_line.x, to_line.y))) * (1.0 - smoothstep(0.1, 0.5, max(w.x, w.y)));
        float thick = 1.0 - smoothstep(1.2, 2.2, min(to_edge.x, to_edge.y));
        base = mix(base * 0.45 + tint[v_level] * 0.55, vec3(0.05), max(thin * 0.45, thick * 0.9));
    }

    if (gone) discard;
    float laid_on = shade.sky * shade.sky * smoothstep(0.35, 0.8, normal.z);
    base = mix(base, base * vec3(0.74, 0.76, 0.80), laid.x * shade.sky);
    base = mix(base, vec3(0.90, 0.93, 0.97), clamp(laid.y * laid_on * 1.3 - 0.35 * fract(sin(dot(floor(v_flat.xy + 0.5), vec2(12.99, 78.23))) * 437.5) * (1.0 - laid.y), 0.0, 1.0) * 0.92);
    shine = max(shine, 0.55 * laid.x * laid_on);
    vec3 lit = base * gathered(shade, normal, sun, v_flat);
    if (altitude > 20000.0) {
        float round_ = length(v_flat.xy) / planet_radius;
        float there = dot(normalize(vec3(v_flat.xy / max(length(v_flat.xy), 1.0) * sin(round_), cos(round_))), sun);
        lit *= mix(1.0, 0.05 + 0.95 * smoothstep(-0.12, 0.22, there), smoothstep(20000.0, 90000.0, altitude));
    }
    if (shine > 0.02 && fine > 0.0) {       // the sun in it, sharper the smoother it is
        vec3 half_way = normalize(toward + sun);
        float rough = mix(0.95, 0.30, shine), a = rough * rough, on = max(dot(normal, half_way), 0.0);
        float d = on * on * (a * a - 1.0) + 1.0, glint = a * a / (3.1416 * d * d);
        float at_rim = 0.04 + 0.96 * pow(1.0 - max(dot(toward, half_way), 0.0), 5.0);
        lit += key * vec3(0.80, 0.75, 0.67) * min(glint * at_rim * 0.8, 1.0) * max(dot(normal, sun), 0.0) * shade.sun * shade.corner * fine;
    }
    if (ashen > 0.0 && far < 3000.0) {
        vec2 metres = mod(vec2(v_first % 1024) + v_quad, 1024.0) * 4.0;
        vec3 vein = crowd(metres / 9.0, 1.0);
        float dots = max(length(dFdx(v_quad)), length(dFdy(v_quad))) * 4.0, some = crowd(metres / 70.0, 3.0).z;    // only here and there the ground is open
        float hot = smoothstep(0.35, 0.75, some) * smoothstep(crater.w * 3.0, crater.w * 1.05, to_crater) + 0.6 * smoothstep(0.84, 0.88, some) * smoothstep(crater.z * 0.8, crater.z * 0.3, to_crater);
        float thin = (1.0 - smoothstep(0.012, 0.05 + 0.03 * vein.z, vein.y)) * (0.35 + 0.65 * vein.z);
        lit += ember(0.62) * hot * mix(thin, 0.05, smoothstep(0.25, 1.2, dots)) * (1.0 - smoothstep(1500.0, 3000.0, far)) * ashen * 1.3;
        lit += vec3(0.9, 0.25, 0.05) * 0.10 * smoothstep(crater.w * 2.2, crater.w, to_crater);        // the lake lights its shore
    }
    float air = haze(far, altitude, altitude + v_flat.z);
    colour = vec4(mix(lit, haze_colour(), show_levels ? air * 0.5 : air), 1.0);
    gl_FragDepth = depth_at(v_depth, v_least);      // even precision from boots to horizon
}
"""
)

# Of land that is not of the finest size: each dot takes its colour from the spot that lies in front of it. See slices.py.
_COLLAPSE: Final = """
uniform bool sliced;
uniform vec2 merges;            // from where on four dots share a spot, and by where they all do
uniform sampler2D front;        // how far off what lies in front is, as it is written
uniform sampler2D fine;         // what was painted, by dot
uniform sampler2D merged;       // and by four of them

float deep_at(ivec2 at) { return exp2(texelFetch(front, at, 0).r * 24.0) - 1.0; }

// Says false if nothing that was painted is this. Then it is for the dot itself to do.
bool collapsed(float slant) {
    ivec2 here = ivec2(gl_FragCoord.xy), last = textureSize(front, 0) - 1, from = here;
    float off = max(0.01, 1.5 * slant), farthest = 0.0;
    bool found = false;
    for (int i = 0; i < 9 && !found; i++) {     // itself first, and then what is round it: at an edge a dot is of two things
        ivec2 at = clamp(here + ivec2[9](ivec2(0), ivec2(1, 0), ivec2(-1, 0), ivec2(0, 1), ivec2(0, -1), ivec2(1, 1), ivec2(-1, -1), ivec2(1, -1), ivec2(-1, 1))[i], ivec2(0), last);
        float there = deep_at(at);
        farthest = max(farthest, there);
        found = abs(there / v_depth - 1.0) < off;
        from = at;
    }
    if (!found) {
        colour = vec4(haze_colour(), 1.0);
        return v_depth > farthest;              // all that is round it lies before it, so nobody will see it
    }
    if (v_level == 0) return false;
    float part = smoothstep(merges.x, merges.y, length(v_flat));
    vec4 near = vec4(0.0), wide = vec4(0.0);
    if (part < 1.0) {
        near = texelFetch(fine, from, 0);
        if (near.a == 0.0) return false;
    }
    if (part > 0.0) {
        vec2 at = vec2(here) / 2.0, over = fract(at);
        float all_ = 0.0;
        for (int i = 0; i < 4; i++) {
            ivec2 step_ = ivec2(i & 1, i >> 1), spot = min(ivec2(at) + step_, last / 2);
            float share = (step_.x == 1 ? over.x : 1.0 - over.x) * (step_.y == 1 ? over.y : 1.0 - over.y);
            if (share == 0.0 || abs(deep_at(spot * 2) / v_depth - 1.0) > 2.0 * off) continue;
            vec4 has = texelFetch(merged, spot, 0);
            wide += has * share * has.a;
            all_ += share * has.a;
        }
        if (all_ == 0.0) return false;
        wide /= all_;
    }
    colour = vec4(mix(near.rgb, wide.rgb, part), 1.0);
    return true;
}

void main() {"""

GROUND_FRAGMENT: Final = _GROUND.replace("void main() {", _COLLAPSE).replace("    COLLAPSES\n", """    float slant = fwidth(v_depth) / v_depth;
    if (sliced && collapsed(slant)) {
        gl_FragDepth = depth_at(v_depth, v_least);
        return;
    }
""")

# Which place of the land this is, and what the paint has to know of it, in whole numbers.
SPOT_FRAGMENT: Final = """
#version 330 core
""" + DEPTH + """
centroid in vec3 v_climate;
centroid in float v_height;
centroid in float v_shore;
centroid in vec3 v_normal;
centroid in vec2 v_quad;
centroid in float v_depth;
centroid in vec3 v_shade;
centroid in float v_polar;
flat in ivec2 v_first;
flat in int v_level;
flat in int v_turn;
flat in int v_slot;
flat in float v_least;
uniform isampler2D corners;
layout(location = 0) out ivec4 place;
layout(location = 1) out ivec4 look;
""" + _BROKEN + """

int whole(float part, float most) { return int(clamp(part, 0.0, 1.0) * most + 0.5); }

void main() {
    if (v_level == 0 && v_slot >= 0 && broken(v_quad, v_slot)) discard;        // one looks into a cave there, and out at the other end
    gl_FragDepth = depth_at(v_depth, v_least);
    vec2 quad = max(v_quad, 0.0);
    ivec2 full = ivec2(floor(quad));
    vec3 normal = normalize(v_normal);
    place = ivec4((v_first + full) * 128 + ivec2(fract(quad) * 128.0), floatBitsToInt(v_height), v_level == 0 ? -1 : v_level | v_turn << 3);
    look = ivec4(whole(normal.x * 0.5 + 0.5, 65535.0) | whole(normal.y * 0.5 + 0.5, 32767.0) << 16, whole(v_climate.x, 65535.0) | whole(v_climate.y, 255.0) << 16 | whole(v_climate.z, 127.0) << 24,
                 floatBitsToInt(v_shore), whole(v_shade.x * 0.5, 65535.0) | whole(v_polar, 255.0) << 16);
}
"""

# The paint of the land, for spots: the same text, but for where it is told what it stands on.
PAINT_FRAGMENT: Final = re.sub(r"^(?:centroid |flat )?in (?=\w+ v_)", "", _GROUND, flags=re.M).replace("    over_x = dFdx(v_even); over_y = dFdy(v_even);\n    COLLAPSES\n", "").replace(
    "    gl_FragDepth = depth_at(v_depth, v_least);      // even precision from boots to horizon\n", "").replace("void main() {", """
uniform isampler2D places;
uniform isampler2D looks;
uniform sampler2D front;
uniform mat3 view;
uniform vec2 lens;
uniform int each;       // one spot for so many dots across and up
uniform vec2 span;      // and only this near and this far, in metres

// How much the place changes to the next spot. At an edge one of its two neighbours is something else: that is the one it changes more to.
vec3 change(ivec4 here, ivec2 at, ivec2 way) {
    vec3 least = vec3(0.0);
    float shortest = 1e30;
    for (int i = -1; i < 2; i += 2) {
        ivec2 to = clamp(at + way * i, ivec2(0), textureSize(places, 0) - 1);
        ivec4 there = texelFetch(places, to, 0);
        if (there.w < 0 || to == at || texelFetch(front, to, 0).r >= 1.0) continue;
        vec3 by = vec3(vec2(there.xy - here.xy) / 128.0, intBitsToFloat(there.z) - intBitsToFloat(here.z)) * float(i);
        if (dot(by, by) < shortest) { shortest = dot(by, by); least = by; }
    }
    return least;
}

void painted();

void main() {
    ivec2 at = min(ivec2(gl_FragCoord.xy) * each, textureSize(places, 0) - 1);
    float deep_ = texelFetch(front, at, 0).r;
    ivec4 place = texelFetch(places, at, 0);
    if (deep_ >= 1.0 || place.w < 0) discard;
    v_depth = exp2(deep_ * 24.0) - 1.0;
    v_height = intBitsToFloat(place.z);
    vec2 look_at = (vec2(at) + 0.5) / vec2(textureSize(places, 0)) * 2.0 - 1.0;
    vec3 bent = vec3(look_at / lens, 1.0) * view * v_depth;
    float along = length(bent.xy) / planet_radius;
    v_flat = vec3(bent.xy / (1.0 + v_height / planet_radius) * (1.0 + along * along / 6.0), v_height - altitude);
    float far = length(v_flat);
    if (far < span.x || far > span.y) discard;
    ivec4 look = texelFetch(looks, at, 0);
    v_first = ivec2(uvec2(place.xy) >> 7u);     // a face and its neighbours just fit in
    v_quad = (vec2(place.xy & 127) + 0.5) / 128.0;
    v_level = place.w & 7;
    v_turn = place.w >> 3;
    v_slot = -1;
    v_cut = 0;
    v_least = v_under = 0.0;
    vec2 lean = vec2(float(look.x & 65535) / 65535.0, float(look.x >> 16 & 32767) / 32767.0) * 2.0 - 1.0;
    v_normal = vec3(lean, sqrt(max(1.0 - dot(lean, lean), 0.0)));
    v_climate = vec3(float(look.y & 65535) / 65535.0, float(look.y >> 16 & 255) / 255.0, float(look.y >> 24 & 127) / 127.0);
    v_shore = intBitsToFloat(look.z);
    v_shade = vec3(float(look.w & 65535) / 32767.5, 1.0, 1.0);
    v_polar = float(look.w >> 16 & 255) / 255.0;
    v_even = vec3(v_quad, v_height);
    over_x = change(place, at, ivec2(each, 0));
    over_y = change(place, at, ivec2(0, each));
    painted();
}

void painted() {""")

SKY_VERTEX: Final = """
#version 330 core
uniform mat3 view;
uniform vec2 lens;
out vec3 v_ray;
void main() {
    vec2 p = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0);
    v_ray = transpose(view) * vec3(p / lens, 1.0);
    gl_Position = vec4(p, 0.9999, 1.0);     // behind all there is, and before nothing at all
}
"""

HEAVEN_VERTEX: Final = """
#version 330 core
out vec2 v_at;
void main() {
    vec2 p = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0);
    v_at = p * 0.5 + 0.5;
    gl_Position = vec4(p, 0.0, 1.0);
}
"""

# The whole sky on one page, out of nothing but hashes of a direction.
HEAVEN_FRAGMENT: Final = """
#version 330 core
in vec2 v_at;
uniform float seed;
out vec4 colour;

float luck(vec3 at) { return fract(sin(dot(at + seed, vec3(12.9898, 78.233, 37.719))) * 43758.5453); }
vec3 lucks(vec3 at) { return vec3(luck(at), luck(at + 17.3), luck(at + 41.9)); }

float smooth_(vec3 p) {
    vec3 c = floor(p), f = p - c;
    f = f * f * (3.0 - 2.0 * f);
    float out_ = 0.0;
    for (int i = 0; i < 8; i++) {
        vec3 o = vec3(i & 1, i >> 1 & 1, i >> 2);
        vec3 w = mix(1.0 - f, f, o);
        out_ += luck(c + o) * w.x * w.y * w.z;
    }
    return out_;
}

float cloud(vec3 p) {
    float much = 0.0, part = 0.5;
    for (int i = 0; i < 6; i++) { much += part * smooth_(p); p = p.yzx * 2.03 + 11.7; part *= 0.5; }
    return much;
}

// One star at most in every cell of a grid that the ball of the sky cuts through.
vec3 stars(vec3 way, float cells, float share, float wide, float bright) {
    vec3 at = way * cells, cell = floor(at), own = lucks(cell);
    if (luck(cell + 71.0) > share) return vec3(0.0);
    vec3 spot = normalize(cell + 0.25 + 0.5 * own);
    float off = length(way - spot) / wide;
    float strong = pow(luck(cell + 5.0), 7.0) * 1.6 + 0.10;
    vec3 hue = mix(vec3(1.0, 0.70, 0.46), vec3(0.66, 0.80, 1.0), smoothstep(0.15, 0.75, luck(cell + 29.0)));
    return hue * strong * bright * (exp(-off * off * 3.0) + 0.10 * strong * exp(-off * 0.9));
}

void main() {
    float turn = v_at.x * 6.2831853, tilt = (v_at.y - 0.5) * 3.1415927;
    vec3 way = vec3(cos(tilt) * cos(turn), cos(tilt) * sin(turn), sin(tilt));

    // A band of far stars, lying askew, with dust before it.
    vec3 across = normalize(vec3(0.62, 0.28, 0.73));
    vec3 bent = way + 0.16 * (vec3(cloud(way * 2.3), cloud(way * 2.3 + 9.0), cloud(way * 2.3 + 23.0)) - 0.5);
    float off = dot(normalize(bent), across);
    float band = exp(-off * off * 26.0);
    float heart = 0.55 + 0.75 * smoothstep(-0.4, 1.0, dot(way, normalize(vec3(-0.5, 0.86, 0.1))));
    float dust = smoothstep(0.38, 0.62, cloud(way * 5.0 + 3.0 * cloud(way * 3.1))) * exp(-off * off * 90.0);
    float glow = band * (0.35 + 1.1 * cloud(way * 7.0)) * heart * (1.0 - 0.80 * dust);
    vec3 sky = glow * mix(vec3(0.30, 0.36, 0.56), vec3(0.72, 0.58, 0.46), exp(-off * off * 120.0) * heart) * 0.30;

    // Clouds of gas, here and there, each region in a colour of its own.
    float gas = pow(smoothstep(0.52, 0.80, cloud(way * 2.1 + 1.7 * cloud(way * 1.9 + 31.0))), 1.6);
    float threads = pow(1.0 - abs(2.0 * cloud(way * 6.5 + 47.0) - 1.0), 5.0);
    vec3 hue = mix(vec3(0.62, 0.14, 0.42), vec3(0.10, 0.44, 0.58), smoothstep(0.35, 0.65, smooth_(way * 1.6 + 60.0)));
    hue = mix(hue, vec3(0.36, 0.20, 0.72), smoothstep(0.55, 0.8, smooth_(way * 1.9 + 90.0)));
    sky += hue * gas * (0.20 + 0.55 * threads);

    sky += stars(way, 300.0, 0.05 + 0.32 * band, 0.0016, 0.34) * (1.0 - 0.7 * dust);
    sky += stars(way, 120.0, 0.10, 0.0022, 0.9);
    sky += stars(way, 34.0, 0.11, 0.0032, 2.2);
    colour = vec4(sky, 1.0);
}
"""

SKY_FRAGMENT: Final = (
    """
#version 330 core
"""
    + _AIR
    + """
in vec3 v_ray;
uniform vec3 true_sun;      // `sun` is whatever gives the light just now, at night a moon
uniform vec4 moon_0;        // where they are, and half as wide as they look
uniform vec4 moon_1;
uniform vec3 moonlight[2];
uniform float night;        // how much of the stars there is to see
uniform float dusk;
uniform float daylight = 1.0;
uniform vec3 cover;         // clouds, how sick they are, and the time in seconds
uniform mat3 stars_by;      // the axes the stars hang by
uniform sampler2D heaven;
out vec4 colour;

float luck(vec2 at) { return fract(sin(dot(at, vec2(12.9898, 78.233))) * 43758.5453); }

float smooth_(vec2 p) {
    vec2 c = floor(p), f = p - c;
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(luck(c), luck(c + vec2(1, 0)), f.x), mix(luck(c + vec2(0, 1)), luck(c + vec2(1, 1)), f.x), f.y);
}

float billow(vec2 p) {
    float much = 0.0, part = 0.5;
    for (int i = 0; i < 5; i++) { much += part * smooth_(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p + 7.1; part *= 0.5; }
    return much;
}

// A ball far off, lit by the same sun: so it waxes and wanes by itself. The last is how much it covers.
vec4 moon(vec3 ray, vec4 at, vec3 hue, float own) {
    float ahead = dot(ray, at.xyz);
    if (ahead < 0.99) return vec4(0.0);
    vec3 side = normalize(cross(at.xyz, vec3(0.0, 0.6, 0.8))), over = cross(side, at.xyz);
    vec2 p = vec2(dot(ray, side), dot(ray, over)) / at.w;
    float out_ = length(p), soft = fwidth(out_);
    if (out_ > 1.0 + soft) return vec4(0.0);
    vec3 face = p.x * side + p.y * over - sqrt(max(1.0 - out_ * out_, 0.0)) * at.xyz;
    float seas = smoothstep(0.42, 0.62, billow(p * 1.7 + own)), pits = billow(p * 7.0 + own * 3.0);
    float lit = smoothstep(-0.05, 0.25, dot(face, true_sun));
    vec3 ground = hue * (0.62 + 0.34 * pits) * (1.0 - 0.38 * seas);
    return vec4(ground * (0.035 + 1.05 * lit), 1.0 - smoothstep(1.0 - soft, 1.0 + soft, out_));
}

void main() {
    if (altitude < 0.0) { colour = vec4(haze_colour() * (0.35 + 0.65 * daylight), 1.0); return; }
    vec3 ray = normalize(v_ray);
    float up = max(altitude, 0.0);
    float dip = atan(sqrt(up * (2.0 * planet_radius + up)) / planet_radius);
    float above = asin(clamp(ray.z, -1.0, 1.0)) + dip;      // angle over the true horizon
    float thin = exp(-altitude / AIR_DARK);
    vec3 zenith = mix(vec3(0.004, 0.006, 0.018), vec3(0.20, 0.42, 0.74) * airlight, thin);
    float band = mix(0.06, 0.38, thin);                     // the air is a thin rim from high up
    float low = exp(-max(above, 0.0) / band);
    vec3 sky = mix(zenith, haze_colour(), low);
    float toward = max(dot(ray, true_sun), 0.0);

    // Evening gathers round where the sun went.
    float side = 0.5 + 0.5 * dot(normalize(ray.xy + 1e-5), normalize(true_sun.xy + 1e-5));
    sky += dusk * thin * (1.0 - 0.8 * cover.x) * (vec3(0.62, 0.22, 0.05) * pow(side, 3.0) * exp(-max(above, 0.0) * 5.0)
           + vec3(0.26, 0.08, 0.20) * exp(-abs(above - 0.32) * 5.0) * (0.35 + 0.65 * side));

    float clear = max(night, 1.0 - thin) * smoothstep(-0.02, 0.22, above);
    if (clear > 0.0) {
        vec3 way = transpose(stars_by) * ray;
        vec2 at = vec2(atan(way.y, way.x) / 6.2831853 + 0.5, asin(clamp(way.z, -1.0, 1.0)) / 3.1415927 + 0.5);
        at.x = fract(at.x + 0.5);
        vec3 there = textureLod(heaven, at, 0.0).rgb;
        float spark = 1.0 - 0.35 * thin * smoothstep(0.25, 0.9, max(there.r, there.b)) * smooth_(gl_FragCoord.xy * 0.13 + cover.z * 2.7);
        sky += there * spark * clear;
    }
    vec4 far = moon(ray, moon_0, moonlight[0], 3.0), near = moon(ray, moon_1, moonlight[1], 19.0);
    float pale = 0.45 + 0.55 * night;           // by day they are only a little lighter than the sky
    sky = mix(sky, max(far.rgb * pale, sky * (0.55 + 0.45 * (1.0 - night))), far.a * smoothstep(-0.02, 0.04, above));
    sky = mix(sky, max(near.rgb * pale, sky * (0.55 + 0.45 * (1.0 - night))), near.a * smoothstep(-0.02, 0.04, above));
    vec3 blaze = mix(vec3(1.0, 0.85, 0.6), vec3(1.0, 0.50, 0.20), dusk);
    float risen = smoothstep(-0.02, 0.0, above);
    sky += blaze * (pow(toward, 1800.0) * 1.8 * risen + pow(toward, 24.0) * 0.12 * thin * smoothstep(-0.25, 0.0, true_sun.z));
    for (int i = 0; i < 2; i++) {
        vec4 at = i == 0 ? moon_0 : moon_1;
        sky += moonlight[i] * 0.10 * night * pow(max(dot(ray, at.xyz), 0.0), 220.0) * (0.5 - 0.5 * dot(at.xyz, true_sun));
    }

    // Clouds, on a flat roof some way up, that bends away at the horizon.
    if (cover.x > 0.01 && ray.z > 0.0) {
        vec2 on = ray.xy / (ray.z + 0.16) * 2.1 + cover.z * vec2(0.010, 0.003);
        float body = billow(on), fine = billow(on * 2.7 + 3.0 * body - cover.z * 0.012);
        float much = mix(0.70, 0.12, cover.x), thick = smoothstep(much, much + 0.26, 0.72 * body + 0.28 * fine);
        thick = max(thick, smoothstep(0.75, 1.0, cover.x) * 0.96);
        vec3 lit = haze_colour() * (1.10 - 0.42 * fine * (0.4 + 0.6 * cover.x) - 0.30 * smoothstep(0.7, 1.0, cover.x) * body);
        lit += key * vec3(0.30, 0.26, 0.20) * pow(max(dot(ray, sun), 0.0), 6.0) * (1.0 - thick);
        lit += dusk * vec3(0.34, 0.10, 0.04) * (1.0 - cover.x) * side;
        lit = mix(lit, lit * vec3(0.92, 1.06, 0.52), 0.6 * cover.y * (0.5 + 0.5 * fine));
        sky = mix(sky, lit, thick * smoothstep(0.0, 0.10, ray.z));
    }
    sky = mix(sky, haze_colour(), (1.0 - exp(-6000.0 * murky)) * exp(-max(above, 0.0) * 1.6));
    colour = vec4(sky, 1.0);
}
"""
)

GRASS_VERTEX: Final = (
    """
#version 330 core
"""
    + _AIR
    + GAO
    + """
uniform mat3 view;
uniform vec2 lens;
uniform float time;
uniform vec2 wind;
uniform vec3 feet;      // of whoever walks here, from the camera
uniform float reach;    // where the last of it stands, in metres
uniform float wide;     // how many times as wide as near by
uniform vec4 afloat;    // which patch the camera is over, and where in it
in vec2 in_corner;      // of a patch of two metres, from the camera
in vec4 in_high;        // how high its corners lie
in vec3 in_look;        // how lush, how dry, and a bit for each half metre that still has its ground
flat out vec3 v_lit;
out vec3 v_flat;
out float v_depth;

float luck(float n) { return fract(sin(n) * 43758.5453); }

void main() {
    int blade = gl_VertexID / 24, cell = gl_VertexID % 24 / 6;
    vec2 at = vec2[6](vec2(-0.5, 0), vec2(0.5, 0), vec2(-0.5, 1), vec2(-0.5, 1), vec2(0.5, 0), vec2(0.5, 1))[gl_VertexID % 6];
    vec2 patch_ = mod(round((in_corner + afloat.zw) / 2.0) + afloat.xy, 512.0);
    float own = dot(patch_, vec2(12.9898, 78.233)) + float(blade) * 3.317;
    vec4 roll = vec4(luck(own), luck(own + 1.7), luck(own + 4.1), luck(own + 9.3));
    vec2 on = roll.xy;
    // The ground is folded from corner to corner, like everywhere.
    float high = on.x >= on.y ? in_high.x + (in_high.y - in_high.x) * on.x + (in_high.w - in_high.y) * on.y
                              : in_high.x + (in_high.z - in_high.x) * on.y + (in_high.w - in_high.z) * on.x;
    vec3 root = vec3(in_corner + on * 2.0, high - 0.02);
    float far = length(root);
    float tall = (0.12 + 0.62 * in_look.x * in_look.x) * (0.55 + 0.75 * roll.z) * smoothstep(reach, reach * 0.72, far);
    bool bare = (int(in_look.z + 0.5) >> (int(on.x * 4.0) + 4 * int(on.y * 4.0)) & 1) == 0;
    if (bare || roll.w > 0.25 + 1.1 * in_look.x || tall < 0.03) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    float up = (float(cell) + at.y) / 4.0, step_ = float(cell) / 4.0;
    // It bends by whole cells, more the higher they are.
    float gust = 0.5 + 0.5 * sin(dot(root.xy + feet.xy * 0.0 + patch_ * 2.0, vec2(0.21, 0.17)) - time * 1.7);
    vec2 lean = wind * (0.020 + 0.045 * gust) + 0.05 * vec2(sin(time * 2.3 + own), cos(time * 1.9 + own));
    lean += (roll.zw - 0.5) * 0.5;
    vec2 off = root.xy - feet.xy;
    float close_ = length(off);
    if (abs(root.z - feet.z) < 1.0) lean += off / max(close_, 0.05) * 1.3 * smoothstep(0.75, 0.15, close_);
    float turn = roll.x * 6.2831853 + roll.y;
    vec2 side = vec2(cos(turn), sin(turn));
    side = normalize(mix(side, normalize(vec2(-root.y, root.x) + 1e-4), smoothstep(3.0, 14.0, far) * 0.8));
    float half_ = 0.030 * wide * (1.0 - 0.62 * step_);
    vec3 spot = root + vec3(side * at.x * half_ * 1.4, 0.0) + vec3(lean * step_ * step_ * tall * 1.6, up * tall * (1.0 - 0.25 * min(dot(lean, lean), 1.0) * step_));
    vec3 green = mix(vec3(0.20, 0.36, 0.10), vec3(0.30, 0.46, 0.14), roll.w), straw = mix(vec3(0.46, 0.42, 0.17), vec3(0.60, 0.53, 0.24), roll.z);
    vec3 base = mix(green, straw, clamp(in_look.y * 0.9 + 0.35 * (roll.x - 0.5), 0.0, 1.0));
    if (roll.y > 0.94 && cell == 3) base = mix(vec3(0.74, 0.66, 0.34), base, 0.2);      // some are in ear
    base *= (0.46 + 0.68 * (step_ + 0.12)) * (0.92 + 0.16 * luck(own + float(cell)));
    vec3 lit = base * 1.15 * gathered(Shade(1.0, 1.0, 0.62 + 0.38 * step_), normalize(vec3(side.yx * vec2(-0.25, 0.25), 1.0)), sun, spot);
    lit += base * key * 0.30 * step_ * pow(max(dot(normalize(spot), sun), 0.0), 4.0);       // light comes through against the sun
    v_lit = mix(lit, haze_colour(), haze(far, altitude, altitude + spot.z));
    vec3 eye = view * spot;
    v_flat = spot;
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""
)

GRASS_FRAGMENT: Final = (
    """
#version 330 core
"""
    + DEPTH
    + """
flat in vec3 v_lit;
in vec3 v_flat;
in float v_depth;
out vec4 colour;
void main() {
    colour = vec4(v_lit, 1.0);
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

RAIN_VERTEX: Final = """
#version 330 core
uniform mat3 view;
uniform vec2 lens;
uniform vec3 afloat;        // the eye, in metres from a corner of the box that the drops repeat in
uniform vec2 wind;
uniform vec2 drift;         // how far it has carried them so far
uniform float time, height; // of the picture, in pixels
uniform bool snows, splash;
uniform sampler2D roofs;    // how high the last thing is that they fall onto, from the eye
uniform vec2 roofs_at;
out vec2 v_at;
out float v_depth;
out float v_thin;
out float v_own;

const float BOX = 32.0;

vec3 lucks(float n) { return fract(sin(vec3(n, n + 0.37, n + 0.71) * vec3(12.9898, 78.233, 37.719)) * 43758.5453); }

void main() {
    vec3 own = lucks(float(gl_InstanceID) * 0.61803 + 1.0);
    vec2 at = vec2[6](vec2(-1, 0), vec2(1, 0), vec2(-1, 1), vec2(-1, 1), vec2(1, 0), vec2(1, 1))[gl_VertexID];
    v_at = at; v_own = own.z; v_thin = 1.0;
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    v_depth = 1.0;
    if (splash) {       // where one has just come down: a ring that opens and is gone
        float beat = time * 3.0 + own.z, turn = floor(beat), part = fract(beat);
        vec2 on = (lucks(float(gl_InstanceID) * 0.317 + mod(turn, 512.0) * 1.7).xy - 0.5) * 22.0;
        ivec2 cell = ivec2(floor((on - roofs_at) / 2.0));
        if (any(lessThan(cell, ivec2(0))) || any(greaterThanEqual(cell, ivec2(16)))) return;
        vec2 spot = (on - roofs_at) / 2.0 - 0.5, f = fract(spot);
        ivec2 low = clamp(ivec2(floor(spot)), ivec2(0), ivec2(14));
        vec4 r = vec4(texelFetch(roofs, low, 0).r, texelFetch(roofs, low + ivec2(1, 0), 0).r, texelFetch(roofs, low + ivec2(0, 1), 0).r, texelFetch(roofs, low + ivec2(1), 0).r);
        if (max(max(r.x, r.y), max(r.z, r.w)) - min(min(r.x, r.y), min(r.z, r.w)) > 3.0) return;
        float roof = mix(mix(r.x, r.y, f.x), mix(r.z, r.w, f.x), f.y) + 0.03;
        vec3 eye = view * vec3(on, roof);
        if (eye.z < 0.3) return;
        float wide = 0.015 + 0.055 * part;
        eye.xy += vec2(at.x, at.y * 0.9) * wide * vec2(1.0, 1.0 - 0.4 * part);
        v_depth = eye.z; v_thin = (1.0 - part) * 0.75;
        gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
        return;
    }
    vec3 fall = snows ? vec3(wind * 0.5, -1.4 - 0.7 * own.z) : vec3(wind * 0.8, -13.0 - 5.0 * own.z);
    vec3 spot = vec3(lucks(float(gl_InstanceID) * 0.7548 + 5.0).xy, own.z) * BOX;
    // Whole falls through the box, so that no drop ever jumps.
    spot += vec3(drift, fall.z * time);
    if (snows) spot.xy += 0.35 * vec2(sin(time * 1.1 + own.x * 40.0), cos(time * 0.9 + own.y * 40.0));
    spot = mod(spot - afloat, BOX) - 0.5 * BOX;
    ivec2 cell = ivec2(floor((spot.xy - roofs_at) / 2.0));
    if (any(lessThan(cell, ivec2(0))) || any(greaterThanEqual(cell, ivec2(16)))) return;
    if (spot.z < texelFetch(roofs, cell, 0).r) return;
    vec3 low = view * spot;
    if (low.z < 0.4) return;
    float pixel = 2.0 * low.z / (lens.y * height);
    if (snows) {
        float wide = max(0.012 + 0.014 * own.x, pixel * 0.9);
        v_thin = min(1.0, (0.012 + 0.014 * own.x) / wide);
        low.xy += (at - vec2(0.0, 0.5)) * vec2(1.0, 2.0) * wide;
    } else {
        vec3 high = view * (spot - fall * 0.035);
        vec2 way = normalize(high.xy / high.z - low.xy / low.z + 1e-6);
        float wide = max(0.004, pixel * 0.55);
        v_thin = min(1.0, 0.0035 / wide + 0.10);
        low = mix(low, high, at.y);
        low.xy += vec2(-way.y, way.x) * at.x * wide;
        if (low.z < 0.3) return;
    }
    v_thin *= smoothstep(16.0, 11.0, length(spot.xy)) * smoothstep(0.4, 1.4, low.z);
    v_depth = low.z;
    gl_Position = vec4(low.xy * lens, low.z - 0.05, low.z);
}
"""

RAIN_FRAGMENT: Final = (
    """
#version 330 core
"""
    + _DAY
    + DEPTH
    + """
uniform bool snows, splash;
uniform vec3 hue;
uniform float sick;
in vec2 v_at;
in float v_depth;
in float v_thin;
in float v_own;
out vec4 colour;
void main() {
    float solid = snows ? 0.92 : splash ? smoothstep(1.0, 0.7, length(vec2(v_at.x, v_at.y * 2.0 - 1.0))) * 0.6 : 0.62 * (1.0 - 0.6 * v_at.y);
    vec3 own = mix(snows ? vec3(0.94, 0.96, 1.0) : vec3(0.74, 0.82, 0.92), vec3(0.55, 0.92, 0.18), sick);
    colour = vec4(own * (0.72 * dome + 0.35 * key) + hue * 0.3 + sick * vec3(0.05, 0.12, 0.0), solid * v_thin);
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

BODY_VERTEX: Final = """
#version 330 core
in vec3 in_position;    // cells, from between the feet
in vec3 in_normal;
in float in_slot;       // which colour of the palette
in float in_part;

uniform mat4 pose[24];  // each part, from cells to metres from the camera
uniform mat3 view;
uniform vec2 lens;

centroid out vec3 v_flat;
centroid out vec3 v_normal;
centroid out float v_depth;
centroid out vec3 v_cell;
flat out int v_slot;

void main() {
    mat4 held = pose[int(in_part + 0.5)];
    // Near enough that the planet does not bend.
    v_flat = (held * vec4(in_position, 1.0)).xyz;
    v_normal = mat3(held) * in_normal;
    v_cell = in_position - in_normal * 0.4;
    v_slot = int(in_slot + 0.5);
    vec3 eye = view * v_flat;
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""

BODY_FRAGMENT: Final = (
    """
#version 330 core
"""
    + _AIR
    + DEPTH
    + GAO
    + """
uniform vec3 palette[12];
uniform vec2 light;     // how much sky and how much sun reaches this body
uniform float flash;    // struck a moment ago. Below nothing: it shines by itself
uniform float clear;    // how solid the skin is, 1 for most
uniform float aura;     // purple, from those with a name

centroid in vec3 v_flat;
centroid in vec3 v_normal;
centroid in float v_depth;
centroid in vec3 v_cell;
flat in int v_slot;
out vec4 colour;

void main() {
    vec3 normal = normalize(v_normal);
    // No two cells are quite the same shade.
    vec3 cell = floor(v_cell);
    float grain = fract(sin(dot(cell, vec3(12.9898, 78.233, 37.719))) * 43758.5453);
    vec3 base = palette[v_slot] * (0.88 + 0.24 * grain);
    vec3 lit = base * gathered(Shade(light.x, light.y, 1.0), normal, sun, v_flat);
    lit = flash < 0.0 ? base * -flash * (0.82 + 0.18 * normal.z) : mix(lit, vec3(1.0, 0.35, 0.25), flash * 0.7);
    float edge = 1.0 - abs(dot(normal, normalize(v_flat)));
    lit += aura * vec3(0.52, 0.10, 0.95) * (0.05 + 0.8 * edge * edge);
    float air = haze(length(v_flat), altitude, altitude + v_flat.z);
    // Jelly is one cell all through, and thickest where the eye goes in at a slant.
    float solid = clear < 1.0 && v_slot == 0 ? mix(1.0, clear, abs(dot(normal, normalize(v_flat)))) : 1.0;
    colour = vec4(mix(lit, haze_colour(), air), solid);
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

HUD_VERTEX: Final = """
#version 330 core
uniform vec4 box;       // left, bottom, right, top, in pixels
uniform vec2 screen;
out vec2 v_pixel;
out vec2 v_uv;
void main() {
    v_uv = vec2(gl_VertexID & 1, gl_VertexID >> 1);
    v_pixel = mix(box.xy, box.zw, v_uv);
    gl_Position = vec4(v_pixel / screen * 2.0 - 1.0, 0.0, 1.0);
}
"""

BLUR_FRAGMENT: Final = """
#version 330 core
in vec2 v_uv;
uniform sampler2D seen;
uniform vec2 screen;
uniform float strength;
uniform float dark;     // and how much of the edges is lost, with the picture as sharp as ever
out vec4 colour;
void main() {
    // Rings of ever coarser copies of the picture: cheap, and smooth enough to be a feeling.
    float wide = strength * 0.05, level = strength * 5.0;
    vec3 sum = textureLod(seen, v_uv, level).rgb * 2.0;
    float all = 2.0;
    for (int i = 0; i < 24; i++) {
        float turn = float(i) * 2.3999632, far = sqrt(float(i + 1) / 24.0);
        vec2 at = v_uv + vec2(cos(turn) * screen.y / screen.x, sin(turn)) * far * wide;
        sum += textureLod(seen, at, level).rgb;
        all += 1.0;
    }
    vec3 soft = sum / all;
    float grey = dot(soft, vec3(0.3, 0.55, 0.15)), rim = length(v_uv - 0.5) * 1.35;
    soft = mix(soft, mix(vec3(grey), vec3(0.55, 0.78, 0.80) * (0.35 + grey), 0.6), strength * 0.75);
    colour = vec4(soft * (1.0 - strength * 0.55 * smoothstep(0.35, 1.0, rim)) * (1.0 - dark * smoothstep(0.25, 0.80, rim)), 1.0);
}
"""

HUD_FRAGMENT: Final = """
#version 330 core
in vec2 v_pixel;
in vec2 v_uv;
uniform vec2 screen;
uniform float scale;
uniform vec4 bars[6];    // how full, a moment ago, worn out, how long: from the bottom up
uniform vec3 hues[6];
uniform int count;
uniform float horn;     // seconds until a lunge lands, or below zero for none
uniform float open_for; // how early a counter still works, in seconds
uniform float hurt;     // 1 when struck, fading
uniform float aim;      // 1 if something to strike is under the crosshair
uniform vec4 stroke;    // a swipe, from here to here
uniform float force;    // what it is worth, 0 to 1
uniform float shown;    // how clearly to draw it
out vec4 colour;

void over(vec4 paint) { colour = vec4(mix(colour.rgb, paint.rgb, paint.a), max(colour.a, paint.a)); }

void bar(vec2 at, vec2 size, float full, float ghost, vec3 hue) {
    vec2 p = (v_pixel - at) / scale;
    if (p.x < -2.0 || p.y < -2.0 || p.x > size.x + 2.0 || p.y > size.y + 2.0) return;
    over(vec4(0.03, 0.03, 0.04, 0.72));
    if (p.x < 0.0 || p.y < 0.0 || p.x > size.x || p.y > size.y) return;
    float part = p.x / size.x;
    if (part < ghost) over(vec4(0.95, 0.80, 0.55, 1.0));
    if (part < full) over(vec4(hue * (0.75 + 0.35 * p.y / size.y), 1.0));
}

void main() {
    colour = vec4(0.0);
    vec2 middle = v_pixel - screen * 0.5;
    float edge = length(middle / screen * 2.0);
    over(vec4(0.55, 0.02, 0.02, hurt * smoothstep(0.55, 1.4, edge) * 0.8));
    for (int i = 0; i < count; i++)
        bar(vec2(28.0, 26.0 + 19.0 * float(i)) * scale, vec2(bars[i].w, 10.0), bars[i].x, bars[i].y,
            bars[i].z > 0.5 ? vec3(0.45, 0.45, 0.40) : hues[i]);

    float far = length(middle) / scale;
    over(vec4(aim > 0.5 ? vec3(1.0, 0.55, 0.35) : vec3(1.0), 0.85 * (1.0 - smoothstep(1.6, 2.6, far))));
    if (shown > 0.0) {      // the way the blade goes: thin where it starts, broad where it bites
        vec2 way = stroke.zw - stroke.xy;
        float part = clamp(dot(v_pixel - stroke.xy, way) / max(dot(way, way), 1.0), 0.0, 1.0);
        float off = length(v_pixel - stroke.xy - way * part) / scale;
        float wide = 2.0 + part * (3.0 + 9.0 * force);
        vec3 hue = mix(vec3(0.85, 0.92, 1.0), vec3(1.0, 0.55, 0.20), force);
        over(vec4(hue, shown * (0.35 + 0.60 * part) * (1.0 - smoothstep(wide * 0.5, wide * 0.5 + 1.2, off))));
        over(vec4(hue, 0.8 * shown * (1.0 - smoothstep(1.2, 2.4, abs(length(v_pixel - stroke.xy) / scale - 8.0)))));
    }
    if (horn >= 0.0) {      // a ring closing in: strike it when it meets the inner one
        float ring = 14.0 + 130.0 * horn;
        vec3 hue = horn < open_for ? vec3(0.45, 1.0, 0.55) : vec3(1.0, 0.75, 0.30);
        over(vec4(hue, 0.9 * (1.0 - smoothstep(1.2, 2.4, abs(far - ring)))));
        over(vec4(1.0, 1.0, 1.0, 0.55 * (1.0 - smoothstep(0.6, 1.6, abs(far - 14.0)))));
    }
}
"""

LARGER_FRAGMENT: Final = """
#version 330 core
in vec2 v_uv;
uniform sampler2D seen;
out vec4 colour;
void main() { colour = vec4(texture(seen, v_uv).rgb, 1.0); }
"""

TEXT_FRAGMENT: Final = """
#version 330 core
in vec2 v_uv;
in vec2 v_pixel;
uniform sampler2D words;
uniform float show;
out vec4 colour;
void main() {
    colour = texture(words, vec2(v_uv.x, 1.0 - v_uv.y));
    colour.a *= show;
}
"""

LINE_VERTEX: Final = """
#version 330 core
in vec3 in_from;        // metres from the camera
in vec3 in_to;
in float in_start;      // metres along the whole line where this piece of it begins
in vec2 in_show;        // how much of it is there, at either end
uniform mat3 view;
uniform vec2 lens;
uniform float wide;     // metres to either side
out vec2 v_at;          // along, in metres, and -1 to 1 across
out float v_show;
out float v_depth;
void main() {
    vec2 corner = vec2[6](vec2(0, -1), vec2(1, -1), vec2(1, 1), vec2(0, -1), vec2(1, 1), vec2(0, 1))[gl_VertexID];
    vec3 at = mix(in_from, in_to, corner.x), along = in_to - in_from;
    float least = max(wide, 0.0016 * length(at));       // never thinner than a pixel or two, or it would crawl
    at += normalize(cross(along, at) + vec3(0.0, 0.0, 1e-6)) * least * corner.y;       // flat to whoever looks
    v_show = mix(in_show.x, in_show.y, corner.x);
    v_at = vec2(in_start + corner.x * length(along), corner.y);
    vec3 eye = view * at;
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""

LINE_FRAGMENT: Final = (
    """
#version 330 core
"""
    + DEPTH
    + """
uniform float time;
in vec2 v_at;
in float v_show;
in float v_depth;
out vec4 colour;
void main() {
    if (v_depth < 0.05) discard;
    float core = exp(-6.0 * v_at.y * v_at.y);
    float beat = pow(0.5 + 0.5 * sin(v_at.x * 1.1 - time * 5.0), 6.0);      // something runs along it
    colour = vec4(mix(vec3(0.25, 0.75, 0.95), vec3(0.95, 1.0, 1.0), core * 0.6 + beat * 0.3), core * (0.45 + 0.5 * beat) * v_show);
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

WARD_VERTEX: Final = """
#version 330 core
in vec3 in_way;         // on a ball one metre wide
in vec3 in_middle;      // the middle of its cell
in vec2 in_corner;
uniform vec3 middle;    // metres from the camera
uniform float wide;
uniform float up;       // 0 to 1, how much of it stands
uniform float met;      // 1 as it turns something back, and then less
uniform float time;
uniform bool ring;      // beads in a circle, not a bubble
uniform mat3 view;
uniform vec2 lens;
out vec2 v_corner;
out vec3 v_way;
out vec3 v_flat;
out float v_depth;
out float v_gone;
void main() {
    float luck = fract(sin(dot(in_middle, vec3(12.99, 78.23, 37.72))) * 43758.5);
    vec3 way = in_way, heart = in_middle;
    if (ring) {         // only the belt of it, every other cell, turning
        bool belt = abs(heart.z) < 0.12;
        v_gone = belt && fract(floor(atan(heart.x, heart.y) / 6.2831853 * 36.0 + 0.5) * 0.5) < 0.25 ? 0.0 : 1.0;
        way = heart + (way - heart) * 0.75;
        float turn = time * 7.0;
        way.xy = mat2(cos(turn), sin(turn), -sin(turn), cos(turn)) * way.xy;
        way.z += 0.10 * sin(turn * 0.5 + atan(way.x, way.y) * 2.0);
    } else {
        v_gone = luck > up * 1.02 ? 1.0 : 0.0;      // its cells come and go one by one
        way = heart + (way - heart) * (0.96 - 0.5 * met);
    }
    v_flat = middle + way * wide;
    v_corner = in_corner;
    v_way = in_middle;
    vec3 eye = view * v_flat;
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""

WARD_FRAGMENT: Final = (
    """
#version 330 core
"""
    + DEPTH
    + """
uniform float up;
uniform float met;
uniform float time;
uniform bool ring;
uniform vec3 tint;
in vec2 v_corner;
in vec3 v_way;
in vec3 v_flat;
in float v_depth;
in float v_gone;
out vec4 colour;
void main() {
    if (v_gone > 0.01) discard;
    vec2 aside = min(v_corner, 1.0 - v_corner);
    float rim = 1.0 - smoothstep(0.02, 0.12, min(aside.x, aside.y));
    float slant = 1.0 - abs(dot(normalize(v_flat), v_way));     // brightest where it is seen along its side
    float beat = 0.5 + 0.5 * sin(time * 9.0 + v_way.z * 7.0 + v_way.x * 3.0);
    vec3 hue = ring ? mix(vec3(0.95, 0.72, 0.30), vec3(0.35, 0.95, 0.80), beat) : tint * (0.85 + 0.3 * beat);
    float strong = ring ? 0.75 * up : (0.10 + 0.42 * rim + 0.50 * slant * slant) * (0.45 + 0.55 * up);
    colour = vec4(mix(hue, vec3(1.0), 0.6 * met), min(strong * (1.0 + met), 1.0) * (met > 0.0 ? met : 1.0));
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

WOOD_VERTEX: Final = """
#version 330 core
in vec3 in_position;
in vec3 in_normal;
in vec2 in_look;        // how open to the sky, and 2 more for a leaf; which picture. 4 more for what sways under water
in vec4 in_spot;        // where its foot is, and its quarter turns, with 4 more where no sky reaches. A 64th for each of its rank.
uniform vec3 shift;     // from the camera to where the spots are counted from
uniform mat3 view;
uniform vec2 lens;
uniform float time;
uniform float far;
centroid out vec3 v_flat;
centroid out vec3 v_normal;
centroid out vec3 v_cell;
flat out vec3 v_side;
flat out int v_turn;
centroid out float v_depth;
out float v_open;
flat out float v_layer;
vec2 turned(vec2 at, int turn) {
    return turn == 0 ? at : turn == 1 ? vec2(-at.y, at.x) : turn == 2 ? -at : vec2(at.y, -at.x);
}
void main() {
    int turn = int(in_spot.w + 0.5) & 3;
    bool weed = in_look.x > 3.9;
    float look = weed ? in_look.x - 4.0 : in_look.x;
    bool leaf = look > 1.9;
    v_open = leaf ? look - 2.0 : look;
    int more = int(in_spot.w + 0.5);
    if ((more & 4) != 0) v_open *= 0.06;
    v_layer = floor(in_look.y);
    v_turn = turn;
    vec3 foot = in_spot.xyz + shift;
    vec3 at = in_position * smoothstep(far, far * 0.86, length(foot.xy));     // the farthest rise out of the ground
    at.xy = turned(at.xy, turn);
    v_cell = in_position - in_normal * 0.01;
    v_side = in_normal;
    if (leaf) at += vec3(0.035, 0.03, 0.02) * sin(time * vec3(1.3, 1.1, 1.7) + dot(foot.xy, vec2(0.7, 0.9)) + in_position.z * 1.5);
    if (weed) at.xy += at.z * vec2(0.11, 0.08) * sin(time * vec2(0.55, 0.43) + dot(in_spot.xy, vec2(0.21, 0.17)));     // the sea leans on it, all of one plant alike
    v_flat = foot + at;
    v_normal = vec3(turned(in_normal.xy, turn), in_normal.z);
    vec3 eye = view * v_flat;
    v_depth = eye.z - fract(in_spot.w) * 64.0 * (0.0001 + 0.00002 * eye.z);    // where two pieces share a face, the same one is always seen
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""

WOOD_FRAGMENT: Final = (
    """
#version 330 core
"""
    + _AIR
    + DEPTH
    + GAO
    + """
uniform sampler2DArray skins;
uniform sampler2DArray forms;   // of each picture how it leans, how high it stands, how it shines: see skins.py
uniform vec3 suits[64];         // and of each how often it repeats in a metre, how tall its relief is, and how much it glows
uniform bool deep;
centroid in vec3 v_flat;
centroid in vec3 v_normal;
centroid in vec3 v_cell;
flat in vec3 v_side;
flat in int v_turn;
centroid in float v_depth;
in float v_open;
flat in float v_layer;
out vec4 colour;
vec2 back(vec2 at) {        // from the world's grain to the shape's own
    return v_turn == 0 ? at : v_turn == 1 ? vec2(at.y, -at.x) : v_turn == 2 ? -at : vec2(-at.y, at.x);
}
vec2 out_(vec2 at) {
    return v_turn == 0 ? at : v_turn == 1 ? vec2(-at.y, at.x) : v_turn == 2 ? -at : vec2(at.y, -at.x);
}
void main() {
    vec3 normal = normalize(v_normal), side = abs(v_side), suit = suits[int(v_layer + 0.5)];
    int face = side.z > max(side.x, side.y) ? 2 : side.x > side.y ? 0 : 1;      // the way it faces most
    vec2 uv = (face == 2 ? v_cell.xy : face == 0 ? v_cell.yz : v_cell.xz) * suit.x;
    vec2 uv_x = dFdx(uv), uv_y = dFdy(uv);
    float far = length(v_flat), sharp = deep ? 1.0 - smoothstep(9.0, 16.0, far) : 0.0;
    vec3 toward = -v_flat / max(far, 1e-3);
    float tall = suit.y * sharp;
    if (tall > 0.002) {         // follow the look into it, until it meets something
        vec3 own = vec3(back(toward.xy), toward.z);
        vec3 look = face == 2 ? own.xyz : face == 0 ? own.yzx : own.xzy;
        float steps = mix(16.0, 7.0, abs(look.z)), level = 1.0, was = 1.0, high = 0.0, last = 0.0;
        vec2 way = -look.xy / max(abs(look.z), 0.3) * tall * suit.x / steps, at = uv;
        for (int i = 0; i < 16 && float(i) <= steps; i++) {
            high = textureGrad(forms, vec3(at, v_layer), uv_x, uv_y).z;
            if (high >= level) break;
            last = high; was = level;
            level -= 1.0 / steps;
            at += way;
        }
        uv = at - way * clamp((high - level) / max(high - level + was - last, 1e-4), 0.0, 1.0);
    }
    vec4 dot_ = textureGrad(skins, vec3(uv, v_layer), uv_x, uv_y);
    if (dot_.a < 0.45) discard;
    vec4 form = textureGrad(forms, vec3(uv, v_layer), uv_x, uv_y);
    float fine = suit.y > 0.0 ? 1.0 - smoothstep(30.0, 70.0, far) : 0.0;
    if (fine > 0.0) {
        vec2 lean = (form.xy * 2.0 - 1.0) * fine;
        vec3 own = face == 2 ? vec3(lean, 0.0) : face == 0 ? vec3(0.0, lean) : vec3(lean.x, 0.0, lean.y);
        normal = normalize(normal + vec3(out_(own.xy), own.z));
    }
    if (!gl_FrontFacing) normal = -normal;
    vec3 lit = 1.2 * dot_.rgb * gathered(Shade(v_open, v_open * v_open, mix(1.0, 0.60 + 0.46 * form.z, fine)), normal, sun, v_flat);
    if (fine > 0.0 && form.w > 0.02) {
        vec3 half_way = normalize(toward + sun);
        float glint = pow(max(dot(normal, half_way), 0.0), mix(8.0, 90.0, form.w));
        lit += key * vec3(0.80, 0.75, 0.67) * glint * form.w * 0.7 * max(dot(normal, sun), 0.0) * v_open * v_open * fine;
    }
    lit += dot_.rgb * suit.z;
    colour = vec4(mix(lit, haze_colour(), haze(far, altitude, altitude + v_flat.z)), 1.0);
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)

WING_VERTEX: Final = """
#version 330 core
const int SPAN = 26, CHORD = 6;     // as in wings.py
uniform mat3 view;
uniform vec2 lens;
uniform vec3 place;     // between the shoulders, in metres from the camera
uniform float heading;
uniform float open;     // 0 folded, 1 spread
uniform float beat;     // how far down they are pressed, -1 to 1
uniform float within;   // 1 for whoever looks out from between them: they reach forward, into view
uniform float time;
out vec2 v_at;          // along the arm, and back from it, both 0 to 1
out float v_depth;
flat out float v_side;
void main() {
    int cell = gl_VertexID / 6, corner = int[6](0, 1, 2, 2, 1, 3)[gl_VertexID % 6];
    float side = cell < SPAN * CHORD ? 1.0 : -1.0;
    cell %= SPAN * CHORD;
    float s = float(cell % SPAN + (corner & 1)) / float(SPAN), t = float(cell / SPAN + (corner >> 1)) / float(CHORD);
    float spread = open * (2.0 - open);
    // The arm: out and up to the wrist, then out and down to the tip.
    float turn = mix(1.35, 0.0, spread);                    // folded, it points down the back
    vec2 arm = vec2(2.5 * s * mix(0.35, 1.0, spread), 0.62 * sin(3.0 * min(s, 1.0) * 0.9) - 0.35 * s);
    float press = beat * (0.25 + 0.75 * s) * 0.85 + 0.05 * sin(time * 2.1 + s * 3.0);
    arm = vec2(arm.x * cos(press + turn) - arm.y * sin(press + turn) * 0.4, arm.y - arm.x * sin(press + turn));
    float along = (0.55 + 0.75 * sin(3.1416 * pow(s, 0.75)) + 0.35 * s) * mix(0.6, 1.0, spread);
    vec3 at = vec3(side * (0.10 + arm.x), -0.16 - along * t + within * s * 3.3, arm.y - t * along * (0.42 - 0.25 * beat * s) + within * (0.42 + 0.25 * s));
    at.y += 0.06 * sin(time * 5.0 + s * 9.0) * t * s;
    vec2 ahead = vec2(sin(heading), cos(heading));
    vec3 flat_ = place + vec3(at.x * vec2(ahead.y, -ahead.x) + at.y * ahead, at.z);
    vec3 eye = view * flat_;
    v_at = vec2(s, t);
    v_side = side;
    v_depth = eye.z;
    gl_Position = vec4(eye.xy * lens, eye.z - 0.05, eye.z);
}
"""

WING_FRAGMENT: Final = (
    """
#version 330 core
"""
    + DEPTH
    + """
uniform float open;
uniform float beat;
uniform float strong;   // of the rune, 0 to 1 and more
uniform float within;
uniform float time;
in vec2 v_at;
in float v_depth;
flat in float v_side;
out vec4 colour;
float hash(float n) { return fract(sin(n * 91.345 + v_side) * 47453.5453); }
// One row of feathers: how bright here, for so many of them, that reach from one line to another.
float feathers(float many, float from_, float to_, float lean) {
    float s = v_at.x * many + v_at.y * lean, which = floor(s), u = fract(s) - 0.5;
    float reach = mix(from_, to_, 0.80 + 0.20 * hash(which));
    float end = reach - u * u * 0.42;                       // round at the end
    float in_ = smoothstep(end + 0.012, end - 0.02, v_at.y) * smoothstep(from_ - 0.10, from_ + 0.10, v_at.y);
    float quill = exp(-abs(u) * 26.0), rim = smoothstep(0.30, 0.50, abs(u)) + smoothstep(end - 0.10, end, v_at.y);
    float run = 0.5 + 0.5 * sin(v_at.y * 15.0 - time * 5.0 + hash(which) * 6.28);
    return in_ * (0.16 + 0.55 * quill + 0.42 * rim + 0.22 * run * run);
}
void main() {
    float long_ = feathers(13.0, 0.30, 1.0, 1.6), middle = feathers(19.0, 0.12, 0.60, 1.0), small = feathers(27.0, -0.05, 0.34, 0.5);
    float bone = exp(-v_at.y * 16.0) * 1.1;
    float bright = long_ * 0.62 + middle * 0.55 + small * 0.55 + bone;
    vec3 root = vec3(0.62, 0.86, 1.0), tip = mix(vec3(0.24, 0.42, 1.0), vec3(0.62, 0.30, 1.0), clamp(strong * 0.6, 0.0, 1.0));
    vec3 hue = mix(root, tip, smoothstep(0.0, 1.0, v_at.y * 0.75 + v_at.x * 0.35));
    float seen = open * smoothstep(0.0, 0.06, v_at.x) * smoothstep(1.0, 0.90, v_at.x);
    bright *= (0.55 + 0.25 * min(strong, 2.0) + 0.45 * max(beat, 0.0)) * seen;
    // Whoever wears them sees them only out of the corner of an eye.
    bright *= mix(1.0, 0.42 * smoothstep(0.25, 0.8, v_at.x), within) * smoothstep(0.15, 0.6, v_depth);
    colour = vec4(hue * bright + vec3(0.7, 0.8, 0.9) * pow(bright, 4.0) * 0.25, 1.0);
    gl_FragDepth = depth_at(v_depth, 0.0);
}
"""
)
