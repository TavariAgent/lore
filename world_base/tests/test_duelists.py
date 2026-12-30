"""Skeletons that fence: see duelists.py."""

import math

import pytest

from test_fiends import STILL, live, quiet, same_life, table_with
from world_base.view import console, poses
from world_base.world import admin, arms, duelists, elites, fiends, things, wards
from world_base.world.actions import counter, hold_back, swing
from world_base.world.blade import LOOK
from world_base.world.combat import FISTS, Event
from world_base.world.creatures import BEATS, Glimpse, Mood
from world_base.world.herds import WOLF
from world_base.world.duelists import RANKS, STYLES, UP, built
from world_base.world.energy import FORCE
from world_base.world.life import POINT, asks
from world_base.world.monsters import fencer
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.wire import pack, unpack

SKELETON = 2
SWORDSMAN, GREATSWORD, ROGUE, ARCHER, ADEPT, BRAWLER, HAMMER = range(7)


@pytest.fixture(autouse=True)
def calm(monkeypatch):
    monkeypatch.setattr(fiends, "gather", lambda *_: None)


def look(yaw, pitch=0.0):
    flat = math.cos(pitch)
    return round(math.sin(yaw) * flat * LOOK), round(math.cos(yaw) * flat * LOOK), round(math.sin(pitch) * LOOK)


def ring(style=SWORDSMAN, rating=5, far=6, seed=1, lag=0.0):
    """Somebody, and one to fence with to their north."""
    table = table_with(seed=seed, lag=lag)
    me, _ = table.sit()
    quiet(table, me)
    wild = table.server.wild
    c = wild.add(SKELETON, me.body.x, me.body.y + far * M, me.body.z)
    duelists.ready(c, built(style, rating, seed))
    c.until = 10 ** 9
    return table, me, c


def tough(table, me, level=60):
    for who in (me, table.guest(me.link).person):
        who.life.health = asks("health", level) * POINT
        who.life.vigour = who.life.most_vigour


def test_the_same_numbers_are_the_same_fighter():
    assert built(SWORDSMAN, 8, 5) == built(SWORDSMAN, 8, 5) != built(SWORDSMAN, 8, 6)
    for style, each in enumerate(STYLES):
        for rating in range(1, len(RANKS) + 1):
            build = built(style, rating, 3)
            f = duelists.alive(build)
            assert all(map(things.real, build.things)) and f.life.held == each.held and f.style == each
            assert len(f.life.worn) == RANKS[rating - 1].pieces and (things.best(f.life, things.SHIELD) >= 0) == each.shield
            assert f.life.level("attacking") == RANKS[rating - 1].level


@pytest.mark.parametrize("style", range(len(STYLES)))
def test_ratings_go_from_weak_to_strong(style):
    table = table_with()
    does, takes = [], []
    for rating in range(1, len(RANKS) + 1):
        c = table.server.wild.add(SKELETON, 0, 0, 0)
        duelists.ready(c, built(style, rating, 3))
        does.append(duelists.harms(c))
        takes.append(c.most)
    assert takes == sorted(set(takes)) and does[0] < does[4] < does[9] and does[9] > 5 * does[0]
    for a, b in zip(RANKS, RANKS[1:], strict=False):
        assert a.windup > b.windup and a.pause >= b.pause and a.every > b.every and a.guards < b.guards and a.force < b.force and a.row <= b.row


def test_it_strikes_by_the_rules_of_a_player():
    table = table_with()
    c = table.server.wild.add(SKELETON, 0, 0, 0)
    duelists.ready(c, built(SWORDSMAN, 6, 1))
    me, _ = table.sit()
    me.life.survival, me.life.held, me.life.bag, me.life.worn = 1, 0, c.fights.life.bag, c.fights.life.worn
    me.life.attacking = asks("attacking", RANKS[5].level) * POINT
    assert duelists.harms(c) == arms.swung(me.life, RANKS[5].force)[1] * STYLES[SWORDSMAN].does // 100
    weaker = duelists.harms(c)
    c.lamed = BEATS
    assert duelists.harms(c) < weaker


