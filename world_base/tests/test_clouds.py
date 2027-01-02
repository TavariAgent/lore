"""Heat, and what it lifts out of water: steam by the grain, clouds by the metre, fog where the air is cold."""

import re

import numpy as np
import pytest

from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.tests.test_things import settle
from world_base.world import air, clouds
from world_base.world.cells import Removal
from world_base.world.clouds import ACROSS, TALL, Cloud, Gas, Mist, opened
from world_base.world.confirm import BUNDLE
from world_base.world.creatures import Wild
from world_base.world.fluids import LATENT, WARMS, Fluids
from world_base.world.flow import FULL, HOT, MAGMA, WATER
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.works import Mark


def cloud_of(warm, much=20_000, gas=0, solid=None):
    made = Cloud(1, 0, 0, 0, gas, warm)
    if solid is not None:
        made.solid[solid] = True
    made.give(np.array([[16, 16, 2]]), np.array([much]))
    return made


def lasts(warm):
    """How many steps, and how many cells at its largest."""
    made, steps, most = cloud_of(warm), 0, 0
    while made.step():
        steps, most = steps + 1, max(most, int((made.thick > 0).sum()))
    return steps, most


def test_the_same_steam_is_a_wisp_in_heat_and_a_bank_in_frost():
    hot, mild, cold = (lasts(degrees * air.DEGREE) for degrees in (38, 12, -20))
    assert hot[0] < mild[0] < cold[0] and hot[1] * 4 < mild[1] * 2 < cold[1]


def test_a_cloud_only_ever_thins():
    made = cloud_of(-30 * air.DEGREE)
    much = made.thick.sum()
    while made.step():
        assert 0 <= made.thick.min() and made.thick.sum() <= much
        much = made.thick.sum()


def test_steam_gathers_under_a_roof():
    roof = np.s_[8:24, 8:24, 6]
    under, free = cloud_of(0, solid=roof), cloud_of(0)
    for _ in range(8):
        under.step()
        free.step()
    assert free.thick[12:20, 12:20, 7:].any() and not under.thick[14:18, 14:18, 7:].any() and not under.thick[roof].any()
    assert under.thick[:, :, 5].sum() > free.thick[:, :, 5].sum()


