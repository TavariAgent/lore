"""Steep land: what may stand on it, and that what is drawn there begins where that ends."""

import math
import re
import subprocess
import sys
from collections import Counter
from itertools import product

import numpy as np
import pytest

from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.view.hands import aimed
from world_base.view import bluffs as drawn
from world_base.view import gl, shaders
from world_base.view.shaders import GROUND_FRAGMENT
from world_base.view.woods import Woods
from world_base.world import bluffs, edges, kernels, plants, terrain, things
from world_base.world.body import Body, Intent, advance
from world_base.world.crafts import gather
from world_base.world.ground import Ground
from world_base.world.plants import BY_NAME, CELL_BITS, CLIFFS, KINDS, PLOT_BITS, girth, plot
from world_base.world.plots import find
from world_base.world.ring import QUAD_BITS, STEPS_PER_M
from world_base.world.things import PICK, gear
from world_base.world.works import Taken

SEED = 1
RAVINE, MOUNTAIN = (9174867 >> PLOT_BITS - QUAD_BITS, 8156841 >> PLOT_BITS - QUAD_BITS), (9148090 >> PLOT_BITS - QUAD_BITS, 8489639 >> PLOT_BITS - QUAD_BITS)
STEEP = 9174867, 8156841  # the quad in the middle of it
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
                 for each in LAND.grown((at[0] >> PLOT_BITS) + i, (at[1] >> PLOT_BITS) + j).values() if each.kind == BY_NAME["crust"] and LAND.stands(each)
                 and (made := LAND.shell(*each.name[:2])) and (made.floor(each.x, each.y, LAND.height(each.x, each.y) + 9 * STEPS_PER_M, True) or 0) > LAND.height(each.x, each.y))  # in some the middle is bare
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


