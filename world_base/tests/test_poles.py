"""The ends of the world: ice over the seas, the ocean round them, and who lives there."""

import math

import pytest

from world_base.tests.test_confirm import LAND, Table
from world_base.tests.test_things import put
from world_base.world import air, fiends, starts
from world_base.world.body import TICKS
from world_base.world.confirm import Server
from world_base.world.creatures import KINDS, Wild
from world_base.world.planet import FACE_STEPS, apart
from world_base.world.ring import QUAD_BITS
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store
from world_base.world.terrain import FROZEN, ICE, NORTH, POLE_SEA, SOUTH, from_the_pole

KM = 1000 * M
POLES = [(2 * FACE_STEPS * face + FACE_STEPS // 2, FACE_STEPS // 2) for face in (NORTH, SOUTH)]


def round_about(pole, far, many=48):
    return [(pole[0] + round(math.sin(n * math.tau / many) * far), pole[1] + round(math.cos(n * math.tau / many) * far)) for n in range(many)]


@pytest.mark.parametrize("pole", POLES)
def test_a_pole_is_frozen_whether_there_is_land_or_sea_under_it(pole):
    land = sea = 0
    for far in (0, 800 * KM, 2500 * KM, 4000 * KM):
        for x, y in round_about(pole, far, 24):
            assert LAND.cold(x, y) >= FROZEN and LAND.frozen(x, y), far
            stands, top = LAND.stand(x, y, LAND.top(x, y)), LAND.top(x, y)
            assert stands == top or stands > top and LAND.rock(x, y, stands - 1, M // 2)  # one walks everywhere, and on a cliff over its blocks
            assert LAND.biome(x, y).startswith("Polar"), LAND.biome(x, y)
            wet = LAND.height(x, y) < LAND.water(x, y)
            land, sea = land + (not wet), sea + wet
    assert land and sea


@pytest.mark.parametrize("pole", POLES)
def test_one_has_to_cross_an_ocean_to_get_there(pole):
    """All the way round, and wide: whoever walks does not arrive."""
    for part in (0.1, 0.5, 0.9):
        far = round((POLE_SEA[0] + part * (POLE_SEA[1] - POLE_SEA[0]))) << QUAD_BITS
        for x, y in round_about(pole, far, 360):
            assert LAND.water(x, y) - LAND.height(x, y) > 8 * M, (part, x, y)
    assert (POLE_SEA[1] - POLE_SEA[0] << QUAD_BITS) / KM > 1000


def test_everywhere_else_is_as_warm_as_it_was():
    for each in starts.starts(7):
        assert LAND.cold(each.x, each.y) == 0
    who, _ = Table().sit()
    assert LAND.cold(who.body.x, who.body.y) == 0 and fiends.dweller(LAND, who.body.x // fiends.PATCH, who.body.y // fiends.PATCH, 0) is None


def test_those_who_live_there_are_the_same_for_everyone_and_strong():
    x, y = POLES[0]
    for far in (0, 2500 * KM, 4600 * KM):
        i, j = (x + far) // fiends.PATCH, y // fiends.PATCH
        met = [fiends.dweller(LAND, i + a, j + b, 5) for a in range(12) for b in range(12)]
        assert all(met) and met == [fiends.dweller(LAND.twin(), i + a, j + b, 5) for a in range(12) for b in range(12)]
        assert all(one.level >= 250 for one in met) and len({one.kind for one in met}) == 4
        assert len({one.number for one in met}) == 144
        assert [one.x for one in met] != [fiends.dweller(LAND, i + a, j + b, 6).x for a in range(12) for b in range(12)]  # after three days, others
    assert fiends.level_at(x, y) == 1000 and 250 <= fiends.level_at(x + 4900 * KM, y) < 300


def test_they_are_out_by_day_and_nobody_else_is():
    table = Table()
    table.server.wild = wild = Wild(table.server._ground)
    who, _ = table.sit()
    x, y = POLES[0][0] + 4500 * KM, POLES[0][1]
    put(table, who, x, y, who.ground.top(x, y))
    who.life.safe = table.guest(who.link).person.life.safe = 1
    for _ in range(4 * TICKS // 8):
        table.pass_time(who)
        table.server.live()
    here = [c for c in wild.creatures.values() if math.hypot(*apart(who.body.x, who.body.y, c.x, c.y)) < 300 * M]
    assert here and all(c.level >= 250 for c in here), [(KINDS[c.kind].name, c.level) for c in here]


def test_one_that_fell_stays_away_even_after_a_restart(tmp_path):
    table = Table()
    first = table.server = Server(LAND.twin(), table.clock, Store(7, tmp_path), Wild(LAND.twin()))
    x, y = POLES[0]
    one = fiends.dweller(LAND, x // fiends.PATCH, y // fiends.PATCH, first.wild.age // fiends.MOVES_IN)
    assert one.number not in first.wild.quiet
    who, _ = table.sit()
    for _ in range(40):
        table.pass_time(who)
        first.live()
    first.wild.quiet.add(one.number)
    first.wild.hushed = True
    for _ in range(4):
        table.pass_time(who)
        first.live()
    first.close()
    assert one.number in Server(LAND.twin(), lambda: 0.0, Store(7, tmp_path), Wild(LAND.twin())).wild.quiet


def test_it_is_cold_there_and_as_ever_elsewhere():
    x, y = POLES[0]
    assert air.mean(LAND.clime(x, y), 0) < -30 * air.DEGREE
    assert [air.mean(humidity, 0) for humidity in range(256)] == [air.mean(humidity | 0 << 8, 0) for humidity in range(256)]
    assert max(air.mean(humidity, 0) for humidity in range(256)) > 20 * air.DEGREE
    assert all(air.mean(humidity | 31 << 8, 0) == air.POLAR for humidity in range(256))
