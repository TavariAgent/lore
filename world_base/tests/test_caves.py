"""Caves are in mountains and ravine edges above the sea, and nowhere else."""

import random
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

from world_base.world import caves as module
from world_base.world import field as fields
from world_base.world import fiends, herds, terrain, weather
from world_base.world.actions import LOOK, blast, walk
from world_base.world.biomes import find_home
from world_base.world.body import TICKS, UNIT, Body
from world_base.world.caves import BED, EDGE, FOOT, GRAIN, LATTICE, PATCH, Caves
from world_base.world.confirm import Server, enter
from world_base.world.creatures import Wild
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


class Later:
    """Runs jobs when it is told to, as a pool with a lot to do would."""

    room = 32

    def __init__(self):
        self.jobs, self.done, self.at_work = [], [], False

    def submit(self, job, wanted=None):
        self.jobs.append((job, wanted))

    def drain(self):
        done, self.done = self.done, []
        return done

    def work(self):
        jobs, self.jobs, self.at_work = self.jobs, [], True
        self.done += [job() for job, wanted in jobs if wanted is None or wanted()]
        self.at_work = False


@pytest.fixture
def unseen(monkeypatch):
    """A land where nobody has been, and where only jobs may work out caves."""
    aside = Later()
    caves = Caves(SEED, aside)

    def only_aside(px, py):
        assert aside.at_work, "whoever draws has worked out a patch"
        return Caves._patch(caves, px, py)
    monkeypatch.setattr(caves, "_patch", only_aside)
    return Ground(SEED, Later(), caves), aside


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


@pytest.mark.parametrize("spot", [(3, 5), (0, 0), (MOUTH[0] // (WIDE << QUAD_BITS), MOUTH[1] // (WIDE << QUAD_BITS))])
def test_in_portions_the_land_is_the_same(spot):
    along = np.arange(-60, 200, dtype=np.int64) * GRAIN
    x, y = np.meshgrid(spot[0] * WIDE + along, spot[1] * WIDE + along, indexing="ij")
    for wet in (True, False):
        whole, some = terrain.grow(SEED, x, y, wet=wet), module._land(SEED, x, y, wet=wet)
        for name in ("height", "humidity", "mountain", "ravine", "water", "cold"):
            one, other = getattr(whole, name), getattr(some, name)
            assert one.dtype == other.dtype and np.array_equal(one, other)


def test_a_patch_is_worked_out_once_however_many_ask(monkeypatch):
    made, caves = [], Caves(SEED)

    def slowly(px, py):
        made.append((px, py))
        time.sleep(0.05)
    monkeypatch.setattr(caves, "_patch", slowly)
    threads = [threading.Thread(target=caves.patch, args=(4, 4)) for _ in range(8)]
    for each in threads:
        each.start()
    for each in threads:
        each.join()
    assert made == [(4, 4)]
    for n in range(module._KEPT):
        caves._patches.put((n, 9), None)
    caves.patch(4, 4)
    assert made == [(4, 4)] * 2 and len(caves._patches) == module._KEPT  # it was forgotten, and nothing else came of that


def test_when_one_breaks_the_next_who_asks_tries_again(monkeypatch):
    caves = Caves(SEED)
    monkeypatch.setattr(caves, "_patch", lambda *_: 1 // 0)
    with pytest.raises(ZeroDivisionError):
        caves.patch(4, 4)
    monkeypatch.setattr(caves, "_patch", lambda *_: None)
    assert caves.patch(4, 4) is None


def test_whoever_only_draws_waits_for_a_job_and_then_sees_the_same(unseen):
    ground, aside = unseen
    x, y, z = way_in()[-1]
    assert not ground.known(x, y) and not ground.known(x, y, 100 * M)
    assert ground.seems(x, y, z) == ground.height(x, y)
    ground.field.explore(x, y)
    assert not ground.field._walls.jobs  # no wall is begun that would have to wait for it
    assert 0 < len(aside.jobs) <= module._SOUGHT
    aside.work()
    ground.field.pump()
    assert ground.known(x, y) and ground.seems(x, y, z) == LAND.footing(x, y, z) < ground.height(x, y)
    ground.field.explore(x, y)
    assert ground.field._walls.jobs and ground.field.caves.column((x >> 14, y >> 14)) == CAVES.column((x >> 14, y >> 14))


def test_a_patch_that_nobody_asks_for_any_more_is_not_begun(unseen):
    ground, aside = unseen
    assert not ground.known(*MOUTH[:2])
    for _ in range(module._PATIENCE + 1):
        ground.field.pump()
    aside.work()
    assert not aside.done and not ground.known(*MOUTH[:2]) and aside.jobs  # and may be asked for again


def test_without_anybody_who_draws_the_answer_is_there_at_once():
    ground = Ground(SEED)
    assert ground.known(*MOUTH[:2]) and not len(ground.field.caves._patches)  # it is as good as known
    assert ground.broken(*MOUTH[:2]) and ground.seems(*MOUTH) == ground.footing(*MOUTH)


def test_a_world_of_ones_own_wakes_when_its_caves_are_known(unseen, monkeypatch):
    """There the server lives on the thread that draws. It asks a little later, and gets the whole answer."""
    ground, aside = unseen
    land = ground.twin()
    now = [0.0]
    server = Server(land, lambda: now[0], wild=Wild(land, random.Random(1), scouts=Later()))
    x, y = MOUTH[0] - 60 * M, MOUTH[1]
    me = Body(x, y, ground.height(x, y) + 30 * M)
    people, came = {1: SimpleNamespace(body=me)}, []
    monkeypatch.setattr(fiends, "gather", lambda *_: came.append(1))
    monkeypatch.setattr(herds, "gather", lambda *_: None)
    server.wild._settle(people)
    assert not came and not server.wild._nests and aside.jobs
    aside.work()
    ground.field.pump()
    server.wild._settle(people)
    assert came and server.wild._nests


def test_high_up_nothing_is_overhead_and_no_cave_is_asked_about(unseen):
    ground, _ = unseen
    x, y, _ = MOUTH
    top = ground.height(x, y)
    assert weather.shelter(ground, x, y, top + 101 * M) == 256 == weather.shelter(LAND, x, y, top + 99 * M)
