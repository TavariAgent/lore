import numpy as np
import pytest

moderngl = pytest.importorskip("moderngl")

from world_base.tests.test_caves import LAND, MOUTH, unseen  # noqa: E402, F401
from world_base.tests.test_planet import beside  # noqa: E402
from world_base.view import gl  # noqa: E402
from world_base.view.cast import around  # noqa: E402
from world_base.view.scene import FOV, MOVES_M, TURNS, Scene, Sight, in_sight, view_rows  # noqa: E402
from world_base.view.shaders import BEND, CUT_VERTEX, GROUND_FRAGMENT, GROUND_VERTEX, SEA_FRAGMENT  # noqa: E402
from world_base.view.woods import Woods  # noqa: E402
from world_base.world import terrain  # noqa: E402
from world_base.world.biomes import find_home  # noqa: E402
from world_base.world.cells import Removal  # noqa: E402
from world_base.world.ground import Ground  # noqa: E402
from world_base.world.planet import RADIUS_M as R  # noqa: E402
from world_base.world.ring import QUAD_BITS, STEPS_PER_M  # noqa: E402
from world_base.world.runner import InlineRunner  # noqa: E402
from world_base.world.stream import Streamer, local_server  # noqa: E402


STEEP = 37636103318, 34284083352  # beside a mountain of seed 1. From 90 m up one looks into the seams between land of two sizes


def test_nobody_is_gone_from_the_screen_because_a_line_is_slow():
    kept = {8: ("a",), 9: ("b",), 14: ("c",)}  # what lies between was never sent
    assert around(kept, 8.25) == (("a",), ("b",), 0.25)
    assert around(kept, 11.5) == (("b",), ("c",), 0.5)
    assert around(kept, 14.0) == around(kept, 90.0) == (("c",), ("c",), 0.0)
    assert around(kept, 2.0) == (("a",), ("a",), 0.0) and around({}, 5.0) == ((), (), 0.0)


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
    ctx.of.sampler(fbo.owns[1], min_filter="nearest", mag_filter="nearest").use(gl.UNITS["seen"])
    ctx.vertex_array(program, []).render(gl.TRIANGLES, vertices=3)
    return np.frombuffer(page.read(), dtype=np.float32).reshape(fbo.height, fbo.width, 4)[..., 0]


def test_land_glides_from_its_base_to_what_it_is(ctx, monkeypatch):
    """However it came, once all is there the picture is the same as without a base. Until then there is no hole in it."""
    from world_base.view import scene as module
    from world_base.view.bedrock import Bedrock
    ground, size, now = Ground(2026), (320, 180), [100.0]
    monkeypatch.setattr(module.clock, "perf_counter", lambda: now[0])
    x, y = find_home(2026)
    z = ground.top(x, y) + 300 * STEPS_PER_M
    bedrock = Bedrock(ctx, 2026)
    assert bedrock.trusted()

    def arrive(lays):
        scene, streamer, seen = Scene(ctx, slots=64), Streamer(2026, InlineRunner(), None), []
        if lays:
            scene.lay_with(bedrock)
            streamer._runner.room = 0
            streamer.lay()
        streamer.update(x, y, z / STEPS_PER_M, 300.0, 300.0)
        for step in range(11):
            scene.apply(streamer.pump())
            target = ctx.begin(size)
            scene.draw(target, x, y, z, 0.4, -0.5)
            seen.append(np.frombuffer(target.read(), dtype=np.uint8).reshape(180, 320, 4)[..., :3].astype(int))
            now[0] += 0.12 if step else 0.0
            streamer._runner.room = 1 << 30
        assert streamer.settled and not scene._gliding and not scene._based
        assert len(scene._free) + len(streamer.live) == len(scene._address)  # and every slot is accounted for
        return seen
    without, laid = arrive(False), arrive(True)
    off = np.abs(without[-1] - laid[-1]).max(axis=2)
    assert off.max() <= 2 and (off > 0).sum() < 20  # where two segments meet, it may matter which is drawn first
    assert (laid[0] != laid[-1]).any()  # it was only the base at first
    middle = laid[4]
    assert (middle != laid[0]).any() and (middle != laid[-1]).any()
    for picture in laid:  # looking down, there is no sky to be seen through it
        assert (picture[:60, :, 2] < picture[:60, :, 1] + 40).all()


