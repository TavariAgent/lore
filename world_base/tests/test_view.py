import numpy as np
import pytest

moderngl = pytest.importorskip("moderngl")

from world_base.tests.test_planet import beside  # noqa: E402
from world_base.view import gl  # noqa: E402
from world_base.view.scene import Scene  # noqa: E402
from world_base.view.shaders import BEND, CUT_VERTEX, GROUND_FRAGMENT, GROUND_VERTEX, SEA_FRAGMENT  # noqa: E402
from world_base.world.biomes import find_home  # noqa: E402
from world_base.world.cells import Removal  # noqa: E402
from world_base.world.ground import Ground  # noqa: E402
from world_base.world.planet import RADIUS_M as R  # noqa: E402
from world_base.world.ring import STEPS_PER_M  # noqa: E402
from world_base.world.runner import InlineRunner  # noqa: E402
from world_base.world.stream import Streamer, local_server  # noqa: E402


def depths(ctx, fbo):
    """Depth itself cannot be read, but a shader can look at it and write down what it sees."""
    program = ctx.program(vertex_shader="""
#version 330 core
void main() { gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.0, 1.0); }""", fragment_shader="""
#version 330 core
uniform sampler2D seen;
out vec4 colour;
void main() { colour = vec4(texelFetch(seen, ivec2(gl_FragCoord.xy), 0).r); }""")
    page = ctx.texture(fbo.size, 4, dtype="f4")
    ctx.framebuffer([page]).use()
    ctx.disable(gl.DEPTH_TEST | gl.CULL_FACE | gl.BLEND)
    ctx.of.sampler(fbo._owns[1], min_filter="nearest", mag_filter="nearest").use(gl.UNITS["seen"])
    ctx.vertex_array(program, []).render(gl.TRIANGLES, vertices=3)
    return np.frombuffer(page.read(), dtype=np.float32).reshape(fbo.height, fbo.width, 4)[..., 0]


def centre_colour(ctx, fbo, scene, x, y, z, pitch):
    scene.draw(fbo, x, y, z, 0.0, pitch)
    return np.frombuffer(fbo.read(), dtype=np.uint8).reshape(90, 160, 4)[45, 80, :3].astype(int)


def test_ground_below_sky_above_and_buffers_grow(ctx):
    fbo = ctx.sheet((160, 90), samples=False)
    scene = Scene(ctx, slots=16)
    streamer = Streamer(1, InlineRunner(), local_server(1))
    home, y = find_home(1)
    for x in (home, home + 100 * STEPS_PER_M, home + 9_000 * STEPS_PER_M):
        streamer.update(x, y, 2000, 2000)
        while not streamer.settled:
            scene.apply(streamer.pump(100))
        down = centre_colour(ctx, fbo, scene, x, y, 2000 * STEPS_PER_M, -1.2)
        up = centre_colour(ctx, fbo, scene, x, y, 2000 * STEPS_PER_M, 1.2)
        assert down[2] < down[1] or down[2] < down[0]  # earth, not air
        assert up[2] > up[1] > up[0]


def test_drawn_height_is_the_collision_height(ctx):
    """Read depth straight down on real land and compare with what a body stands on."""
    ground, scene = Ground(1), Scene(ctx, slots=1024)
    fbo = ctx.sheet((161, 91), samples=False)
    streamer = Streamer(1, InlineRunner(), None)
    hx, hy = find_home(1)
    streamer.update(hx, hy, 100, 100)
    scene.apply(streamer.pump())
    for x, y in np.random.default_rng(3).integers(0, 600 * STEPS_PER_M, (25, 2)).tolist():
        x, y = hx + x, hy + y
        z = ground.height(x, y) + 40 * STEPS_PER_M
        scene.draw(fbo, x, y, z, 0.0, -np.pi / 2)
        value = depths(ctx, fbo)[45, 80]
        assert 2 ** (float(value) * 24) - 1 == pytest.approx(40, abs=0.03)


