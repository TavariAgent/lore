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
from world_base.world.things import COAT, gear  # noqa: E402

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


@pytest.mark.parametrize("fps", [20, 60, 144, 500])
def test_whoever_sat_once_walks_like_anybody_else(fps):
    """A trace of sitting was left for good, and it held the legs still while both arms swung together."""
    sat = 0.0
    for _ in range(3 * fps):
        sat = poses.toward(sat, 1.0, 5 / fps)
    assert sat == 1.0
    for _ in range(3 * fps):
        sat = poses.toward(sat, 0.0, 5 / fps)
    assert sat == 0.0


def test_sitting_and_walking_run_into_each_other():
    """However little of the one is left, the other is nearly all there: no pose takes over at a stroke."""
    for step in range(20):
        walks, sits = poses.person(step / 20, 5, 1.0), poses.person(step / 20, 5, 1.0, sitting=1.0)
        for much, whole in ((1e-9, walks), (1 - 1e-9, sits)):
            for name, turn in poses.person(step / 20, 5, 1.0, sitting=much).items():
                assert (turn.pitch, turn.roll, turn.yaw, *turn.push) == pytest.approx((whole[name].pitch, whole[name].roll, whole[name].yaw, *whole[name].push), abs=1e-5), name
        assert sits["leg_left"] == Turn(pitch=-86, yaw=38) and sits["shin_left"] == Turn() and sits["arm_left"].pitch == sits["arm_right"].pitch == -38
    legs = [poses.person(step / 20, 5, 1.0, sitting=0.01)["leg_left"].pitch for step in range(20)]
    assert max(legs) - min(legs) > 60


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
    life.found, life.woodcutting, life.building, life.worn = (1 << 30) - 1, 1, 1, (gear(COAT, 2),)  # and everything that is made by hand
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


def test_slow_legs_walk_too():
    """Behind a loaded cart one goes two metres a second. The feet of whoever does that stay where they are put."""
    from world_base.view.poses import Pace
    for speed in (1.0, 2.0, 5.0):
        most = max(abs(poses.gait(part / 40, speed)[0]["leg_left"].pitch) for part in range(40))
        pace, turned = Pace(), 0.0
        for _ in range(240):
            before = pace.stride
            pace.go(speed / 60, 0.0, 1 / 60)
            turned += (pace.stride - before) % 1.0
        steps = turned / 4
        assert most > 12 and 0.8 < steps < 2.6
        assert 0.6 < speed / steps / (2.4 * (most / 36.7)) < 1.4  # as long as the legs reach


def test_a_cart_comes_along_smoothly_and_its_wheels_roll_forward():
    from world_base.view.carts import HITCH, _Rolled, trail
    from world_base.world.ring import STEPS_PER_M as M
    from world_base.world.works import BY_NAME, Work
    x, y = 10**10, 10**10
    was = _Rolled(Work(1, BY_NAME["hand cart"], x, y, 0, 0, 0, (), stands=True))
    moved = []
    for frame in range(1, 181):  # three seconds north at 5 m/s
        to = trail(was, x, y + HITCH + round(frame * 5 * M / 60))
        moved.append(to[1] - was.y)
        was.roll(to[0] - was.x, to[1] - was.y, 1 / 60)
        was.x, was.y = to
    assert max(moved) - min(moved) <= 2 and abs(sum(moved) - 15 * M) < 3 and abs(was.gone - 15) < 0.1
    assert trail(was, was.x, was.y + M) == (was.x, was.y)  # walking back to it pushes nothing
    heading, gone = was.heading, was.gone
    was.roll(0, -M // 100, 1 / 60)
    assert was.heading == heading and was.gone < gone
    wheel = next(part for part in __import__("world_base.view.carts", fromlist=["_hand_cart"])._hand_cart(0).parts if part.name == "left")
    top = pose_matrices(_figure(wheel), {"left": Turn(pitch=20)}, np.eye(4))[0] @ (0, 0, 10, 1)
    rest = pose_matrices(_figure(wheel), {}, np.eye(4))[0] @ (0, 0, 10, 1)
    assert top[1] > rest[1]  # the top of a wheel goes the way the cart does


def test_whoever_pulls_keeps_hold_while_the_legs_walk():
    """Arms that swung along with the legs went right through the shafts."""
    from world_base.view.carts import _hand_cart, _spring_cart
    from world_base.world.figures import dressed
    from world_base.world.ring import STEPS_PER_M as M
    from world_base.world.wagons import HITCH
    from world_base.world.works import BY_NAME, PIECES
    figure = dressed(0, 9, 0, -1, ())
    names = [part.name for part in figure.parts]
    for name, cart in (("hand cart", _hand_cart(0)), ("spring cart", _spring_cart(0))):
        bar = max((box for box in cart.parts[0].boxes if box.slot == HORN), key=lambda box: box.y0)  # what lies across, in front
        ahead, high = (bar.y0 + bar.y1) / 2 * cart.cell / M - HITCH / M, (bar.z0 + bar.z1) / 2 * cart.cell / M
        for speed in (0.8, 1.25, 2.7, 5.0):
            legs = []
            for part in range(20):
                pose = poses.person(part / 20, speed, 0.0, pulls=poses.HOLDS[PIECES[BY_NAME[name]].rolls])
                placed = pose_matrices(figure, pose, standing(figure, 0, 0, 0, 0.0))
                for arm, side in (("arm_left", -5.5), ("arm_right", 5.5)):
                    hand = placed[names.index(arm)] @ (side, -0.5, 12, 1)
                    assert abs(hand[1] - ahead) < 0.12 and abs(hand[2] - high) < 0.17
                legs.append(pose["leg_left"].pitch)
            assert max(legs) - min(legs) > 15
    free, strikes = poses.person(0.25, 5, 0.0), poses.person(0.25, 5, 0.0, blade=(0.0, 0.0, 1.0), pulls=-16.0)
    assert abs(free["arm_left"].pitch - free["arm_right"].pitch) > 30  # with nothing to hold they swing as ever
    assert strikes["arm_right"].pitch < -50 and strikes["arm_left"].pitch > -30  # and one lets go to strike


def _figure(part):
    from world_base.world.figures import Figure
    return Figure(128, (part,), ((0.5, 0.5, 0.5),) * 8)


def test_names_behind_each_other_are_one():
    from world_base.view.people import Tag, gathered

    def tag(name, x, y=100.0, size=0.8, title="Level 3"):
        return Tag(name, title, "", x, y, size, 1.0, True)
    near, *rest = gathered([tag("Bat", 110, size=0.6), tag("Bat", 100, title="Level 9"), tag("Bat", 90, 110), tag("Ghoul", 100), tag("Bat", 700)])
    assert (near.name, near.title, near.x) == ("Bat  \u00d73", "Level 9", 100) and sorted(each.name for each in rest) == ["Bat", "Ghoul"]
    assert gathered([]) == []