def test_grass_is_asked_about_a_little_at_a_time(ctx, monkeypatch):
    """Where nobody has been, a patch may take long. Then few are asked about in one picture, and all of them in the end."""
    from world_base.view import grass as module
    now = [0.0]
    monkeypatch.setattr(module.clock, "perf_counter", lambda: now[0])
    ground = Ground(2026)
    x, y = find_home(2026)
    eye, target = (x, y, ground.top(x, y) + 2 * STEPS_PER_M), ctx.begin((64, 36))
    counts = []

    def picture(cost):
        def ask(i, j):
            now[0] += cost
            counts[-1] += 1
            return 0, 0, 0, 0, 0, 0, 0
        grass._ask = ask
        counts.append(0)
        grass.draw(target, eye, (0.0, 0.0, 0.0), 0.0, 0.0, 0.0, (0.0, 0.0), 0.0, [])
    grass = module.Grass(ctx, ground)
    picture(0.03)
    picture(0.002)
    assert counts == [1, 3]
    while counts[-1]:
        picture(0.0)
    assert max(counts) == module._NEW and sum(counts) == len(grass._round)


def test_drawing_never_works_out_caves(ctx, unseen):
    """Grass, trees, walls and light come a little later where nobody has been, and are what they would have been."""
    from world_base.view.cast import light_at
    from world_base.view.grass import Grass
    ground, aside = unseen
    x, y = next((MOUTH[0] + i * 40 * STEPS_PER_M, MOUTH[1] + j * 40 * STEPS_PER_M) for i in range(-40, 40) for j in range(-40, 40)
                if LAND.grass(MOUTH[0] + i * 40 * STEPS_PER_M >> 11, MOUTH[1] + j * 40 * STEPS_PER_M >> 11) > 60)
    z = ground.top(x, y) + 2 * STEPS_PER_M
    grass, woods, target = Grass(ctx, ground), Woods(ctx, ground), ctx.begin((64, 36))
    woods._jobs = InlineRunner()  # as in a browser, where they are done between two pictures

    def picture():
        ground.known(x, y, 320 * STEPS_PER_M)
        ground.field.explore(x, y)
        ground.field.pump()
        woods.update(x, y, 2.0, set())
        light_at(ground, MOUTH[0], MOUTH[1], MOUTH[2])
        ground.seems(*MOUTH)
        grass.draw(target, (x, y, z), (0.0, 0.0, 0.0), 0.0, 0.0, 0.0, (0.0, 0.0), 0.0, [])
    picture()
    assert not grass._known and not woods._plots and not woods.settled and light_at(ground, *MOUTH) == (1.0, 1.0)
    for _ in range(400):
        aside.work()
        picture()
        if woods._plots and grass._at[2]:
            break
    whole = Grass(ctx, LAND)
    assert len(grass._known) == len(grass._round) and grass._known == {at: whole._ask(*at) for at in grass._known}
    assert light_at(ground, *MOUTH) == light_at(LAND, *MOUTH)


