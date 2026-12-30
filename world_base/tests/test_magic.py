"""Bars that never fill by themselves, sitting still, and what fire does."""

import math
import random

import pytest

from world_base.tests import test_combat
from world_base.tests.test_combat import HUMAN, SHELLED, STAND, Meadow, Tame
from world_base.tests.test_confirm import HOME, LAND
from world_base.view.grip import way_of
from world_base.world import skills
from world_base.world.actions import counter, flame_blast, hold_back, sit, swing, wield
from world_base.world.bars import BARS, FOCUS, MANA
from world_base.world.blade import LOOK
from world_base.world.body import EYE, TICKS
from world_base.world.combat import WAND, WARNING, Calm, gone
from world_base.world.creatures import BEAT, BEATS, LARGEST, Mood
from world_base.world.life import POINT, SPECIES, Life, born
from world_base.world.magic import GATHER, LEAST_COST, MOST_COST, MOST_HURT, MOST_WIDE, Burst, Flame, cost, fly, power_for, scorched
from world_base.world.planet import FACES, apart
from world_base.world.ring import FACE_STEPS, STEPS_PER_M as M


@pytest.fixture(autouse=True)
def tame(monkeypatch):
    monkeypatch.setattr(test_combat, "Wild", Tame)


def mage(table, mana=100, **learned):
    """Someone who has sat still long enough, with a wand in hand."""
    me, link = table.sit()
    for who in (me, table.guest(link).person):
        who.life.stillness, who.life.mana = 30 * 64, mana * POINT
        for name, amount in learned.items():
            setattr(who.life, name, amount)
    table.pass_time(me, ticks=8)
    assert wield(me, WAND)
    table.pass_time(me, ticks=24)
    return me, link


def throw(table, me, pitch=-20.0, held=GATHER, yaw=90.0, trail=()):
    look = way_of(math.radians(yaw), math.radians(pitch))
    assert hold_back(me, *look)
    table.pass_time(me, ticks=held)
    return flame_blast(me, *look, 20 * M, *trail)


# Bars.


def test_every_bar_grows_without_end():
    lives = [born(HUMAN, (0, 0, 0)) for _ in range(5)]
    for life, level in zip(lives, (1, 50, 1000, 2000, 4000), strict=True):
        life.stillness = 30 * 64
        life.health = life.endurance = life.wisdom = life.meditation = 20 * level * level * POINT
    for bar in (bar for bar in BARS if not bar.open):
        first, fifty, *far = [bar.most(life) for life in lives]
        assert 0 < first < fifty < far[0] and all(1.6 < b / a < 1.72 for a, b in zip(far, far[1:], strict=False)), bar.name  # never twice as much for twice the level
    assert MANA.most(Life()) == FOCUS.most(Life()) == 0  # they wake together
    assert all(species.mana for species in SPECIES)


def test_sitting_past_rest_wakes_wisdom_and_standing_up_never_does():
    table = Meadow()
    me, link = table.sit()
    table.pass_time(me, ticks=60 * TICKS)
    assert me.life.stillness == 0 and not wield(me, WAND)
    assert sit(me, True, LOOK, 0)
    table.pass_time(me, ticks=30 * TICKS)
    assert not skills.level(me.life, skills.WISDOM)
    table.pass_time(me, ticks=2 * TICKS)
    assert skills.level(me.life, skills.WISDOM) == 1 and MANA.most(me.life) == 100 * POINT
    table.pass_time(me, ticks=20 * TICKS)
    assert 65 * POINT < me.life.mana < 85 * POINT and me.life.wisdom > 10 * POINT and link.refused == 0
    table.pass_time(me, ticks=60 * TICKS)
    learned = me.life.wisdom, me.life.meditation
    assert me.life.mana == MANA.most(me.life)
    table.pass_time(me, ticks=60 * TICKS)
    assert (me.life.wisdom, me.life.meditation) == learned  # sitting for nothing teaches nothing


def test_meditation_teaches_itself():
    def regained(learned):
        table = Meadow()
        me, link = table.sit()
        for who in (me, table.guest(link).person):
            who.life.meditation, who.life.stamina = learned, 0
        assert sit(me, True, LOOK, 0)
        table.pass_time(me, ticks=6 * TICKS)
        assert link.refused == 0
        return me.life.stamina

    assert regained(0) == 50 * POINT and regained(80 * POINT) == pytest.approx(55 * POINT, rel=0.01)  # well fed, or it would be 40


