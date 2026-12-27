"""Pools keep the world's time, whoever is there, and give everything back in the end."""

import math
import random

import pytest

from world_base.tests import test_combat
from world_base.tests.test_combat import Meadow, Tame
from world_base.tests.test_confirm import HOME, LAND
from world_base.world.body import TICKS, Body
from world_base.world.confirm import Server, enter
from world_base.world.creatures import CROWD, WAITING, Mood
from world_base.world.nests import CELL, Spot, darkest
from world_base.world.pools import DEEP, LONGEST, SHORTEST, Pool, dig, lasts, way_out
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store


@pytest.fixture(autouse=True)
def tame(monkeypatch):
    monkeypatch.setattr(test_combat, "Wild", Tame)


def on_the_plain(luck=8, north=14 * M):
    x, y = HOME[0], HOME[1] + north
    cell = x // CELL, y // CELL
    made = dig(LAND, cell, Spot(x, y, LAND.height(x, y), 1.0, 9 * M), random.Random(luck), 0.0)
    assert made
    return made


def beside(pool, holes, lag=0.03, away=0, store=None):
    """A table with one pool near it, and a clock for the world that starts at nothing."""
    table = Meadow(lag, seed=3)
    wild = table.wild
    wild.clock = table.clock
    wild.pools[pool.cell], wild._dug = pool, list(holes)
    wild._settle = lambda people: [wild._well(pool, any(
        math.hypot(p.body.x - pool.x, p.body.y - pool.y) < 250 * M for p in people.values()))]
    me, link = table.sit(east=away)
    return table, me, link


def alive(table):
    return [c for c in table.wild.creatures.values() if c.mood != Mood.DOWN]


def test_lives_are_as_often_short_as_long():
    dice = random.Random(1)
    lives = [lasts(dice) for _ in range(3000)]
    assert min(lives) >= SHORTEST and max(lives) <= LONGEST and min(lives) < 400 and max(lives) > 5 * 24 * 3600
    assert 0.2 < sum(life < 3600 for life in lives) / 3000 < 0.45 and 0.15 < sum(life > 24 * 3600 for life in lives) / 3000 < 0.4


def test_the_basin_holds_water():
    pool, holes = on_the_plain()
    ground = LAND.twin()
    for hole in holes:
        ground.field.remove(hole)
    assert ground.footing(pool.x, pool.y, pool.z) <= pool.z - DEEP // 2
    for turn in range(16):
        way = math.tau * turn / 16
        x, y = (at + round(part * (pool.wide + M)) for at, part in zip((pool.x, pool.y), (math.sin(way), math.cos(way))))
        assert ground.footing(x, y, pool.z + 3 * M) > pool.z  # the shore is higher than the water, all round
    assert pool.wide >= 5 * M // 2 and len(holes) < 50


def test_no_pool_on_a_slope():
    cliff = type("Cliff", (), {"height": staticmethod(lambda x, y: x)})
    assert dig(cliff, (0, 0), Spot(0, 0, 0, 1.0, 9 * M), random.Random(1), 0.0) is None


def test_each_wave_is_larger_until_it_overflows():
    pool = Pool((0, 0), 0, 0, 0, 5 * M, 0.0, 700.0, 6)
    came = {second: pool.due(second) for second in range(0, 700, 10)}
    assert [count for waves in came.values() for count in waves] == [1, 2, 3, 4, 5, 6]
    assert pool.horde > 6 and pool.part(0) == 0 and pool.part(350) == 128 and pool.part(9999) == 256
    late = Pool((0, 0), 0, 0, 0, 5 * M, 0.0, 700.0, 6)
    assert late.due(450) == [1, 2, 3, 4] and late.due(451) == []