def test_bend_is_true_from_boots_to_horizon(ctx):
    """Against the real curve in double precision."""
    # A software renderer has a perfect sin, so only the source can catch its return.
    code = "\n".join(line.split("//")[0] for line in BEND.splitlines())
    assert not any(name in code for name in ("sin(", "cos(", "tan("))

    far = np.geomspace(0.01, 3_000_000, 400)
    turn, height = np.linspace(0, 40, 400), 250.0
    flat = np.stack([far * np.sin(turn), far * np.cos(turn), np.full(400, -90.0)], axis=1).astype("f4")
    program = ctx.program(
        vertex_shader="#version 330 core\n" + BEND + """
in vec3 place;
uniform float height;
uniform float radius;
flat out vec3 bent;
void main() { bent = bend(place, height, radius); gl_Position = vec4((float(gl_VertexID) + 0.5) / 200.0 - 1.0, 0.0, 0.0, 1.0); gl_PointSize = 1.0; }""",
        fragment_shader="""
#version 330 core
flat in vec3 bent;
out vec4 colour;
void main() { colour = vec4(bent, 1.0); }""")
    program["height"], program["radius"] = height, R
    sheet = ctx.texture((400, 1), 4, dtype="f4")
    ctx.framebuffer([sheet]).use()
    ctx.disable(gl.DEPTH_TEST | gl.CULL_FACE | gl.BLEND)
    ctx.vertex_array(program, [(ctx.buffer(flat.tobytes()), "3f", "place")]).render(gl.POINTS)
    got = np.frombuffer(sheet.read(), dtype="f4").reshape(-1, 4)[:, :3].astype(float)

    place = flat.astype(float)
    along = np.hypot(place[:, 0], place[:, 1])
    reach = (R + height) * np.sin(along / R)
    assert np.allclose(np.hypot(got[:, 0], got[:, 1]), reach, rtol=5e-7, atol=0)
    drop = 2 * (R + height) * np.sin(along / R / 2) ** 2
    assert np.allclose(got[:, 2], place[:, 2] - drop, rtol=5e-7, atol=1e-5)


def test_a_lamp_never_darkens_anything(ctx):
    """The rule of GAO: occlusion holds light back, and nothing takes light away."""
    ground, scene = Ground(1, InlineRunner()), Scene(ctx, slots=1024)
    x, y = find_home(1)
    streamer = Streamer(1, InlineRunner(), None)
    streamer.update(x, y, 100, 2)
    scene.apply(streamer.pump())
    deep = ground.height(x, y) - 14 * STEPS_PER_M
    for i in range(6):
        ground.field.remove(Removal(x, y + i * 2 * STEPS_PER_M, deep, 3 * STEPS_PER_M))
    for hit in ground.field.pump():
        scene.carve(hit.cutouts)
    fbo = ctx.sheet((160, 90), samples=False)

    def look(lantern):
        scene.draw(fbo, x, y, deep, 0.0, 0.0, lantern=lantern)
        return np.frombuffer(fbo.read(), dtype=np.uint8).reshape(-1, 4)[:, :3].astype(int)

    dark, lit = look(0.0), look(1.5)
    assert dark.max() < 12  # a sealed cave is black
    assert (lit >= dark).all() and lit.mean() > 20


@pytest.mark.parametrize("face, side", [(0, 0), (1, 1), (2, 3), (3, 1), (3, 3)])  # every way two faces can lie
def test_no_grass_is_left_over_a_hole_on_an_edge(ctx, face, side):
    """Look straight down on a hole across an edge, and find its floor all the way over."""
    ground, scene = Ground(2026, InlineRunner()), Scene(ctx, slots=1024)
    x, y = beside(face, side, 100, dry=True)
    top = ground.height(x, y)
    streamer = Streamer(2026, InlineRunner(), None)
    streamer.update(x, y, 30, 2)
    scene.apply(streamer.pump())
    ground.field.remove(Removal(x, y, top, 8 * STEPS_PER_M))
    for hit in ground.field.pump():
        scene.carve(hit.cutouts)
    fbo = ctx.sheet((161, 161), samples=False)
    scene.draw(fbo, x, y, top + 10 * STEPS_PER_M, 0.0, -np.pi / 2)
    far = 2 ** (depths(ctx, fbo)[50:111, 50:111].astype(float) * 24) - 1
    assert far.min() > 14  # the land is at 10, and this is its middle


def test_depth_is_never_guessed_outside_a_triangle():
    """Software renderers hide this one, so hold the source to it."""
    for source in (GROUND_VERTEX, CUT_VERTEX):
        assert "centroid out float v_depth;" in source
    for source in (GROUND_FRAGMENT, SEA_FRAGMENT):
        assert "centroid in float v_depth;" in source and "gl_FragDepth = depth_at(v_depth, v_least);" in source


def test_every_shader_is_one_that_browsers_read(ctx):
    """WebGL 2 speaks a stricter language. Here they are all put into it, as moderngl.js will."""
    import re

    from world_base.view import shaders, sparks

    head = "#version 300 es\nprecision highp float;\nprecision highp int;\nprecision highp sampler2DArray;\nprecision highp isampler2D;"
    made = 0
    for where in (shaders, sparks):
        for name in [each for each in vars(where) if each.endswith("_VERTEX")]:
            fragment = getattr(where, name.replace("_VERTEX", "_FRAGMENT"), None)
            for source in (getattr(where, name), fragment):
                if source is not None:
                    assert source.strip().startswith("#version 330 core") and "buffer " not in re.sub(r"//.*", "", source)
            if fragment is None:
                continue
            program = gl.Program(ctx, getattr(where, name), fragment)
            for at, text in enumerate(program._texts):
                ctx.of.shaders["ab"[at]] = re.sub(r"^\s*#version 330 core", head, text)
            ctx.of.program("a", "b", samplers=program.units, uniforms=program._types)
            made += 1
    assert made >= 12