def test_a_shield_covers_the_front_costs_stamina_and_breaks():
    table, me, c = ring(rating=4)
    c.heading, f = math.pi, c.fights  # it looks south, at me
    front, back = (c.x, c.y - 2 * M), (c.x, c.y + 2 * M)
    bare = duelists.takes(c, 20 * POINT, FORCE, *front)
    assert 0 < bare < 20 * POINT and not f.fended
    f.guard, had = 99, f.life.stamina
    assert duelists.takes(c, 20 * POINT, FORCE, *front) < bare // 3 and f.fended and f.life.stamina < had
    assert duelists.takes(c, 20 * POINT, FORCE, *back) == bare and not f.fended
    c.mood = Mood.LUNGE
    assert duelists.takes(c, 20 * POINT, FORCE, *front) == bare and duelists.kit(c)[4] == duelists.DOWN
    c.mood = Mood.HUNT
    for _ in range(60):
        duelists.takes(c, 20 * POINT, FORCE, *front)
    assert f.life.winded and not f.guard and duelists.kit(c)[4] == duelists.SPENT


def test_a_blow_on_a_shield_breaks_no_bones():
    table, me, c = ring(rating=4)
    wild, c.heading = table.server.wild, math.pi
    live(table, me, ticks=8)
    c.heading, c.fights.guard, c.mood = math.pi, 99, Mood.HUNT
    number = next(iter(table.server.guests))
    for guarded in (True, False):
        c.fights.guard = 99 * guarded
        c.health = c.most
        wild.hurt(c.number, c.most // 2, number, True, (0, M))
        wild.shake(c.number, c.most // 2, (0, M), 500, 50, 80)
        assert (c.lamed == 0) == guarded and any(c.drift)


@pytest.mark.parametrize("away", [False, True])
def test_a_step_back_is_enough(away):
    table, me, c = ring(rating=2, far=3)
    tough(table, me)
    landed = dodged = 0
    for _ in range(14 * 64):
        due = [t for t in me.threats.values() if t.arm and 0 <= t.at - me.tick <= 24]
        table.pass_time(me, ticks=1, wish=(0, -1024, 0, False, False, False, False) if away and due else STILL)
        if me.tick % 4 == 0:
            table.server.live()
        landed += sum(felt.what == Event.HURT for felt in me.felt)
        dodged += sum(felt.what == Event.DODGED for felt in me.felt)
        me.felt.clear()
    assert me.link.refused == 0 and (dodged >= 2 and landed == 0 if away else landed >= 2)


@pytest.mark.parametrize("lag", [0.0, 0.12])
@pytest.mark.parametrize("style", range(len(STYLES)))
def test_a_duel_is_the_same_on_both_sides(style, lag):
    table, me, c = ring(style, 7, lag=lag)
    tough(table, me)
    felt = set()
    for k in range(14 * 64):
        table.pass_time(me, ticks=1, wish=(0, 0, 0, False, False, False, k // 300 % 2 == 1))
        if k % 4 == 0:
            table.server.live()
        if any(0 <= t.at - me.tick < 8 for t in me.threats.values()) and k % 3 == 0:
            counter(me)
        felt |= {each.what for each in me.felt}
    assert felt & {Event.HURT, Event.BLOCKED, Event.COUNTERED} and me.link.refused == 0 and me.life.cornered == 0 and same_life(table, me)


@pytest.mark.parametrize("rating, raises", [(1, False), (10, True)])
def test_the_good_ones_see_a_blow_coming(rating, raises):
    seen = 0
    for seed in range(6):
        table, me, c = ring(rating=rating, far=3, seed=seed)
        tough(table, me)
        c.fights.rest = 99
        live(table, me, ticks=16)
        assert hold_back(me, *look(-0.6))
        for _ in range(8):
            live(table, me, ticks=8)
            if any(g.kit and g.kit[4] == UP for g in me.sights[me.link.beat]):
                seen += 1
                break
    assert (seen >= 3) if raises else seen == 0


def test_blows_come_about_every_four_fifths_of_a_second_and_faster_from_the_good_ones():
    gaps = {}
    for rating in (1, 5, 10):
        table, me, c = ring(rating=rating, far=3)
        tough(table, me, 400)
        ats = set()
        for _ in range(12 * 8):
            live(table, me, ticks=8)
            ats |= {t.at for t in me.threats.values() if t.arm}
        ats = sorted(ats)
        gaps[rating] = sorted(b - a for a, b in zip(ats, ats[1:], strict=False))
    usual = {rating: each[len(each) // 2] for rating, each in gaps.items()}
    assert usual[1] >= usual[5] > usual[10] and 45 <= usual[5] <= 58 and len(gaps[1]) >= 7 and len(gaps[10]) >= 11


def test_it_steps_after_whoever_gives_way():
    table, me, c = ring(rating=6, far=3)
    tough(table, me, 400)
    began, ats = me.body.y, set()
    for k in range(10 * 64):  # a step back every other second
        table.pass_time(me, ticks=1, wish=(0, -600, 0, False, False, False, False) if k // 32 % 3 == 0 else STILL)
        if k % 4 == 0:
            table.server.live()
        ats |= {(t.at, t.y) for t in me.threats.values() if t.arm}
    assert began - me.body.y > 5 * M and len(ats) >= 7 and len({y for _, y in ats}) >= 5 and me.link.refused == 0


def test_an_archer_keeps_away_and_what_it_shoots_flies():
    table, me, c = ring(ARCHER, 8, far=6)
    tough(table, me)
    flew = 0
    for _ in range(12 * 8):
        live(table, me, ticks=8)
        flew += any(by == -c.number for by, *_ in table.server.wild.flames_near(me.body))
    assert flew and me.life.vigour < me.life.most_vigour and c.health == c.most and me.link.refused == 0
    assert math.hypot(c.x - me.body.x, c.y - me.body.y) > 7 * M  # it began at 6, and is between 7.5 and 10 by then, whatever the dice


def test_a_stray_arrow_starts_no_quarrel_between_friends():
    table, me, archer = ring(ARCHER, 4, far=9)
    tough(table, me)
    wild = table.server.wild
    friend = wild.add(SKELETON, me.body.x, me.body.y + 5 * M, me.body.z)
    duelists.ready(friend, built(SWORDSMAN, 4, 1))
    friend.until = 10 ** 9
    wild.hurt(friend.number, 5 * POINT, biter=archer.number)
    assert friend.health < friend.most and not friend.foe
    came = 0
    for _ in range(12 * 8):
        live(table, me, ticks=8)
        came += any(t.arm for t in me.threats.values())
    assert came and not friend.foe and not archer.foe and me.link.refused == 0
    wolf = wild.add(WOLF, friend.x, friend.y + M, friend.z)
    wild.hurt(friend.number, POINT, biter=wolf.number)
    assert friend.foe == wolf.number  # that one is another matter


def test_one_with_a_name_has_what_goes_with_it():
    wild = table_with().server.wild
    one = fiends.name(wild, SKELETON, 0, 0, 0, elites.ELITE, 14)
    c = fiends.wake(wild, one)
    assert c.fights.build == duelists.named(one.named, 14) and c.fights.build.rating == 5 and c.harm < 300
    assert duelists.fits(0) == 1 and duelists.fits(1000) == 10 and 50 < duelists.skilled(1000) < 1000


def test_an_archer_remembers_whom_it_felled():
    table, me, c = ring(ARCHER, 9, far=9)
    wild = table.server.wild
    one = next(each for each in (elites.Elite(1, SKELETON, n, elites.ELITE, 20, 2 * M, c.x, c.y, c.z) for n in range(99)) if things.family_of(duelists.named(each.named, 20).things[0]) == things.BOW)
    wild.creatures.clear()
    wild.elites[1] = one
    fiends.wake(wild, one).until = 10 ** 9
    for who in (me, table.guest(me.link).person):
        who.life.vigour = POINT
    for _ in range(12 * 8):
        live(table, me, ticks=8)
    assert me.life.falls == 1 and one.falls == 1 and one.level == 21 and me.link.refused == 0


def test_whoever_fell_gets_up_with_what_was_on_them():
    table = table_with()
    me, _ = table.sit()
    quiet(table, me)
    sword, coat, rags = things.gear(things.SWORD, 4), things.gear(things.COAT, 3), things.gear(things.COAT, 0)
    body = wards.heap((things.WOOD, 5, rags, 1, coat, 1, sword, 1), me.body.x + 2 * M, me.body.y, me.body.z, 5, 77, look=1).now
    build = duelists.fallen(body)
    assert set(build.things) == {sword, coat} and duelists.alive(build).life.held == things.SWORD
    bare = wards.heap((things.WOOD, 5), me.body.x, me.body.y, me.body.z, 6, 77, look=1).now
    assert duelists.fallen(bare) is None
    wild = table.server.wild
    assert "Nobody" in fiends.order_duel(wild, me.body, -1, 1) and not wild.creatures
    table.server._ground.works.put(body.number, body)
    assert not fiends.order_duel(wild, me.body, -1, 1)
    c, = wild.creatures.values()
    assert c.fights.build == build and body.bag  # they still lie there: it is only for practice
    better = wards.heap((things.gear(things.SWORD, 5), 1, *(part for each in things.ARMOUR for part in (things.gear(each, 5), 1))), 0, 0, 0, 7, 77, look=1).now
    assert duelists.fallen(better).rating > build.rating


def test_an_admin_can_ask_for_one():
    def find(_):
        return None
    word = console.COMMANDS["duel"].means
    assert word(["rogue", "7"], find) == [(admin.DUEL, ROGUE, 7, 0)] and word(["frost", "adept", "2"], find) == [(admin.DUEL, ADEPT, 2, 0)]
    assert word(["fallen"], find) == [(admin.DUEL, -1, 1, 0)] and word(["4"], find)[0][2] == 4
    with pytest.raises(console.Wrong):
        word(["rogue", "11"], find)
    table = table_with()
    me, _ = table.sit()
    quiet(table, me)
    assert not admin.order(me, admin.DUEL, len(STYLES), 7, 0) and admin.order(me, admin.DUEL, ROGUE, 7, 0)
    live(table, me, ticks=32)
    c, = table.server.wild.creatures.values()
    assert c.fights.build.rating == 7 and c.fights.style.name == "rogue" and me.link.refused == 0


def test_it_can_be_seen():
    table, me, c = ring(GREATSWORD, 9)
    live(table, me, ticks=16)
    seen, = me.sights[me.link.beat]
    assert seen.kit == duelists.kit(c) and seen.kit[:4] == (things.GREATSWORD, 4, -1, 9)
    assert unpack(pack(seen), {Glimpse}) == seen
    for held in (*(each.held for each in STYLES), FISTS):
        names = {part.name for part in fencer(False, 0, held, 3, 2, (things.gear(things.BOOTS, 3),)).parts}
        assert {"shin_left", "boot_left", "sword", "head"} <= names
    # Held back for as long as it is told, through as the blow lands, and then home.
    assert poses.fences(3, 40, 30) is None and poses.fences(3, 20, 30)[2] == 1.0
    before, after = poses.fences(3, 10, 30), poses.fences(3, 0, 30)
    assert before[:2] != after[:2] and poses.fences(3, -40, 30) is None


def test_a_player_can_beat_one():
    table, me, c = ring(rating=1, far=3)
    tough(table, me)
    for k in range(20 * 64):
        table.pass_time(me, ticks=1, wish=STILL)
        if k % 4 == 0:
            table.server.live()
        if c.mood == Mood.DOWN:
            break
        yaw = math.atan2(c.x - me.body.x, c.y - me.body.y)
        if me.life.cocked < 0 and me.tick >= me.ready:
            hold_back(me, *look(yaw - 0.6))
        elif me.life.cocked >= 0 and me.tick - me.life.cocked > 18:
            swing(me, me.link.beat, *look(yaw + 0.6, -0.2))
    assert c.mood == Mood.DOWN and me.link.refused == 0
    live(table, me, ticks=80)
    assert me.life.laid == 1
