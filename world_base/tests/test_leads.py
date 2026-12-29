"""Blows that are aimed ahead of whoever runs: what they hit, what beats them, and that both sides see it alike."""

import math
import random

import pytest

from world_base.tests.test_confirm import HEATH, LAND
from world_base.tests.test_survival import both, peaceful
from world_base.tests.test_things import put, quiet
from world_base.world import combat, elites, fiends, herds
from world_base.world.actions import counter
from world_base.world.body import TICKS, UNIT
from world_base.world.combat import FASTEST, WARNING, Threat, aim_of
from world_base.world.creatures import BEATS, KINDS, Mood
from world_base.world.life import KEPT, POINT
from world_base.world.planet import apart, home
from world_base.world.ring import FACE_STEPS, STEPS_PER_M as M

NORTH, SOUTH, EAST, STAND = (0, UNIT), (0, -UNIT), (UNIT, 0), (0, 0)
BOSS, ELITE = elites.LEADS[elites.BOSS], elites.LEADS[elites.ELITE]
GHOUL = KINDS[fiends.GHOUL]


def run(way, fast=True):
    return (*way, 0, False, fast, False, False)


def arena(lag=0.0, at=HEATH):
    """Somebody on open grass, who has room to run."""
    table = peaceful()
    table.lag = lag
    who, link = table.sit()
    put(table, who, *at)
    quiet(table, who)
    return table, who, link


def announce(table, who, share, wide=GHOUL.wide, lands=WARNING, at=(0, 11 * M)):
    """A blow like a ghoul's, from so far east and north of where they are now. Whoever sprints is seven metres further on when it leaps."""
    guest = table.guest(who.link)
    body = guest.person.body
    x, y, _ = home(body.x + at[0], body.y + at[1])
    threat = Threat(99, guest.person.tick + lands, x, y, body.z, 5 * POINT, 0, leap=GHOUL.leap, windup=GHOUL.windup, wide=wide, fiend=True, share=share)
    table.server._hand(guest, threat)
    return threat


def meet(table, who, threat, before, after, early=0):
    """Go one way until it leaps, or a little sooner, and then another. Says whether it hit."""
    while who.tick < threat.at - threat.leap - early:
        table.pass_time(who, ticks=1, wish=before)
    while who.tick < threat.at + 1:
        table.pass_time(who, ticks=1, wish=after)
    hit = who.life.hurt == threat.at
    quiet(table, who)
    mine, theirs = both(table, who)
    assert not who.link.refused and mine.life == theirs.life and mine.body == theirs.body
    return hit


def of_a_boss():
    """How wide the blow of a large ghoul is."""
    return GHOUL.wide + (4 * M - GHOUL.size) // 3


@pytest.mark.parametrize("lag", [0.0, 0.1, 0.25])
def test_a_straight_sprint_gets_away_from_a_common_one_and_not_from_a_boss(lag):
    for share, hits in ((0, False), (BOSS - elites.WAVERS, True), (BOSS, True), (BOSS + elites.WAVERS, True)):
        table, who, _ = arena(lag)
        table.pass_time(who, ticks=TICKS, wish=run(NORTH))
        threat = announce(table, who, share, wide=of_a_boss() if share else GHOUL.wide)
        assert meet(table, who, threat, run(NORTH), run(NORTH)) == hits, share


@pytest.mark.parametrize("then", [EAST, SOUTH, STAND, (724, -724)])
@pytest.mark.parametrize("share", [BOSS - elites.WAVERS, BOSS, BOSS + elites.WAVERS])
def test_a_turn_and_a_stop_each_beat_a_boss(share, then):
    table, who, _ = arena()
    table.pass_time(who, ticks=TICKS, wish=run(NORTH))
    assert not meet(table, who, announce(table, who, share, wide=of_a_boss()), run(NORTH), run(then))


def test_a_counter_beats_a_boss_and_gives_it_back():
    table, who, link = arena(0.05)
    table.pass_time(who, ticks=TICKS, wish=run(NORTH))
    threat = announce(table, who, BOSS, wide=of_a_boss())
    while who.tick < threat.at - 6:
        table.pass_time(who, ticks=1, wish=run(NORTH))
    assert counter(who)
    before = who.life.vigour
    table.pass_time(who, ticks=20, wish=run(NORTH))
    quiet(table, who)
    assert who.life.countered == 1 and who.life.vigour == before and not link.refused


