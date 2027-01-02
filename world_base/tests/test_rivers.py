"""Rivers: everybody finds the same ones, they run downhill and end somewhere, and they carry whoever is in them."""

import io

import numpy as np
import pytest

from world_base.world import kernels, rides, rivers, terrain, waters
from world_base.world.body import AFLOAT, TICKS, Body, Intent, advance
from world_base.world.ground import Ground
from world_base.world.ring import FACE_QUADS, FACE_STEPS, QUAD_BITS
from world_base.world.rivers import BIN, COUNTRY, M, MARGIN, STEP

SEED, NAME = 2026, (2026, 0, 15, 20)
LEFT, BELOW = 15 * COUNTRY, 20 * COUNTRY


@pytest.fixture(scope="module")
def rows():
    return rivers.country(*NAME).rows


@pytest.fixture(scope="module")
def ground():
    return Ground(SEED)


def middle(row):
    """In the middle of a piece, in quads."""
    x, y = rivers._back(SEED, (row[:1] + row[2:3]) / 2, (row[1:2] + row[3:4]) / 2)
    return int(x[0]), int(y[0])


def a_river(rows, flow, low=100 * M, high=3000 * M):
    runs = rows[(rows[:, 14] == 0) & (rows[:, 7] > low) & (rows[:, 6] < high) & (rows[:, 6] - rows[:, 7] < 20 * M)]
    return runs[abs(runs[:, 10] - flow).argmin()]


def patch(x, y, stride, side=40):
    return np.meshgrid(x + np.arange(side) * stride, y + np.arange(side) * stride, indexing="ij")


def test_whoever_finds_them_finds_the_same(rows, tmp_path, monkeypatch):
    again = rivers.found(*NAME)
    assert len(rows) > 1000 and np.array_equal(again.rows, rows)
    monkeypatch.setattr(rivers, "FOLDER", [tmp_path])
    rivers._keep(NAME, again)
    kept = rivers._read(NAME)
    assert np.array_equal(kept.rows, rows) and np.array_equal(kept.begins, again.begins) and np.array_equal(kept.which, again.which)
    file = rivers._file(NAME)
    file.write_bytes(file.read_bytes()[:999])
    assert rivers._read(NAME) is None  # a broken one is found anew


def test_water_only_runs_down(rows):
    assert (rows[:, 7] <= rows[:, 6]).all() and (rows[:, 6:8] >= 0).all()
    assert (rows[:, 4:6] > 0).all() and (rows[:, 8:10] > 0).all()
    runs = rows[rows[:, 14] == 0]
    ends = {(round(x, 3), round(y, 3)): level for x, y, level in runs[:, [0, 1, 6]].tolist()}
    follows = [(level, ends[place]) for x, y, level in runs[:, [2, 3, 7]].tolist() if (place := (round(x, 3), round(y, 3))) in ends]
    assert len(follows) > 0.95 * len(runs) and all(below <= above + 1 for above, below in follows)


def test_none_comes_near_the_border_of_its_country(rows):
    """So whoever asks for a place needs one country, and there is no seam between two."""
    far = rows[:, 4:6].max(axis=1) * 1.5 + rows[:, 13] + rivers.BENDS[1]
    for at, edge in ((0, LEFT), (1, BELOW)):
        low, high = rows[:, [at, at + 2]].min(axis=1) - far, rows[:, [at, at + 2]].max(axis=1) + far
        assert low.min() > edge and high.max() < edge + COUNTRY
    assert MARGIN * STEP > 1.5 * BIN


@pytest.mark.parametrize("stride", (1, 16, 48, 240))
def test_the_compiled_way_carves_the_same(rows, stride, monkeypatch):
    lake = rows[rows[:, 14] == 1][0]
    pool = rows[rows[:, 14] == 0.5][0]
    for row in (a_river(rows, 4000), a_river(rows, 100_000), rows[(rows[:, 6] - rows[:, 7]).argmax()], lake, pool):
        x, y = middle(row)
        if row[14]:
            x += int(row[4])  # its shore
        at = patch(x - 20 * stride, y - 20 * stride, stride)
        one = terrain.grow(SEED, *at, stride)
        monkeypatch.setattr(kernels, "on", [False])
        other = terrain.grow(SEED, *at, stride)
        monkeypatch.undo()
        for name in ("height", "humidity", "mountain", "ravine", "water", "cold"):
            assert np.array_equal(getattr(one, name), getattr(other, name)), name


def test_a_river_is_wet_green_and_lies_in_its_valley(rows):
    for flow in (3000, 30_000):
        row = a_river(rows, flow)
        x, y = middle(row)
        land = terrain.grow(SEED, *patch(x - 1, y - 1, 1, 3))
        assert (land.water > land.height + M).all() and (land.water % 2 == 1).all() and (land.mountain == 0).all() and (land.humidity >= rivers.GREEN).all()
        assert row[7] - 2 <= land.water[1, 1] <= row[6] + 2


