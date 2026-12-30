"""How many come at night, and who sees to it that there are not too many: see nights.py."""

import pytest

from test_fiends import HOME, LAND, live, put, table_with
from world_base.view.poses import fences
from world_base.world import duelists, elites, fiends, heavens, herds, nights
from world_base.world.creatures import KINDS, SEEN, Mood, far_from
from world_base.world.life import POINT
from world_base.world.nights import BAT, CROWDED, FIRST, GHOUL, HELPED, MORE, MOST, SKELETON, Host
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store


def dusk(table, late=0.70):
    table.server._turn_to(table.server.since + heavens.until(table.server.age, *HOME, late))


def nightly(wild):
    return [c for c in wild.creatures.values() if KINDS[c.kind].nightly]


def through(table, me, seconds):
    """That long, for somebody who only stands there and can't fall. Who came?"""
    seen, most = {}, 0
    for _ in range(seconds // 2):
        live(table, me, ticks=128)
        put(table, me, *HOME)
        for who in (me, table.guest(me.link).person):
            who.life.vigour = who.life.most_vigour
        seen |= {c.number: c.kind for c in nightly(table.server.wild)}
        most = max(most, len(nightly(table.server.wild)))
    return list(seen.values()), most


# The count.


def test_a_new_home_has_a_couple_of_packs_and_one_more_each_night():
    grew = []
    for i in range(200):
        host = Host((i, 3))
        counts = [host.dusk(LAND, night, 0) or len(host.packs) for night in range(5)]
        grew.append(counts[:4])
    assert grew == [[FIRST, 3, 4, 5]] * 200
    host = Host((1, 3))
    host.dusk(LAND, 8, 0)
    assert host.dusk(LAND, 8, 0) == "" and len(host.packs) == FIRST  # once a night
    assert host.dusk(LAND, 500, 0) == "" and len(host.packs) == FIRST + 1  # and nights that nobody was there for don't count


def test_there_are_more_where_the_land_is_hard_but_never_without_end():
    after = {hard: [] for hard in (0, 11)}
    for hard, each in after.items():
        for i in range(100):
            host = Host((i, 5))
            most = 0
            for night in range(40):
                host.dusk(LAND, night, hard)
                most = max(most, len(host.packs))
                if night == 2:
                    each.append(len(host.packs))
            assert most <= MOST + hard // 3
    assert sum(after[0]) < sum(after[11])


def test_whoever_fells_them_keeps_the_land_quiet():
    host = Host((4, 4))
    for night in range(30):
        host.dusk(LAND, night, 0)
        assert len(host.packs) == FIRST
        host.packs.clear()


def test_wardens_clear_them_when_there_are_too_many():
    heard = []
    for i in range(60):
        host = Host((i, 9))
        for night in range(20):
            before, words = len(host.packs), host.dusk(LAND, night, 0)
            assert (words == HELPED) == (len(host.packs) < before) and (words != HELPED or len(host.packs) == FIRST and before >= CROWDED)
            assert (words == MORE) == (before < CROWDED <= len(host.packs))
            heard.append(words)
    assert heard.count(HELPED) > 60 and heard.count(MORE) > 60


def test_a_pack_is_the_same_for_whoever_asks_and_grows_with_the_nights():
    host = Host((2, 2))
    host.dusk(LAND, 3, 0)
    for number in host.packs:
        young = host.pack(LAND, number, 0)
        assert young == host.pack(LAND, number, 0) and young.kind != GHOUL and young.many <= (3 if young.kind == BAT else 1)
    was, host.night = {number: host.pack(LAND, number, 0) for number in host.packs}, 12
    for number, young in was.items():
        old = host.pack(LAND, number, 0)
        assert old.kind == young.kind and old.at == young.at and old.many > young.many
    host.packs = dict.fromkeys(range(3, 400), 12)
    each = [host.pack(LAND, number, 0) for number in host.packs]
    assert {pack.kind for pack in each} == {SKELETON, GHOUL, BAT} and min(pack.at for pack in each) < 0.3 and max(pack.at for pack in each) > 0.6


# In the world.


def test_the_first_night_out_is_a_quiet_one():
    table = table_with()
    me, _ = table.sit()
    dusk(table, 0.82)
    came, most = through(table, me, 6 * 60)
    assert 1 <= len(came) <= 6 and most <= 6 and me.link.refused == 0


def test_by_day_there_are_none_and_those_not_felled_are_still_counted(monkeypatch):
    monkeypatch.setattr(herds, "gather", lambda *_: None)  # or wolves get at them
    monkeypatch.setattr(fiends, "LED", 0)
    table = table_with()
    me, _ = table.sit()
    wild, host = table.server.wild, fiends.host_at(table.server.wild, *HOME)
    night, _ = heavens.nights(table.server.age, *HOME)
    host.night, host.packs = night, {5: night, 6: night}
    came, _ = through(table, me, 60)
    assert came and len({c.comes for c in nightly(wild)}) <= nights.AT_ONCE
    table.server._turn_to(table.server.since + heavens.until(table.server.age, *HOME, 0.5))
    live(table, me, ticks=128)
    assert not nightly(wild) and len(host.packs) == 2


def test_a_pack_that_is_felled_does_not_come_again_and_one_left_behind_does():
    table = table_with()
    me, _ = table.sit()
    wild = table.server.wild
    host = fiends.host_at(wild, *HOME)
    night, _ = heavens.nights(table.server.age, *HOME)
    host.night, host.packs = night, {8: night - 9}  # a large one
    for _ in range(60):
        live(table, me)
        wild.elites.clear()
        host.packs.setdefault(8, night - 9)
        if nightly(wild):
            break
    pack = nightly(wild)
    assert len(pack) >= 2 and {c.comes for c in pack} == {(*host.square, 8)}
    for c in pack[1:]:
        wild.hurt(c.number, 10 ** 9)
    assert 8 in host.packs  # one of them is still up
    del wild.creatures[pack[0].number]
    live(table, me, ticks=256)
    assert not nightly(wild)  # and gives them a while
    wild.rested.clear()
    for _ in range(30):
        live(table, me)
        if nightly(wild):
            break
    for c in nightly(wild):
        wild.hurt(c.number, 10 ** 9)
    assert not host.packs


def test_what_is_out_there_is_written_down(tmp_path):
    store = Store(LAND.seed, tmp_path)
    table = table_with(store=store)
    me, _ = table.sit()
    dusk(table, 0.8)
    live(table, me, ticks=192)
    host = fiends.host_at(table.server.wild, *HOME)
    assert len(host.packs) == FIRST and store.hosts() == {host.square: host}


def test_words_of_it_reach_whoever_is_there():
    table = table_with()
    me, link = table.sit()
    wild, night = table.server.wild, heavens.nights(table.server.age, *HOME)[0]
    host = fiends.host_at(wild, *HOME)
    host.night, host.given, host.packs = night - 1, 9, dict.fromkeys(range(CROWDED - 1), night - 1)
    live(table, me, ticks=192)
    assert MORE in [each.text for each in link.said]


# Wardens.


def warden(table, me, away=6):
    x, y = me.body.x + away * M, me.body.y
    return herds.make(table.server.wild, herds.WARDEN, x, y, LAND.height(x, y))


@pytest.fixture
def calm(monkeypatch):
    monkeypatch.setattr(fiends, "gather", lambda *_: None)
    monkeypatch.setattr(herds, "gather", lambda *_: None)


def test_wardens_fell_what_hunts_people_and_let_people_be(calm):
    table = table_with()
    me, _ = table.sit()
    wild, one = table.server.wild, warden(table, me)
    for i in range(3):
        fiends.make(wild, SKELETON, me.body.x + 20 * M, me.body.y + 4 * i * M, LAND.height(me.body.x + 20 * M, me.body.y + 4 * i * M))
    for _ in range(40):
        live(table, me, ticks=64)
        if not nightly(wild):
            break
    assert not nightly(wild) and one.mood != Mood.DOWN and one.number in wild.creatures and me.link.refused == 0
    assert me.life.laid == 0  # that was not our doing


def test_nothing_a_player_does_hurts_a_warden(calm):
    table = table_with()
    me, _ = table.sit()
    wild, one = table.server.wild, warden(table, me)
    number = me.number
    wild.hurt(one.number, 10 ** 9, by=number)
    wild.mark(one.number, 10 ** 9, True, True, True)
    wild.shake(one.number, 10 ** 9, (0, M), 900, 90, 90)
    live(table, me, ticks=192)
    assert one.health == one.most and not one.burning and me.life.vigour == me.life.most_vigour
    wild.hurt(one.number, 10 ** 9)  # what hunts people can
    assert one.mood == Mood.DOWN and me.life.culled == 0


def test_wardens_come_where_the_nights_are_crowded_and_nowhere_else(monkeypatch):
    monkeypatch.setattr(fiends, "gather", lambda *_: None)
    table = table_with()
    me, _ = table.sit()
    wild = table.server.wild
    wild.age = table.server.age
    host = fiends.host_at(wild, *HOME)
    for packs, some in ((FIRST, False), (CROWDED, True)):
        host.packs = dict.fromkeys(range(packs), 0)
        for _ in range(900):
            herds.gather(wild, me.body)
        there = [c for c in wild.creatures.values() if c.kind == herds.WARDEN]
        assert (2 <= len(there) <= 3 and all(c.fights and c.fights.build.rating >= 5 for c in there)) if some else not there
    seen = next(g for g in wild.near(me.body) if g.kind == herds.WARDEN) if any(far_from(me.body, c) < SEEN for c in there) else None
    assert seen and seen.kit[0] in {duelists.STYLES[which].held for which in herds.ARMS} and KINDS[seen.kind].friend


def test_those_with_a_name_lead_packs_that_were_left_alone():
    table = table_with()
    me, _ = table.sit()
    wild, night = table.server.wild, heavens.nights(table.server.age, *HOME)[0]
    host = fiends.host_at(wild, *HOME)
    host.packs = dict.fromkeys(range(1, 40), 0)
    early = next(number for number in host.packs if host.pack(LAND, number, 0).at < 0.4)
    led = {}
    for age in (0, 9):
        led[age] = 0
        for _ in range(120):
            host = fiends.host_at(wild, *HOME)
            host.night, host.packs = night, {early: night - age}
            wild.creatures.clear()
            wild.elites.clear()
            wild.rested.clear()
            wild.age = table.server.age
            for _ in range(20):
                fiends.gather(wild, table.guest(me.link).person, {})
            led[age] += any(one.rank in (elites.ELITE, elites.BOSS) for one in wild.elites.values()) and not host.packs
    assert led[0] < led[9] and led[9] > 15


def test_a_blow_at_something_else_can_be_drawn():
    assert fences(4, 20, 24) and fences(4, 0, 24) and POINT > 0
