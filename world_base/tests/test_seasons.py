"""Forests of one season: where they are, what they are called, and that the screen agrees."""
import numpy as np
import pytest

from world_base.world import seasons
from world_base.world.air import DEGREE, mean
from world_base.world.biomes import find_home, in_season, nearest
from world_base.world.ground import TALL, Ground
from world_base.world.plants import KINDS, PLOT_BITS, TREES
from world_base.world.ring import FACE_QUADS, STEPS_PER_M as M
from world_base.world.seasons import AUTUMN, NAMES, WINTER, shares
from world_base.world.shapes import DOOR, ROOM, SHAPES, shapes
from world_base.world.starts import starts

SEED = 2026
LAND = Ground(SEED)
HOME = find_home(SEED)
WET_ENOUGH = 60 * 65536 // 100


def spot(name):
    found = nearest(SEED, *HOME, name)
    assert found
    return found


def grown(name, reach=2):
    x, y = spot(name)
    return [plant for i in range(-reach, reach + 1) for j in range(-reach, reach + 1) for plant in LAND.grown((x >> PLOT_BITS) + i, (y >> PLOT_BITS) + j).values()]


def test_each_is_called_by_its_name_and_is_still_a_forest():
    for name in NAMES:
        assert LAND.biome(*spot(name)) == name and "Forest" in name.split()
    assert LAND.biome(*spot("Forest")) == "Forest"
    assert in_season("Desert", AUTUMN, 256) == "Desert" and in_season("Forest", AUTUMN, 100) == "Forest"


def test_there_is_some_of_each_and_more_of_none():
    dice = np.random.default_rng(5)
    x, y = (dice.integers(FACE_QUADS // 4, FACE_QUADS * 3 // 4, 40_000) for _ in range(2))
    each = (shares(SEED, x, y, np.full(len(x), WET_ENOUGH)) > 0.5).mean(axis=0)
    assert (each > 0.03).all() and each.sum() < 0.5
    for dry in (20, 90):
        assert not shares(SEED, x, y, np.full(len(x), dry * 65536 // 100)).any()
    assert (shares(SEED, x, y, np.full(len(x), WET_ENOUGH)) != shares(SEED + 1, x, y, np.full(len(x), WET_ENOUGH))).any()


def test_trees_are_those_of_the_season():
    for name, own, never in (("Autumn Forest", "maple", "snowy pine"), ("Winter Forest", "snowy pine", "flax"), ("Spring Forest", "blossom tree", "snowy oak")):
        kinds = [KINDS[plant.kind].name for plant in grown(name, 0)]
        assert kinds.count(own) > 10 and never not in kinds, name


def test_mushrooms_stand_in_groves_and_a_few_are_great():
    plants = grown("Autumn Forest", 4)
    small, great = ([p for p in plants if KINDS[p.kind].name == name] for name in ("mushroom tree", "great mushroom"))
    assert great and len(small) > 4 * len(great)
    for one in great:
        assert one.is_tree and not any(p.is_tree and p is not one and max(abs(p.name[0] - one.name[0]), abs(p.name[1] - one.name[1])) <= 1 for p in plants)


@pytest.mark.parametrize("n", range(SHAPES))
def test_one_can_walk_into_a_great_mushroom_by_its_door_alone(n):
    shape, girth = shapes("great mushroom")[n], 3 * M // 10

    def shut(x, y):
        return any(max(abs(x - east), abs(y - north)) < half + girth for east, north, half, _ in shape.stems)
    far = ROOM[1] * M // 8 + M
    for turn, blocked in (((1, 0), False), ((-1, 0), True), ((0, 1), True), ((0, -1), True)):
        assert any(shut(turn[0] * at, turn[1] * at) for at in range(0, far, M // 16)) == blocked
    assert DOOR[1] * M // 8 > TALL and not any(x0 < 8 and x1 > -8 and y0 < 8 and y1 > -8 and 0 < z1 and z0 < 38 for x0, y0, z0, x1, y1, z1 in shape.solid)


def test_winter_is_cold_and_its_lakes_are_ice():
    x, y = spot("Winter Forest")
    assert LAND.winter(x, y) > 200
    assert mean(LAND.clime(x, y), LAND.height(x, y)) < 2 * DEGREE < mean(LAND.clime(x, y) & 255, LAND.height(x, y))
    which, much = LAND.season(*spot("Autumn Forest"))
    assert (which, much > 200) == (AUTUMN, True) and LAND.winter(*spot("Autumn Forest")) == 0
    assert WINTER == NAMES.index("Winter Forest")


def test_nobody_begins_in_one():
    for start in starts(SEED):
        assert LAND.season(start.x, start.y)[1] < 128


def test_all_trees_are_known_as_trees():
    assert {KINDS[n].name for n in TREES} >= {"oak", "cactus", "autumn oak", "birch", "great mushroom"} and all(KINDS[n].tool == "axe" for n in TREES)


def test_the_screen_says_the_same(ctx):
    """The very text that paints the ground, asked for many spots."""
    from world_base.view import gl
    from world_base.view.shaders import HASH, SEASONS
    side = 160
    program = ctx.program(vertex_shader="""#version 330 core
        void main() { gl_Position = vec4(vec2(gl_VertexID & 1, gl_VertexID >> 1) * 4.0 - 1.0, 0.0, 1.0); }""",
                          fragment_shader="#version 330 core\nuniform ivec2 from;\nuniform int apart;\nuniform float humid;\nout vec4 said;\n" + HASH + SEASONS
                          + "void main() { said = vec4(seasons(from + ivec2(gl_FragCoord.xy) * apart, vec2(0.0), humid), 1.0); }")
    page = ctx.texture((side, side), 4, dtype="f4")
    target, nothing = ctx.framebuffer((page,)), ctx.vertex_array(program, [])
    program["seasoned"] = seasons.salt(SEED)
    found = 0
    for start, apart, humid in (((0, 0), 90, 0.5), ((7_000_000, 9_000_000), 330, 0.6), ((7_000_000, 9_000_000), 330, 0.4), ((FACE_QUADS - 6000, 5_000_000), 37, 0.71)):
        target.use()
        ctx.disable(gl.DEPTH_TEST | gl.BLEND | gl.CULL_FACE)
        program["from"], program["apart"], program["humid"] = start, apart, humid
        nothing.render(gl.TRIANGLES, vertices=3)
        said = np.frombuffer(page.read(), dtype=np.float32).reshape(side, side, 4)[..., :3]
        along = np.arange(side, dtype=np.int64) * apart
        x, y = np.meshgrid(start[0] + along, start[1] + along)
        meant = shares(SEED, x, y, np.full(x.shape, round(humid * 65536)))
        found += int((meant > 0.5).sum())
        assert np.abs(said - meant).max() < 0.01
    assert found > 5000
    for each in (nothing, target, page, program):
        each.release()
