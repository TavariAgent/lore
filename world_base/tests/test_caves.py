"""Caves are in mountains and ravine edges above the sea, and nowhere else."""

import numpy as np
import pytest

from world_base.world import field as fields
from world_base.world import terrain
from world_base.world.actions import LOOK, blast, walk
from world_base.world.biomes import find_home
from world_base.world.body import TICKS, UNIT, Body
from world_base.world.caves import BED, EDGE, FOOT, GRAIN, LATTICE, PATCH, Caves
from world_base.world.confirm import Server, enter
from world_base.world.ground import Ground
from world_base.world.noise import ONE
from world_base.world.ring import QUAD_BITS, STEPS_PER_M as M
from world_base.world.runner import InlineRunner

SEED = 2026
HOME = find_home(SEED)
LAND = Ground(SEED)
CAVES = LAND.field.caves
MOUTH = CAVES.nearest_mouth(*HOME)
WIDE = LATTICE * PATCH


def some_patches(kind, count=6):
    dice = np.random.default_rng(5)
    x, y = ((at >> QUAD_BITS) + dice.integers(-300_000, 300_000, 60_000) for at in HOME)
    land = terrain.grow(SEED, x, y, wet=False)
    at = np.flatnonzero(getattr(land, kind) > ONE * 9 // 10)[:count]
    return [(int(x[k]) // WIDE, int(y[k]) // WIDE) for k in at]


@pytest.mark.parametrize("kind", ["mountain", "ravine"])
def test_nowhere_else(kind):
    seen = 0
    for spot in some_patches(kind):
        patch = CAVES.patch(*spot)
        if patch is None:
            continue
        seen += len(patch.x)
        assert (patch.z - patch.radius > 0).all()  # above the sea
        x, y = ((at + (GRAIN << QUAD_BITS - 1)) // (GRAIN << QUAD_BITS) * GRAIN for at in (patch.x, patch.y))
        land = terrain.grow(SEED, x, y, wet=False)
        fine = (land.mountain > ONE // 2) | (patch.z > land.height)  # a mouth steps out into the air
        rest = np.flatnonzero(~fine)
        if len(rest):  # then a ravine's bed must be in reach
            off = np.arange(-EDGE, EDGE + 1) * GRAIN
            dx, dy = (a.ravel() for a in np.meshgrid(off, off))
            for part in np.array_split(rest, len(rest) // 500 + 1):
                around_it = terrain.grow(SEED, x[part][:, None] + dx, y[part][:, None] + dy, wet=False)
                bed = around_it.ravine > BED
                assert bed.any(axis=1).all()
                foot = (abs(dx) <= FOOT * GRAIN) & (abs(dy) <= FOOT * GRAIN)
                assert (~bed[:, foot]).any(axis=1).all()  # and this must not be out on it
    assert seen > 1000


def test_home_has_none():
    column = HOME[0] >> 14, HOME[1] >> 14
    assert not CAVES.column(column) and not LAND.broken(*HOME)


def test_everyone_has_the_same_caves():
    column = MOUTH[0] >> 14, MOUTH[1] >> 14
    assert CAVES.column(column) and CAVES.column(column) == Caves(SEED).column(column)
    assert CAVES.column(column) != Caves(SEED + 1).column(column)


def way_in():
    """The balls from the mouth to its room, nearest first."""
    patch = next(p for dx in (0, -1, 1) for dy in (0, -1, 1)
                 if (p := CAVES.patch((MOUTH[0] >> QUAD_BITS) // WIDE + dx, (MOUTH[1] >> QUAD_BITS) // WIDE + dy))
                 and any((p.mouths == MOUTH).all(axis=1)))
    end = int(np.flatnonzero((patch.x == MOUTH[0]) & (patch.y == MOUTH[1]) & (patch.z == MOUTH[2]))[0])
    return [(int(patch.x[k]), int(patch.y[k]), int(patch.z[k])) for k in range(end, end - 64, -1)]


def test_a_player_walks_in_and_the_server_agrees():
    now = [0.0]
    server = Server(LAND.twin(), lambda: now[0], dev=True)
    x, y, _ = MOUTH
    me, link = enter(server, Body(x, y, LAND.height(x, y), grounded=True), LAND.twin(), 0.05, lambda: now[0])
    path = way_in()
    for x, y, _ in [*path[4::4], path[-1]]:
        for _ in range(3 * TICKS):
            dx, dy = x - me.body.x, y - me.body.y
            far = max(1, int(np.hypot(dx, dy)))
            if far < M:
                break
            now[0] += 1 / TICKS
            walk(me, dx * UNIT // far, dy * UNIT // far, 0, False, False, False, False)
            assert link.listen()
    room = path[-1]
    assert np.hypot(me.body.x - room[0], me.body.y - room[1]) < 4 * M
    assert me.body.z < me.ground.height(me.body.x, me.body.y) - 5 * M  # under the hill
    assert blast(me, 10**8, 0, LOOK, 0)  # and may dig on from there
    for _ in range(TICKS):
        now[0] += 1 / TICKS
        walk(me, 0, 0, 0, False, False, False, False)
        assert link.listen()
    assert len(server.news) == 1 and not server.guests[link.number].flags


def test_caves_are_drawn_near_a_player_and_let_go(monkeypatch):
    near = [(i, j) for i, j in fields._OUTWARD if i * i + j * j <= 9]
    monkeypatch.setattr(fields, "_OUTWARD", near)
    monkeypatch.setattr(fields, "_EXPLORE", 3)
    ground, drawn = LAND.twin(), {}
    ground.field._walls = InlineRunner()

    def visit(x, y):
        for _ in range(8):
            ground.field.explore(x, y)
            for strike in ground.field.pump():
                assert not strike.dug
                drawn.update((c.column, c) for c in strike.cutouts)

    visit(*MOUTH[:2])
    held = {column for column, cut in drawn.items() if len(cut.vertices)}
    assert held and any(drawn[column].opened for column in held)
    for step in range(1, 4):
        visit(MOUTH[0] + step * 2000 * M, MOUTH[1])
    assert all(not len(drawn[column].vertices) and not drawn[column].opened for column in held)
    visit(*MOUTH[:2])
    assert held == {column for column, cut in drawn.items() if len(cut.vertices)}