def test_running_round_in_a_tight_ring_beats_it_and_a_wide_one_hardly():
    def ring(radius):
        hits = 0
        for start in range(6):
            table, who, _ = arena()
            turn = 9 / radius / TICKS
            def go(ticks):
                for _ in range(ticks):
                    angle = who.tick * turn + start
                    table.pass_time(who, ticks=1, wish=run((round(math.sin(angle) * UNIT), round(math.cos(angle) * UNIT))))
            go(TICKS)
            on = [(who.tick + i) * turn + start for i in range(48)]
            threat = announce(table, who, BOSS, wide=of_a_boss(), at=(round(sum(map(math.sin, on)) * 9 * M / TICKS), round(sum(map(math.cos, on)) * 9 * M / TICKS)))
            go(threat.at + 1 - who.tick)
            hits += who.life.hurt == threat.at
        return hits
    assert ring(2) == 0 and ring(30) >= 5  # once a hump is in the way


def test_whoever_stands_or_has_only_just_come_is_struck_where_they_are():
    for share in (0, BOSS):
        table, who, _ = arena()
        threat = announce(table, who, share, at=(0, 4 * M))
        assert meet(table, who, threat, run(STAND), run(STAND))
        assert aim_of(who.life, threat.at)[1:3] == (who.body.x, who.body.y)


def test_a_jump_from_one_place_to_another_leads_nowhere():
    table, who, _ = arena()
    threat = announce(table, who, BOSS)
    for _ in range(threat.at - threat.leap - 6 - who.tick):
        table.pass_time(who, ticks=1)
    quiet(table, who)
    put(table, who, who.body.x + 8 * M, who.body.y)
    while who.tick < threat.at - threat.leap:
        table.pass_time(who, ticks=1)
    assert aim_of(who.life, threat.at)[1:3] == (who.body.x, who.body.y)
    assert 8 * M * TICKS > FASTEST * 24


def test_it_leads_across_an_edge_of_the_planet():
    y = next(y for y in range(HEATH[1], HEATH[1] + 4000 * M * 64, 97 * M) if LAND.height(FACE_STEPS - M, y) > LAND.water(FACE_STEPS - M, y) + M and abs(
        LAND.height(FACE_STEPS - 12 * M, y) - LAND.height(FACE_STEPS - M, y)) < 3 * M and LAND.barred(FACE_STEPS - M, y, LAND.height(FACE_STEPS - M, y)) is None)
    table, who, link = arena(at=(FACE_STEPS - 14 * M, y))
    guest = table.guest(link)
    threat = announce(table, who, BOSS, at=(8 * M, 0))
    turned = who.body.turn, who.body.x
    while who.tick < threat.at - threat.leap:
        east, north = _ahead(who, turned[0])
        table.pass_time(who, ticks=1, wish=run((east, north)))
    _, x, y, _ = aim_of(who.life, threat.at)
    led = apart(who.body.x, who.body.y, x, y)
    assert who.body.turn != turned[0] or abs(who.body.x - turned[1]) > 5 * M
    assert math.hypot(*led) < 3 * M  # it knows where they went, whatever the ground calls it
    quiet(table, who)
    assert not link.refused and guest.person.life == who.life


def _ahead(who, was):
    """East as it was before the edge."""
    east, north = UNIT, 0
    for _ in range((who.body.turn - was) % 4):
        east, north = -north, east
    return east, north


