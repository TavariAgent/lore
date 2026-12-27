"""GAO: start black, let light add, and never the other way round."""

import numpy as np
import pytest

from world_base.world.biomes import find_home
from world_base.world.cells import Removal
from world_base.world.field import Field
from world_base.world.ground import Ground
from world_base.world.planet import sun_at
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.runner import InlineRunner
from world_base.world.shade import crowding, reach

SEED = 2026
HOME = find_home(SEED)
SKY, SUN = 10, 11
LIGHT = sun_at(*HOME)


def pit(across, deep, size=40, tall=60):
    """Flat ground with a square shaft in the middle."""
    solid = np.zeros((size, size, tall), dtype=bool)
    solid[:, :, : tall - 4] = True
    outside = ~solid
    a, b = size // 2 - across // 2, size // 2 + across - across // 2
    solid[a:b, a:b, tall - 4 - deep : tall - 4] = False
    return solid, outside


def test_deeper_and_narrower_is_darker():
    def floor(across, deep):
        solid, outside = pit(across, deep)
        return reach(solid, outside, LIGHT)[0][20, 20, 56 - deep]

    assert floor(20, 4) == pytest.approx(1)
    assert floor(20, 4) > floor(20, 16) > floor(20, 40) > 0
    assert floor(20, 16) > floor(6, 16) > 0


def test_a_sealed_cave_is_black_and_open_air_is_not():
    solid, outside = pit(10, 0)
    solid[10:20, 10:20, 10:20] = False
    sky, sun = reach(solid, outside, LIGHT)
    assert sky[10:20, 10:20, 10:20].max() == sun[10:20, 10:20, 10:20].max() == 0
    assert sky[outside].min() == sun[outside].min() == 1


def test_the_sun_falls_from_its_own_side():
    solid, outside = pit(16, 16)
    _, sun = reach(solid, outside, LIGHT)
    west, east = sun[13, 20, 44], sun[26, 20, 44]
    assert west > 0.5 > east  # it stands in the east, so the east wall throws the shadow


def test_corners_are_more_crowded_than_walls():
    solid = np.zeros((20, 20, 20), dtype=bool)
    solid[:, :, :8] = solid[:8] = True
    space = crowding(solid)
    corner, wall, air = space[9, 10, 9], space[14, 10, 9], space[14, 10, 14]
    assert (corner, wall, air) == pytest.approx((0.64, 0.8, 1.0))


def test_shade_is_the_same_on_both_sides_of_a_column():
    """Each column works alone, so where two meet they must have come to the same answer."""
    ground = Ground(SEED, InlineRunner())
    x, y = HOME
    for i in range(3):
        ground.field.remove(Removal(x + i * 7000, y + i * 3000, ground.height(x, y) - 2 * M, 7 * M))
    columns = {c.column: c for hit in ground.field.pump() for c in hit.cutouts}
    seen, gaps = {}, []
    for c in columns.values():
        for v in c.vertices[c.vertices[:, 9] > 0.6]:
            place = (*np.rint(v[:3] * M).astype(int) + [(c.column[0] << 14), (c.column[1] << 14), c.base],
                     *np.round(v[3:6], 2))
            other = seen.setdefault(place, (c.column, v[SKY:SUN + 1]))
            if other[0] != c.column:
                gaps.append(np.abs(other[1] - v[SKY:SUN + 1]).max())
    assert not gaps or np.quantile(gaps, 0.95) < 0.15


def test_untouched_field_has_no_shade_to_work_out():
    assert Field(SEED).pump() == []
