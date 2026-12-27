"""Bodies are cells on joints, and whatever they wear bolts on."""

import math

import numpy as np
import pytest

moderngl = pytest.importorskip("moderngl")

from world_base.tests.test_field import open_edges  # noqa: E402
from world_base.view import poses  # noqa: E402
from world_base.view import gl  # noqa: E402
from world_base.view.bodies import MOST_PARTS, Bodies, Turn, part_mesh, pose_matrices, standing  # noqa: E402
from world_base.view.hud import Gauge, Glass, Hud, quest_lines  # noqa: E402
from world_base.view.scene import aim  # noqa: E402
from world_base.world.figures import BODIES, CREATURES, HORN, METAL, Box, Part  # noqa: E402
from world_base.world.life import POINT, SPECIES, Life  # noqa: E402
from world_base.world.quests import QUESTS, current  # noqa: E402

EVERYONE = (*BODIES, *CREATURES)
HELMET = Part("helmet", (0, 0, 22), (Box(-4, -4, 26, 4, 4, 30, METAL),), "head")


@pytest.mark.parametrize("figure", EVERYONE)
def test_every_part_is_a_closed_shape_in_its_own_colours(figure):
    assert len(figure.parts) <= MOST_PARTS and len({p.name for p in figure.parts}) == len(figure.parts)
    for part in figure.parts:
        mesh = part_mesh(part)
        assert open_edges(np.rint(mesh[:, :3] * 256).astype(int).reshape(-1, 3, 3)) == 0
        assert set(mesh[:, 6]) <= {float(box.slot) for box in part.boxes}
        assert np.allclose(np.linalg.norm(mesh[:, 3:6], axis=1), 1)


def test_feet_are_on_the_ground():
    for figure in EVERYONE:
        assert min(box.z0 for part in figure.parts for box in part.boxes) == 0


def test_gear_moves_with_what_it_is_bolted_to():
    knight = BODIES[0].wearing(HELMET)
    assert len(knight.parts) == len(BODIES[0].parts) + 1
    assert len(knight.wearing(Part("helmet", HELMET.joint, (Box(-4, -4, 26, 4, 4, 31, HORN),), "head")).parts) == len(knight.parts)
    names = [part.name for part in knight.parts]
    held = pose_matrices(knight, {"head": Turn(pitch=40, yaw=20)}, standing(knight, 0, 0, 0, 0))
    assert np.allclose(held[names.index("helmet")], held[names.index("head")])
    assert not np.allclose(held[names.index("head")], held[names.index("body")])


def test_everyone_stands_where_they_are_put():
    figure = BODIES[0]
    root = standing(figure, 3, 4, 5, math.pi / 2)  # facing east
    assert np.allclose(root @ (0, 0, 0, 1), (3, 4, 5, 1))
    ahead = (root @ (0, 16, 0, 1))[:3] - (3, 4, 5)
    assert np.allclose(ahead, (1, 0, 0), atol=1e-9)


@pytest.mark.parametrize("mood", ["graze", "run", "bay", "gather", "leap", "down"])
def test_poses_only_name_parts_there_are(mood):
    names = {part.name for part in CREATURES[0].parts}
    assert set(poses.rabbit(mood, 1.0, 0.3, 0.5)[0]) <= names
    every = {part.name for body in BODIES for part in body.parts}
    assert set(poses.person(0.2, 5, 1.0, 1.0, (30.0, -20.0, 0.5), 0.5, True, True)) <= every
    assert set(poses.person(0.2, 0, 1.0, sitting=0.5)) <= every


def test_everyone_can_be_drawn_with_the_glass_over_them(ctx):
    fbo = ctx.sheet((160, 90), samples=False)
    bodies, hud = Bodies(ctx), Hud(ctx)
    for figure in EVERYONE:
        fbo.use()
        fbo.clear(depth=1.0)
        ctx.enable(gl.DEPTH_TEST)
        aim(bodies.program, fbo, 10**10, 10**10, 2000, 0.0, 0.0)
        bodies.program["lantern"] = 0.0
        bodies.draw(figure, {}, standing(figure, 0, 3, -0.6, 2.5), (1.0, 1.0))
        lit = np.frombuffer(fbo.read(), dtype=np.uint8).reshape(-1, 4)[:, :3]
        assert lit.max() > 60
    hud.draw(fbo, Glass((Gauge(0.5, 0.6, False, 260, (1.0, 0.2, 0.2)),) * 3, 0.2, 0.25, 0.3, True), quest_lines(current(Life()), Life()), (("Hi", 30, (255,) * 4),), 1.0)
    assert hud.quests.texture is not None