def test_a_wall_in_between_has_it_aim_at_them_instead(monkeypatch):
    table, who, link = arena()
    table.pass_time(who, ticks=TICKS, wish=run(NORTH))
    threat = announce(table, who, BOSS, at=(3 * M, 27 * M // 4))
    for person in both(table, who):  # rock, but only where they are about to be
        monkeypatch.setattr(person.ground, "solid", lambda x, y, z, person=person: y > person.body.y + M // 3)
    monkeypatch.setattr("world_base.world.body._walk", lambda body, intent, ground: setattr(body, "y", body.y + 9 * M // TICKS))
    while who.tick < threat.at - threat.leap:
        table.pass_time(who, ticks=1, wish=run(NORTH))
    on, x, y, _ = aim_of(who.life, threat.at)
    assert on and (x, y) == (who.body.x, who.body.y)


def test_two_blows_close_together_do_not_share_an_aim():
    table, who, _ = arena()
    table.pass_time(who, ticks=TICKS, wish=run(NORTH))
    boss, common = announce(table, who, BOSS, wide=of_a_boss(), lands=WARNING), announce(table, who, 0, lands=WARNING + 4)
    while who.tick < boss.at - 2:
        table.pass_time(who, ticks=1, wish=run(NORTH))
    first, second = aim_of(who.life, boss.at), aim_of(who.life, common.at)
    assert first[0] == second[0] == 1 and first[2] > second[2] + M
    while who.tick < boss.at:
        table.pass_time(who, ticks=1, wish=run(NORTH))
    assert who.life.hurt == boss.at and aim_of(who.life, common.at)[0] == 1  # the one that is still on its way stays on it
    table.pass_time(who, ticks=4, wish=run(NORTH))
    quiet(table, who)
    assert who.life.hurt == boss.at and not who.link.refused


def test_who_leads_and_how_much():
    dice = random.Random(1)
    many = {rank: [elites.leads(dice, rank) for _ in range(400)] for rank in (0, elites.ELITE, elites.BOSS)}
    assert set(many[0]) == {0}
    for rank in (elites.ELITE, elites.BOSS):
        assert min(many[rank]) == elites.LEADS[rank] - elites.WAVERS and max(many[rank]) == elites.LEADS[rank] + elites.WAVERS < 100
    assert Threat(1, 1, 0, 0, 0, 0, 0).share == 0


def test_common_ones_packs_and_guards_aim_at_where_somebody_is(monkeypatch):
    monkeypatch.setattr(fiends, "gather", lambda *_: None)
    table, who, _ = arena()
    wild, person = table.server.wild, table.guest(who.link).person
    x, y = person.body.x + 2 * M, person.body.y
    found = {}
    for word, c in (("common", fiends.make(wild, fiends.GHOUL, x, y, LAND.height(x, y))), ("wolf", herds.make(wild, herds.WOLF, x, y, LAND.height(x, y))),
                    ("elite", fiends.wake(wild, fiends.name(wild, fiends.GHOUL, x, y, LAND.height(x, y), elites.ELITE, 5))),
                    ("boss", fiends.wake(wild, fiends.name(wild, fiends.GHOUL, x, y, LAND.height(x, y), elites.BOSS, 5)))):
        wild.busy.clear()
        c.until, c.sore, c.grudge = 1 << 60, 99, person.number
        found[word] = next(threat for _ in range(3 * BEATS) if (threat := (herds if word == "wolf" else fiends).live(wild, c, {person.number: person})))[1].share
    assert found["common"] == found["wolf"] == 0 and 40 <= found["elite"] <= 60 and 70 <= found["boss"] <= 90


def test_a_boss_comes_down_where_it_was_aimed(monkeypatch):
    monkeypatch.setattr(fiends, "gather", lambda *_: None)
    table, who, _ = arena()
    wild = table.server.wild
    x, y = who.body.x, who.body.y + 18 * M
    boss = fiends.wake(wild, fiends.name(wild, fiends.GHOUL, x, y, LAND.height(x, y), elites.BOSS, 1))
    boss.until = 1 << 60
    for _ in range(4 * TICKS):
        table.pass_time(who, ticks=1, wish=run(NORTH, fast=False))
        table.server.live()
        if boss.mood == Mood.SPENT:
            break
    _, x, y, _ = aim_of(who.life, boss.lands)
    assert boss.lands == who.life.led and math.hypot(*apart(boss.x, boss.y, x, y)) < boss.size // 2 + M + M // 4


def test_nothing_of_it_is_written_down():
    assert not {"led", "led_x", "led_far", "trod"} & set(KEPT) and {"bleeding", "sprain", "numb"} <= set(KEPT)


def test_whoever_glides_is_led_at_their_height_and_a_fast_ride_not_at_all():
    for speed, height, leads in ((10, 3 * M, True), (30, 3 * M, False), (12, 0, True)):
        _, who, _ = arena()
        body, life = who.body, who.life
        body.z, body.grounded = body.z + height, not height
        back = 16 + who.tick % 8
        life.trod = (body.x, body.y - speed * M * back // TICKS, body.x, body.y, body.x, body.y)
        threat = Threat(99, who.tick + 16, body.x, body.y + 4 * M, body.z, 5 * POINT, 0, leap=16, share=BOSS)
        combat._take_aim(who, threat)
        on, x, y, z = aim_of(life, threat.at)
        assert on and x == body.x and (y == body.y + speed * M * 16 * BOSS // (TICKS * 100) if leads else y == body.y)
        assert z == body.z or not height
