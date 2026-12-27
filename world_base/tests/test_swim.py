"""Under water, and out of breath."""

import numpy as np
import pytest

from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.tests.test_needs import same_life
from world_base.tests.test_things import put, quiet
from world_base.world import needs, terrain
from world_base.world.body import AFLOAT, SWIM, TICKS, UNIT, Body, Intent, advance
from world_base.world.life import POINT
from world_base.world.ring import QUAD_BITS
from world_base.world.ring import STEPS_PER_M as M


@pytest.fixture(scope="module")
def deep():
    """The middle of a lake that one can dive in, and never freezes."""
    for lake in terrain.lakes_near(LAND.seed, *(at >> QUAD_BITS for at in HOME), 8000):
        across = np.arange(-lake.reach, lake.reach + 1, 2)
        x, y = np.meshgrid(lake.x + across, lake.y + across)
        land = terrain.grow(LAND.seed, x, y)
        under = np.where(land.water == lake.level, land.water - land.height, 0)
        at = np.unravel_index(under.argmax(), under.shape)
        spot = (int(x[at]) << QUAD_BITS) + M, (int(y[at]) << QUAD_BITS) + M
        if under[at] > 9 * M and not LAND.frozen(*spot) and not LAND.broken(*spot):
            return spot
    raise AssertionError("no deep lake near")


def swim(body, ticks, **wish):
    for _ in range(ticks):
        advance(body, Intent(**wish), LAND)


def test_one_floats_dives_and_drifts_up_again(deep):
    level = LAND.water(*deep)
    body = Body(*deep, level + AFLOAT, grounded=True)
    swim(body, 64)
    assert body.z == level + AFLOAT and body.grounded  # nothing happens by itself
    swim(body, 64, up=-UNIT)
    assert body.z == level + AFLOAT - SWIM // TICKS * 64 and not body.grounded and LAND.under(body.x, body.y, body.z + M)
    low = body.z
    swim(body, 64)
    assert low < body.z < low + M  # slowly
    swim(body, 200, jump=True)
    assert body.z >= level + AFLOAT - M  # and from there a stroke jumps out of the water
    swim(body, 3000)
    assert body.z == level + AFLOAT and body.grounded


def test_the_bottom_holds_and_one_can_swim_along_it(deep):
    body = Body(*deep, LAND.water(*deep) + AFLOAT, grounded=True)
    swim(body, 1000, up=-UNIT)
    assert body.z == LAND.height(body.x, body.y)
    x = body.x
    swim(body, 64, up=-UNIT, east=UNIT)
    assert body.x > x + 2 * M and body.z >= LAND.height(body.x, body.y)


def test_breath_runs_out_under_water_and_comes_back(deep):
    table = Table()
    who, _ = table.sit()
    quiet(table, who)
    put(table, who, *deep, LAND.water(*deep) + AFLOAT)
    table.pass_time(who, ticks=128)
    assert who.life.breath == needs.FULL_OF
    down = (0, 0, -UNIT, False, False, False, False)
    table.pass_time(who, ticks=20 * TICKS, wish=down)
    assert 40 * POINT < who.life.breath < 60 * POINT and who.life.vigour == 100 * POINT
    table.pass_time(who, ticks=25 * TICKS, wish=down)
    assert who.life.breath == 0 and who.life.vigour < 100 * POINT and who.link.refused == 0
    up = (0, 0, UNIT, True, False, False, False)
    table.pass_time(who, ticks=10 * TICKS, wish=up)
    assert who.life.breath > 0 and same_life(table, who)
