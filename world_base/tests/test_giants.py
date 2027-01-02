"""Giants, bumps, and the caverns under them."""

import math

import numpy as np
import pytest

from world_base.world import segments, terrain
from world_base.world.biomes import find_home
from world_base.world.caves import BREAKS, HOLLOW, LATTICE, PATCH, Caves
from world_base.world.ground import Ground
from world_base.world.ring import FACE_QUADS, QUAD_BITS, QUAD_M, STEPS_PER_M as M
from world_base.world.runner import InlineRunner
from world_base.world.stream import Streamer
from world_base.world.terrain import CLOSE, DRY, GIANT_M, GIANTS, HIGHEST_M, MILD, ORDINARY_M, SEAM, WET, giants, grow, lid, walls_of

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
        if not walls_of(SEED, each.x // GIANTS, each.y // GIANTS):
            assert foot.max() < ORDINARY_M * M
        across = np.arange(-20, 21) * 60
        top = grow(SEED, *(axis.ravel() + at for axis, at in zip(np.meshgrid(across, across), (each.x, each.y))), wet=False).height.max()
        assert each.tall * M * 9 // 10 < top < HIGHEST_M * M
        inside = min(each.x % (2 * FACE_QUADS), FACE_QUADS - each.x % (2 * FACE_QUADS), each.y, FACE_QUADS - each.y)
        assert inside > each.wide + SEAM  # never cut by an edge of the planet


def test_walls_join_those_that_stand_close(near):
    """Half way between two that are joined it is high, and there are about as many walls as giants."""
    squares = [(each.x // GIANTS, each.y // GIANTS) for each in near]
    walls = {(wall.one, wall.other): wall for at in squares for wall in walls_of(SEED, *at)}
    assert len(walls) > len(near) // 3
    high = 0
    for (one, other), wall in walls.items():
        assert wall.long <= CLOSE and max(one.wide, other.wide) < wall.reach < GIANTS
        part = np.linspace(-1, 1, 121) * wall.reach  # across it, half way
        x = (one.x + other.x) // 2 + (part * (other.y - one.y) / wall.long).astype(np.int64)
        y = (one.y + other.y) // 2 - (part * (other.x - one.x) / wall.long).astype(np.int64)
        top = grow(SEED, x, y, wet=False).height.max() // M
        high += top > (one.tall + other.tall) // 4
        assert top < HIGHEST_M
    assert high == len(walls)


def test_the_ground_on_a_wall_has_no_stairs():
    """Counted in whole quads, a steep side went up in steps of 20 m."""
    middle, seen, worst = FACE_QUADS // 2, 0, 0
    for each in giants(SEED, middle, middle, 4_000_000)[:20]:
        for wall in walls_of(SEED, each.x // GIANTS, each.y // GIANTS)[:2]:
            dice = np.random.default_rng(seen)
            x, y = ((one + other) // 2 + dice.integers(-wall.one.wide, wall.one.wide, 1500) for one, other in ((wall.one.x, wall.other.x), (wall.one.y, wall.other.y)))
            west, here, east = (grow(SEED, x + i, y, wet=False).height for i in (-1, 0, 1))
            worst, seen = max(worst, int(np.abs(west - 2 * here + east).max())), seen + 1
    assert seen > 5 and worst < 16 * M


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


def test_wet_ground_is_bumpier_than_dry_and_still_walked_over():
    """In the middle of many places, for hills differ more than that from one to the next. Not against desert: that has dunes."""
    across, along = np.random.default_rng(2).integers(0, FACE_QUADS, (2, 60_000))
    land = grow(SEED, across, along, wet=False)
    plain = (land.mountain == 0) & (land.ravine == 0) & (land.height > 30 * M)
    steps, rough = np.arange(64), {}
    for name, fits in (("dry", (land.humidity > DRY) & (land.humidity < (DRY + MILD) // 2)), ("wet", land.humidity > WET)):
        found = []
        for x, y in zip(across[plain & fits][:60], along[plain & fits][:60], strict=True):
            height = grow(SEED, *np.meshgrid(x + steps, y + steps), wet=False).height / M
            smooth = sum(np.roll(height, (i, j), (0, 1)) for i in (-3, 0, 3) for j in (-3, 0, 3)) / 9
            found.append((np.abs(height - smooth)[4:-4, 4:-4].mean(), (np.hypot(*np.gradient(height, QUAD_M)) > 1).mean()))
        assert len(found) == 60
        rough[name], steep = np.median(found, axis=0)
        assert steep < 0.05
    assert rough["wet"] > 2 * rough["dry"]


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
    x, y, _ = caves.nearest_cavern(*HOME)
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