@pytest.mark.parametrize("disturb", ["hurt", "swing", "counter", "block"])
def test_what_gets_you_up(disturb):
    table = Meadow()
    me, link = table.sit()
    table.pass_time(me, ticks=8)
    assert sit(me, True, LOOK, 0)
    table.pass_time(me, ticks=8)
    if disturb == "hurt":
        table.until(me, table.attack(link).at + 1)
    elif disturb == "block":
        table.pass_time(me, ticks=1, wish=test_combat.GUARD)
    else:
        assert counter(me) if disturb == "counter" else hold_back(me, 0, LOOK, 0)
    table.pass_time(me, ticks=16)
    assert not me.life.sitting and link.refused == 0


# The flame.


def test_longer_held_is_stronger_and_never_more_than_there_is_mana_for():
    assert power_for(0, 100 * POINT) == 0 and power_for(GATHER, 100 * POINT) == power_for(999, 100 * POINT) == 256
    assert cost(0) == LEAST_COST and cost(256) == MOST_COST and power_for(50, LEAST_COST - 1) is None
    for mana in range(LEAST_COST, MOST_COST, 7):
        assert cost(power_for(GATHER, mana)) <= mana


def test_a_flame_costs_mana_and_a_wand_cannot_cut():
    table = Meadow(0.05)
    me, link = mage(table, mana=30)
    assert throw(table, me) and me.life.mana == 10 * POINT and me.life.casts == 1
    table.pass_time(me, ticks=TICKS)
    assert not flame_blast(me, 0, LOOK, 0, 20 * M)  # nothing was gathered
    assert throw(table, me) and me.life.mana < POINT
    table.pass_time(me, ticks=TICKS)
    assert not throw(table, me) and not swing(me, link.beat, 0, LOOK, 0)
    assert me.life.magics == pytest.approx(15 * POINT * 1.25, abs=4)
    table.pass_time(me, ticks=TICKS)
    assert link.refused == 0 and wield(me, 0) and not wield(me, 0)