def test_the_rock_past_the_edge_of_a_patch_belongs_to_that_patch_and_can_be_mined():
    table = Table()
    who, link = table.sit()
    there, ground = table.guest(link).person, who.ground
    at = ground.field.caves.nearest_mine(*HOME)  # a mine is dug where it is steep
    i, j = at[0] >> CELL_BITS, at[1] >> CELL_BITS
    bare = [(i + a, j + b) for a, b in product(range(-40, 40), repeat=2) if ground._cliffy((i + a, j + b)) and not any(KINDS[each.kind].name in CLIFFS for each in ground._cliff((i + a, j + b)))]
    spot = next((x, y, z) for a, b in bare for u, v in product(range(1, 8, 2), repeat=2) for x, y in [((a << CELL_BITS) + u * STEPS_PER_M, (b << CELL_BITS) + v * STEPS_PER_M)]
                for z in [ground.height(x, y) + STEPS_PER_M // 2] if ground.rock(x, y, z))
    owner = ground.patch_of(*spot)
    below = LAND.twin()
    assert below.barred(spot[0], spot[1], spot[2] - 40 * STEPS_PER_M) is None and not below._shells  # in a mine under it nobody has it worked out
    assert owner is not None and ground.stands(owner) and (spot[0] >> CELL_BITS, spot[1] >> CELL_BITS) != owner.name[:2]
    for each in (who, there):
        each.body.x, each.body.y, each.body.z = spot[0], spot[1], spot[2] + STEPS_PER_M
        each.life.bag = (gear(PICK, 3), 1)
    assert aimed(who, (spot[0], spot[1], spot[2] + STEPS_PER_M), (0, 0, -1000)).plant is not None
    assert any(gather(who, *owner.name) or table.pass_time(who, ticks=8, wish=(0, 0, 0, False, False, True, False)) for _ in range(6))


def told(square, patches=None):
    """What a square is made of, with this on each patch: everything stands unless one says otherwise."""
    many = (1 << bluffs.WIDE_BITS[square[0]] - CELL_BITS) + 2 * bluffs.AROUND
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
    made, beside = bluffs.build(SEED, steep(size), told(steep(size))), bluffs.build(SEED, steep(size, 1), told(steep(size, 1)))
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
    sides = np.zeros(4)
    for east in range(-2, 3):  # one patch by itself, in the middle of four
        size, i, j = steep(1, east)
        for a, b in ((0, 0), (1, 0), (0, 1), (1, 1)):
            here = np.zeros((6, 6), dtype=np.int64)
            here[2 + a, 2 + b] = bluffs.STANDS
            made = bluffs.build(SEED, (size, i, j), told((size, i, j), here))
            stands = made.corners[made.corners[:, 3] > 0.1][:, :2] - np.array([a, b]) * 8.0
            sides = np.maximum(sides, [-stands[:, 0].min(), stands[:, 0].max() - 8, -stands[:, 1].min(), stands[:, 1].max() - 8])
            assert np.hypot(*np.maximum(np.abs(stands - 4) - 4, 0).T).max() < bluffs.BEYOND[1] / STEPS_PER_M + 3.5  # and half of the largest block
    assert (sides > 1).all()


def test_what_was_mined_is_open_and_ore_is_not_hidden():
    square = steep(1)
    patches = told(square)[0].copy()
    patches[2, 2] = bluffs.TAKEN
    made, whole = bluffs.build(SEED, square, told(square, patches)), bluffs.build(SEED, square, told(square))

    def inside(one, by):
        return one.corners[((one.corners[:, :2] > by) & (one.corners[:, :2] < 8 - by)).all(axis=1), 3].max(initial=0)
    assert inside(whole, 2.2) > 0.5 and inside(made, 2.2) < 0.05  # blocks beside it may lean in a little
    size, i, j = square
    ore = np.array([[(i << bluffs.WIDE_BITS[size]) + 8 * STEPS_PER_M, (j << bluffs.WIDE_BITS[size]) + 8 * STEPS_PER_M]])

    def over(one):
        return one.corners[np.hypot(one.corners[:, 0] - 8, one.corners[:, 1] - 8) < 1, 3].max()
    east, north = bluffs._Land(SEED, *(at << bluffs.WIDE_BITS[size] for at in (i, j)), 1 << bluffs.WIDE_BITS[size]).lean(*ore.T)[0]
    assert over(bluffs.build(SEED, square, (told(square)[0], ore, told(square)[2]))) < 1.2 * math.hypot(1, east, north)  # out of the slope, and not straight up


def test_what_runs_over_the_edge_covers_no_hole_and_no_yard():
    patches = np.array([[bluffs.STANDS, bluffs.NOTHING, bluffs.NOTHING, bluffs.NOTHING]] * 3)
    shut = bluffs.closed(patches, (0, 0), lambda x, y: x >> CELL_BITS == 1)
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

    def learn_rock(self, patch, key, made):
        pass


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
            self.done.append((number, bluffs.Crust(square, 0, corners, faces, None)))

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
    assert 0 < len(made) < 30 and all(abs((i * 2 + 1 << bluffs.WIDE_BITS[size] - 1) - x) < (1 << bluffs.WIDE_BITS[size]) + (3 << CELL_BITS) for size, i, _ in made)
    rock.update(x, y, everywhere, far=True)
    assert not rock.shown and rock.settled
    settle()
    assert rock.shown  # straight up and straight down again
    rock.release()


def test_where_three_sides_meet_the_corner_is_one_flat_face():
    """A block of 4 m by itself in the air: eight corners, and each is cut off by a plane."""
    cell = 1 << bluffs.FINEST
    solid = np.zeros((24, 24, 24), dtype=np.bool_)
    solid[4:20, 4:20, 4:20] = True
    whole = solid.sum()
    cuts = np.array([(*(20 if sign > 0 else 4 for sign in signs), *signs, 2 * STEPS_PER_M) for signs in bluffs._SIGNS])
    bluffs._cut(solid, cuts, cell)
    assert whole - solid.sum() == 8 * 84
    shift, flat = bluffs._flatten(solid, cuts, cell)
    made = edges.wall(solid, np.where(flat, 0, 60), cell, shift=shift)
    for cut in cuts:
        signs = np.array(cut[3:6])
        off = (((np.array(cut[:3]) - 1) * cell - made) * signs).sum(axis=2) - cut[6]  # how far past the plane, for each corner of each triangle
        on = (np.abs(off) <= 3).all(axis=1)
        across = np.cross(made[on][:, 1] - made[on][:, 0], made[on][:, 2] - made[on][:, 0])
        size = np.linalg.norm(across, axis=1)
        assert size.sum() / 2 == pytest.approx(math.sqrt(3) / 2 * cut[6] ** 2, rel=0.01)  # all of the triangle it should be, and nothing twice
        assert ((across / size[:, None]) @ signs / math.sqrt(3) > 0.99).all() and off.min() > -cell  # it looks straight out
    flat_ = made.reshape(-1, 3)
    _, which = np.unique(flat_, axis=0, return_inverse=True)
    sides = np.sort(np.concatenate([which.reshape(-1, 3)[:, pair] for pair in ([0, 1], [1, 2], [2, 0])]), axis=1)
    assert (np.unique(sides, axis=0, return_counts=True)[1] % 2 == 0).all()  # and no hole


def test_what_is_drawn_and_what_one_walks_into_are_made_of_the_same():
    """The view knows plots by rows, the ground by plants. Both have to come to the very same bytes, or one would see other rock than one touches."""
    woods, ground = Woods.__new__(Woods), Ground(SEED)
    woods._ground, woods._nature, woods._plots, woods._asked, woods._cliffs, woods._as_of, woods.as_of = ground, ground.twin(), {}, set(), {}, {}, 0
    woods._middle, woods._stale = RAVINE, False
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            woods._take_in(*find(woods._nature, (False, RAVINE[0] + i, RAVINE[1] + j)))
    crusts = [each for each in around(RAVINE, 0) if each.kind == BY_NAME["crust"]]
    for each in crusts[:3]:
        ground.taken.add(each.name)
    woods.changed()
    seen = 0
    for i in range(RAVINE[0] * 16 - 2, RAVINE[0] * 16 + 16, 3):
        for j in range(RAVINE[1] * 16 - 2, RAVINE[1] * 16 + 16, 3):
            mine, theirs = ground.told(i - 2, j - 2, 5), woods.patches(i - 2, j - 2, 5)
            assert [each.tobytes() for each in mine] == [each.tobytes() for each in theirs]
            seen += bool(len(mine[1])) + bool(len(mine[2]))
    assert seen > 15
    square = 0, crusts[9].name[0], crusts[9].name[1]
    drawn_ = bluffs.build(SEED, square, ground.told(square[1] - 2, square[2] - 2, 5))
    assert (drawn_.shell.solid == ground.shell(*square[1:]).solid).all()


def test_the_blocks_of_a_cliff_hold_and_stop_whoever_walks_there():
    ground, x, y = Ground(SEED), STEEP[0] << QUAD_BITS, STEEP[1] << QUAD_BITS
    held = 0
    for n in range(12):
        at = x + (n * 7 - 40) * STEPS_PER_M, y + (n * 5 - 30) * STEPS_PER_M
        body, way = Body(*at, ground.height(*at) + 12 * STEPS_PER_M), n * math.tau / 12
        for tick in range(64 * 5):
            advance(body, Intent(east=int(1000 * math.sin(way)), north=int(1000 * math.cos(way)), jump=tick % 50 == 0), ground)
            assert tick < 150 or not ground.within(body.x, body.y, body.z)  # nobody is ever inside of one
        held += body.grounded and body.z > ground.height(body.x, body.y) + STEPS_PER_M // 8
    assert held > 2  # they stand on blocks, and not on the slope under them
    flyer = Body(x, y, ground.height(x, y) + 20 * STEPS_PER_M)
    for _ in range(400):
        advance(flyer, Intent(fly=True, up=-1000), ground)
    assert not ground.rock(flyer.x, flyer.y, flyer.z + 8)
    for n in range(8):
        flyer = Body(x + (n * 9 - 36) * STEPS_PER_M, y, ground.height(x + (n * 9 - 36) * STEPS_PER_M, y) + 14 * STEPS_PER_M)
        for tick in range(150):
            advance(flyer, Intent(fly=True, up=-600, east=int(300 * math.sin(n)), north=int(300 * math.cos(n))), ground)
            assert not ground.within(flyer.x, flyer.y, flyer.z)


def test_a_mined_patch_holds_nobody_at_once_and_its_neighbours_stay():
    ground = Ground(SEED)
    patch = next(each for each in around(RAVINE, 0) if each.kind == BY_NAME["crust"] and (made := ground.shell(*each.name[:2])) and made.solid.any())
    i, j, _ = patch.name

    def over():
        """Cells of it over the land, two metres in from every side."""
        made, many = ground.shell(i, j), 0
        for a, b in product(range(8, 24, 3), repeat=2):
            at = (i << CELL_BITS) + a * 256 + 128, (j << CELL_BITS) + b * 256 + 128
            top = made.floor(*at, ground.height(*at) + 9 * STEPS_PER_M, True) if made else None
            many += top is not None and top > ground.height(*at) + 128
        return many
    assert over() > 20
    before = ground.shell(i + 5, j)
    ground.apply(Taken(i, j, patch.name[2], False))
    assert over() == 0 and ground.shell(i + 5, j) is before
    ground.apply(Taken(i, j, patch.name[2], True))
    assert over() > 20


def test_nobody_waits_for_rock_that_was_worked_out_ahead_or_has_changed():
    """On a server one of these takes as long as everything else in a tick."""
    class Later:
        room = 9

        def __init__(self):
            self.jobs = []

        def submit(self, job, wanted=None):
            self.jobs.append(job)

        def drain(self):
            return []

        def work(self):
            done, self.jobs = [job() for job in self.jobs], []
            self.drain = lambda: [done.pop(0) for _ in range(len(done))]

    aside, alone = Later(), Ground(SEED)
    ground = Ground(SEED, hewers=aside)
    patch = next(each for each in around(RAVINE, 0) if each.kind == BY_NAME["crust"])
    i, j, _ = patch.name
    for _ in range(9):
        ground.rock_ahead(patch.x, patch.y, ground.height(patch.x, patch.y))
    assert 0 < len(aside.jobs) <= 25 and ground.shell(i, j, waits=False) is None
    aside.work()
    made = ground.shell(i, j, waits=False)
    assert (made.solid == alone.shell(i, j).solid).all() and not aside.jobs
    for each in (ground, alone):
        each.apply(Taken(*patch.name, False))
    assert ground.shell(i, j) is made and ground.shell(i, j) is made and len(aside.jobs) == 1  # the old holds, and it is asked for once
    aside.work()
    now = ground.shell(i, j)
    assert (now is None) == (alone.shell(i, j) is None) and (now is None or (now.solid == alone.shell(i, j).solid).all() and now is not made)
    assert ground.shell(i, j) is now and not aside.jobs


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


def test_each_point_of_a_wall_is_made_once_and_only_where_there_is_one():
    dice = np.random.default_rng(4)
    solid, bevel, asked = dice.random((9, 10, 11)) < 0.4, dice.integers(60, 129, (8, 9, 10)), list[int]()

    def told(at):
        asked.append(len(at))
        return bevel[at[:, 0], at[:, 1], at[:, 2]]
    points, faces = edges.stitched(solid, told, 256)
    there, same = edges.stitched(solid, bevel, 256)
    assert (points == there).all() and (faces == same).all()
    full = sum(solid[i : i + 8, j : j + 9, k : k + 10].astype(int) for i in (0, 1) for j in (0, 1) for k in (0, 1))
    assert asked == [((full > 0) & (full < 8)).sum()]  # only corners with both rock and air round them
    assert (np.unique(faces) == np.arange(len(points))).all()  # none is made for nothing
    nothing = edges.stitched(np.ones((5, 5, 5), dtype=bool), np.full((4, 4, 4), 60), 256)
    assert not len(nothing[0]) and not len(nothing[1]) and edges.wall(np.zeros((5, 5, 5), dtype=bool), np.full((4, 4, 4), 60), 256).shape == (0, 3, 3)


@pytest.mark.skipif(not kernels.there, reason="Numba is not installed")
def test_compiled_or_not_it_is_the_same_rock():
    """One may play with Numba and the other without, or in a browser. Both have to stand on the same, to the last bit."""
    ground, many = Ground(SEED), 0
    for size in range(bluffs.SIZES):
        shift = bluffs.WIDE_BITS[size] - CELL_BITS
        for across, along in (RAVINE, MOUNTAIN):
            for i, j in ((3, 5), (8, 8), (12, 6)):
                square = size, (across * 16 + i) >> shift, (along * 16 + j) >> shift
                told = ground.told((square[1] << shift) - bluffs.AROUND, (square[2] << shift) - bluffs.AROUND, (1 << shift) + 2 * bluffs.AROUND)
                made = []
                for kernels.on[0] in (True, False):
                    made.append(bluffs.build(SEED, square, told))
                kernels.on[0] = True
                one, other = made
                assert one.base == other.base and np.array_equal(one.corners, other.corners) and np.array_equal(one.faces, other.faces)
                assert (one.shell is None) == (other.shell is None) and (one.shell is None or np.array_equal(one.shell.bits, other.shell.bits))
                many += len(one.faces) > 0
    assert many > 12


def test_a_square_takes_its_land_from_the_tile_it_lies_on():
    x, y = STEEP[0] << QUAD_BITS, STEEP[1] << QUAD_BITS
    small, large = (bluffs._Land(SEED, x >> bits << bits, y >> bits << bits, 1 << bits) for bits in (bluffs.WIDE_BITS[0], bluffs.WIDE_BITS[-1]))
    assert np.shares_memory(small.heights, large.heights) and not small.heights.flags.writeable
    at = np.array([x + 700]), np.array([y + 2900])
    assert small.high(*at) == large.high(*at) == Ground(SEED).height(int(at[0][0]), int(at[1][0]))
    assert (small.lean(*at) == large.lean(*at)).all() and small.climate(*at) == large.climate(*at)


@pytest.mark.skipif(not kernels.there, reason="Numba is not installed")
def test_nothing_is_compiled_while_somebody_plays():
    """Numba compiles again for every new kind of array. All that cliffs need has to be there once `ready` is done."""
    code = """
from world_base.tests.test_cliffs import MOUNTAIN, SEED, CELL_BITS
from world_base.view import gather
from world_base.world import bluffs, hewing, kernels, shaping
from world_base.world.cells import Removal
from world_base.world.ground import Ground
from world_base.world.plots import find
import numpy as np
rules = {name: rule for file in (kernels, hewing, shaping, gather) for name, rule in vars(file).items() if hasattr(rule, "signatures") and not rule.targetoptions.get("inline")}
bluffs.ready(gather.ready).join()
had = {name: list(rule.signatures) for name, rule in rules.items()}
print(len(rules) > 20 and all(kinds or name[0] == '_' for name, kinds in had.items()))  # what only others call comes along with those
ground = Ground(SEED)
at = [each * 16 << CELL_BITS for each in MOUNTAIN]
ground.field.remove(Removal(*at, ground.height(*at), 4096))
ground.field.pump()
found = find(ground, (False, at[0] >> 17, at[1] >> 17))
gather.Gatherer(np.ones(gather.PARTS)).gather({found[0]: found[1].rows}, *at, {(0, at[0] >> 18, at[1] >> 18)}, 100)
for size in range(bluffs.SIZES):
    shift = bluffs.WIDE_BITS[size] - CELL_BITS
    i, j = (at * 16 >> shift for at in MOUNTAIN)
    made = bluffs.build(SEED, (size, i, j), ground.told((i << shift) - bluffs.AROUND, (j << shift) - bluffs.AROUND, (1 << shift) + 2 * bluffs.AROUND))
    print(len(made.faces) > 0)
print(had == {name: list(rule.signatures) for name, rule in rules.items()})
"""
    told = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert told.split() == ["True"] * (bluffs.SIZES + 2)
