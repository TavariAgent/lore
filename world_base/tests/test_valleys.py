"""One place for everybody to begin: by a lake, in a valley that mountains close in."""

import math

import numpy as np
import pytest

from world_base import service
from world_base.settings import FILE, FOLDERS, change, folder_of
from world_base.tests.test_open import running
from world_base.world import lots, ruins, terrain, valleys
from world_base.world.body import Body
from world_base.world.confirm import Server, Welcome, enter
from world_base.world.ground import Ground
from world_base.world.net import visit
from world_base.world.planet import face_of
from world_base.world.ring import QUAD_BITS
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.starts import SHIPPED, SIX, _file, rings, starts
from world_base.world.wire import pack, unpack

SEED = 2026
VALLEY = valleys.valley(SEED)
X, Y = VALLEY.x >> QUAD_BITS, VALLEY.y >> QUAD_BITS
LAND = Ground(SEED)


def _lake():
    """The one it lies by."""
    from world_base.world import rivers
    near = valleys._lakes(SEED, [(SEED, 0, X // rivers.COUNTRY, Y // rivers.COUNTRY)])
    return min(near, key=lambda each: math.dist((each.x, each.y), (X, Y)) - each.wide)


def test_the_one_that_comes_with_the_game_is_of_this_land():
    """If this fails the land has changed: run python -m world_base.view.chart, and commit what it writes."""
    assert _file(SEED, SHIPPED, valleys.KIND, valleys.RULE).exists()
    assert valleys.find(SEED) == VALLEY and VALLEY.rings == rings(SEED, VALLEY.x, VALLEY.y)


def test_mountains_stand_all_round_it_and_there_is_no_way_out():
    lake = _lake()
    assert valleys._wall(SEED, lake) > 8000 and valleys.way_out(SEED, lake) > 8000
    for turn in np.linspace(0, math.tau, 16, endpoint=False):
        far = np.linspace(0, 60_000, 400)
        x, y = (X + np.sin(turn) * far).astype(np.int64), (Y + np.cos(turn) * far).astype(np.int64)
        land = terrain.grow(SEED, x, y, 16)
        assert np.maximum(land.height, land.water).max() > 5000 * M  # a river's canyon too ends somewhere at a wall


def test_a_valley_with_a_gap_is_not_closed(monkeypatch):
    """The same land, with a cut through the mountains to the edge of what is looked at."""
    grown = valleys.grow

    def cut(seed, x, y, stride=1, wet=True):
        land = grown(seed, x, y, stride, wet)
        land.height[(y > lake.y) & (abs(x - lake.x) < 300)] = (lake.level + 50) * M
        return land
    lake = _lake()
    monkeypatch.setattr(valleys, "grow", cut)
    assert valleys.way_out(SEED, lake) == 50


def test_the_door_is_dry_and_near_the_lake():
    assert face_of(VALLEY.x) == 0 and LAND.biome(VALLEY.x, VALLEY.y) in ("Forest", "Grassland")
    assert LAND.height(VALLEY.x, VALLEY.y) > 4 * M > LAND.water(VALLEY.x, VALLEY.y) - LAND.height(VALLEY.x, VALLEY.y)
    assert ruins.site(SEED, VALLEY.x, VALLEY.y) is None
    wet = [(dx, dy) for dx in range(-200, 201, 10) for dy in range(-200, 201, 10) if LAND.water(VALLEY.x + dx * M, VALLEY.y + dy * M) > LAND.height(VALLEY.x + dx * M, VALLEY.y + dy * M)]
    assert wet and min(max(map(abs, each)) for each in wet) > 50
    around = [LAND.height(VALLEY.x + dx * M, VALLEY.y + dy * M) for dx in range(-40, 41, 10) for dy in range(-40, 41, 10)]
    assert max(around) - min(around) < 4 * M


def test_the_six_are_as_they_were():
    every = valleys.places(SEED)
    assert every[:SIX] == starts(SEED) and every[SIX:] == (VALLEY,) and len({each.name for each in every}) == SIX + 1


def test_a_land_without_one_begins_where_it_always_did(monkeypatch, tmp_path):
    monkeypatch.setattr(valleys, "find", lambda _: None)
    monkeypatch.setattr(valleys, "starts", lambda *_: starts(SEED))
    assert valleys.valley(99, tmp_path) == starts(SEED)[0]
    monkeypatch.setattr(valleys, "find", lambda _: 1 / 0)  # and nobody looks again
    assert valleys.valley(99, tmp_path) == starts(SEED)[0]


def test_no_tree_hides_the_lake():
    land = LAND.twin()
    trees = [each for each in land.plants_near(VALLEY.x, VALLEY.y, 300 * M) if each.is_tree]
    small = [each for each in land.plants_near(VALLEY.x, VALLEY.y, 300 * M) if not each.is_tree]
    inside = [each for each in trees if max(abs(each.x - VALLEY.x), abs(each.y - VALLEY.y)) < lots.CLEARING]
    assert len(inside) > 100
    land.lots.cleared = ((VALLEY.x, VALLEY.y),)
    now = land.plants_near(VALLEY.x, VALLEY.y, 300 * M)
    assert {each.name for each in trees} - {each.name for each in now} == {each.name for each in inside}
    assert {each.name for each in small} <= {each.name for each in now}
    assert all(land.meddled(each) for each in inside)


def test_homes_reach_twice_as_far():
    at = (VALLEY.x, VALLEY.y)
    land = LAND.twin()
    server = Server(land, homes=(at,), rings=valleys.RINGS)
    far = at[0] + (lots.RINGS + 3) * lots.SIDE, at[1]
    assert land.lots.kept(*far) and not land.lots.kept(at[0] + (valleys.RINGS + 1) * lots.SIDE, at[1])
    assert len(lots.squares(valleys.RINGS)) == 1080 and lots.squares(valleys.RINGS)[: len(lots.SQUARES)] == lots.SQUARES
    theirs = LAND.twin()
    who, _ = enter(server, Body(*at, land.height(*at)), theirs)
    assert theirs.lots.rings == valleys.RINGS and theirs.lots.kept(*far)
    home = land.lots.of(who.mark)
    assert home and max(abs(home.x - at[0]), abs(home.y - at[1])) < 6 * lots.SIDE


def test_there_is_room_for_more_than_the_live_server_holds():
    land = LAND.twin()
    land.lots.starts, land.lots.rings = ((VALLEY.x, VALLEY.y),), valleys.RINGS
    some = lots.squares(valleys.RINGS)[::9]
    assert sum(lots.spot(land, 0, *each) is not None for each in some) * 9 > 400


@pytest.mark.parametrize("homes", [False, True])
def test_everybody_begins_there_whatever_they_chose(homes):
    """In the clearing, or each at the door of a home of their own round it."""
    host, end = running(valley=True, homes=homes)
    try:
        assert host.server.haven == ((VALLEY.x, VALLEY.y),)
        for n, place in enumerate((0, 3, 6)):
            land = LAND.twin()
            who, link = visit(f"127.0.0.1:{host.port}", f"Ann {'abc'[n]}", bytes([n + 1]) * 32, land, place=place)
            assert max(abs(who.body.x - VALLEY.x), abs(who.body.y - VALLEY.y)) < (6 * lots.SIDE if homes else 20 * M)
            assert (land.lots.of(who.mark) is not None) == homes
            assert land.lots.cleared == land.commons == host.server.haven and (not homes or land.lots.rings == valleys.RINGS)
            assert valleys.told(SEED, None, land.commons) == (VALLEY,)
    finally:
        end()


def test_what_a_server_says_when_one_comes_in_goes_over_the_line():
    server = Server(LAND.twin(), homes=((VALLEY.x, VALLEY.y),), rings=valleys.RINGS)
    server._ground.lots.cleared = ((VALLEY.x, VALLEY.y),)
    welcome = server.join("Joe", Body(VALLEY.x, VALLEY.y, LAND.height(VALLEY.x, VALLEY.y)))
    there = unpack(pack(welcome))
    assert isinstance(there, Welcome) and there.rings == valleys.RINGS and there.cleared == ((VALLEY.x, VALLEY.y),)


def test_it_is_a_world_of_its_own(tmp_path, monkeypatch):
    """Switched on for a server that people have played on, it leaves their world alone."""
    assert len(set(FOLDERS)) == 4 and folder_of(False, False) == "hosted" and folder_of(True, False) == "hosted-survival"
    monkeypatch.setattr(service, "SAVES", tmp_path)
    assert service.folder(["--survival"]).name == "hosted-survival" and service.folder(["--survival", "--valley"]).name == "hosted-survival-valley"
    change(tmp_path / FILE, {"valley": True})
    assert service.folder([]).name == "hosted-valley"
    (tmp_path / "hosted-valley").mkdir()
    (tmp_path / "hosted-valley" / "alive").touch()
    assert service.running() == tmp_path / "hosted-valley"


def test_it_is_the_seventh_place_in_a_world_of_ones_own():
    from world_base.view import front
    page = front.Front.__new__(front.Front)
    page._place, page._places, page._maps, page._drawing = 6, valleys.places(SEED), {6: (), 0: ()}, -1
    page._typed, page._sorry, page._at, page._sure = {"name": "Joe", "address": "", "password": ""}, "", "", ""

    class Board:
        def fresh(self):
            pass
    page._board = Board()
    page._asking = front.Choice()
    said = [entry.text for entry in page._starts()[1].entries if entry.do]
    assert any(VALLEY.name in each for each in said)
    page._where(front.Choice(join="?"))  # a server has its own say in this
    assert page._place == 0 and not any(VALLEY.name in entry.text for entry in page._starts()[1].entries)
