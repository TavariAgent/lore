"""What grows: the same for everyone, where it should be, and solid."""

import numpy as np
import pytest

from world_base.world.biomes import find_home, nearest
from world_base.world.body import TICKS, UNIT, Body, Intent, advance
from world_base.world.cells import Removal
from world_base.world.ground import Ground
from world_base.world.plants import CELL_BITS, KINDS, PLOT_BITS, plot
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.shapes import SHAPES, Dice, shapes

SEED = 2026
LAND = Ground(SEED)
HOME = find_home(SEED)


def around(name):
    x, y = nearest(SEED, *HOME, name)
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
    trees = {name: [KINDS[p.kind].name for p in around(name) if p.is_tree] for name in ("Forest", "Jungle", "Savanna", "Desert", "Grassland")}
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
    from world_base.view.woods import _STANDS, Woods, _land_under
    from world_base.world.segments import STRIDES, WIDTH_M
    from world_base.world.surface import generate
    woods = Woods.__new__(Woods)
    woods._ground, (hx, hy) = Ground(2026), find_home(2026)
    key = woods._middle = hx >> PLOT_BITS, hy >> PLOT_BITS
    rows, plants = woods._grow(key)[1]
    for level in (1, 2):
        wide = WIDTH_M[level] * M
        step = STRIDES[level] * 4 * M
        for row in rows[:40].tolist():
            sx, sy = row[0] // wide, row[1] // wide
            corners = generate(2026, np.array([[level, sx, sy]])).heights[0]
            a, b = (row[0] - sx * wide) // step + 1, (row[1] - sy * wide) // step + 1
            four = [int(corners[b + q, a + p]) for p, q in ((0, 0), (1, 0), (0, 1), (1, 1))]
            assert min(four) - 1 <= row[_STANDS + level] <= max(four) + 1
    here = {(2, int(rows[0, 0]) // (WIDTH_M[2] * M), int(rows[0, 1]) // (WIDTH_M[2] * M))}
    assert _land_under(rows[:1], here).tolist() == [2] and _land_under(rows[:1], set()).tolist() == [3]
    woods._middle = key[0] + 50, key[1]
    assert woods._grow(key)[1] is None  # left behind: not worked out at all
