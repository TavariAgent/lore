"""The planet closes. Whatever works in the middle of a face works over its edges."""

import math

import numpy as np
import pytest

from world_base.tests.test_field import open_edges
from world_base.world import planet, terrain
from world_base.world.actions import LOOK, blast, walk
from world_base.world.body import TICKS, UNIT, Body, Intent, advance
from world_base.world.cells import CHUNK_BITS, Removal
from world_base.world.confirm import Server, enter
from world_base.world.field import place
from world_base.world.ground import Ground
from world_base.world.planet import JOINS, SIDES, apart, face_of, home, seen_from, turned
from world_base.world.ring import FACE_QUADS, FACE_STEPS as S, QUAD_BITS, STEPS_PER_M as M
from world_base.world.runner import InlineRunner

SEED = 2026
LAND = Ground(SEED)
BORDERS = list(JOINS)
ONCE = [(face, side) for (face, side), (there, _) in JOINS.items() if face < there]  # each edge of the cube


def beside(face, side, in_from_edge, dry=False):
    """A place this far in from one side of a face, on dry land if asked."""
    for along in range(S // 3, 2 * S // 3, 977 * M):
        x, y = {0: (S - in_from_edge, along), 1: (along, S - in_from_edge),
                2: (in_from_edge, along), 3: (along, in_from_edge)}[side]
        x += 2 * S * face
        if not dry or 10 * M < LAND.height(x, y) < 300 * M:
            return x, y
    raise AssertionError("no dry land on this edge")


def test_every_edge_has_two_sides():
    assert len(ONCE) == 12
    for (face, side), (there, turn) in JOINS.items():
        back = turned(-SIDES[side][0], -SIDES[side][1], turn)
        assert JOINS[there, SIDES.index(back)] == (face, -turn % 4)


@pytest.mark.parametrize("size", [S, 1023, 31])
def test_over_an_edge_and_back(size):
    dice = np.random.default_rng(size % 1000)
    for face, a, b, side, far in zip(*(dice.integers(0, n, 3000).tolist() for n in (6, size, size, 4, size // 3))):
        x, y = 2 * size * face + a, b
        assert home(x, y, size) == (x, y, 0)
        out = x + SIDES[side][0] * far, y + SIDES[side][1] * far
        there = home(*out, size)
        assert seen_from(face, *there[:2], size, points=False)[:2] == out
        dx, dy = turned(-SIDES[side][0], -SIDES[side][1], there[2])
        back = home(there[0] + dx * far, there[1] + dy * far, size)
        assert back[:2] == (x, y) and (back[2] + there[2]) % 4 == 0


@pytest.mark.parametrize("way", SIDES)
def test_straight_on_is_home_again(way):
    at, going = (S // 2 + 5, S // 3), way
    for _ in range(4 * 8):
        x, y, turn = home(at[0] + going[0] * S // 8, at[1] + going[1] * S // 8)
        at, going = (x, y), turned(*going, turn)
    assert at == (S // 2 + 5, S // 3) and going == way
    assert planet.AROUND_M == 4 * S // M


@pytest.mark.parametrize("face, side", BORDERS)
def test_two_faces_give_the_same_land_where_they_meet(face, side):
    dice = np.random.default_rng(face * 4 + side)
    along, off = dice.integers(0, FACE_QUADS, 1500), dice.integers(-9000, 9000, 1500)
    off[:300] = 0
    x, y = {0: (FACE_QUADS + off, along), 1: (along, FACE_QUADS + off), 2: (-off, along), 3: (along, -off)}[side]
    x = x + 2 * FACE_QUADS * face
    here, there = terrain.grow(SEED, x, y, wet=False), terrain.grow(SEED, *planet.beyond(x, y, face, side, FACE_QUADS), wet=False)
    for part in ("height", "humidity", "mountain", "ravine"):
        assert np.array_equal(getattr(here, part), getattr(there, part))


def test_corners_lie_under_level_sea():
    dice = np.random.default_rng(4)
    for face in range(6):
        for cx in (0, FACE_QUADS):
            for cy in (0, FACE_QUADS):
                far, turn = 740_000 * np.sqrt(dice.random(500)), dice.random(500) * 2 * np.pi
                x, y = cx + (far * np.cos(turn)).astype(np.int64), cy + (far * np.sin(turn)).astype(np.int64)
                assert (terrain.grow(SEED, x + 2 * FACE_QUADS * face, y).height == terrain.BASIN_FLOOR).all()


@pytest.mark.parametrize("face, side", BORDERS)
def test_a_walker_crosses_every_edge_in_a_straight_line(face, side, monkeypatch):
    monkeypatch.setattr(LAND, "barred", lambda *_: None)  # as the crow flies: no trees
    x, y = beside(face, side, 20 * M, dry=True)
    body = Body(x, y, LAND.height(x, y), grounded=True)
    for _ in range(12 * TICKS):
        east, north = turned(*SIDES[side], body.turn)  # what a player holding W sends
        before = LAND.height(body.x, body.y)
        advance(body, Intent(east * UNIT, north * UNIT), LAND)
        assert abs(LAND.height(body.x, body.y) - before) < M // 2 and body.grounded
    assert face_of(body.x) == JOINS[face, side][0]
    dx, dy = apart(x, y, body.x, body.y)
    assert abs(dx - SIDES[side][0] * 60 * M) < 2 * M and abs(dy - SIDES[side][1] * 60 * M) < 2 * M


@pytest.mark.parametrize("face, side", ONCE)
def test_a_hole_over_an_edge_is_one_hole(face, side):
    ground = LAND.twin()
    ground.field._walls = InlineRunner()
    x, y = beside(face, side, M + 77)
    z = min(ground.height(x, y), 0) - 30 * M
    ball = Removal(x, y, z, 6 * M)
    ground.field.remove(ball)

    dice = np.random.default_rng(7)
    for dx, dy, dz in dice.integers(-9 * M, 9 * M, (1500, 3)).tolist():
        far = math.sqrt(dx * dx + dy * dy + dz * dz)
        if abs(far - 6 * M) > M:
            assert ground.field.gone(x + dx, y + dy, z + dz) == (far < 6 * M)

    (hit,) = ground.field.pump()
    assert hit.soil + hit.rock == pytest.approx(4 / 3 * math.pi * 216, rel=0.1)
    assert {face_of(c.column[0], S >> CHUNK_BITS) for c in hit.cutouts} == {face, JOINS[face, side][0]}
    # Bring every column into our own grain, as the renderer does. The walls must close.
    points = []
    for c in hit.cutouts:
        east, north, turn = place(c.column, x, y)
        at = np.rint(c.vertices[:, :3] * M).astype(int)
        a, b = 2 * at[:, 0] - 16 * M, 2 * at[:, 1] - 16 * M
        for _ in range(turn):
            a, b = -b, a
        points.append(np.stack([(a + 16 * M) // 2 + round(east * M), (b + 16 * M) // 2 + round(north * M),
                                at[:, 2] + c.base], axis=-1))
    triangles = np.concatenate(points).reshape(-1, 3, 3)
    assert open_edges(triangles) == 0

    ground.field.restore(ball)
    assert not ground.field._removals and not ground.field._woken
    assert not any(len(c.vertices) for c in ground.field.pump()[0].cutouts)


def test_the_server_agrees_over_an_edge():
    now = [0.0]
    server = Server(LAND.twin(), lambda: now[0], dev=True)
    x, y = beside(1, 1, 15 * M, dry=True)  # north off face 1, where the grain turns
    me, link = enter(server, Body(x, y, LAND.height(x, y), grounded=True), LAND.twin(), 0.05, lambda: now[0])
    for tick in range(10 * TICKS):
        now[0] += 1 / TICKS
        east, north = turned(0, UNIT, me.body.turn)
        walk(me, east, north, 0, False, False, False, False)
        if tick % 100 == 50:
            assert blast(me, 10**8, 0, 0, -LOOK)
        assert link.listen()
    assert me.body.turn == 1 and face_of(me.body.x) == 4
    assert len(server.news) >= 5 and link.refused == 0 and not server.guests[link.number].flags
    assert me.ground.field._removals == server._ground.field._removals


@pytest.mark.parametrize("face, side", BORDERS)
def test_sun_and_compass_do_not_jump_at_an_edge(face, side):
    for along in np.linspace(0.05, 0.95, 19):
        a = int(along * S)
        x, y = {0: (S - 1, a), 1: (a, S - 1), 2: (0, a), 3: (a, 0)}[side]
        x += 2 * S * face
        there_x, there_y, turn = home(x + SIDES[side][0], y + SIDES[side][1])
        here, there = planet.sun_at(x, y), planet.sun_at(there_x, there_y)
        c, s = turned(1, 0, turn)
        assert (c * here[0] - s * here[1], s * here[0] + c * here[1], here[2]) == pytest.approx(there, abs=1e-6)
        change = planet.north_from(there_x, there_y) - planet.north_from(x, y) + turn * math.pi / 2
        assert math.cos(change) == pytest.approx(1, abs=1e-6)


def test_the_map():
    middle = S // 2
    assert planet.latitude_longitude(middle, middle) == pytest.approx((0, 0), abs=1e-6)
    assert planet.latitude_longitude(2 * S + middle, middle) == pytest.approx((0, 90), abs=1e-6)
    assert planet.latitude_longitude(8 * S + middle, middle)[0] == pytest.approx(90, abs=1e-6)
    assert planet.latitude_longitude(10 * S + middle, middle)[0] == pytest.approx(-90, abs=1e-6)
    assert planet.north_from(middle, middle) == pytest.approx(0, abs=1e-6)


def test_land_does_not_depend_on_what_was_asked_with_it():
    """Batches mix places by an edge, by a corner and far from both. Each must answer for itself."""
    dice = np.random.default_rng(11)
    x = np.concatenate([dice.integers(0, 12_000, 400), dice.integers(0, FACE_QUADS, 400), dice.integers(0, 900_000, 400)])
    y = np.concatenate([dice.integers(0, FACE_QUADS, 800), dice.integers(0, 900_000, 400)])
    x += dice.integers(0, 6, 1200) * 2 * FACE_QUADS
    whole = terrain.grow(SEED, x, y, wet=False)
    for part in np.array_split(dice.permutation(1200), 150):
        alone = terrain.grow(SEED, x[part], y[part], wet=False)
        for name in ("height", "humidity", "mountain", "ravine"):
            assert np.array_equal(getattr(whole, name)[part], getattr(alone, name))
