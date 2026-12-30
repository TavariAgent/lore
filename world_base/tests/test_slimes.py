"""Slimes come apart, hunt in turns, and teach. So do rabbits, in their own way."""

import math
import random

import pytest

from world_base.tests import test_combat
from world_base.tests.test_combat import GUARD, Meadow, Tame, look_at, stab
from world_base.tests.test_confirm import LAND
from world_base.world import creatures, skills
from world_base.world.actions import counter
from world_base.world.body import TICKS, UNIT, Body
from world_base.world.combat import WARNING, Threat, cut, gone
from world_base.world.creatures import BEATS, KINDS, LARGEST, RABBIT, SCRAP, SLIME, SLIME_LEAP, TURNS, Mood
from world_base.world.life import POINT, Life
from world_base.world.nests import CELL, Spot, gather, gloom
from world_base.world.planet import apart
from world_base.world.quests import QUESTS, current
from world_base.world.ring import STEPS_PER_M as M

SWORD_BLOW = 8 * POINT
RUN = (0, UNIT, 0, False, True, False, False)


@pytest.fixture(autouse=True)
def tame(monkeypatch):
    monkeypatch.setattr(test_combat, "Wild", Tame)


def volume(wild):
    return sum((c.size / M) ** 3 for c in wild.creatures.values() if c.mood != Mood.DOWN)