def test_a_cloud_arrives_as_it_was_sent():
    made = cloud_of(0)
    for _ in range(9):
        made.step()
    at, thick = opened(made.sent().cells)
    was = made.thick[tuple(at.T)]
    assert len(at) == (made.thick > 0).sum() and (np.abs(thick - np.minimum(was, 255 * 255 // 9)) <= 3 + was // 8).all()
    assert len(opened(b"")[0]) == 0 and len(made.sent().cells) < 20_000


def test_weather_changes_slowly_and_mountains_are_cold():
    here = [air.warmth(1, 140, 0, 0, 0, beat) for beat in range(0, 40_000, 8)]
    assert max(here) - min(here) > 3 * air.DEGREE and max(abs(a - b) for a, b in zip(here, here[1:], strict=False)) <= 2
    along = [air.warmth(1, 140, x * 50 * M, 0, 0, 0) for x in range(2000)]
    assert max(abs(a - b) for a, b in zip(along, along[1:], strict=False)) <= 2
    assert air.mean(140, 6000 * M) < air.FREEZES < air.mean(140, 0) < air.mean(20, 0)
    held = [air.holds(warm) for warm in range(-200, 420)]
    assert held == sorted(held) and held[0] > 0


def pool(degrees):
    """A pit with water in it, and the air this warm."""
    ground = LAND.twin()
    x, y = HOME
    top = ground.height(x, y)
    ground.field.remove(Removal(x, y, top, 5 * M))
    fluids = Fluids(ground)
    fluids.air = lambda *_: degrees * air.DEGREE
    for i in range(30):
        fluids.pour(x + (i % 3 - 1) * M, y + (i // 3 % 3 - 1) * M, top - 3 * M, WATER, 4 * FULL)
    for beat in range(160):
        fluids.run(beat)
    return fluids, next(iter(fluids.basins.values()))


def test_magma_in_a_pool_boils_it_away_and_every_bit_of_heat_is_counted():
    fluids, basin = pool(10)
    water = basin.kind == WATER
    had, much = int(basin.heat[water].sum()), int(basin.mass[water].sum())
    for _ in range(4):
        fluids.pour(HOME[0], HOME[1], LAND.height(*HOME) + 2 * M, MAGMA, 4 * FULL)
    brought = int((basin.kind == MAGMA).astype(int).ravel() @ basin.heat.ravel()) * WARMS
    assert len(fluids.basins) == 1 and brought == 16 * FULL * HOT * WARMS
    for beat in range(160, 240):
        fluids.run(beat)
    water = basin.kind == WATER
    left, warm = int(basin.mass[water].sum()), int(basin.heat[water].sum())
    steam = fluids.boiled / air.GRAIN
    assert steam > much * 0.05 and left < much and abs(much - left - steam) < much * 0.02
    # What it warmed and what went up is no more than the magma had. The rest is in the rock, and in the air.
    took = warm - had + (much - left) * had // much + steam * LATENT
    assert brought * 0.3 < took < brought
    assert fluids.clouds and any(work.piece.name == "volcanic rock" for work in fluids.made)


def test_water_steams_before_magma_touches_it():
    fluids, basin = pool(5)
    before, kind = fluids.boiled, basin.kind
    warm = int(basin.heat[kind == WATER].sum())
    i, j, k = np.argwhere(kind == WATER)[np.argwhere(kind == WATER)[:, 2].argmax()].tolist()
    basin.kind[i, j, k + 3], basin.mass[i, j, k + 3], basin.heat[i, j, k + 3] = MAGMA, FULL, FULL * HOT
    basin.wall[i, j, k + 2] = True  # it hangs over it, and is held there
    fluids._cool(basin, 160)
    assert fluids.boiled > before and int(basin.heat[kind == WATER].sum()) > warm
    assert (basin.kind == MAGMA).sum() == 1


def test_what_is_poured_from_high_up_falls_into_the_pool_below():
    fluids, basin = pool(10)
    top = LAND.height(*HOME)
    assert fluids.pour(*HOME, top + 9 * M, MAGMA, FULL) == FULL and len(fluids.basins) == 1
    assert fluids.pour(*HOME, top + 90 * M, WATER, FULL) == FULL and len(fluids.basins) == 2


def test_players_see_it_and_a_poisonous_one_takes_its_maker_too():
    clouds.GASES.append(Gas("poison", -20, 6, 900, 1))
    try:
        table = Table()
        table.server.wild = Wild(table.server._ground)
        who, _ = table.sit()
        settle(table, who, ticks=64)
        fluids, body = table.server.fluids, table.guest(who.link).person.body
        made = fluids.clouds[7] = Cloud(7, body.x - 16 * M, body.y - 16 * M, body.z - 4 * M, len(clouds.GASES) - 1)
        for i in range(-3, 4):
            made.give(np.array([[16 + i, 16 + j, 5] for j in range(-3, 4)]), np.full(7, 30_000), 200)
        heard = []
        for _ in range(3 * 64 // BUNDLE):
            settle(table, who, ticks=BUNDLE)
            heard += who.link.mist.values()
            who.link.mist.clear()
        assert who.life.toxin > 20 * 64 and who.life == table.guest(who.link).person.life and not who.link.refused
        assert len(heard) > 3 and all(mist.number == 7 and mist.gas == made.gas and mist.cells for mist in heard)
        made.thick[:] = 0
        settle(table, who, ticks=64)
        assert not fluids.clouds and who.link.mist[7] == Mist(7, 0, 0, 0, 0, b"")
    finally:
        clouds.GASES.pop()


def test_a_wall_in_the_pool_is_a_wall_for_the_cloud():
    fluids, basin = pool(-10)
    for _ in range(3):
        fluids.pour(*HOME, LAND.height(*HOME) + 2 * M, MAGMA, 4 * FULL)
    for beat in range(160, 200):
        fluids.run(beat)
        for work in fluids.made:
            fluids._ground.apply(Mark(work.number, work, None))
        fluids.made.clear()
    cloud = fluids.clouds[basin.number]
    assert cloud.solid.any() and not cloud.thick[cloud.solid].any() and cloud.thick.shape == (ACROSS, ACROSS, TALL)


def test_the_ground_shader_knows_the_same_numbers():
    pytest.importorskip("moderngl")
    from world_base.view.shaders import GROUND_FRAGMENT
    from world_base.view.soil import SOILS, soils
    for name, which in (("TALL", [tall for tall, *_ in SOILS.values()]), ("OFTEN", [1 / often for _, often, *_ in SOILS.values()])):
        found = re.search(rf"{name}\[7\] = float\[7\]\(([^)]*)\)", GROUND_FRAGMENT)
        assert [float(each) for each in found[1].split(",")] == which
    colours, reliefs, large = soils(None)
    assert large and len(colours) == len(reliefs) == 7 and reliefs.shape[1:] == (*colours.shape[1:3], 4)
    flat = reliefs[..., :2].mean(axis=(1, 2))
    assert np.abs(flat - 127.5).max() < 4  # about as many dots lean one way as the other. Beds of rock are steeper below than above, and lean most: 3.1


def test_fog_lies_where_the_air_is_colder_than_the_lake():
    pytest.importorskip("moderngl")
    from world_base.view.mists import fogged
    from world_base.world.fog import standing
    by_air = {}
    for beat in range(0, 200_000, 500):
        by_air[air.warmth(1, 150, 0, 0, 0, beat)] = fogged(1, 150, 0, 0, 0, beat)
    thick = [by_air[warm] for warm in sorted(by_air)]
    assert thick == sorted(thick, reverse=True) and thick[0] > 0.3 and thick[-1] == 0
    _, wet = standing(LAND.seed, HOME[0] >> 16, HOME[1] >> 16)
    assert wet.shape[1] == 3
