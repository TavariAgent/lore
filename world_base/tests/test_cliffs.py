"""Steep land: what may stand on it, and that what is drawn there begins where that ends."""

import math
import re
from collections import Counter

import numpy as np
import pytest

from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.view.hands import aimed
from world_base.view import bluffs as drawn
from world_base.view import gl, shaders
from world_base.view.bluffs import closed
from world_base.view.shaders import GROUND_FRAGMENT
from world_base.world import bluffs, plants, terrain, things
from world_base.world.crafts import gather
from world_base.world.ground import Ground
from world_base.world.plants import BY_NAME, CELL_BITS, CLIFFS, KINDS, PLOT_BITS, girth, plot
from world_base.world.ring import QUAD_BITS, STEPS_PER_M
from world_base.world.things import PICK, gear

SEED = 1
RAVINE, MOUNTAIN = (9212807 >> PLOT_BITS - QUAD_BITS, 8383585 >> PLOT_BITS - QUAD_BITS), (9211530 >> PLOT_BITS - QUAD_BITS, 8381661 >> PLOT_BITS - QUAD_BITS)
STEEP = 9211530, 8381661  # the quad in the middle of it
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


def told(square, patches=None):
    """What a square is made of, with this on each patch: everything stands unless one says otherwise."""
    many = (1 << bluffs.WIDE_BITS[square[0]] - CELL_BITS) + 2
    nothing = np.zeros((0, 2), dtype=np.int64), np.zeros((0, 6), dtype=np.int64)
    return np.full((many, many), bluffs.STANDS) if patches is None else patches, *nothing


def steep(size, east=0):
    """A square of that size in the steepest part round here."""
    bits = bluffs.WIDE_BITS[size]
    return size, (STEEP[0] << QUAD_BITS >> bits) + east, STEEP[1] << QUAD_BITS >> bits


def open_edges(made):
    """Edges that only one triangle has, as corners."""
    faces = np.sort(np.concatenate([made.faces[:, [0, 1]], made.faces[:, [1, 2]], made.faces[:, [2, 0]]]), axis=1)
    edges, times = np.unique(faces, axis=0, return_counts=True)
    return edges[times % 2 == 1]


@pytest.mark.parametrize("size", range(bluffs.SIZES))
def test_the_rock_of_a_cliff_is_one_skin_without_holes_and_squares_of_it_meet(size):
    made, beside = bluffs.build(SEED, steep(size), *told(steep(size))), bluffs.build(SEED, steep(size, 1), *told(steep(size, 1)))
    wide, cell = (1 << bluffs.WIDE_BITS[size]) / STEPS_PER_M, (1 << bluffs.FINEST + size) / STEPS_PER_M
    assert len(made.faces) > 1000 and made.corners[:, 3].max() > 0.5
    edges = open_edges(made)
    at = made.corners[edges]
    in_hill = (at[:, :, 3] == 0).all(axis=1)
    rim = (np.minimum(at[:, :, :2], wide - at[:, :, :2]).min(axis=2) < cell).all(axis=1)
    assert (in_hill | rim).all() and rim.any()

    def along(one, off):
        """Where the skin is open on the side they share, in steps from the same corner. Near its ends it also is toward other squares."""
        edges, side = open_edges(one), int(wide * STEPS_PER_M)
        shows, near = (one.corners[edges][:, :, 3] > 0.02).any(axis=1), int(cell * STEPS_PER_M)
        at = np.rint(one.corners[edges][:, :, :3] * STEPS_PER_M).astype(np.int64) + [off, 0, one.base]
        return {tuple(sorted(map(tuple, each.tolist()))) for each in at[shows] if (abs(each[:, 0] - side) < near).all() and (near < each[:, 1]).all() and (each[:, 1] < side - near).all()}
    mine, theirs = along(made, 0), along(beside, int(wide * STEPS_PER_M))
    assert len(mine) > 20 and mine == theirs


def test_it_runs_on_a_metre_and_more_past_every_edge_of_a_cliff():
    patches = np.zeros((4, 4), dtype=np.int64)
    patches[1, 1] = bluffs.STANDS
    sides = np.zeros(4)
    for east in range(-2, 3):  # one patch by itself, in the middle of four
        size, i, j = steep(1, east)
        for a, b in ((0, 0), (1, 0), (0, 1), (1, 1)):
            here = np.zeros((4, 4), dtype=np.int64)
            here[1 + a, 1 + b] = bluffs.STANDS
            made = bluffs.build(SEED, (size, i, j), *told((size, i, j), here))
            stands = made.corners[made.corners[:, 3] > 0.1][:, :2] - np.array([a, b]) * 8.0
            sides = np.maximum(sides, [-stands[:, 0].min(), stands[:, 0].max() - 8, -stands[:, 1].min(), stands[:, 1].max() - 8])
            assert np.hypot(*np.maximum(np.abs(stands - 4) - 4, 0).T).max() < bluffs.BEYOND[1] / STEPS_PER_M + 3.5  # and half of the largest block
    assert (sides > 1).all()