def test_a_lake_is_still_and_deep(rows):
    for row in rows[rows[:, 14] == 1]:
        x, y = middle(row)
        land = terrain.grow(SEED, *patch(x, y, 1, 2))
        assert (land.water % 2 == 0).all() and (land.water - land.height > 100 * M).all()


def test_it_carries_whoever_swims_and_every_boat(rows, ground):
    row = a_river(rows, 60_000)
    x, y = (each << QUAD_BITS for each in middle(row))
    way = np.array([row[2] - row[0], row[3] - row[1]]) / np.hypot(row[2] - row[0], row[3] - row[1])
    east, north = ground.current(x, y)
    assert M < np.hypot(east, north) <= 6 * M and (way @ (east, north)) > 0.99 * np.hypot(east, north)
    body = Body(x, y, ground.water(x, y) + AFLOAT, grounded=True)
    for _ in range(5 * TICKS):
        advance(body, Intent(), ground)
    gone = np.array([body.x - x, body.y - y])
    assert way @ gone > 4 * M and abs(body.z - ground.water(body.x, body.y) - AFLOAT) <= M // 8
    assert ground.runs(x, y) and not ground.frozen(x, y) and rides.afloat(ground, x, y)


def test_on_land_and_in_lakes_nothing_pulls(rows, ground):
    row = a_river(rows, 30_000)
    x, y = middle(row)
    assert ground.current(x + 3000 << QUAD_BITS, y << QUAD_BITS) == (0, 0) or ground.runs(x + 3000 << QUAD_BITS, y << QUAD_BITS)
    x, y = middle(rows[rows[:, 14] == 1][0])
    assert ground.current(x << QUAD_BITS, y << QUAD_BITS) == (0, 0)


def test_a_small_lake_gives_way(rows):
    """Or its water would hang over the valley."""
    for row in rows[rows[:, 14] == 0][:: 2500]:
        x, y = middle(row)
        for lake in terrain.lakes_near(SEED, x, y, 3000):
            assert not rivers.beside(SEED, 0, lake.x, lake.y, lake.reach)


def test_who_is_near_a_border_needs_both_sides():
    at = LEFT + 100 << QUAD_BITS, BELOW + COUNTRY // 2 << QUAD_BITS
    assert set(waters.near(SEED, at)) == {(SEED, 0, 14, 20), (SEED, 0, 15, 20)}
    over = waters.near(SEED, (FACE_STEPS - M, FACE_STEPS // 2))  # the edge of the face
    assert {face for _, face, _, _ in over} == {0, terrain_face_east()}
    assert all(0 <= i <= FACE_QUADS // COUNTRY and 0 <= j <= FACE_QUADS // COUNTRY for _, _, i, j in over)


def terrain_face_east():
    from world_base.world.planet import JOINS
    return JOINS[0, 0][0]


def test_a_browser_gets_what_the_server_has_and_nothing_else(rows):
    name = rivers.called(NAME)
    handed = waters.handed(SEED, name)
    assert np.array_equal(rivers._rows(NAME, io.BytesIO(handed)).rows, rows)
    for other in ("../" + name, name + "x", name.replace("2026", "7"), name.replace("_15_", "_3_"), "0" * 12 + name[12:], ""):
        assert waters.handed(SEED, other) is None
    from world_base.world.web import Question, Site
    site = Site()
    site.rivers = lambda file, plays: waters.handed(SEED, file, plays)
    assert site.tell(Question("GET", "/rivers/" + name, {}), {}).startswith(b"HTTP/1.1 200")
    assert site.tell(Question("GET", "/rivers/nothing", {}), {}).startswith(b"HTTP/1.1 404")


def test_it_looks_for_rivers_only_for_somebody_who_plays(monkeypatch):
    from world_base.world.web import Question, Site
    sought = []
    monkeypatch.setattr(waters, "_seek", sought.append)
    site = Site()
    site.rivers = lambda file, plays: waters.handed(SEED, file, plays)
    far = Question("GET", "/rivers/" + rivers.called((SEED, 3, 7, 9)), {})
    assert site.tell(far, {}).startswith(b"HTTP/1.1 404") and not sought
    assert site.tell(far, {}, True).startswith(b"HTTP/1.1 202") and sought == [(SEED, 3, 7, 9)]
    for none in ((SEED, 6, 7, 9), (SEED, 3, 99, 9)):  # there is no such place
        assert site.tell(Question("GET", "/rivers/" + rivers.called(none), {}), {}, True).startswith(b"HTTP/1.1 404")
    monkeypatch.setattr(waters, "_WAITING", {(SEED, 3, 1, n) for n in range(waters.MOST_SOUGHT)})
    assert site.tell(far, {}, True).startswith(b"HTTP/1.1 404") and len(sought) == 1


def test_what_is_ahead_is_found_to_one_side():
    told = []
    waters.prepare([NAME], lambda *how: told.append(how))
    assert not told  # it was there
    waters.ahead(SEED, LEFT + COUNTRY // 2 << QUAD_BITS, BELOW + COUNTRY // 2 << QUAD_BITS)
    assert NAME not in waters._WAITING