def test_they_walk_out_of_the_middle_and_then_all_come():
    pool, holes = on_the_plain()
    pool.ends, pool.waves = 40.0, 6
    table, me, link = beside(pool, holes, away=40 * M)
    emerged = set()
    for _ in range(38 * TICKS // 8):
        table.pass_time(me, ticks=8)
        for c in alive(table):
            if c.mood == Mood.EMERGE and c.number not in emerged and c.beats < 3:
                emerged.add(c.number)
                assert math.hypot(c.x - pool.x, c.y - pool.y) < 2 * M
    assert not pool.over and pool.done >= 5 and len(emerged) >= 10
    assert link.pools and link.pools[0][4] > 230 and len(table.server.news) == len(holes)
    table.pass_time(me, ticks=20 * TICKS)
    assert pool.over and not link.pools and len(alive(table)) <= CROWD and len(alive(table)) > len(emerged)
    assert all(c.horde for c in alive(table)) and link.refused == 0 and not table.guest(link).flags


def test_time_goes_on_while_nobody_is_near():
    pool, holes = on_the_plain()
    pool.ends, pool.waves = 1000.0, 8
    table, me, link = beside(pool, holes, away=40 * M)
    table.pass_time(me, ticks=2 * TICKS)
    truth = table.guest(link).person
    truth.body.x += 900 * M
    table.wild._settle({1: truth})
    assert not pool.awake and not alive(table)
    table.now += 600
    truth.body.x -= 900 * M
    table.wild._settle({1: truth})
    assert pool.done == 5 and len(alive(table)) == 1 + 2 + 3 + 4 + 5 and not pool.over
    truth.body.x += 900 * M
    table.wild._settle({1: truth})
    assert len(pool.held) == 15  # they are remembered, not counted twice
    table.now += 10**6
    truth.body.x -= 900 * M
    table.wild._settle({1: truth})
    assert pool.over and len(alive(table)) == WAITING and all(c.horde for c in alive(table))


def test_a_flood_finds_its_way_out_of_a_cave():
    """From a pool deep in a cave to its mouth, though the way is steep and winding."""
    dice, best = random.Random(4), None
    x, y, _ = LAND.field.caves.nearest_mouth(*HOME)
    for i in range(-12, 13):
        for j in range(-12, 13):
            cell = x // CELL + i, y // CELL + j
            spot = darkest(LAND, cell, dice)
            if spot is None or LAND.height(spot.x, spot.y) - spot.z < 3 * M:
                continue
            way = way_out(LAND, spot.x, spot.y, spot.z)
            if len(way) > 3 and (best is None or len(way) < len(best[1])):
                best = spot, way
    if best is None:
        pytest.skip("no cave here with a pool and a mouth")
    spot, way = best
    end = way[-1]
    pool = Pool((spot.x // CELL, spot.y // CELL), spot.x, spot.y, spot.z, 3 * M, 0.0, 10.0, 6)
    table = Meadow(0.0, seed=3)
    table.wild.clock = table.clock
    table.wild.pools[pool.cell] = pool
    table.wild._settle = lambda people: table.wild._well(pool, True)
    me, link = enter(table.server, Body(end[0], end[1], LAND.height(end[0], end[1]) + 60 * M), LAND.twin(), 0.0, table.clock)
    for _ in range(90):
        table.pass_time(me, ticks=TICKS, wish=(0, 0, 0, False, False, True, False))
    out = [c for c in alive(table) if c.along >= len(c.way) - 2]
    assert pool.over and len(out) > len(alive(table)) // 2 > 5


def test_pools_and_what_is_out_of_them_are_saved(tmp_path):
    pool, holes = on_the_plain()
    pool.ends, pool.waves = 30.0, 6
    table, me, link = beside(pool, holes, away=40 * M)
    table.server._store = Store(7, tmp_path)
    table.wild.changed.add(pool.cell)
    table.pass_time(me, ticks=20 * TICKS)
    out = len(alive(table)) + len(pool.queue)
    assert out > 3
    table.server.close()
    again = Server(LAND.twin(), table.clock, Store(7, tmp_path), Tame(LAND.twin(), random.Random(1)))
    (kept,) = again.wild.pools.values()
    assert (kept.cell, kept.ends, kept.done, kept.over, len(kept.held)) == (pool.cell, 30.0, pool.done, False, out)
    assert len(again.news) == len(holes) and not kept.awake
