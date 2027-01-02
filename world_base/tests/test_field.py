"""Removals, the cells they leave, the walls around them, and living with the holes."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from world_base.world.biomes import find_home
from world_base.world.body import TICKS, UNIT, Body, Intent, advance
from world_base.world.cells import CELL, CHUNK, CHUNK_BITS, FULL, RAGGED, SIDE, WHOLE, Removal, carve
from world_base.world.edges import wall
from world_base.world.field import Field
from world_base.world.ground import Ground
from world_base.world.impact import ROCK_STRENGTH, SOIL_STRENGTH, crater
from world_base.world.noise import lattice
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.runner import InlineRunner

SEED = 2026
HOME = find_home(SEED)


def strike(ground, *removals):
    for removal in removals:
        ground.field.remove(removal)
    return ground.field.pump()


def open_edges(triangles):
    """Directed edges with no partner. A closed surface has none."""
    seen = Counter()
    for triangle in np.asarray(triangles).tolist():
        corners = [tuple(corner) for corner in triangle]
        seen.update(zip(corners, corners[1:] + corners[:1]))
    return sum(1 for (a, b), n in seen.items() if seen.get((b, a), 0) != n)


@pytest.mark.parametrize("full", [0.05, 0.2, 0.4, 0.6, 0.9])
def test_walls_always_close(full):
    rng = np.random.default_rng(int(full * 100))
    solid = np.zeros((14, 14, 14), dtype=bool)
    solid[2:-2, 2:-2, 2:-2] = rng.random((10, 10, 10)) < full
    triangles = wall(solid, rng.integers(60, CELL // 2 + 1, (13, 13, 13)), CELL)
    assert open_edges(triangles) == 0
    volume = np.einsum("ij,ij->", triangles[:, 0].astype(float), np.cross(triangles[:, 1], triangles[:, 2])) / 6
    assert 0.5 < volume / CELL**3 / solid.sum() < 1.15  # faces look outward, bevels trim, fills add


def test_order_never_matters_and_cells_come_in_sizes():
    rng = np.random.default_rng(3)
    balls = [Removal(*(int(v) for v in rng.integers(0, 16 * M, 3)), int(rng.integers(M, 5 * M))) for _ in range(9)]
    gone, size = carve(SEED, (0, 0, 0), tuple(balls))
    for _ in range(4):
        rng.shuffle(balls)
        again, _ = carve(SEED, (0, 0, 0), tuple(balls))
        assert np.array_equal(gone, again)
    assert {1, 2, 4} <= set(np.unique(size).tolist()) <= set(WHOLE)


def plainly(chunk, removals):
    """What `carve` finds, cell by cell and size by size, with nothing left out. Every hole ever dug hangs on this rule."""
    middle = (np.arange(SIDE, dtype=np.int64) << 9) + CELL // 2
    fill = np.full((SIDE,) * 3, FULL, dtype=np.int64)
    for r in removals:
        x, y, z = (middle + (c << CHUNK_BITS) - at for c, at in zip(chunk, (r.x, r.y, r.z), strict=True))
        beyond = ((x * x)[:, None, None] + (y * y)[:, None] + z * z - r.radius * r.radius) // (2 * r.radius)
        fill = np.minimum(fill, np.clip(FULL // 2 + beyond * FULL // CELL, 0, FULL))
    gone, size = np.zeros((SIDE,) * 3, dtype=bool), np.zeros((SIDE,) * 3, dtype=np.uint8)
    for across, whole in WHOLE.items():
        many = SIDE // across
        average = fill.reshape(many, across, many, across, many, across).mean(axis=(1, 3, 5)).astype(np.int64)
        limit = np.full_like(average, whole)
        if across in (2, 4):
            gx, gy, gz = np.meshgrid(*(np.arange(many) + c * many for c in chunk), indexing="ij")
            limit += ((lattice(SEED, 40 + across, gx, gy * 0x10001 + gz).view(np.int64) & 0xFF) * 2 * RAGGED >> 8) - RAGGED
        for settled, is_gone in ((average >= limit, False), (average <= FULL - limit if across > 1 else average < limit, True)):
            wide = settled.repeat(across, 0).repeat(across, 1).repeat(across, 2) & (size == 0)
            gone[wide], size[wide] = is_gone, across
    return gone, size


def test_cells_come_out_as_the_rule_has_them_to_the_last_one():
    rng = np.random.default_rng(8)
    for n in range(150):
        chunk = tuple(int(at) for at in rng.integers(-60_000, 3_000_000, 3))
        balls = tuple(Removal(*((c << CHUNK_BITS) + int(at) for c, at in zip(chunk, rng.integers(-20 * M, 36 * M, 3), strict=True)), int(np.exp(rng.uniform(5.3, 10.6)))) for _ in range(n % 7))
        for ours, theirs in zip(carve(SEED, chunk, balls), plainly(chunk, balls), strict=True):
            assert ours.dtype == theirs.dtype and np.array_equal(ours, theirs)


def test_digging_on_finds_what_digging_all_at_once_does():
    """A chunk goes on from what it knew last. Whatever was asked before, in whichever order, undone or not, and by however many threads, the answer is the rule's."""
    rng = np.random.default_rng(21)
    chunk = (40, 50, 1)
    balls = [Removal(*((c << CHUNK_BITS) + int(at) for c, at in zip(chunk, rng.integers(-2 * M, 18 * M, 3), strict=True)), int(rng.integers(M // 2, 3 * M))) for _ in range(40)]
    asked = [tuple(balls[:n]) for n in range(41)]  # one after another
    asked += [tuple(balls[:n] + balls[n + 1 :]) for n in (39, 20, 0)]  # one of them undone
    asked += [tuple(balls[: n + 1]) for n in (5, 30, 12)] + [tuple(balls[::-1]), (), tuple(balls[:3])]
    right = {balls: plainly(chunk, balls) for balls in asked}
    rule = carve.__wrapped__  # past what is remembered of whole answers

    def same(balls):
        return all(np.array_equal(ours, theirs) for ours, theirs in zip(rule(SEED, chunk, balls), right[balls], strict=True))

    assert all(same(balls) for balls in asked)
    mixed = [asked[n] for n in rng.integers(0, len(asked), 400)]
    with ThreadPoolExecutor(8) as hands:
        assert all(hands.map(same, mixed))


def test_caves_and_digging_are_one_hole_and_come_apart_again():
    ground = Ground(SEED, InlineRunner())
    field, chunk = ground.field, (40, 50, 1)
    cave, first, second = (Removal(*((c << CHUNK_BITS) + CHUNK // 2 + off for c in chunk), 2 * M) for off in (0, 3 * M, -3 * M))
    field.caves.at = lambda at: (cave,) if at == chunk else ()
    assert field._holes(chunk) == (cave,)
    field.remove(first)
    assert field._holes(chunk) == (cave, first)
    field.remove(second)
    assert field._holes(chunk) == (cave, first, second) and field.gone(second.x, second.y, second.z)
    field.restore(second)
    assert field._holes(chunk) == (cave, first) and not field.gone(second.x, second.y, second.z)
    field.restore(first)
    assert field._holes(chunk) == (cave,) and field.gone(cave.x, cave.y, cave.z)


@pytest.mark.parametrize("radius", [2, 5, 9])
def test_a_hole_yields_what_it_removed_and_only_once(radius):
    ground = Ground(SEED, InlineRunner())
    x, y = HOME
    ball = Removal(x, y, ground.height(x, y) // M * M - 41 * M // 2, radius * M)
    first, again = strike(ground, ball, ball)
    assert first.soil == 0 and first.rock == pytest.approx(4 / 3 * np.pi * radius**3, rel=0.12)
    assert again.soil == again.rock == 0


def test_caves_close_across_columns():
    ground = Ground(SEED, InlineRunner())
    x, y = HOME
    z = ground.height(x, y) - 20 * M
    columns = {}
    for hit in strike(ground, *(Removal(x + i * 4000, y + i * 2500, z, 5000) for i in range(4))):
        assert not any(c.opened for c in hit.cutouts)
        columns |= {c.column: c for c in hit.cutouts}
    points = [np.rint(c.vertices[:, :3] * M).astype(int)
              + [(c.column[0] << CHUNK_BITS) - x, (c.column[1] << CHUNK_BITS) - y, c.base] for c in columns.values()]
    assert open_edges(np.concatenate(points).reshape(-1, 3, 3)) == 0


def test_energy_buys_volume():
    soft = crater(0, 0, 0, 0, SOIL_STRENGTH)
    assert 2 / 3 * np.pi * (soft.radius / M) ** 3 == pytest.approx(1, rel=0.02)
    deep = [crater(0, 0, -50 * M, 50 * M, ROCK_STRENGTH * n).radius for n in (100, 800)]
    assert deep[1] == pytest.approx(2 * deep[0], rel=0.01)  # eight times the energy, twice the size
    assert crater(0, 0, 0, 0, 1000) is None


def test_walker_falls_in_and_stays_out_of_the_walls():
    ground = Ground(SEED, InlineRunner())
    x, y = HOME
    level = ground.height(x, y)
    strike(ground, Removal(x + 12 * M, y, level - 3 * M, 5 * M))
    body = Body(x, y, level, grounded=True)
    for _ in range(12 * TICKS):
        advance(body, Intent(east=UNIT), ground)
        assert not ground.solid(body.x, body.y, body.z + M)
    assert body.grounded and level - 9 * M < body.z < level - 5 * M
    assert x + 8 * M < body.x < x + 17 * M  # the far wall held


def test_walker_goes_through_a_tunnel_under_the_land():
    ground = Ground(SEED, InlineRunner())
    x, y = HOME
    z = ground.height(x, y) - 12 * M
    strike(ground, *(Removal(x + i * 2 * M, y, z, 3 * M) for i in range(12)))
    body = Body(x, y, z)
    for _ in range(4 * TICKS):
        advance(body, Intent(east=UNIT), ground)
    assert body.x > x + 15 * M and body.z < ground.height(body.x, body.y) - 8 * M
    for _ in range(TICKS):
        advance(body, Intent(up=UNIT, fly=True), ground)
    assert body.z < ground.height(body.x, body.y) - 8 * M  # a roof is a roof


def test_untouched_ground_sleeps():
    ground = Ground(SEED, InlineRunner())
    assert not ground.broken(*HOME) and Field(SEED).pump() == []


def test_a_hole_taken_back_leaves_nothing_behind():
    ground = Ground(SEED, InlineRunner())
    x, y = HOME
    keep, undo = Removal(x, y, ground.height(x, y), 4 * M), Removal(x + 3 * M, y, ground.height(x, y), 5 * M)
    (before,) = strike(ground, keep)
    strike(ground, undo)
    ground.field.restore(undo)
    (after,) = ground.field.pump()
    mended = {c.column: c for c in after.cutouts}
    for cutout in before.cutouts:
        if cutout.column in mended:
            assert np.array_equal(cutout.vertices, mended[cutout.column].vertices)
            assert cutout.opened == mended[cutout.column].opened
    assert after.soil == after.rock == 0
    ground.field.restore(keep)
    (empty,) = ground.field.pump()
    assert not any(len(c.vertices) or c.opened for c in empty.cutouts) and not ground.broken(x, y)


def test_the_rim_is_smooth():
    """Every step of a round hole's outline stays close to the circle it stands for."""
    ground = Ground(SEED, InlineRunner())
    x, y = HOME
    radius = 6 * M
    (hit,) = strike(ground, Removal(x, y, ground.height(x, y), radius))
    rim = []
    for c in hit.cutouts:
        v = c.vertices.reshape(-1, 3, 13)
        top = v[v[:, 0, 9] < 0][:, :, :2] * M + [(c.column[0] << CHUNK_BITS) - x, (c.column[1] << CHUNK_BITS) - y]
        rim.append(np.hypot(top[..., 0], top[..., 1]).min(axis=1))
    inner = np.sort(np.concatenate(rim))[:60]
    assert radius * 0.88 < inner[0] and inner[-1] - inner[0] < M // 2
