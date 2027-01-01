"""Steep land: what may stand on it, and that what is drawn there begins where that ends."""

import math
import re
from collections import Counter

import numpy as np
import pytest

from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.view.hands import aimed
from world_base.view.shaders import GROUND_FRAGMENT, WOOD_VERTEX
from world_base.view.woods import CUT, SKIRT, _drawn
from world_base.world import plants, terrain, things
from world_base.world.crafts import gather
from world_base.world.ground import Ground
from world_base.world.plants import BY_NAME, CLIFFS, KINDS, PLOT_BITS, girth, plot
from world_base.world.plots import of_cliff
from world_base.world.ring import QUAD_BITS, STEPS_PER_M
from world_base.world.things import PICK, gear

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


def around(at, far=1):
    return [each for i in range(-far, far + 1) for j in range(-far, far + 1) for each in plot(SEED, at[0] + i, at[1] + j).values() if each.z > 0]


@pytest.mark.parametrize("at", [RAVINE, MOUNTAIN], ids=["ravine", "mountain"])
def test_only_rock_and_ore_stand_on_a_cliff(at):
    found = around(at)
    steep = {KINDS[each.kind].name for each in found if slant(each) >= 45 and each.name[2]}
    assert len(found) > 100 and steep <= ORES | set(CLIFFS) and not any(each.is_tree and slant(each) >= 45 for each in found)
    assert any(40 < slant(each) < 45 for each in found)  # and up to there the rest does


def test_small_blocks_cover_nine_tenths_and_the_larger_ones_are_rarer():
    found = around(RAVINE, 3)
    many = [sum(KINDS[each.kind].name == name for each in found) for name in CLIFFS]
    assert many[0] > many[1] > many[2] > many[3] > 0
    cells = covered = 0
    for i in range(-3, 4):
        for j in range(-3, 4):
            q = np.arange(33)
            x, y = (at + off << PLOT_BITS - QUAD_BITS for at, off in zip(RAVINE, (i, j), strict=True))
            high = terrain.grow(SEED, *np.meshgrid(x + q, y + q, indexing="ij")).height.reshape(33, 33)
            over, up = high[2::2, 1::2] - high[:-2:2, 1::2], high[1::2, 2::2] - high[1::2, :-2:2]
            cells += int(((over * over + up * up >= 4 * plants.CLIFF**2) & (high[1::2, 1::2] > 2 * STEPS_PER_M)).sum())
            covered += sum(each.kind == BY_NAME["crust"] for each in plot(SEED, RAVINE[0] + i, RAVINE[1] + j).values())
    assert 0.85 < covered / cells < 0.95
    assert sum(KINDS[each.kind].name in ORES for each in found) > 20


def test_what_the_card_is_told_of_a_cliff_fits_a_float_and_says_how_it_climbs():
    found = [each for each in around(RAVINE) if each.kind == BY_NAME["crust"]]
    x, y = (np.array([getattr(each, axis) for each in found]) for axis in "xy")
    told = of_cliff(SEED, x, y)
    assert (told.astype(np.float32).astype(np.int64) == told).all() and (told & 8).all() and not (told & 7).any()
    climb = np.hypot((told >> 10 & 63) / 8 - 4, (told >> 16 & 63) / 8 - 4)
    assert climb.min() > 0.9 and np.degrees(np.arctan(climb.max())) > 60


def test_no_rock_closes_the_way_into_a_cave(monkeypatch):
    ground = Ground(SEED)
    rock = next(each for each in around(RAVINE) if each.kind == BY_NAME["crag"])
    assert ground.stands(rock)
    corner = rock.x + girth(rock), rock.y + girth(rock)
    monkeypatch.setattr(type(ground), "broken", lambda self, x, y: True)
    monkeypatch.setattr(type(ground.field), "gone", lambda self, x, y, z: (x, y) == corner)
    assert not ground.stands(rock)


def test_a_patch_of_it_can_be_aimed_at_and_mined_and_both_sides_agree():
    table = Table()
    who, link = table.sit()
    there = table.guest(link).person
    at = LAND.field.caves.nearest_mine(*HOME)
    found = next(each for far in range(4) for i in range(-far, far + 1) for j in range(-far, far + 1)
                 for each in LAND.grown((at[0] >> PLOT_BITS) + i, (at[1] >> PLOT_BITS) + j).values() if each.kind == BY_NAME["crust"] and LAND.stands(each))
    for each in (who, there):
        each.body.x, each.body.y, each.body.z = found.x, found.y, LAND.height(found.x, found.y) + STEPS_PER_M
        each.life.bag = (gear(PICK, 3), 1)
    eye = found.x, found.y, who.body.z + STEPS_PER_M
    aim = aimed(who, eye, (0, 0, -1000)).plant
    assert aim is not None and KINDS[aim.kind].name in (*CLIFFS, *ORES)
    before = who.life.bag
    for _ in range(40):
        if not who.ground.stands(found):
            break
        gather(who, *found.name)
        table.pass_time(who, ticks=32, wish=(0, 0, 0, False, False, True, False))
    table.pass_time(who, ticks=64, wish=(0, 0, 0, False, False, True, False))
    assert not who.ground.stands(found) and not there.ground.stands(found)
    assert who.life.bag != before and things.STONE in who.life.bag[::2] and who.life.bag == there.life.bag
    assert not link.refused and not table.guest(link).flags


@pytest.mark.parametrize("climb", [(0.0, 0.0), (1.2, 0.3), (-0.7, 2.5)], ids=["flat", "steep", "steepest"])
def test_the_small_blocks_are_one_skin_without_holes(climb):
    assert WOOD_VERTEX.count(f"{CUT}, {CUT}") == 1  # the card cuts as far as the shape does
    near, middle, far = _drawn(CLIFFS[0], 0)
    assert len(near) // 3 < 700 and len(middle) // 3 < 250 and len(far) // 3 < 70  # a box for each was 1,080, 360 and 90
    for rows in (near, middle, far):
        mine, other = (height + sum(climb[a] * ((whose.astype(int) >> 6 * a & 63) / 8 - 4) for a in (0, 1)) for height, whose in ((rows[:, 2], rows[:, 4]), (rows[:, 3], rows[:, 5])))
        z = mine + np.clip((other - mine) / 2, -CUT, CUT)  # as WOOD_VERTEX does
        at = [tuple(each) for each in np.round(np.stack([rows[:, 0], rows[:, 1], z], axis=1) * 512).astype(int).tolist()]
        edges = Counter(frozenset(pair) for n in range(0, len(at), 3) for pair in ((at[n], at[n + 1]), (at[n + 1], at[n + 2]), (at[n + 2], at[n])) if pair[0][:2] != pair[1][:2])
        single = [each for each, times in edges.items() if times % 2]
        rim = 4 * round(math.sqrt(len(set(rows[:, 4].tolist()))))
        assert len(single) == rim  # only the lowest ones all round, deep in the hill
    assert SKIRT > 2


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
