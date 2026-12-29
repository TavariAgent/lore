"""Giants, bumps, and the caverns under them."""

import math

import numpy as np
import pytest

from world_base.tests.test_confirm import HEATH
from world_base.world import segments, terrain
from world_base.world.biomes import find_home
from world_base.world.caves import BREAKS, HOLLOW, LATTICE, PATCH, Caves
from world_base.world.ground import Ground
from world_base.world.ring import FACE_QUADS, QUAD_BITS, QUAD_M, STEPS_PER_M as M
from world_base.world.runner import InlineRunner
from world_base.world.stream import Streamer
from world_base.world.terrain import GIANT_M, HIGHEST_M, ORDINARY_M, SEAM, giants, grow, lid

SEED = 2026
HOME = find_home(SEED)
DOOR = HOME[0] >> QUAD_BITS, HOME[1] >> QUAD_BITS


@pytest.fixture(scope="module")
def near():
    return giants(SEED, *DOOR, 6_000_000)


def test_home_has_one_on_the_horizon(near):
    away = min(math.dist((each.x, each.y), DOOR) * QUAD_M for each in near if each.tall > 45_000)
    assert away < 700_000
    ground = Ground(SEED)
    assert ground.biome(*HOME) in ("Grassland", "Forest") and ground.height(*HOME) > 20 * M


def test_they_are_as_tall_as_they_say_and_whole(near):
    assert len(near) > 5 and all(GIANT_M[0] <= each.tall < GIANT_M[1] for each in near)
    for each in near[:8]:
        turn = np.linspace(0, math.tau, 64, endpoint=False)
        foot = grow(SEED, each.x + (np.sin(turn) * each.wide * 1.02).astype(np.int64),
                    each.y + (np.cos(turn) * each.wide * 1.02).astype(np.int64), wet=False).height
        assert foot.max() < ORDINARY_M * M
        across = np.arange(-20, 21) * 60
        top = grow(SEED, *(axis.ravel() + at for axis, at in zip(np.meshgrid(across, across), (each.x, each.y))), wet=False).height.max()
        assert each.tall * M * 9 // 10 < top < HIGHEST_M * M
        inside = min(each.x % (2 * FACE_QUADS), FACE_QUADS - each.x % (2 * FACE_QUADS), each.y, FACE_QUADS - each.y)
        assert inside > each.wide + SEAM  # never cut by an edge of the planet


def test_nothing_stands_over_the_lid(near):
    dice = np.random.default_rng(3)
    for each in near[:3]:
        x, y = (at + dice.integers(-each.wide * 5 // 4, each.wide * 5 // 4, 3000) for at in (each.x, each.y))
        height = grow(SEED, x, y, wet=False).height
        assert all(h < lid(SEED, int(a), int(b)) * M for h, a, b in zip(height, x, y))


def test_the_same_from_afar_as_from_near(near):
    """A coarse mesh leaves out the small ribs and nothing else, or the mountain would change as one came."""
    each = near[0]
    along = np.arange(-30, 31) * (each.wide // 40)
    x, y = (axis.ravel() + at for axis, at in zip(np.meshgrid(along, along), (each.x, each.y)))
    assert np.abs(grow(SEED, x, y, 1, False).height - grow(SEED, x, y, 240, False).height).max() < 2500 * M


def test_wet_ground_is_the_bumpiest_and_still_walked_over():
    from world_base.world.biomes import nearest
    rough = {}
    for name in ("Desert", "Jungle"):
        x, y = nearest(SEED, *HEATH, name)
        along = np.arange(192)
        ax, ay = np.meshgrid((x >> QUAD_BITS) + along, (y >> QUAD_BITS) + along)
        height = grow(SEED, ax, ay).height / M
        smooth = sum(np.roll(height, (i, j), (0, 1)) for i in (-6, 0, 6) for j in (-6, 0, 6)) / 9
        rough[name] = np.abs(height - smooth)[8:-8, 8:-8].mean()
        steep = np.hypot(*np.gradient(height, QUAD_M))
        assert (steep > 1).mean() < 0.05
    assert rough["Jungle"] > 1.5 * rough["Desert"]


def test_a_giant_is_streamed_from_beyond_the_horizon(near):
    each = min(near, key=lambda each: math.dist((each.x, each.y), DOOR))
    s = Streamer(SEED, InlineRunner(), None)
    s.update(*HOME, 160.0, 2.0, 300.0)
    far = {key for key in s._rank if key[0] == 4 and math.dist(
        ((key[1] + 0.5) * segments.WIDTH_M[4], (key[2] + 0.5) * segments.WIDTH_M[4]), (each.x * QUAD_M, each.y * QUAD_M)) < 60_000}
    assert len(far) > 6 and len(s._rank) < 2600
    plain = segments.plan(*HOME, 200_000.0).address
    assert {tuple(row) for row in plain.tolist()} >= {key for key in s._rank if key[0] < 3}  # near land is as it was


def hollows(caves, x, y, reach=2):
    wide = LATTICE * PATCH
    for i in range(-reach, reach + 1):
        for j in range(-reach, reach + 1):
            patch = caves.patch((x >> QUAD_BITS) // wide + i, (y >> QUAD_BITS) // wide + j)
            if patch is not None:
                yield patch


def test_a_cavern_is_one_space():
    """Every hollow has its middle inside one that is larger, back to the first."""
    caves = Caves(SEED)
    x, y, _ = caves.nearest_mouth(*HOME)
    found = 0
    for patch in hollows(caves, x, y):
        ball = np.stack([patch.x, patch.y, patch.z], axis=-1).astype(np.float64)
        great = np.flatnonzero(patch.radius >= HOLLOW[0])
        found += len(great)
        for n in np.flatnonzero(patch.radius >= 5 * M):  # too large to be a way or a room's bud
            larger = patch.radius > patch.radius[n]
            inside = np.linalg.norm(ball - ball[n], axis=1) <= patch.radius * 1.01
            assert patch.radius[n] >= HOLLOW[0] or (larger & inside).any() or patch.radius[n] <= 8 * M
    assert found > 4 and math.prod(BREAKS) == 60


def test_there_is_rock_over_a_cavern_and_no_sea_in_it():
    caves, ground = Caves(SEED), Ground(SEED)
    x, y, _ = caves.nearest_mouth(*HOME)
    for patch in hollows(caves, x, y, 1):
        for n in np.flatnonzero(patch.radius >= HOLLOW[0]).tolist():
            assert patch.z[n] + patch.radius[n] < ground.height(int(patch.x[n]), int(patch.y[n]))
            assert patch.z[n] - patch.radius[n] > 0


def test_a_great_hollow_can_be_stood_in():
    ground = Ground(SEED)
    x, y, z = ground.field.caves.nearest_cavern(*HOME)
    floor = ground.footing(x, y, z)
    assert ground.broken(x, y) and floor < z < ground.height(x, y) and ground.fits(x, y, floor)
