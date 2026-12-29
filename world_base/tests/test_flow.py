"""Fluid: nothing is made, nothing is lost, and both ways of working it out agree."""

import numpy as np
import pytest

from world_base.tests.test_confirm import HEATH, HOME, LAND, Table
from world_base.tests.test_things import settle, way
from world_base.world.body import TICKS, Body
from world_base.world.combat import TIDE_STAFF
from world_base.world.confirm import enter
from world_base.world.creatures import Wild
from world_base.world.fluids import Fluids, opened
from world_base.world.flow import FULL, HOT, MAGMA, NONE, SAP, WATER, step
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.works import BY_NAME, Work


def a_place(seed, shape=(18, 15, 12), fluid=0.3):
    dice = np.random.default_rng(seed)
    wall = dice.random(shape) < 0.25
    wall[:, :, 0] = True
    mass = np.where(dice.random(shape) < fluid, dice.integers(1, FULL + 1, shape), 0).astype(np.int32)
    mass[wall] = 0
    kind = np.where(mass > 0, dice.integers(1, 4, shape), NONE).astype(np.uint8)
    heat = np.where(kind == MAGMA, mass * dice.integers(0, HOT + 1, shape), 0).astype(np.int32)
    return mass, heat, kind, wall


def total(mass, kind):
    return [int(mass[kind == each].sum()) for each in (WATER, MAGMA, SAP)]


@pytest.mark.parametrize("seed", range(6))
def test_nothing_is_made_or_lost(seed):
    mass, heat, kind, wall = a_place(seed)
    before, warmth = total(mass, kind), heat.sum()
    for beat in range(200):
        step(mass, heat, kind, wall, beat)
        assert heat.sum() == warmth and heat.min() >= 0 and not heat[kind != MAGMA].any() and (heat <= mass * HOT + 200).all()
        assert total(mass, kind) == before and mass.min() >= 0 and mass.max() <= FULL
        assert not mass[wall].any() and ((mass > 0) == (kind != NONE)).all()


def test_it_falls_and_lies_level():
    mass, kind = np.zeros((16, 16, 10), np.int32), np.zeros((16, 16, 10), np.uint8)
    wall = np.zeros_like(mass, dtype=bool)
    wall[:, :, 0] = wall[0] = wall[-1] = wall[:, 0] = wall[:, -1] = True
    mass[7:9, 7:9, 5:9], kind[7:9, 7:9, 5:9] = FULL, WATER
    for beat in range(400):
        step(mass, np.zeros_like(mass), kind, wall, beat)
    floor = mass[1:-1, 1:-1, 1]
    assert mass.sum() == floor.sum() == 16 * FULL and floor.max() - floor.min() < 48


def test_magma_is_slower():
    far = []
    for which in (WATER, MAGMA):
        mass, kind = np.zeros((41, 41, 3), np.int32), np.zeros((41, 41, 3), np.uint8)
        wall = np.zeros_like(mass, dtype=bool)
        wall[:, :, 0] = True
        mass[20, 20, 1:], kind[20, 20, 1:] = FULL, which
        for beat in range(9):
            step(mass, np.zeros_like(mass), kind, wall, beat)
        far.append(int((mass > 0).sum()))
    assert far[1] < far[0]


def test_warp_agrees_to_the_last_unit():
    pytest.importorskip("warp")
    from world_base.world import flow_warp
    for seed in range(4):
        one = a_place(seed)
        other = tuple(part.copy() for part in one)
        for beat in range(60):
            step(*one, beat)
            flow_warp.step(*other, beat)
            assert all((a == b).all() for a, b in zip(one, other, strict=True)), beat