def test_what_lies_in_the_walls_is_looked_for_only_close_by(ctx):
    """Under a mountain it takes twenty times as long as the trees on top, and nobody sees it from afar."""
    from world_base.view.gather import FAR_M, SMALL_M
    from world_base.view.woods import PLOT_M
    woods = Woods(ctx, LAND.twin())
    asked = []

    class Never:
        def submit(self, what, wanted=None):
            asked.append(what.args[1])
            woods._plots[what.args[1]] = None

        def drain(self):
            return []
    woods._jobs, woods._stale, woods._gathered = Never(), False, float("inf")
    for _ in range(80):
        woods.update(*MOUTH[:2], 2.0, set())
        woods._asked.clear()
    px, py = woods._middle
    trees, below = ({what[1:] for what in asked if what[0] == which} for which in (False, True))
    for found, reach in ((trees, FAR_M), (below, SMALL_M)):  # wherever on the plot one stands, all within reach is there
        wide = int(np.ceil(reach / PLOT_M))
        assert {(px + i, py + j) for i in range(-wide, wide + 1) for j in range(-wide, wide + 1) if np.hypot(max(abs(i) - 1, 0), max(abs(j) - 1, 0)) * PLOT_M < reach} <= found
    assert len(below) < 25 < len(trees)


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
        pairs = [(each, each.replace("_VERTEX", "_FRAGMENT")) for each in vars(where) if each.endswith("_VERTEX")]
        for name, other in pairs + [("GROUND_VERTEX", "SPOT_FRAGMENT"), ("SKY_VERTEX", "PAINT_FRAGMENT"), ("BLUFF_VERTEX", "GROUND_FRAGMENT"), ("BLUFF_VERTEX", "SPOT_FRAGMENT")] * (where is shaders):  # the last ones: see slices.py and bluffs.py
            fragment = getattr(where, other, None)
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


def test_nothing_that_shows_is_called_out_of_sight():
    """Not even once one has turned and gone on a little since it was asked."""
    luck = np.random.default_rng(5)
    size, focal = (1600, 900), 1 / np.tan(FOV / 2)
    middle = luck.normal(size=(4000, 3)) * luck.choice([5, 80, 2000, 90_000], (4000, 1))
    reach = np.abs(luck.normal(size=4000)) * luck.choice([0.5, 30, 900], 4000)
    out = luck.normal(size=(4000, 3))
    spot = middle + out / np.linalg.norm(out, axis=1)[:, None] * reach[:, None]  # on the rim of each
    left = shown = 0
    for yaw, pitch in luck.uniform((-4, -1.55), (4, 1.55), (60, 2)):
        kept = in_sight(middle, reach, yaw, pitch, size)
        turned, gone = luck.uniform(-TURNS / 2, TURNS / 2, 2), luck.normal(size=3)
        right, up, ahead = view_rows(yaw + turned[0], pitch + turned[1]) @ (spot - gone / np.linalg.norm(gone) * MOVES_M).T
        shows = (ahead > 0) & (np.abs(up) * focal < ahead) & (np.abs(right) * focal * size[1] / size[0] < ahead)
        assert kept[shows].all()
        shown, left = shown + shows.sum(), left + (~kept).sum()
    assert shown > 10_000 and left > 100_000  # and it does leave out most


def test_sight_holds_until_one_turns_or_goes_on():
    sight, eye = Sight(), (0, 0, 0)
    assert sight.stale(eye, 3.1, 0.0, "wide") and not sight.stale(eye, 3.1, 0.0, "wide")
    assert not sight.stale(eye, 3.15 - 2 * np.pi, 0.0, "wide")  # round the back of the head
    assert not sight.stale((3 * STEPS_PER_M, 0, 0), 3.1, 0.04, "wide")
    assert sight.stale(eye, 3.1, 0.2, "wide") and sight.stale(eye, 3.1, 0.2, "narrow")
    assert sight.stale((0, 0, 5 * STEPS_PER_M), 3.1, 0.2, "narrow")
    sight.forget()
    assert sight.stale((0, 0, 5 * STEPS_PER_M), 3.1, 0.2, "narrow")


