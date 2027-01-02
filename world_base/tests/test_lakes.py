"""Water above the sea: level, held in, and the same for everybody."""

import threading

import numpy as np
import pytest

from world_base.world import lakes, terrain
from world_base.world.biomes import find_home, nearest
from world_base.world.body import AFLOAT, TICKS, UNIT, Body, Intent, advance
from world_base.world.ground import Ground
from world_base.world.lakes import SORTS
from world_base.world.plants import PLOT_BITS
from world_base.world.starts import starts
from world_base.world.ring import QUAD_BITS
from world_base.world.ring import STEPS_PER_M as M

SEED = 2026
HOME = find_home(SEED)
QX, QY = (at >> QUAD_BITS for at in (starts(SEED)[2].x, starts(SEED)[2].y))  # home has a river, and small lakes give way to that
NEAR = terrain.lakes_near(SEED, QX, QY, 8000)


def _round(lake, reach=None, stride=1):
    along = np.arange(-(reach or lake.reach), (reach or lake.reach) + 1, stride)
    return np.meshgrid(lake.x + along, lake.y + along)


def test_there_are_lakes_of_every_sort_near_a_start():
    assert {lake.sort for lake in NEAR} == set(range(len(SORTS)))
    assert not Ground(SEED).water(*HOME)  # but none over the door


@pytest.mark.parametrize("sort", range(len(SORTS)))
def test_water_lies_level_and_is_held_in(sort):
    for lake in [each for each in NEAR if each.sort == sort][:3]:
        x, y = _round(lake)
        land = terrain.grow(SEED, x, y)
        mine = land.water == lake.level
        wet = mine & (land.height < land.water)
        assert wet.sum() > lake.wide  # there is something to swim in
        # Where its water ends, ground stands: nobody sees the side of a lake.
        edge = np.zeros_like(wet)
        edge[1:, :] |= wet[:-1, :] & ~mine[1:, :]
        edge[:-1, :] |= wet[1:, :] & ~mine[:-1, :]
        edge[:, 1:] |= wet[:, :-1] & ~mine[:, 1:]
        edge[:, :-1] |= wet[:, 1:] & ~mine[:, :-1]
        assert not edge.any(), lake


def test_lakes_keep_out_of_each_others_way():
    for n, a in enumerate(NEAR):
        for b in NEAR[n + 1 :]:
            if a.sort != b.sort:
                assert (a.x - b.x) ** 2 + (a.y - b.y) ** 2 >= (a.reach + b.reach) ** 2


def test_whoever_asks_first_gets_the_same_answer():
    lake = next(each for each in NEAR if each.sort == 1)
    x, y = _round(lake, 300, 6)
    whole = terrain.grow(SEED, x, y)
    lakes._KNOWN.clear()
    parts = [terrain.grow(SEED, x[n : n + 1], y[n : n + 1]) for n in reversed(range(0, len(x), 7))]
    for part, n in zip(parts, reversed(range(0, len(x), 7))):
        assert (part.height[0] == whole.height[n]).all() and (part.water[0] == whole.water[n]).all()

    lakes._KNOWN.clear()
    wrong = []

    def ask():
        for _ in range(6):
            land = terrain.grow(SEED, x[::5], y[::5])
            if (land.height != whole.height[::5]).any() or (land.water != whole.water[::5]).any():
                wrong.append(1)

    threads = [threading.Thread(target=ask) for _ in range(4)]
    for each in threads:
        each.start()
    for _ in range(300):
        lakes._KNOWN.clear()  # as happens when too much is known
    for each in threads:
        each.join()
    assert not wrong


def test_great_lakes_show_from_afar():
    lake = next(each for each in NEAR if each.sort == 0)
    x, y = _round(lake, 48 * 14, 48)
    x, y = x // 48 * 48, y // 48 * 48
    land = terrain.grow(SEED, x, y, 48)
    assert ((land.height < land.water) & (land.water == lake.level)).sum() > 3


def test_swimming_in_a_lake():
    ground = Ground(SEED)
    lake = next(each for each in NEAR if each.sort == 1)
    x, y = lake.x << QUAD_BITS, lake.y << QUAD_BITS
    assert ground.water(x, y) == lake.level and ground.top(x, y) == lake.level and ground.biome(x, y) == "Lake"
    body = Body(x, y, lake.level + 3 * M)
    for _ in range(4 * TICKS):
        advance(body, Intent(0, 0, 0, False, False, False), ground)
    assert body.z == lake.level + AFLOAT and body.grounded
    # Out of it again on foot.
    for _ in range(90 * TICKS):
        advance(body, Intent(UNIT, 0, 0, False, True, False), ground)
        if ground.height(body.x, body.y) > lake.level + M // 2:
            break
    assert body.z >= lake.level


def test_nothing_grows_under_water():
    ground = Ground(SEED)
    lake = next(each for each in NEAR if each.sort == 1)
    x, y = lake.x << QUAD_BITS, lake.y << QUAD_BITS
    for i in (-1, 0, 1):
        for plant in ground.grown((x >> PLOT_BITS) + i, y >> PLOT_BITS).values():
            assert plant.z >= ground.water(plant.x, plant.y)


def test_an_admin_can_find_one():
    x, y = nearest(SEED, *HOME, "Lake")
    assert Ground(SEED).biome(x, y) == "Lake"
    assert nearest(SEED, *HOME, "Ravine Pool")


def test_ravines_have_many_pools():
    """Ravine country, where there were half as many until 0.3.5."""
    found = [each for each in terrain.lakes_near(SEED, 7481325, 7183140, 700) if SORTS[each.sort].ravine]
    assert len(found) >= 20
    x, y = np.array([each.x for each in found]), np.array([each.y for each in found])
    land = terrain.grow(SEED, x, y)
    assert (land.ravine > 0).all() and (land.height < land.water).mean() > 0.9
