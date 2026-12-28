"""Fields to mow."""

import math

from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.tests.test_things import give, quiet, put
from world_base.world import grass, things
from world_base.world.blade import LOOK
from world_base.world.cells import Removal
from world_base.world.actions import hold_back, swing, wield
from world_base.world.crafts import mow
from world_base.world.ring import STEPS_PER_M as M


def toward(*way):
    long = math.hypot(*way)
    return tuple(round(part * LOOK / long) for part in way)


def field_near():
    i, j = HOME[0] >> grass.BITS, HOME[1] >> grass.BITS
    return min(((a, b) for a in range(i - 40, i + 40) for b in range(j - 40, j + 40) if LAND.grass(a, b) > 200),
               key=lambda at: abs(at[0] - i) + abs(at[1] - j))


def test_fields_have_edges_and_none_grows_in_water_or_on_a_mountain():
    i, j = HOME[0] >> grass.BITS, HOME[1] >> grass.BITS
    much = [LAND.grass(a, b) for a in range(i - 40, i + 40) for b in range(j - 40, j + 40)]
    assert 0.15 < sum(each > grass.WAIST for each in much) / len(much) < 0.85 and max(much) > 200
    for x in range(-300, 300, 7):
        at = HOME[0] + x * 16 * M, HOME[1] + x * 5 * M
        if LAND.height(*at) < LAND.water(*at):
            assert not LAND.grass(at[0] >> grass.BITS, at[1] >> grass.BITS)


def test_what_is_mown_is_gone_for_everyone_and_grows_again():
    table = Table()
    who, _ = table.sit()
    friend, _ = table.sit()
    patch = field_near()
    x, y = ((at << grass.BITS) + M for at in patch)
    quiet(table, who)
    put(table, who, x, y)
    before = things.count(who.life.bag, things.FIBRE)
    assert mow(who, *patch) and not mow(who, *patch)
    quiet(table, who)
    quiet(table, friend)
    assert things.count(who.life.bag, things.FIBRE) > before and who.link.refused == 0
    assert not friend.ground.grass(*patch) and not table.server._ground.grass(*patch)
    table.server._taken = dict.fromkeys(table.server._taken, 0.0)
    put(table, who, x + 40 * M, y)
    table.server._regrow()
    quiet(table, friend)
    assert friend.ground.grass(*patch) > 200


def test_a_swing_that_meets_nothing_else_cuts_grass():
    table = Table()
    who, _ = table.sit()
    patch = field_near()
    x, y = ((at << grass.BITS) + M for at in patch)
    give(table, who, (things.gear(things.SWORD, 2), 1))
    put(table, who, x, y - 3 * M // 2)
    wield(who, 0)
    table.pass_time(who, ticks=64)
    assert hold_back(who, *toward(0.5, 0.7, -0.5))
    table.pass_time(who, ticks=30)
    assert swing(who, 0, *toward(-0.1, 0.86, -0.5))
    quiet(table, who)
    assert who.ground.taken and who.link.refused == 0 and all(name[2] == grass.PLACE for name in who.ground.taken)


def test_grass_goes_with_the_ground_under_it_and_nowhere_else():
    ground, patch = LAND.twin(), field_near()
    x, y = ((at << grass.BITS) for at in patch)
    assert ground.turf(*patch) == 0xFFFF
    corner = Removal(x + M // 4, y + M // 4, ground.height(x, y), M * 14 // 10)
    was = ground.field.digs
    ground.field.remove(corner)
    left = ground.turf(*patch)
    assert ground.field.digs > was and not left & 1 and left >> 15 & 1 and 6 < left.bit_count() < 16 and ground.grass(*patch)
    for i in range(-2, 3):  # every half metre that is gone is one that nobody can stand on at the old height
        for j in range(-2, 3):
            mask = ground.turf(patch[0] + i, patch[1] + j)
            for n in range(16):
                at = x + i * 2 * M + n % 4 * M // 2 + M // 4, y + j * 2 * M + n // 4 * M // 2 + M // 4
                assert bool(mask >> n & 1) == ground.earth(*at, ground.height(*at) - 1)
    ground.field.remove(Removal(x + M, y + M, ground.height(x, y), 3 * M))
    assert not ground.turf(*patch) and not ground.grass(*patch)


def test_the_name_of_a_mown_patch_is_no_plant():
    """A patch is named in 2 m and a plant in 8 m: read as a plant, this one lies off the planet, and the server died of it."""
    assert LAND.plant(352992294, 12413674, grass.PLACE) is None