def test_one_blast_takes_a_whole_pack_and_teaches_no_predation():
    table = Meadow(0.05)
    me, link = mage(table)
    table.wild._hunt = lambda c, people: None
    for i in range(6):
        table.wild.add(1, me.body.x + 12 * M + (i % 3) * M, me.body.y + (i // 3) * M, size=M)
    table.pass_time(me, ticks=16)
    level = LAND.height(me.body.x + 12 * M, me.body.y) + M // 2 - me.body.z - EYE
    assert throw(table, me, math.degrees(math.atan2(level, 12 * M)))
    table.pass_time(me, ticks=3 * TICKS)
    assert not [c for c in table.wild.creatures.values() if c.mood != Mood.DOWN]
    assert me.life.burst == me.life.predation == me.life.cuts == 0 and link.refused == 0
    assert len(link.bursts) == 1


def test_fire_shrinks_a_slime_and_goes_on_burning_it():
    wild = Tame(LAND, random.Random(1))
    wild._settle = lambda people: None
    slime = wild.add(1, *HOME, size=LARGEST)
    wild._hunt = lambda c, people: None
    x, y, z = slime.x, slime.y, slime.z + 6 * M
    wild._flames.append(Flame(1, 1, x, y, z, (0, 0, -LOOK), 256, MOST_HURT))
    sizes = []
    for beat in range(4 * BEATS):
        wild.step(beat, {})
        sizes.append(slime.size)
    assert len(wild.creatures) == 1  # still in one piece
    assert sizes == sorted(sizes, reverse=True) and len(set(sizes)) == 6  # the blast, four times burning, and before
    lost = (LARGEST**3 - slime.size**3) / M**3
    assert lost == pytest.approx(48 * 1.5 / 16, abs=0.2) and not slime.burning


def test_a_wall_shelters():
    burst = Burst(0, 0, 50 * M, MOST_WIDE, 256, 1)

    class Room:
        def __init__(self, wall):
            self.solid = lambda x, y, z: wall and M < x < 2 * M

    class Thing:
        x, y, z, size = 3 * M, 0, 50 * M - M // 2, M

    assert 0 < scorched(burst, 1000, Room(False), Thing) < 1000 and scorched(burst, 1000, Room(True), Thing) == 0
    Thing.x = 9 * M
    assert scorched(burst, 1000, Room(False), Thing) == 0


def test_a_flame_flies_straight_over_the_edge_of_the_planet():
    for face in range(FACES):
        x, y, z = 2 * FACE_STEPS * face + FACE_STEPS - 5 * M, FACE_STEPS // 3, 9000 * M
        flame = Flame(1, 1, x, y, z, (LOOK, 0, 0), 0, 0)
        assert fly(flame, LAND, [], 20) is None and fly(flame, LAND, [], 20) is None
        dx, dy = apart(x, y, flame.x, flame.y)
        assert abs(dx - 40 * 28 * M / 64) < M // 2 and abs(dy) < M // 8


def test_it_goes_out_at_the_ground_in_the_sea_and_in_the_end():
    x, y = HOME
    ground = LAND.height(x, y)
    down = fly(Flame(1, 1, x, y, ground + 5 * M, (0, 0, -LOOK), 0, 0), LAND, [], 200)
    assert down and 0 <= down.z - ground < M
    up = Flame(1, 1, x, y, ground + 5 * M, (0, 0, LOOK), 0, 0)
    assert fly(up, LAND, [], 1000) and 60 * M < up.z - ground < 80 * M


@pytest.mark.parametrize("lag", [0.0, 0.1])
def test_a_slime_that_burns_to_nothing_never_lands(lag):
    """Whoever killed it. Its leap was already announced, so its end has to be as well."""
    table = Meadow(lag)
    me, link = table.sit()
    slime = table.wild.add(1, me.body.x + 6 * M, me.body.y, size=M)
    while not me.threats:
        table.pass_time(me, ticks=1)
    assert slime.mood == Mood.LUNGE
    table.wild.hurt(slime.number, 99 * POINT, fire=True)
    (threat,) = me.threats.values()
    table.pass_time(me, ticks=WARNING + 20)
    assert me.life.health == 0 and link.refused == 0 and not me.threats and not me.calms
    me.warn(99, Calm(me.tick + 5, threat.creature))
    assert not gone(me, threat)


@pytest.mark.parametrize("cheat", [
    lambda who: setattr(who.life, "mana", 10**6),
    lambda who: setattr(who.life, "vigour", who.life.vigour + 1),
    lambda who: setattr(who.life, "stillness", 30 * 64),
    lambda who: setattr(who.life, "held", WAND),
])
def test_nobody_fills_their_own_bars(cheat):
    table = Meadow(0.02)
    me, link = table.sit()
    table.pass_time(me, ticks=16)
    cheat(me)
    table.pass_time(me, ticks=64)
    assert link.refused >= 1 and table.guest(link).flags and me.life == table.guest(link).person.life


def test_a_slid_flame_bends_and_still_lands_on_its_mark():
    far, height = 20 * M, 5000 * M

    def path(trail):
        flame = Flame(1, 1, 10**9, 10**9, height, (0, LOOK, 0), 0, 0, far, trail)
        found = []
        while flame.y - 10**9 < far - M // 2:
            assert fly(flame, LAND, [], 1) is None
            found.append(((flame.x - 10**9) / M, (flame.y - 10**9) / M, (flame.z - height) / M))
        return found

    straight, flick = path(()), path(tuple((-LOOK // 2 + LOOK * i // 32, 0) for i in range(16)))
    assert all(abs(x) < 0.01 and abs(z) < 0.01 for x, _, z in straight)
    assert max(x for x, _, _ in flick) > 3 and min(x for x, _, _ in flick) > -0.1  # out to the side it was slid to
    assert abs(flick[-1][0]) < 1.2 and max(abs(z) for _, _, z in flick) < 0.01
    loop = path(tuple((round(LOOK * 0.4 * math.cos(i / 15 * math.tau)), round(LOOK * 0.4 * math.sin(i / 15 * math.tau)))
                      for i in range(16)))
    assert max(z for _, _, z in loop) > 1 and min(z for _, _, z in loop) < -0.5 and abs(loop[-1][0]) < 1.2


def test_a_trail_is_agreed_on_and_nonsense_is_not_flown():
    table = Meadow(0.05)
    me, link = mage(table)
    assert not throw(table, me, trail=(1, 2, 3)) and not throw(table, me, trail=(LOOK * 9, 0)) and not throw(table, me, trail=(0,) * 40)
    look = way_of(math.radians(90), 0.2)
    assert not flame_blast(me, *look, 0) and not flame_blast(me, *look, 10**6)
    assert throw(table, me, trail=(0, 0, 9000, 5000, 20000, 0))
    table.pass_time(me, ticks=2 * TICKS)
    assert link.refused == 0 and len(link.bursts) == 1


def test_others_see_it():
    table = Meadow()
    me, link = mage(table)
    you, yours = table.sit(east=20 * M)
    table.pass_time(me, you, ticks=16)
    assert throw(table, me, pitch=10.0)
    seen = 0
    for _ in range(200):
        table.pass_time(me, you, ticks=1)
        seen += any(by == link.number for by, *_ in yours.flames)
    assert seen > 40 and len(yours.bursts) == len(link.bursts) == 1 and yours.refused == link.refused == 0
    assert SHELLED and STAND and BEAT
