"""What grows: the same for everyone, where it should be, and solid."""

import numpy as np
import pytest

from world_base.tests.test_confirm import HEATH, Table
from world_base.world import plants, terrain
from world_base.world.biomes import find_home, nearest
from world_base.world.body import AFLOAT, TICKS, UNIT, Body, Intent, advance
from world_base.world.cells import Removal
from world_base.world.ground import STEP_UP, Ground
from world_base.world.noise import ONE
from world_base.world.plants import CELL_BITS, KINDS, PLOT_BITS, plot
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.shapes import SHAPES, Dice, shapes

SEED = 2026
LAND = Ground(SEED)
HOME = find_home(SEED)


def around(name, start=HOME):
    x, y = nearest(SEED, *start, name)
    return [plant for i in (-1, 0, 1) for j in (-1, 0, 1) for plant in LAND.grown((x >> PLOT_BITS) + i, (y >> PLOT_BITS) + j).values()]


def test_luck_is_the_same_on_every_machine():
    d = Dice(7)
    assert [d.roll(0, 999) for _ in range(6)] == PINNED


PINNED = [940, 299, 390, 201, 726, 683]


@pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.name)
def test_every_kind_has_its_shapes(kind):
    made = shapes(kind.name)
    assert len(made) == SHAPES
    for shape in made:
        assert shape.solid or shape.leaves
        assert all(a < d and b < e and c < f for a, b, c, d, e, f in shape.solid)
        assert 0 < shape.tall < 40 * M and all(half > 0 and tall > 0 for _, _, half, tall in shape.stems)


def test_biomes_have_what_belongs_to_them():
    trees = {name: [KINDS[p.kind].name for p in around(name) if p.is_tree] for name in ("Forest", "Jungle", "Savanna", "Desert")}
    trees["Grassland"] = [p for p in around("Grassland", HEATH) if p.is_tree]  # the nearest to home lies beside a forest
    assert set(trees["Forest"]) <= {"oak", "pine", "mangrove"} and "kapok" in trees["Jungle"]
    assert set(trees["Desert"]) <= {"cactus", "acacia"}
    assert len(trees["Jungle"]) > len(trees["Grassland"]) * 5


def test_each_stands_on_the_ground_in_its_own_cell():
    for plant in around("Forest")[:300]:
        assert plant.z == LAND.height(plant.x, plant.y)
        assert (plant.x >> CELL_BITS, plant.y >> CELL_BITS) == plant.name[:2]


def test_both_sides_grow_the_same():
    across, along = HOME[0] >> PLOT_BITS, HOME[1] >> PLOT_BITS
    assert plot(SEED, across, along) == Ground(SEED).grown(across, along)


def _tree():
    return next(p for p in around("Forest") if p.is_tree and len(p.stems) == 1 and not LAND.broken(p.x, p.y))


def test_nobody_walks_through_a_trunk_but_nobody_is_stuck_in_one():
    tree = _tree()
    body = Body(tree.x, tree.y - 3 * M, LAND.height(tree.x, tree.y - 3 * M), grounded=True)
    if LAND.barred(body.x, body.y, body.z):
        pytest.skip("something else stands there")
    for _ in range(3 * TICKS):
        advance(body, Intent(0, UNIT), LAND)
    assert LAND.barred(body.x, body.y, body.z) is None
    inside = Body(tree.x, tree.y, tree.z, grounded=True)
    for _ in range(3 * TICKS):
        advance(inside, Intent(UNIT, 0), LAND)
    assert inside.x > tree.x + M


def test_what_was_taken_or_dug_out_is_gone_for_that_world_only():
    tree, land, other = _tree(), LAND.twin(), LAND.twin()
    assert land.barred(tree.x, tree.y, tree.z) is not None
    land.taken.add(tree.name)
    assert land.barred(tree.x, tree.y, tree.z) is None and tree not in land.plants_near(tree.x, tree.y, 4 * M)
    other.field.remove(Removal(tree.x, tree.y, tree.z, 2 * M))
    assert not other.stands(tree) and LAND.stands(tree)


@pytest.mark.parametrize("kind", [k.name for k in KINDS if k.name in ("oak", "pine", "kapok", "mangrove", "acacia")])
def test_no_tree_hangs_in_the_air_from_afar(kind):
    from world_base.view.woods import _drawn, _trunk
    for n in range(SHAPES):
        far = _drawn(kind, n)[2]
        bark = np.unique(far[far[:, 6] < 2][:, 2])
        assert bark.min() <= 0  # it starts in the ground
        shape = shapes(kind)[n]
        at = np.array(shape.solid, dtype=float).reshape(-1, 6) / shape.cells
        carry = at[_trunk(at)]
        assert all(b[2] <= a[5] for a, b in zip(carry, carry[1:])) and carry[-1][5] >= 0.35 * max(at[:, 5].max(), 0)


