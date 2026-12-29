"""What you did is still there tomorrow."""

import pytest

from world_base.tests.test_confirm import DOWN, HOME, LAND, holes
from world_base.world import store as stores
from world_base.world.actions import blast, dig, walk
from world_base.world.body import TICKS, UNIT, Body
from world_base.world.cells import Removal
from world_base.world.confirm import Server, enter
from world_base.world.field import Field
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.runner import InlineRunner
from world_base.world.store import Store

SEED = 2026


def play(folder, name="player", ground=None):
    now = [0.0]
    server = Server(LAND.twin(), lambda: now[0], Store(SEED, folder), dev=True)
    body = Body(*HOME, LAND.height(*HOME), grounded=True)
    me, link = enter(server, body, ground or LAND.twin(), 0.0, lambda: now[0], name)

    def spend(ticks, *wish):
        for _ in range(ticks):
            now[0] += 1 / TICKS
            assert walk(me, *(wish or (0, 0, 0, False, False, False, False))) and link.listen()

    return server, me, link, spend


def test_you_wake_where_you_slept_among_your_own_holes(tmp_path):
    server, me, _, spend = play(tmp_path)
    assert blast(me, 10**9, *DOWN)
    spend(3 * TICKS, UNIT, 0, 0, False, False, False, False)
    assert dig(me, *DOWN)
    spend(TICKS)
    place, world = (me.body.x, me.body.y, me.body.z), holes(me.ground)
    server.close()

    server, me, link, spend = play(tmp_path)
    assert (me.body.x, me.body.y, me.body.z) == place != HOME
    assert holes(me.ground) == holes(server._ground) == world and len(server.news) == 2
    spend(TICKS)  # and play goes on from there
    assert dig(me, *DOWN)
    spend(TICKS)
    assert link.refused == 0 and len(server.news) == 3
    server.close()

    _, stranger, *_ = play(tmp_path, "stranger")
    assert (stranger.body.x, stranger.body.y) == HOME and len(stranger.ground.field._removals) > 0


def test_what_was_refused_is_never_kept(tmp_path):
    server, me, link, _ = play(tmp_path)
    me.carve(Removal(*HOME, me.body.z, 30 * M))
    walk(me, 0, 0, 0, False, False, False, False)
    link.send()
    assert not link.listen()
    server.close()
    assert Store(SEED, tmp_path).holes() == []


def test_a_crash_loses_no_confirmed_hole(tmp_path):
    _, me, link, _ = play(tmp_path)
    dig(me, *DOWN)
    link.send()
    assert link.listen()  # and now the plug is pulled: nobody calls close
    assert len(Store(SEED, tmp_path).holes()) == 1


def test_new_land_begins_a_new_file(tmp_path, monkeypatch):
    first = Store(SEED, tmp_path)
    first.dig("me", [Removal(1, 2, 3, 4)])
    first.close()
    monkeypatch.setattr(stores, "GENERATOR_VERSION", stores.GENERATOR_VERSION + 1)
    assert Store(SEED, tmp_path).holes() == []
    monkeypatch.undo()
    assert Store(SEED, tmp_path).holes() == [Removal(1, 2, 3, 4)]


def test_saved_holes_are_drawn_when_you_come_near():
    ball = Removal(*HOME, LAND.height(*HOME), 5 * M)
    fresh, loaded = Field(SEED, InlineRunner()), Field(SEED, InlineRunner())
    fresh.remove(ball)
    want = {c.column: c for c in fresh.pump()[0].cutouts if len(c.vertices)}
    loaded.load([ball])
    assert loaded.pump() == []

    def visit(x, y):
        got = {}
        for _ in range(60):
            loaded.explore(x, y)
            got |= {c.column: c for strike in loaded.pump() for c in strike.cutouts if len(c.vertices)}
        return got

    assert not visit(HOME[0] + 3000 * M, HOME[1])
    got = visit(HOME[0] + 700 * M, HOME[1])
    assert got.keys() == want.keys()
    for column, cutout in want.items():
        assert got[column].vertices == pytest.approx(cutout.vertices) and got[column].opened == cutout.opened


def test_a_world_of_0_3_6_goes_on_with_its_people_and_pieces(tmp_path):
    import random
    import sqlite3
    from contextlib import closing
    from pathlib import Path

    from world_base.world import elites, things
    from world_base.world.creatures import Wild
    from world_base.world.life import POINT
    from world_base.world.works import PIECES
    written = (Path(__file__).parent / "world_0_3_6.sql").read_text(encoding="utf-8")
    (tmp_path / "seal.key").write_bytes(bytes.fromhex(written.partition("\n")[0].rpartition(" ")[2]))
    where = stores._file(SEED, tmp_path)
    with closing(sqlite3.connect(where)) as old:
        old.executescript(written)
        assert old.execute("PRAGMA user_version").fetchone() == (1,)

    store = Store(SEED, tmp_path)
    server = Server(LAND.twin(), lambda: 0.0, store, dev=True, survival=True)
    server.wild = Wild(server._ground, random.Random(1))
    works = server._ground.works.all
    assert [PIECES[work.kind].name for work in sorted(works.values(), key=lambda work: work.x)] == ["floor", "wall", "door", "roof", "chest", "campfire", "cauldron"]
    assert next(work.bag for work in works.values() if work.bag) == (things.IRON, 5) and len(server.news) == 1
    assert [(one.level, one.rank) for one in store.elites()] == [(7, elites.BOSS)] and server.age >= 19_000
    me, link = enter(server, Body(*HOME, 0), LAND.twin(), 0.0, lambda: 0.0, "Ada")
    life, coat = me.life, things.gear(things.COAT, 1)
    assert not store.broken and things.count(life.bag, things.FIBRE) == 40 and things.count(life.bag, things.GREENS) == 3 and life.worn == (coat,)
    assert (life.countered, life.defending, life.falls, life.fed // POINT) == (4, 900 * POINT, 2, 60) and life.held == things.SWORD
    assert (life.bleeding, life.sprain, life.numb) == (0, 0, 0)
    assert walk(me, 0, 0, 0, False, False, False, False) and link.listen() and not link.refused
    life.bleeding = server.guests[link.number].person.life.bleeding = 33  # and what is new is written down, too
    server.close()
    again = Store(SEED, tmp_path)
    assert again._db.execute("PRAGMA user_version").fetchone() == (2,) and again.find("Ada")[1].bleeding == 33 and len(again.works()) == 7


def test_what_was_poured_before_there_was_a_word_for_it(tmp_path):
    import json

    from world_base.world.works import BY_NAME, Work
    store = Store(2026, tmp_path)
    old = {"number": 7, "kind": BY_NAME["stone block"], "x": 1, "y": 2, "z": 3, "turn": 0, "owner": 9, "bag": [], "stands": True,
           "locked": False, "open": False, "hurt": -1}
    with store._db:
        store._db.execute("INSERT INTO works VALUES (7, ?)", (json.dumps(old),))
    assert store.works() == [Work(7, BY_NAME["stone block"], 1, 2, 3, 0, 9, (), True, poured=True)]