@pytest.mark.parametrize("size", [SCRAP, M // 2, M, 3 * M // 2, 2 * M, LARGEST])
def test_a_slime_comes_apart_until_nothing_is_left(size):
    wild = Tame(LAND, random.Random(2))
    wild.add(1, *test_combat.HOME, size=size)
    blows, before = 0, volume(wild)
    while before:
        blows += 1
        assert blows < 100
        wild.hurt(next(n for n, c in wild.creatures.items() if c.mood != Mood.DOWN), SWORD_BLOW, 1, True)
        now = volume(wild)
        assert now < before  # nothing is ever made of nothing
        before = now
    assert (blows == 1) == (size <= 3 * M // 4)
    assert len(wild._felled) == (blows + 1) // 2 and all(c.by == {1} for c in wild._felled)


def test_a_harder_blow_leaves_more_pieces_and_less_slime():
    def after(points):
        wild = Tame(LAND, random.Random(2))
        wild.hurt(wild.add(1, *test_combat.HOME, size=2 * M).number, points * POINT)
        return len(wild.creatures), volume(wild)

    assert after(8)[0] == 2 and after(8)[1] == pytest.approx(7.5, abs=0.05)
    assert after(30)[0] == 3 and after(60)[0] == 4 and after(60)[1] == pytest.approx(8 - 3.75, abs=0.05)


def test_a_blow_meant_for_a_slime_that_came_apart_finds_a_piece():
    wild = Tame(LAND, random.Random(2))
    first = wild.add(1, *test_combat.HOME, size=2 * M).number
    for count in (2, 3, 4):
        wild.hurt(first, SWORD_BLOW)
        assert len(wild.creatures) == count


@pytest.mark.parametrize("lag", [0.0, 0.1, 0.2])
def test_a_pack_takes_turns_and_nobody_is_ever_refused(lag):
    table = Meadow(lag, seed=4)
    me, link = table.sit()
    table.pass_time(me, ticks=16)
    for i in range(4):
        table.wild.add(1, me.body.x + (15 + 2 * i) * M, me.body.y + 2 * i * M, size=M // 2 + i * M // 4, pack=9)
    landings = set()
    for k in range(30 * TICKS):
        landings |= {t.at for t in me.threats.values()}
        if k % 40 == 0:
            counter(me)
        near = [e for e in me.sights.get(link.beat, ()) if e.mood != Mood.DOWN]
        if near and k % 30 == 0:
            stab(me, link.beat, look_at(me, min(near, key=lambda e: math.hypot(*apart(me.body.x, me.body.y, e.x, e.y)))))
        table.pass_time(me, ticks=1)
    order = sorted(landings)
    assert len(order) > 4 and min(b - a for a, b in zip(order, order[1:])) >= TURNS > SLIME_LEAP
    assert link.refused == 0 and not table.guest(link).flags and me.life.cuts > 1
    assert me.life.cornered == me.life.trapping == 0  # nothing was cornered here


def slime_attack(table, link, size=M):
    guest = table.guest(link)
    body = guest.person.body
    threat = Threat(77, guest.person.tick + WARNING, body.x + 5 * M, body.y, body.z, 10 * POINT, 0,
                    SLIME_LEAP, 44, min((3 * M + size) // 2, 5 * M // 2), soft=True)
    guest.person.warn(1, threat)
    link._who.warn(1, threat)
    return threat


def test_cutting_a_slime_ends_its_leap():
    for struck in (77, 78):
        table = Meadow()
        me, link = table.sit()
        threat = slime_attack(table, link)
        for who in (me, table.guest(link).person):
            cut(who.life, struck)
        assert gone(me, threat) == (struck == 77)
        table.pass_time(me, ticks=WARNING + 8)
        assert (me.life.vigour == me.life.most_vigour) == (struck == 77)


@pytest.mark.parametrize("size", [M // 2, LARGEST])
def test_a_sprint_clears_any_slime_and_a_walk_does_not(size):
    for wish, hit in ((RUN, False), ((0, UNIT, 0, False, False, False, False), True), (GUARD, True)):
        table = Meadow()
        me, link = table.sit()
        table.until(me, slime_attack(table, link, size).at + 1, wish)
        assert (me.life.health > 0) == hit


def test_felling_teaches_what_the_creature_lives_by():
    table = Meadow(0.1)
    me, link = table.sit()
    table.pass_time(me)
    for kind in (0, 1):
        table.wild.hurt(table.wild.add(kind, me.body.x + 30 * M, me.body.y, size=M // 2).number, 99 * POINT, link.number, True)
    table.wild.hurt(table.wild.add(0, me.body.x + 30 * M, me.body.y).number, 99 * POINT)  # not our doing
    table.pass_time(me, ticks=3 * TICKS)
    assert me.life.felled == me.life.burst == 1 and link.refused == 0
    assert me.life.fleeting == RABBIT.lesson * 125 // 100 and me.life.predation == SLIME.lesson * 125 // 100


def test_nobody_teaches_themselves():
    table = Meadow(0.02)
    me, link = table.sit()
    table.pass_time(me, ticks=16)
    me.life.fleeting += 1
    table.pass_time(me, ticks=64)
    assert link.refused == 1 and table.guest(link).flags and me.life.fleeting == 0


def test_skills_sleep_until_their_quest_is_done():
    life = Life(fleeting=100 * POINT, predation=25 * POINT)
    assert not any(skills.level(life, skill) for skill in skills.SKILLS)
    life.countered = 10
    assert skills.level(life, skills.FLEETING) == 3 and skills.level(life, skills.PREDATION) == 0
    assert "Cut Down to Size" not in [quest.name for quest in current(life, 9)]
    life.cuts = 1  # it is offered only to someone who has taken a sword to one
    assert "Cut Down to Size" in [quest.name for quest in current(life, 9)]
    life.cuts, life.burst = 20, 10
    assert skills.level(life, skills.PREDATION) == 2
    assert {quest.gives for quest in QUESTS if quest.gives} == {skill.name for skill in skills.SKILLS}
    assert all(hasattr(life, skill.name) for skill in skills.SKILLS)


def test_fleeting_makes_running_cheaper_and_predation_cuts_deeper():
    def used(learned):
        table = Meadow()
        me, link = table.sit()
        for who in (me, table.guest(link).person):
            who.life.countered, who.life.fleeting = 10 * bool(learned), learned
        table.pass_time(me, ticks=5 * TICKS, wish=RUN)
        assert link.refused == 0
        return (me.life.most_stamina - me.life.stamina) / POINT

    assert used(0) == 12.5 and used(1) == pytest.approx(12.5 * 8 / 9, abs=0.1)
    assert used(80 * POINT) == pytest.approx(12.5 * 8 / 11, abs=0.1)

    def blow(predation):
        table = Meadow()
        me, link = table.sit()
        rabbit = table.wild.add(0, me.body.x + 2 * M, me.body.y)
        table.wild._live = lambda c, people: None
        table.wild.shake = lambda *_: None  # only the cut itself, not what bleeds after it
        for who in (me, table.guest(link).person):
            who.life.cuts, who.life.burst, who.life.predation = 20, 10, predation
        table.pass_time(me, ticks=16)
        assert stab(me, link.beat, look_at(me, me.sights[link.beat][0]))
        table.pass_time(me, ticks=16)
        assert link.refused == 0
        return RABBIT.health - rabbit.health

    assert blow(0) == 6 * POINT * 21 // 20 and blow(80 * POINT) == 6 * POINT * 23 // 20


def test_a_slime_catches_a_rabbit_that_cannot_run():
    wild = Tame(LAND, random.Random(5))
    wild._settle = lambda people: None
    x, y = test_combat.HOME
    rabbit = wild.add(0, x, y)
    slime = wild.add(1, x + 6 * M, y, size=2 * M)
    wild._live = lambda c, people: None
    for beat in range(20 * BEATS):
        assert not wild.step(beat, {})  # and nobody learns from it
    assert rabbit.number not in wild.creatures and slime.number in wild.creatures


def test_only_a_sword_teaches_predation():
    """So a player who never wants it can fell slimes all day, some other way."""
    for sword, learned in ((False, 0), (True, SLIME.lesson * 125 // 100)):
        table = Meadow()
        me, link = table.sit()
        slime = table.wild.add(1, me.body.x + 30 * M, me.body.y, size=M // 2)
        table.wild.hurt(slime.number, 99 * POINT, link.number, sword)
        table.pass_time(me, ticks=2 * TICKS)
        assert me.life.predation == learned and me.life.burst == bool(learned)


# Where they are.


def around(x, y, reach=4, luck=1):
    """Every pack in the nests around a place."""
    dice = random.Random(luck)
    cells = [(x // CELL + i, y // CELL + j) for i in range(-reach, reach + 1) for j in range(-reach, reach + 1)]
    return [pack for cell in cells if (pack := gather(LAND, cell, dice, SCRAP, LARGEST))]


def test_open_grass_has_no_slimes_and_caves_do():
    assert not around(*test_combat.HOME)
    mouth = LAND.field.caves.nearest_mouth(*test_combat.HOME)
    packs = around(mouth[0], mouth[1])
    assert packs and all(2 <= len(pack) <= 5 for pack in packs)
    under = [s for pack in packs for s in pack if LAND.height(s.x, s.y) - s.z > 3 * M]
    assert under
    for spot in under:  # standing in a cave, not in the rock
        assert LAND.footing(spot.x, spot.y, spot.z) == spot.z and SCRAP <= spot.room <= LARGEST
        assert not LAND.solid(spot.x, spot.y, spot.z + M // 4)


def test_shade_and_water_together_make_gloom():
    class Place:
        def __init__(self, humidity, ravine=0, height=60 * M):
            self.climate = lambda x, y: (humidity, 0, ravine)
            self.height = lambda x, y: height
            self.water = lambda x, y: 0
            self.broken = lambda x, y: False
            self.cold = lambda x, y: 0

    dry, forest, jungle = Place(110), Place(165), Place(200)
    assert gloom(dry, 0, 0) == 0 < gloom(forest, 0, 0) < gloom(jungle, 0, 0) < gloom(dry, 0, 0, under=True)
    assert gloom(Place(165, height=10 * M), 0, 0) > gloom(forest, 0, 0)  # a swamp is wetter
    assert gloom(Place(110, ravine=255), 0, 0) > 0 and gloom(Place(200, height=-M), 0, 0) == 0


def test_a_nest_waits_empties_and_fills_again(monkeypatch):
    x, y = test_combat.HOME
    spot = Spot(x + 100 * M, y, LAND.height(x + 100 * M, y), 1.0, M)
    monkeypatch.setattr(creatures, "gather", lambda ground, cell, *_: [spot] * 3 if cell == (spot.x // CELL, spot.y // CELL) else [])
    wild = Tame(LAND.twin(), random.Random(1))
    body = Body(x, y, LAND.height(x, y))
    slimes = lambda: [c for c in wild.creatures.values() if c.kind == 1]
    for _ in range(12):
        wild._wake_nests(body)
    assert len(slimes()) == 3 and all(c.size == M for c in slimes())

    class Someone:
        pass

    far, near = Someone(), Someone()
    far.body, near.body = Body(x - 900 * M, y, body.z), body
    wild._settle({1: far})
    assert not slimes()  # out of sight, out of memory, but still there
    wild._wake_nests(body)
    assert len(slimes()) == 3
    for each in slimes():
        del wild.creatures[each.number]
    for _ in range(12):
        wild._wake_nests(body)
    assert not slimes()  # emptied
    wild.beat += creatures.REGROWN + 1
    for _ in range(12):
        wild._wake_nests(body)
    assert len(slimes()) == 3


def test_nobody_on_the_plain_is_ever_visited():
    table = Meadow(crowd=True)
    me, link = table.sit()
    for who in (me, table.guest(link).person):
        who.life.countered = 50
    for _ in range(90):
        table.pass_time(me, ticks=TICKS)
        assert all(KINDS[c.kind].manner == "roams" or c.kind == 0 for c in table.wild.creatures.values())