def test_what_was_mined_is_open_and_ore_is_not_hidden():
    square = steep(1)
    patches = told(square)[0].copy()
    patches[1, 1] = bluffs.TAKEN
    made, whole = bluffs.build(SEED, square, *told(square, patches)), bluffs.build(SEED, square, *told(square))

    def inside(one, by):
        return one.corners[((one.corners[:, :2] > by) & (one.corners[:, :2] < 8 - by)).all(axis=1), 3].max(initial=0)
    assert inside(whole, 2.2) > 0.5 and inside(made, 2.2) < 0.05  # blocks beside it may lean in a little
    size, i, j = square
    ore = np.array([[(i << bluffs.WIDE_BITS[size]) + 8 * STEPS_PER_M, (j << bluffs.WIDE_BITS[size]) + 8 * STEPS_PER_M]])

    def over(one):
        return one.corners[np.hypot(one.corners[:, 0] - 8, one.corners[:, 1] - 8) < 1, 3].max()
    assert over(bluffs.build(SEED, square, told(square)[0], ore, told(square)[2])) < 1.2


def test_what_runs_over_the_edge_covers_no_hole_and_no_yard():
    patches = np.array([[bluffs.STANDS, bluffs.NOTHING, bluffs.NOTHING, bluffs.NOTHING]] * 3)
    shut = closed(patches, (0, 0), lambda x, y: x >> CELL_BITS == 1)
    assert shut[1].tolist() == [bluffs.STANDS, bluffs.TAKEN, bluffs.NOTHING, bluffs.NOTHING] and shut[0, 1] == bluffs.NOTHING


class Everywhere:
    """A cliff without an end."""

    def __init__(self):
        self.as_of, self.since, self.mined = 1, {}, None

    def stamp(self, across, along, many):
        return tuple(self.since.get((a, b), 1) for a in range(across >> 4, (across + many - 1 >> 4) + 1) for b in range(along >> 4, (along + many - 1 >> 4) + 1))

    def patches(self, across, along, many):
        out = np.full((many, many), bluffs.STANDS)
        if self.mined and 0 <= self.mined[0] - across < many and 0 <= self.mined[1] - along < many:
            out[self.mined[0] - across, self.mined[1] - along] = bluffs.TAKEN
        return out, *told((0, 0, 0))[1:]


def test_each_square_is_made_once_and_again_only_if_something_near_it_was_mined(ctx, monkeypatch):
    made = Counter()

    class Now:
        """A pool that is done at once. What a square is made of does not matter here."""
        def __init__(self, name):
            self.done = []

        def submit(self, job, wanted=None):
            square, number = job.args[1], job.args[-1]
            made[square] += 1
            corners, faces = np.array([[0, 0, 0, 1, 0, 0], [1, 0, 0, 1, 0, 0], [0, 1, 1, 1, 0, 0]], dtype=np.float32), np.array([[0, 1, 2]], dtype=np.int32)
            self.done.append((number, bluffs.Crust(square, 0, corners, faces)))

        def drain(self):
            done, self.done = self.done, []
            return done

    monkeypatch.setattr(drawn, "SisterRunner", Now)
    paint, spot = gl.Program(ctx, shaders.BLUFF_VERTEX, GROUND_FRAGMENT), gl.Program(ctx, shaders.BLUFF_VERTEX, shaders.SPOT_FRAGMENT)
    everywhere, x, y = Everywhere(), STEEP[0] << QUAD_BITS, STEEP[1] << QUAD_BITS
    rock = drawn.Bluffs(ctx, SEED, paint, spot)

    def settle():
        for n in range(900):
            rock.update(x, y, everywhere)
            if rock.settled:
                return
        raise AssertionError("it goes on for ever")
    for step in (0, 1, 3, 9):  # wherever one stands in a square
        x += step * 5 * STEPS_PER_M
        settle()
    assert set(made.values()) == {1}
    area = sum(4.0**size for size, *_ in rock.shown)
    assert len(rock.shown) == len(set(rock.shown)) and area * 64 > 3.14 * (drawn.REACHES[-1] - 40) ** 2  # no gap anywhere, and nothing twice

    made.clear()
    everywhere.mined = x >> CELL_BITS, y >> CELL_BITS
    everywhere.as_of, everywhere.since[x >> CELL_BITS + 4, y >> CELL_BITS + 4] = 2, 2
    settle()
    assert 0 < len(made) < 12 and all(abs((i * 2 + 1 << bluffs.WIDE_BITS[size] - 1) - x) < 1 << bluffs.WIDE_BITS[size] + 1 for size, i, _ in made)
    rock.update(x, y, everywhere, far=True)
    assert not rock.shown and rock.settled
    settle()
    assert rock.shown  # straight up and straight down again
    rock.release()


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
