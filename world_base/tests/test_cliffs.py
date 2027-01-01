"""Steep land: what may stand on it, and that what is drawn there begins where that ends."""

import math
import re

import numpy as np
import pytest

from world_base.view.shaders import GROUND_FRAGMENT
from world_base.world import plants, terrain
from world_base.world.plants import BY_NAME, KINDS, PLOT_BITS, plot
from world_base.world.ring import QUAD_BITS, STEPS_PER_M

SEED = 1
RAVINE, MOUNTAIN = (9212807 >> PLOT_BITS - QUAD_BITS, 8383585 >> PLOT_BITS - QUAD_BITS), (9211530 >> PLOT_BITS - QUAD_BITS, 8381661 >> PLOT_BITS - QUAD_BITS)
ORES = {"coal", "copper", "tin", "iron", "mithril"}


def slant(plant):
    """In degrees, of the triangle it stands on."""
    a, b = plant.x >> QUAD_BITS, plant.y >> QUAD_BITS
    c00, c10, c01, c11 = (int(each) for each in terrain.grow(SEED, np.array([a, a + 1, a, a + 1]), np.array([b, b, b + 1, b + 1])).height)
    u, v = plant.x & (1 << QUAD_BITS) - 1, plant.y & (1 << QUAD_BITS) - 1
    way = (c10 - c00, c11 - c10) if u >= v else (c11 - c01, c01 - c00)
    return math.degrees(math.atan(math.hypot(*way) / (1 << QUAD_BITS)))


@pytest.mark.parametrize("at", [RAVINE, MOUNTAIN], ids=["ravine", "mountain"])
def test_nothing_but_ore_stands_on_a_cliff(at):
    found = [each for i in (-1, 0, 1) for j in (-1, 0, 1) for each in plot(SEED, at[0] + i, at[1] + j).values() if each.z > 0]
    steep = [KINDS[each.kind].name for each in found if slant(each) >= 45]
    assert len(found) > 100 and set(steep) <= ORES
    assert any(40 < slant(each) < 45 for each in found)  # and up to there they do


def test_there_are_a_tenth_of_the_boulders(monkeypatch):
    def many():
        return sum(each.kind == BY_NAME["boulder"] for i in range(-2, 3) for j in range(-2, 3) for each in plot(SEED, RAVINE[0] + i, RAVINE[1] + j).values())
    now = many()
    monkeypatch.setattr(plants, "BOULDERS", plants.BARE)
    assert 0 < now < many() * 0.16


def test_a_cliff_is_drawn_from_where_nothing_stands_any_more():
    begins, whole, frayed = (float(each) for each in re.search(r"bluff = .*?smoothstep\(([\d.]+), ([\d.]+), 1\.0 - normal\.z \+ ([\d.]+)", GROUND_FRAGMENT).groups())
    first, half = (math.degrees(math.acos(1 - each)) for each in (begins - frayed / 2, (begins + whole) / 2))
    assert 44.5 < first < 46 and 46.5 < half < 49
    assert plants.CLIFF == 4 * STEPS_PER_M == 1 << QUAD_BITS
