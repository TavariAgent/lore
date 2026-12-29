"""The rules of the land, checked over the whole planet."""

import numpy as np
import pytest

from world_base.world import biomes, noise, terrain
from world_base.world.ground import Ground
from world_base.world.noise import ONE
from world_base.world.ring import FACE_QUADS, FACE_STEPS, STEPS_PER_M as M

SEED = 2026


@pytest.fixture(scope="module")
def planet():
    dice = np.random.default_rng(0)
    x, y = dice.integers(0, FACE_QUADS, (2, 400_000))
    x += dice.integers(0, 6, 400_000) * 2 * FACE_QUADS
    return terrain.grow(SEED, x, y, wet=False)


def test_simplex_is_smooth():
    rng = np.random.default_rng(1)
    x, y = rng.integers(0, FACE_STEPS, (2, 200_000))
    for quads in (3720, 440, 40):
        here = noise.simplex(SEED, 1, x, y, quads)
        assert 0.9 * ONE < np.abs(here).max() < 1.1 * ONE
        for east, north in ((1, 0), (0, 1)):
            there = noise.simplex(SEED, 1, x + east, y + north, quads)
            assert np.abs(there - here).max() < 100  # one step is about a millimetre


def test_exp2():
    v = np.arange(0, 6 * ONE, 501)
    assert np.allclose(noise.exp2(v) / ONE, 2.0 ** (v / ONE), rtol=0.004)


def test_there_is_land_and_deep_sea(planet):
    land = (planet.height > 0).mean()
    assert 0.45 < land < 0.75
    assert planet.height.min() < -6000 * M and planet.height.max() > 3000 * M


def test_every_biome_exists_and_mountains_stand_in_each(planet):
    names = {biomes.name_at(int(h), int(c)) for h, c in zip(planet.height, biomes.pack(planet))}
    for biome in biomes.Biome:
        assert biome in names, biome
    for biome in ("Desert", "Savanna", "Grassland", "Forest", "Jungle"):
        assert f"{biome} Mountains" in names, biome


def test_features_stay_on_land(planet):
    sea = planet.height < 0
    assert not planet.ravine[sea].any()  # ravines never cut through the sea
    assert planet.mountain[sea].max() < ONE // 2


def test_ravines_grow_in_their_own_zone(planet):
    land = planet.height > 60 * M
    zone = (planet.humidity > terrain.ARID) & (planet.humidity < terrain.DRY)
    wet = planet.humidity > terrain.MILD
    carved = planet.ravine > ONE // 2
    assert carved[land & zone].mean() > 2 * carved[land & wet].mean() > 0


def test_ground_never_breaks():
    """Steep is fine, a sudden step is not: slope may not jump at borders or shores.

    The sharpest honest kink is the V at the bottom of a ravine, about 13 m.
    """
    rng = np.random.default_rng(2)
    x, y = rng.integers(1, FACE_QUADS - 1, (2, 300_000))
    west, here, east = (terrain.grow(SEED, x + i, y, wet=False).height for i in (-1, 0, 1))
    assert np.abs(west - 2 * here + east).max() < 16 * M


def test_home_is_gentle():
    for seed in (1, 2, SEED):
        x, y = biomes.find_home(seed)
        assert Ground(seed).height(x, y) > 8 * M
        assert Ground(seed).biome(x, y) in ("Grassland", "Forest")


def test_two_noises_for_the_price_of_one():
    rng = np.random.default_rng(3)
    x, y = rng.integers(0, FACE_STEPS, (2, 50_000))
    one, two = noise.perlins(SEED, 1, x, y, 90)
    assert (one == noise.perlin(SEED, 1, x, y, 90)).all()  # and the first is the one we had
    assert 0.5 * ONE < np.abs(two).max() < 1.1 * ONE and abs(np.corrcoef(one, two)[0, 1]) < 0.05


def test_ravines_stay_above_the_sea_and_are_not_all_alike(planet):
    deep = planet.ravine > ONE // 2
    assert planet.height[deep].min() > 4 * M and np.quantile(planet.height[deep], 0.001) >= 9 * M  # lower only where a face ends
    assert 0.08 < deep[planet.height > 0].mean() < 0.18
    # How wide a ravine is, along straight lines over ravine country.
    at = np.flatnonzero(planet.ravine > ONE * 9 // 10)[:150]
    dice = np.random.default_rng(0)
    x, y = dice.integers(0, FACE_QUADS, (2, 400_000))
    x += dice.integers(0, 6, 400_000) * 2 * FACE_QUADS  # the same places as `planet` has
    along = np.arange(-300, 301)
    inside = terrain.grow(SEED, x[at][:, None] + along, np.repeat(y[at][:, None], len(along), 1), wet=False).ravine > ONE // 2
    wide = [len(run) for row in inside for run in "".join("x" if each else " " for each in row).split()]
    assert np.quantile(wide, 0.9) > 4 * np.quantile(wide, 0.2) > 0