def poured(table, who, kind, look, times=1):
    from world_base.world.crafts import pour
    for person in (who, table.guest(who.link).person):
        person.life.countered, person.life.wisdom, person.life.casts, person.life.mana = 1, 100 * 256, 5, 100 * 256
        person.life.held = kind
    settle(table, who, ticks=TICKS)
    for _ in range(times):
        assert pour(who, *look), (who.tick, who.ready, who.life.mana, who.life.held, who.life.winded)
        settle(table, who, ticks=TICKS // 2)


def test_a_staff_pours_and_others_see_it():
    table = Table()
    table.server.wild = Wild(table.server._ground)
    who, link = table.sit()
    other, _ = enter(table.server, Body(who.body.x + 3 * M, who.body.y, who.body.z, grounded=True), LAND.twin(), 0, table.clock, "Sly")
    poured(table, who, TIDE_STAFF, way(0, 3, -1), 3)
    settle(table, who, other, ticks=2 * TICKS)
    assert link.wet and other.link.wet == link.wet
    at, mass, kind, _ = opened(next(iter(link.wet.values())).cells)
    basin = next(iter(table.server.fluids.basins.values()))
    assert mass.sum() == basin.mass.sum() > 0 and set(kind.tolist()) == {WATER} and basin.mass[tuple(at.T)].tolist() == mass.tolist()
    assert who.life.mana < 100 * 256


def heat_of(fluids):
    return sum(int(basin.heat.sum()) for basin in fluids.basins.values())


def test_magma_runs_out_and_is_rock():
    fluids = Fluids(LAND)
    x, y = HOME
    fluids.pour(x, y, LAND.height(x, y) + M // 2, MAGMA, 6 * FULL, 7)
    whole = heat_of(fluids)
    assert whole == 6 * FULL * HOT
    before = whole
    for beat in range(8 * 200):
        fluids.run(beat)
        now = heat_of(fluids)
        assert now <= before  # it only ever goes down
        before = now
    assert not fluids.basins and fluids.made
    assert {work.piece.name for work in fluids.made} <= {"volcanic rock", "volcanic crust"} and all(work.owner == 7 for work in fluids.made)


def test_water_takes_the_heat_and_is_gone_with_it():
    times = []
    for wet in (0, 12 * FULL):
        fluids = Fluids(LAND.twin())
        x, y = HOME
        z = LAND.height(x, y)
        fluids.pour(x, y, z + M // 2, MAGMA, 6 * FULL)
        for beat in range(8):
            fluids.run(beat)
        fluids.pour(x + 3 * M // 2, y, z + M // 2, WATER, wet)
        while any((basin.kind == MAGMA).any() for basin in fluids.basins.values()):
            beat += 1
            fluids.run(beat)
        left = sum(int(basin.mass[basin.kind == WATER].sum()) for basin in fluids.basins.values())
        assert left < max(wet, 1)
        times.append(beat)
    assert times[1] < times[0]


def fire(poured, piece="wall", spares=None, owner=0, beats=8 * 90):
    """Pour so much magma against something made of wood, and see what is left of it."""
    land = LAND.twin()
    fluids = Fluids(land)
    if spares:
        fluids.spares = spares
    x, y = (part // 512 * 512 for part in HOME)
    z = land.height(x, y) // 256 * 256
    land.works.put(1, Work(1, BY_NAME[piece], x, y + 1024, z, 0, owner, (), True))
    fluids.pour(x, y, z + M, MAGMA, poured, 7)
    for beat in range(beats):
        fluids.run(beat)
        for deed in fluids.burnt:
            land.apply(deed)
        fluids.burnt.clear()
        for work in fluids.made:
            land.works.put(work.number, work)
        fluids.made.clear()
    return land.works.all[1]


def test_magma_burns_wood_for_as_long_as_its_heat_lasts():
    little, much = fire(2 * FULL), fire(24 * FULL)
    assert little.stands and little.hurt > 0
    assert not much.stands and much.hurt == 0, much  # its outline is left, to be built again
    assert fire(24 * FULL, "stone wall").hurt == 0 and fire(24 * FULL, "glass wall").hurt == 0 and fire(24 * FULL, "volcanic wall").hurt == 0


def test_burning_costs_the_magma_its_heat():
    left = []
    for with_wall in (False, True):
        land = LAND.twin()
        fluids = Fluids(land)
        x, y = (part // 512 * 512 for part in HEATH)  # where no bush can catch fire
        z = land.height(x, y) // 256 * 256
        if with_wall:
            land.works.put(1, Work(1, BY_NAME["wall"], x, y + 512, z, 0, 0, (), True))
        fluids.pour(x, y, z + M // 2, MAGMA, 6 * FULL)
        for beat in range(40):
            fluids.run(beat)
        assert bool(fluids.fires) == with_wall
        left.append(heat_of(fluids))
    assert left[1] < left[0]


def test_some_things_are_spared():
    assert fire(24 * FULL, spares=lambda _x, _y, owner, by: owner != by, owner=3).hurt == 0
    assert not fire(24 * FULL, spares=lambda _x, _y, owner, by: owner != by, owner=7).stands


def test_a_burnt_chest_leaves_what_was_in_it():
    from world_base.world.things import IRON, WOOD, count
    from world_base.world.works import Mark
    land = LAND.twin()
    fluids = Fluids(land)
    x, y = (part // 512 * 512 for part in HOME)
    z = land.height(x, y) // 256 * 256
    land.works.put(1, Work(1, BY_NAME["chest"], x, y, z, 0, 0, (WOOD, 3, IRON, 5), True))
    fluids.pour(x + M, y, z + M, MAGMA, 24 * FULL)
    for beat in range(400):
        fluids.run(beat)
        for deed in fluids.burnt:
            land.apply(deed)
            assert isinstance(deed, Mark) or deed
        fluids.burnt.clear()
    now = land.works.all[1]
    assert not now.stands and count(now.bag, IRON) == 5


def test_trees_burn_and_stones_do_not():
    from world_base.world.plants import KINDS
    from world_base.world.works import Taken
    land = LAND.twin()
    x, y = HOME
    plants = land.plants_near(x, y, 90 * M)
    for names, burns in ((("oak",), True), (("stone",), False)):
        plant = next(each for each in plants if KINDS[each.kind].name in names)
        fluids = Fluids(land)
        for beat in range(1200):
            if beat % 40 == 0 and beat < 400:
                fluids.pour(plant.x + M, plant.y, plant.z + M, MAGMA, 10 * FULL)
            fluids.run(beat)
        assert any(isinstance(deed, Taken) and (deed.x, deed.y, deed.place) == plant.name for deed in fluids.burnt) == burns


def test_glass_from_magma():
    from world_base.tests.test_things import give
    from world_base.world import things
    from world_base.world.crafts import bring, craft, outline, scoop
    from world_base.world.things import CRUCIBLE, GLASS, MOLTEN, RECIPES, STONE, count
    from world_base.world.works import numbered, settled
    table = Table()
    table.server.wild = Wild(table.server._ground)
    who, link = table.sit()
    spot = who.body.x + 3 * M // 2, who.body.y, who.body.z + M // 4
    assert not scoop(who, *spot)  # with nothing to hold it
    give(table, who, (CRUCIBLE, 1), (STONE, 14))
    settle(table, who, ticks=TICKS)
    assert scoop(who, *spot)
    settle(table, who, ticks=2 * TICKS)
    assert not count(who.life.bag, MOLTEN)  # and there was none
    table.server.fluids.pour(*spot, MAGMA, 8 * FULL)
    for n in range(4):
        assert scoop(who, *spot)
        settle(table, who, ticks=2 * TICKS)
        assert count(who.life.bag, MOLTEN) == n + 1
    assert not scoop(who, *spot)  # four is what one crucible holds
    at = settled(who.body.x, who.body.y + 2 * M, who.body.z)
    assert outline(who, BY_NAME["furnace"], *at, 0)
    settle(table, who, ticks=TICKS)
    assert bring(who, numbered(BY_NAME["furnace"], *at, 0))
    settle(table, who, ticks=TICKS)
    assert craft(who, next(i for i, recipe in enumerate(RECIPES) if recipe.makes == GLASS))
    settle(table, who, ticks=TICKS)
    assert count(who.life.bag, GLASS) == 2 and count(who.life.bag, MOLTEN) == 3 and things.called(GLASS) == "Glass"


def test_sap_sets_into_wood_and_water_soaks_away():
    fluids = Fluids(LAND)
    x, y = HOME
    z = LAND.height(x, y)
    for dx in range(3):
        fluids.pour(x + dx * M // 2, y, z + M // 2, SAP, 4 * FULL)
    for beat in range(600):
        fluids.run(beat)
    assert {work.piece.name for work in fluids.made} <= {"block"} and not fluids.basins and fluids.gone
    fluids.pour(x, y, z + M // 2, WATER, 2 * FULL)
    for beat in range(3000):
        fluids.run(beat)
    assert not fluids.basins


def test_it_runs_into_a_hole_and_a_wall_holds_it():
    land = LAND.twin()
    fluids = Fluids(land)
    x, y = (part // 512 * 512 for part in HOME)
    z = land.height(x, y) // 512 * 512 + 512
    wall, height = BY_NAME["stone wall"], 0
    for spot, turn in (((x, y - 1536), 0), ((x, y + 1536), 0), ((x - 1536, y), 1), ((x + 1536, y), 1)):
        land.works.put(height, Work(height, wall, *spot, z - 512, turn, 0, (), True))
        height += 1
    fluids.pour(x, y, z + 512, WATER, 30 * FULL)
    for beat in range(120):
        fluids.run(beat)
    at, mass, _, _ = opened(next(iter(fluids.basins.values())).sent().cells)
    assert mass.sum() > 25 * FULL and np.abs(at[:, 0] - 32).max() <= 3 and np.abs(at[:, 1] - 32).max() <= 3
    land.works.put(0, None)  # and when one falls, out it runs
    for beat in range(120, 200):
        fluids.run(beat)
    at, _, _, _ = opened(next(iter(fluids.basins.values())).sent().cells)
    assert np.abs(at[:, 1] - 32).max() > 4


def test_magma_burns_whoever_stands_in_it():
    table = Table()
    table.server.wild = Wild(table.server._ground)
    who, link = table.sit()
    settle(table, who, ticks=TICKS)
    before = who.life.vigour
    for _ in range(3):
        table.server.fluids.pour(who.body.x, who.body.y, who.body.z + M // 4, MAGMA, 4 * FULL)
        settle(table, who, ticks=TICKS)
    assert who.life.vigour < before and link.refused == 0


def test_walls_are_where_things_stand():
    """However the walls are put together, they are what one walks into."""
    import random

    from world_base.world.fluids import CELL, DEEP
    from world_base.world.works import PIECES, settled
    dice = random.Random(4)
    land = LAND.twin()
    x, y = HOME
    z = land.height(x, y)
    for n in range(60):
        spot = settled(x + dice.randint(-9, 9) * M, y + dice.randint(-9, 9) * M, z + dice.randint(0, 5) * M // 2)
        land.works.put(n, Work(n, dice.randrange(len(PIECES)), *spot, dice.randrange(4), 0, (), dice.random() < 0.9, open=dice.random() < 0.1))
    fluids = Fluids(land)
    fluids.pour(x, y, z + 6 * M, WATER, FULL)
    basin = next(iter(fluids.basins.values()))
    fluids._look(basin, slice(8, 56), slice(8, 56))
    for i in range(8, 56, 2):
        for j in range(8, 56, 2):
            for k in range(DEEP):
                a, b, c = basin.spot(i, j, k)
                assert basin.wall[i, j, k] == land.solid(a, b, c + CELL // 2) or not land.works.near(a, b, 512), (i, j, k)


def test_a_dug_hole_lets_it_down():
    from world_base.world.impact import crater
    land = LAND.twin()
    fluids = Fluids(land)
    x, y = HOME
    z = land.height(x, y)
    for beat in range(40):
        fluids.pour(x, y, z + M // 2, WATER, FULL) if beat < 10 else None
        fluids.run(beat)
    low = min(int(basin.corner[2] + np.argwhere(basin.mass > 0)[:, 2].min()) for basin in fluids.basins.values())
    hole = crater(x, y, z - 10, 0, 40_000_000)
    land.field.remove(hole)
    fluids.dug(hole.x, hole.y, hole.radius)
    for beat in range(40, 100):
        fluids.pour(x, y, z + M // 2, WATER, FULL) if beat < 50 else None
        fluids.run(beat)
    assert min(int(basin.corner[2] + np.argwhere(basin.mass > 0)[:, 2].min()) for basin in fluids.basins.values()) < low


def test_a_lot_of_magma_does_not_hold_up_the_server():
    import time
    land = LAND.twin()
    fluids = Fluids(land)
    x, y = HOME
    z = land.height(x, y)
    spent = []
    for beat in range(500):
        if beat < 400 and beat % 6 == 0:
            fluids.pour(x + (beat // 60 % 5) * M, y + (beat // 150) * M, z + 2 * M, MAGMA if beat % 4 else WATER, 4 * FULL)
        began = time.perf_counter()
        fluids.run(beat)
        spent.append(time.perf_counter() - began)
        for work in fluids.made:
            land.works.put(work.number, work)
        fluids.made.clear()
        fluids.burnt.clear()
    assert len(land.works.all) > 100
    assert sum(spent) / len(spent) < 0.04  # of the 0.125 s there are