def test_trees_stand_on_the_land_that_is_drawn():
    from world_base.view.gather import PARTS, Gatherer
    from world_base.world.plots import STANDS, find
    from world_base.world.segments import STRIDES, WIDTH_M
    from world_base.world.surface import generate
    rows = find(LAND, (False, HOME[0] >> PLOT_BITS, HOME[1] >> PLOT_BITS))[1].rows
    for level in (1, 2):
        wide = WIDTH_M[level] * M
        step = STRIDES[level] * 4 * M
        for row in rows[:40].tolist():
            sx, sy = row[0] // wide, row[1] // wide
            corners = generate(2026, np.array([[level, sx, sy]])).heights[0]
            a, b = (row[0] - sx * wide) // step + 1, (row[1] - sy * wide) // step + 1
            four = [int(corners[b + q, a + p]) for p, q in ((0, 0), (1, 0), (0, 1), (1, 1))]
            assert min(four) - 1 <= row[STANDS + level] <= max(four) + 1
    tree = next(row for row in rows if row[5] == 1)
    gatherer, at = Gatherer(np.zeros(PARTS)), (int(tree[0]), int(tree[1]))
    for level in (0, 1, 2, 3):  # it stands on whatever land is there, and where there is none it is not drawn
        found = gatherer.gather({(False, *(each >> PLOT_BITS for each in at)): tree[None]}, *at, {(level, *(each // (WIDTH_M[level] * M) for each in at))}, 9)
        assert len(found.spots) == (level < 3) and (level == 3 or found.base == (tree[STANDS + level] if level else tree[2]))


def _woods(ground):
    from world_base.view.woods import Woods
    from world_base.world.runner import InlineRunner
    woods = Woods.__new__(Woods)
    woods._ground, woods._nature, woods._jobs = ground, ground.twin(), InlineRunner()
    woods._plots, woods._asked, woods._stale = {}, set(), False
    woods._cliffs, woods._as_of, woods.as_of = {}, {}, 0
    return woods


def test_a_plot_comes_in_two_parts_and_nothing_is_missing():
    from world_base.world.plots import STANDS, find
    adit = LAND.field.caves.nearest_mine(*HOME)
    across, along = adit[0] >> PLOT_BITS, adit[1] >> PLOT_BITS
    props = []
    for i in (-1, 0, 1):
        at = across + i, along
        (_, above), (_, below) = (find(LAND, (part, *at)) for part in (False, True))
        assert above.plants == list(LAND.grown(*at).values()) and below.plants == list(LAND.veins(*at).values())
        left = LAND.field.caves.props(at[0] << PLOT_BITS, at[1] << PLOT_BITS, 1 << PLOT_BITS)
        assert len(above.rows) == len(above.plants) and len(below.rows) == len(below.plants) + len(left)
        for part in (above, below):
            assert part.rows[: len(part.plants), STANDS].tolist() == [LAND.stands(each) for each in part.plants]
            assert part.rows[: len(part.plants), :3].tolist() == [[each.x, each.y, each.z] for each in part.plants]
        assert below.rows[len(below.plants):, :3].tolist() == [[each.x, each.y, each.z] for each in left] and (below.rows[:, 4] >= 4).all()
        props += left
    assert props


def test_what_was_taken_or_dug_while_a_job_was_away_is_gone_when_it_comes_back():
    from world_base.world.plots import STANDS, find
    tree, land = _tree(), LAND.twin()
    woods, what = _woods(land), (False, tree.x >> PLOT_BITS, tree.y >> PLOT_BITS)
    woods._middle = what[1:]
    n = list(land.grown(*what[1:])).index(tree.name)

    def stands():
        return bool(woods._plots[what][0][n, STANDS])
    found = find(woods._nature, what)
    hole = Removal(tree.x, tree.y, tree.z, 2 * M)
    land.field.remove(hole)
    woods._take_in(*found)
    assert not stands() and found[1].plants[n] == tree
    land.field.restore(hole)
    woods.changed([(tree.x >> 14, tree.y >> 14)])
    assert stands()
    land.taken.add(tree.name)
    woods.changed()
    assert not stands()
    woods._middle = what[1] + 50, what[2]
    woods._plots.clear()
    woods._take_in(*find(woods._nature, what))
    assert not woods._plots  # we are somewhere else by now


def test_whoever_draws_waits_for_the_ore_and_the_rest_do_not(monkeypatch):
    """It takes a third of a second to find under a mountain. Hands and gas ask for it in every frame, in a world of one's own even on the thread that draws."""
    from random import Random

    from world_base.view.hands import ARMS
    from world_base.world import veins
    from world_base.world.caves import Caves
    from world_base.world.damp import Damp
    from world_base.world.fluids import Fluids
    from world_base.world.runner import InlineRunner
    adit = LAND.field.caves.nearest_mine(*HOME)
    ore = next(each for i in (0, -1, 1, -2, 2) for each in LAND.veins((adit[0] >> PLOT_BITS) + i, adit[1] >> PLOT_BITS).values() if each.z < LAND.height(each.x, each.y) - 3 * M)
    spot = ore.x, ore.y, ore.z
    drawn = Ground(SEED, caves=Caves(SEED, InlineRunner()))
    assert LAND.mapped(*spot[:2], ARMS) and not drawn.mapped(*spot[:2], ARMS) and not drawn.twin().mapped(*spot[:2], ARMS)
    whole, asked = veins.plot, []
    monkeypatch.setattr(veins, "plot", lambda *what: asked.append(what[-2:]) or whole(*what))
    Damp(drawn.twin(), Fluids(drawn), Random(1)).look([spot])
    assert not asked
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            across, along = (spot[0] >> PLOT_BITS) + i, (spot[1] >> PLOT_BITS) + j
            drawn.learn(across, along, veins=LAND.veins(across, along))
    asked.clear()
    assert drawn.mapped(*spot[:2], ARMS) and drawn.twin().mapped(*spot[:2], ARMS)
    assert ore in drawn.veins_near(*spot, ARMS) and drawn.veins_near(*spot, ARMS) == LAND.veins_near(*spot, ARMS) and not asked


def _sea(least, most, count=8, warm=True):
    """Plots with nothing but sea of such a depth, in metres."""
    dice = np.random.default_rng(3)
    x, y = (int(at) >> 12 for at in HOME)
    x, y = x + dice.integers(-1_000_000, 1_000_000, 60_000), y + dice.integers(-1_000_000, 1_000_000, 60_000)
    land = terrain.grow(SEED, x, y, wet=False)
    found = []
    for n in np.flatnonzero((land.height < -least * M) & (land.height > -most * M)).tolist():
        key = int(x[n]) >> 5, int(y[n]) >> 5
        ax, ay = np.meshgrid((key[0] << 5) + np.arange(0, 33, 8), (key[1] << 5) + np.arange(0, 33, 8))
        all_of = terrain.grow(SEED, ax, ay, wet=False).height
        if all_of.max() < -least * M and all_of.min() > -most * M:
            found.append(key)
        if len(found) == count:
            break
    assert len(found) == count
    return [KINDS[plant.kind].name for key in found for plant in plot(SEED, *key).values()]


def test_the_sea_has_coral_and_ore_and_more_of_it_farther_down():
    shallow, deep, abyss = _sea(3, 20), _sea(40, 60), _sea(130, 450)
    assert set(shallow + deep + abyss) <= CORALS | set(plants.WEEDS) | {"copper", "tin", "iron", "mithril"}
    ore = [sum(name in ORE for name in names) for names in (shallow, deep, abyss)]
    assert ore[1] > 1.5 * ore[0] > 0 and ore[2] >= ore[1]
    reefs = [sum(name in CORALS for name in names) for names in (shallow, deep, abyss)]
    assert reefs[0] > 0 and reefs[1] > 0 and not reefs[2]  # it is dark there
    assert CORALS <= set(shallow + deep) and "kelp" in shallow and not set(abyss) & set(plants.WEEDS)
    assert not _sea(700, 3000)


def test_the_sea_leaves_logs_and_weed_on_its_beaches():
    found = [plants._what(place, luck, z, 0, terrain.MILD + 1, 0, 0) for place in range(3) for luck in range(256) for z in (M // 4, M, 2 * M - 1)]
    assert {name for name in found if name} == {"driftwood", "wrack"} and found.count("driftwood") < found.count("wrack")
    low, high = (sum(plants._what(1, luck, z, 0, terrain.MILD + 1, 0, 0) == "wrack" for luck in range(256)) for z in (M // 2, 3 * M // 2))
    assert low > 3 * high > 0  # most of it where the water is
    assert plants._what(1, 0, M, 4 * M, terrain.MILD + 1, 0, 0) is None  # nothing stays on a steep one
    assert all(shape.tall <= STEP_UP and not shape.stems for kind in ("driftwood", "wrack") for shape in shapes(kind))  # one steps over


def test_seaweed_stands_under_the_water_and_away_from_reefs():
    kelp = max(shape.tall for shape in shapes("kelp"))
    for deep in range(2, 60):
        names = {plants._below(0, luck, deep * M, 0, -ONE // 3, more) for luck in range(256) for more in range(0, 256, 5)}
        assert deep * M > kelp + M or "kelp" not in names
        assert ("seagrass" in names) == (deep < plants.GRASS_M) and ("kelp" in names) == (plants.KELP_M[0] <= deep < plants.KELP_M[1])
        assert not {plants._below(0, luck, deep * M, 0, ONE // 3) for luck in range(256)} & set(plants.WEEDS)


def test_seaweed_can_be_eaten_and_does_not_keep():
    from world_base.world import needs, things, wards
    assert all(things.GIVES[kind.name] for kind in KINDS if kind.name in CORALS | {"driftwood", "wrack", "kelp", "seagrass"})
    assert things.GIVES["kelp"][0][0] == things.GIVES["wrack"][0][0] == things.SEAWEED and things.SEAWEED in needs.FOODS and things.SEAWEED in wards.SPOILS_SOON


def test_nothing_new_stands_on_the_beach_or_in_a_lake():
    assert plants._below(1, 0, 2 * M - 1, 0, ONE) is None and plants._below(1, 0, 3 * M, 0, ONE) in CORALS
    assert plants._below(2, 0, 3 * M, 7 * M, 0) is None  # nor on a cliff


ORE = {"coal", "copper", "tin", "iron", "mithril"}
CORALS = {name for name, _ in plants._CORALS + plants._DIM_CORALS}


def test_ore_in_the_open_is_half_a_percent_and_only_by_rock_or_a_lake():
    def share(wild, bare, up=100):
        found = [plants._what(2, luck, up * M, 0, terrain.MILD + 1, wild, more << 8, bare) for luck in range(256) for more in range(64)]
        return [name for name in found if name in ORE]
    rock, shore, field, high = share(ONE, True), share(0, True), share(0, False), share(ONE, True, 400)
    assert len(rock) == len(shore) == len(high) == plants.OPEN and plants.OPEN / plants.FINE == pytest.approx(0.005, abs=0.0001) and not field
    assert set(rock) == {"coal", "copper", "tin"} and set(high) == {"coal", "copper", "tin", "iron"} and set(share(ONE, True, 9500)) == ORE


def test_beside_a_lake_is_a_few_quads_and_no_more():
    lake = np.zeros((20, 20), dtype=np.bool_)
    assert not plants._beside(lake).any()
    lake[10, 10] = True
    near = plants._beside(lake)
    assert near[10, 10 + plants.SHORE] and near[10 - plants.SHORE, 10] and not near[10, 11 + plants.SHORE] and not near[0, 0]


def test_somebody_who_dives_can_gather_and_come_up_again():
    """Down to the bed of the sea, a coral and a copper, and up, on one breath."""
    from world_base.tests.test_things import give, put, quiet
    from world_base.world import needs, things
    from world_base.world.crafts import gather
    from world_base.world.life import POINT
    table = Table()
    who, _ = table.sit()
    quiet(table, who)
    give(table, who, (things.gear(things.PICK, 1), 1))
    x, y = (int(at) >> 12 for at in HOME)
    dice = np.random.default_rng(3)
    x, y = x + dice.integers(-1_000_000, 1_000_000, 60_000), y + dice.integers(-1_000_000, 1_000_000, 60_000)
    height = terrain.grow(SEED, x, y, wet=False).height
    near = {}
    for n in np.flatnonzero((height < -10 * M) & (height > -16 * M)).tolist():
        near = {KINDS[plant.kind].name: plant for plant in plot(SEED, int(x[n]) >> 5, int(y[n]) >> 5).values() if -18 * M < plant.z < -8 * M}
        if {"coral", "copper"} <= near.keys():
            break
    for name, gives in (("coral", things.BONE), ("copper", things.COPPER_ORE)):
        plant = near[name]
        quiet(table, who)
        put(table, who, plant.x, plant.y, AFLOAT)
        table.pass_time(who, ticks=20 * TICKS)  # to breathe
        assert who.life.breath == needs.FULL_OF
        blows = 0
        for _ in range(40 * TICKS):
            table.pass_time(who, ticks=1, wish=(0, 0, -UNIT, False, False, False, False))
            blows += gather(who, *plant.name)
            if plant.name in who.ground.taken:
                break
        assert blows and plant.name in who.ground.taken and things.count(who.life.bag, gives)
        assert who.life.breath > 25 * POINT  # with ten seconds left, and it takes six to the top
        for _ in range(10 * TICKS):
            table.pass_time(who, ticks=1, wish=(0, 0, UNIT, True, False, False, False))
        assert who.body.z > AFLOAT - M // 2 and who.life.vigour == who.life.most_vigour
    assert not who.link.refused