@pytest.mark.parametrize("beside_giant", (False, True))
def test_what_is_out_of_sight_is_left_out_and_nobody_sees_it(ctx, beside_giant):
    ground, size = Ground(1), (320, 180)
    x, y = find_home(1)
    if beside_giant:
        near = x >> QUAD_BITS, y >> QUAD_BITS
        giant = min(terrain.giants(1, *near, 6_000_000), key=lambda each: np.hypot(each.x - near[0], each.y - near[1]))
        x, y = giant.x << QUAD_BITS, giant.y - giant.wide << QUAD_BITS  # high up, on a wall that runs from it
    z = ground.top(x, y) + 2 * STEPS_PER_M
    scene, woods, streamer = Scene(ctx), Woods(ctx, ground), Streamer(1, InlineRunner(), None)

    def look(spares, yaw, pitch, eye=(x, y, z)):
        scene.spares = woods.spares = spares
        target = ctx.begin(size)
        scene.draw(target, *eye, yaw, pitch)
        ctx.shows("trees")
        woods.draw(target, eye, yaw, pitch, 5.0, 0.0, [])
        return np.frombuffer(target.read(), dtype=np.uint8).astype(int), sum(triangles for _, triangles in ctx.sent.values())

    streamer.update(x, y, z / STEPS_PER_M, 2.0, 300.0)
    rounds = 0
    while not (streamer.settled and woods.settled):
        scene.apply(streamer.pump(512))
        woods.update(x, y, 2.0, streamer.live)
        if rounds % 8 == 0:
            look(True, 0.1, 0.0)  # what comes after this has to be seen as well
        rounds += 1
    late, whole = look(True, 0.1, 0.0)[0], look(False, 0.1, 0.0)[0]
    assert np.abs(late - whole).max() <= 1

    all_of = some = 0
    for pitch in (-1.55, -0.6, 0.0, 0.7, 1.55):
        for yaw in np.arange(8) * np.pi / 4 + 0.1:
            whole, many = look(False, yaw, pitch)
            look(True, yaw + 0.06, pitch - 0.03, (x + 2 * STEPS_PER_M, y - 2 * STEPS_PER_M, z))  # what was in sight from there still counts
            spared, few = look(True, yaw, pitch)
            assert np.abs(whole - spared).max() <= 1  # a card is off by one now and then, even if told the same twice
            all_of, some = all_of + many, some + few
    assert some < all_of / 2


@pytest.mark.parametrize("where", ("before a cave", "in it", "on a mountain"))
def test_nobody_sees_that_land_has_one_side_only(ctx, where):
    """Half of what was painted lay behind what stood before it. Where two sizes of land meet one does look at the back of something: of skirts, which have two."""
    from world_base.tests.test_caves import LAND, MOUTH, SEED, way_in

    land, seed = (Ground(1), 1) if where == "on a mountain" else (LAND, SEED)
    x, y = STEEP if seed == 1 else MOUTH[:2]
    x, y, z = way_in()[-1] if where == "in it" else (x, y, land.top(x, y))
    z += (90 if seed == 1 else 2) * STEPS_PER_M
    ground, scene, streamer, size = land.twin(), Scene(ctx), Streamer(seed, InlineRunner(), None), (640, 360)
    ground.field._walls = InlineRunner()
    for _ in range(30):
        ground.field.explore(x, y)
        for hit in ground.field.pump():
            scene.carve(hit.cutouts)
    streamer.update(x, y, z / STEPS_PER_M, 2.0, 300.0)
    while not streamer.settled:
        scene.apply(streamer.pump(512))

    def look(one_sided, yaw, pitch, sliced=True):
        scene.one_sided, scene.sliced = one_sided, sliced
        target = ctx.begin(size)
        scene.draw(target, x, y, z, yaw, pitch, lantern=1.0)
        return np.frombuffer(target.read(), dtype=np.uint8).astype(int).reshape(-1, 4)

    assert scene._cuts or seed == 1
    seen = 0
    for pitch in (-1.2, -0.5, 0.0, 1.5):
        for yaw in np.arange(6) * np.pi / 3:
            one, two = look(True, yaw, pitch), look(False, yaw, pitch)
            assert np.count_nonzero(np.abs(one - two).max(axis=1) > 24) < len(one) // 2000  # one dot here and there, on the line of an edge. With skirts of one side it is many more
            seen += len(np.unique(one, axis=0))
            # And what far land looks like does not hang on whether it is painted by spots, but for its grain: see slices.py.
            layers = look(True, yaw, pitch, sliced=False)
            off = np.abs(one - layers).max(axis=1)
            assert np.count_nonzero(off > 40) < len(one) // 1000 and abs((one - layers).mean()) < 0.1
    assert seen > 500
    scene.ease(True)  # low-end mode is softer, but no darker and no brighter, and nothing is missing
    soft = look(True, 0.0, 0.0)
    assert np.abs(soft - look(True, 0.0, 0.0, sliced=False)).mean() < 4