def test_quests_turn_up_and_go():
    life = Life()
    assert [quest.name for quest in current(life)] == ["Complete the Counter"]
    life.cornered = life.countered = 1
    assert [quest.name for quest in current(life)] == ["Behind the Shield", "Empty Pockets"]
    life.found, life.woodcutting, life.building, life.worn = (1 << 30) - 1, 1, 1, (142,)  # and everything that is made by hand
    life.blocked, life.trapping = 1, 20 * POINT
    assert [quest.name for quest in current(life)] == ["No Way Out"]
    life.health = 1
    assert [quest.name for quest in current(life)] == ["Catch Your Breath", "No Way Out"]
    life.rested, life.stillness = 5 * 64, 3 * 64
    assert "Be Still" in [quest.name for quest in current(life)]
    life.stillness = 30 * 64
    assert [quest.name for quest in current(life)] == ["First Flame", "Five Spirits", "No Way Out"]
    life.casts, life.touches, life.best = 3, 5, 5
    assert [quest.name for quest in current(life)] == ["Clean Water", "No Way Out"]
    life.cleansed = 1
    life.cornered, life.countered, life.defending = 10, 10, 10**6
    assert current(life) == []
    life.cuts = 1
    assert [quest.name for quest in current(life)] == ["Cut Down to Size"]
    life.cuts, life.burst, life.sworn = 20, 10, 1
    life.laid = 1
    assert [quest.name for quest in current(life)] == ["After Dark"]
    life.laid, life.staked, life.winged, life.famed = 5, 2, 8, 1
    assert current(life) == [] and all(quest.done(life) for quest in QUESTS)
    assert len(BODIES) == len(SPECIES)


def test_a_walk_is_the_same_at_any_number_of_frames():
    """Our body moves 64 times a second and is drawn between two of those, so a fast screen must not see it stand still."""
    from world_base.view.poses import Pace
    for speed in (5.0, 9.0):
        ways = []
        for frames in (30, 60, 144, 240, 1000):
            pace, turned = Pace(), 0.0
            for _ in range(frames * 3):
                before = pace.stride
                pace.go(speed / frames, 0.0, 1 / frames)
                turned += (pace.stride - before) % 1.0
            assert pace.speed == pytest.approx(speed, rel=0.01)
            ways.append(turned)
        assert max(ways) - min(ways) < 0.25  # of a stride, after three seconds
    pace.go(5000.0, 0.0, 0.01)  # moved across the planet: nobody ran there
    assert pace.speed < 9.1
    assert pace.way(math.pi / 2) == pytest.approx(0) and abs(pace.way(-math.pi / 2)) == pytest.approx(math.pi)


def test_legs_take_turns_and_feet_stay_on_the_ground():
    from world_base.world.figures import dressed
    figure = dressed(0, 0, 0, -1, ())
    names = [part.name for part in figure.parts]
    left, right = names.index("shin_left"), names.index("shin_right")
    for speed in (2.0, 5.0, 9.0):
        ahead = []
        for way in (0.0, math.pi / 2, math.pi):
            for i in range(24):
                placed = pose_matrices(figure, poses.person(i / 24, speed, 0.0, way=way), np.eye(4))
                a, b = (placed[leg] @ (side * 2, 0, 0, 1) for leg, side in ((left, -1), (right, 1)))  # the soles
                assert -1.2 < min(a[2], b[2]) < 1.2, (speed, way, i)
                if way == 0.0:
                    ahead.append(a[1] - b[1])
        assert max(ahead) > speed / 2 and min(ahead) < -speed / 2  # first one, then the other
    still = poses.person(0.3, 0.0, 0.0)
    assert still["leg_left"].pitch == still["leg_right"].pitch == still["shin_left"].pitch == 0


def test_what_one_sees_of_oneself():
    from world_base.view.cast import _below
    from world_base.world import things
    from world_base.world.figures import dressed
    for species in range(3):
        whole = dressed(species, 0, 3, 3, tuple(things.gear(family, 3) for family in things.ARMOUR))
        seen = {part.name for part in _below(whole).parts}
        assert {"body", "leg_left", "shin_right", "boot_left", "coat", "skirt"} <= seen
        assert not seen & {"head", "helm", "arm_left", "sword", "shield", "plate_left", "plate_right", "wing_left"}
        pose_matrices(_below(whole), poses.person(0.2, 5, 1.0), np.eye(4))  # nothing hangs from what is not there
