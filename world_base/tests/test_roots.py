"""What was poured meets the ground: see view/roots.py and view/flood.py."""

import numpy as np
import pytest

from world_base.tests.test_confirm import LAND, Table
from world_base.world.flow import MAGMA, WATER
from world_base.world.fluids import CELL
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.works import BY_NAME, Work, numbered

pytest.importorskip("moderngl")
from world_base.view.flood import CELL_M, lowest, surface  # noqa: E402
from world_base.view.roots import MOST, Roots  # noqa: E402


class Slope:
    """Ground that rises by so much of its way eastward, and that somebody dug a pit into past 100 m."""

    def __init__(self, rise=0.5):
        self.rise, self.works = rise, LAND.twin().works

    def height(self, x, y):
        return round(x * self.rise)

    def soil(self, x, y, z, dug):
        return self.height(x, y) - 3 * M if dug else self.height(x, y)

    def known(self, x, y, reach=0):
        return True

    def broken(self, x, y):
        return x > 100 * M


def film(cells, rise, much=40, kind=WATER, bedded=True):
    """Triangles of these columns on a slope, each in the cell the rules would put it in, and the ground under them as a function."""
    at = np.array([(i, j, int(np.floor(i * rise + 0.5)) + 8 + up) for i, j, up in cells], dtype=np.int64)
    bed = np.array([[(i + a) * rise + 8 for a in (-0.5, 0.5, 0.5, -0.5)] for i, _, _ in at], dtype=np.float32)
    many = len(at)
    rows = surface(at, np.full(many, much, np.int32), np.full(many, kind, np.uint8), np.zeros(many, np.uint8), bed if bedded else None)
    return rows, lambda x: (x / CELL_M * rise + 8) * CELL_M


@pytest.mark.parametrize("rise", [0.0, 0.2, 0.45, 0.8, -0.6])
def test_a_film_lies_along_the_slope_and_never_hangs_over_it(rise):
    start = 20 if rise < 0 else 2
    rows, ground = film([(start + i, 2 + j, 0) for i in range(8) for j in range(4)], rise)
    over = rows[:, 2] - ground(rows[:, 0])
    assert over.min() >= -0.04 and over.max() < 0.25  # 40 of 256 is eight centimetres
    tops = rows[:32 * 6]
    assert (tops[:, 2] - ground(tops[:, 0])).min() > 0.02  # and all of it shows


def test_without_ground_it_is_as_level_as_its_cells():
    rows, _ = film([(i, 2, 0) for i in range(2, 8)], 0.0, bedded=False)
    level, _ = film([(i, 2, 0) for i in range(2, 8)], 0.0)
    assert rows[:, 2].min() == pytest.approx(level[:, 2].min(), abs=0.04) and len(rows) == len(level)


def test_what_stands_deep_stays_level():
    """A pool two cells deep on uneven ground has the top it always had."""
    cells = [(i, j, up) for i in range(4, 10) for j in range(4, 10) for up in (0, 1)]
    rows, _ = film(cells, 0.0, much=256)
    tops = rows[rows[:, 2] > 4.6]
    assert np.ptp(tops[:, 2]) < 0.01


def test_what_falls_or_lies_on_a_floor_is_left_alone():
    at = np.array([(5, 5, 20)], dtype=np.int64)
    bed = np.full((1, 4), 8.0, np.float32)  # the ground is far below
    rows = surface(at, np.array([128], np.int32), np.array([MAGMA], np.uint8), np.array([9], np.uint8), bed)
    assert rows[:, 2].min() == 20 * CELL_M and rows[:, 2].max() == 20.5 * CELL_M


def test_only_the_lowest_of_a_column_asks_for_the_ground():
    at = np.array([(1, 1, 0), (1, 1, 1), (1, 2, 5), (1, 2, 7), (0, 63, 31)], dtype=np.int64)
    assert lowest(at).tolist() == [True, False, True, True, True]


def rock(x, z, name="volcanic rock", poured=True):
    kind = BY_NAME[name]
    return Work(numbered(kind, x, 0, z, 0), kind, x, 0, z, 0, 1, stands=True, poured=poured)


def test_what_set_has_roots_down_to_the_ground():
    ground = Slope()
    x = 10 * M
    lift, many = Roots(ground).of(rock(x, ground.height(x, 0)))
    assert (lift, many) == (0, 1)  # downhill the ground is an eighth of a metre lower
    assert Roots(Slope(0.0)).of(rock(x, 0)) == (0, 0)  # none where it is level
    assert Roots(Slope(20.0)).of(rock(x, 200 * M))[1] <= MOST
    assert Roots(ground).of(rock(x, ground.height(x, 0), poured=False)) == (0, 0)  # what somebody built is as they built it
    assert Roots(ground).of(rock(x, ground.height(x, 0) + 2 * M)) == (0, 0)  # on a bridge, or over a gap
    assert Roots(ground).of(rock(x, ground.height(x, 0), "wall")) == (0, 0)
    below = rock(x, ground.height(x, 0) - CELL)
    ground.works.put(below.number, below)
    assert Roots(ground).of(rock(x, ground.height(x, 0))) == (0, 0)  # it stands on another


def test_a_thin_crust_is_not_lost_in_the_slope():
    ground = Slope()
    x = 10 * M
    lift, _ = Roots(ground).of(rock(x, ground.height(x, 0) - M // 4, "volcanic crust"))
    assert lift + M // 8 == M // 4 + M // 16


def test_a_pit_beside_it_is_not_filled_with_roots():
    ground, x = Slope(), 110 * M
    roots = Roots(ground)
    assert roots.of(rock(x, ground.height(x, 0))) == (0, 0) and not roots._known  # and it is asked again once more is dug


def test_soil_is_the_floor_of_a_hole_or_the_simple_surface():
    who, _ = Table().sit()
    x, y = who.body.x, who.body.y
    assert who.ground.soil(x, y, who.body.z, False) == who.ground.height(x, y) == who.ground.soil(x, y, who.body.z, True)


def test_the_bed_is_kept_and_looked_at_again_once_somebody_digs():
    from world_base.view.flood import Flood
    from world_base.world.fluids import Wet
    flood = object.__new__(Flood)
    flood._ground, flood._beds = ground, _ = Slope(), {}
    ground.changes, asked = 0, []
    high = ground.height
    ground.height = lambda x, y: asked.append((x, y)) or high(x, y)
    wet = Wet(5, 90 * M, 0, 39 * M, b"")
    at = np.array([(1, 3, 12), (2, 3, 12), (2, 3, 13)], dtype=np.int64)
    first = flood._bed(wet, at)
    assert first.shape == (3, 4) and (first[2] == 13).all() and len(asked) == 6  # corners are shared, and one with some below it has no need
    assert flood._bed(wet, at).tolist() == first.tolist() and len(asked) == 6
    ground.broken = lambda x, y: x > 80 * M
    assert flood._bed(wet, at).tolist() == first.tolist()
    ground.changes = 1
    assert (flood._bed(wet, at)[:2] < first[:2] - 5).all()  # three metres, in cells