def test_the_card_lets_go_of_what_nobody_holds(ctx):
    """By hand first, and else by the net, on the thread that draws and no other."""
    import threading

    from engine_tools.type_sis.cleanup import cleanup
    from engine_tools.type_sis.pools import PoolTag

    def tidied():
        for _ in range(200):
            cleanup()._sweep_at = 0.0
            ctx.tidy()
    tidied()
    gl.FOUND.clear()
    kept, lost, freed = ctx.buffer(b"kept"), ctx.buffer(b"lost"), ctx.buffer(b"freed")
    page = ctx.texture((4, 4), 4, bytes(64))
    page.use(0)
    of = [lost.of, page.of, page._sampler]
    freed.release()
    del lost, freed, page
    assert gl.CARD not in {str(each) for each in PoolTag}  # once it was called as the pool of a server's helpers is, and they ended the program
    others = threading.Thread(target=lambda: [cleanup().turn(str(each)) for each in PoolTag for _ in range(50)])
    others.start()
    others.join()
    assert not any(each.released for each in of)  # another thread may find them, but only this one lets go
    tidied()
    assert all(each.released for each in of) and gl.FOUND == {"Buffer": 1, "Texture": 2}
    assert not kept.of.released and kept.read()[:4] == b"kept"


def test_a_vertex_array_that_is_dropped_takes_its_orders_along(ctx):
    from engine_tools.type_sis.cleanup import cleanup

    program = ctx.program(vertex_shader="""
#version 330 core
in vec4 in_spot;
void main() { gl_Position = in_spot; }""", fragment_shader="""
#version 330 core
out vec4 colour;
void main() { colour = vec4(1.0); }""")
    spots = ctx.buffer(bytes(16 * 8), dynamic=True)
    array = ctx.vertex_array(program, [(spots, "4f/i", "in_spot")])
    array.orders(np.array([[3, 2, 0, 0], [3, 2, 0, 2]]))
    old = [of for of, _ in array._each]
    array.orders(np.array([[3, 1, 0, 1]]))
    new = [of for of, _ in array._each] + [array.of]
    assert all(each.released for each in old) and not any(each.released for each in new)
    del array
    for _ in range(200):
        cleanup()._sweep_at = 0.0
        ctx.tidy()
    assert all(each.released for each in new) and not spots.of.released


def test_what_stands_in_the_sea_is_seen_from_above_it(ctx):
    """Water covers whatever is not there yet when it is drawn. So it comes last."""
    ground, size = Ground(2026), (160, 90)
    x, y = (270466 << 17) + (1 << 16), (287860 << 17) + (1 << 16)  # over a reef, a few metres down
    z = 12 * STEPS_PER_M
    scene, woods, streamer = Scene(ctx, slots=64), Woods(ctx, ground), Streamer(2026, InlineRunner(), None)
    woods._jobs = InlineRunner()
    streamer.update(x, y, z / STEPS_PER_M, 300.0, 300.0)
    for _ in range(400):
        scene.apply(streamer.pump(512))
        woods.update(x, y, 2.0, streamer.live)
        if streamer.settled and woods.settled:
            break

    def look(plants, first):
        target = ctx.begin(size)
        scene.draw(target, x, y, z, 0.0, -1.2, sea=first)
        if plants:
            woods.draw(target, (x, y, z), 0.0, -1.2, 0.0, 0.0, [])
        if not first:
            scene.draw_sea(target, 0.0)
        return np.frombuffer(target.read(), dtype=np.uint8).reshape(90, 160, 4)[..., :3].astype(int)

    assert (look(False, True) == look(False, False)).all()  # water alone is the same either way
    seen, hidden = ((np.abs(look(True, first) - look(False, first)).max(axis=2) > 8).mean() for first in (False, True))
    assert seen > 0.01 and hidden < seen / 4
