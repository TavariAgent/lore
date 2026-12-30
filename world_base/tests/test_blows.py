"""What a blow does beside the harm: shoves, deep wounds, broken bones, and heads that swim."""

import random

import pytest

from world_base.world import blows, injuries, needs, things
from world_base.world.actions import DRAW, kindle, swing, hold_back
from world_base.world.blade import LOOK
from world_base.world.blows import CLAWS, CRUSH, FANGS, HITS, HORN, SHOT, Marks, marks
from world_base.world.body import TICKS
from world_base.world.combat import BOW, DAGGERS, GREATSWORD, IN_HAND, SWORDS, Event, Threat
from world_base.world.creatures import DEER, KINDS, RABBIT, SKELETON, WOLF, Wild
from world_base.world.crafts import drink
from world_base.world.energy import BLAST, FORCE, HEAT, lands
from world_base.world.life import POINT, Life
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.things import COAT, SPLINT, gear
from world_base.world.wire import pack, unpack

from test_confirm import Table
from test_survival import both, someone
from test_things import give, quiet

STILL = (0, 0, 0, False, False, False, False)

NORTH = (0, LOOK, 0)


def hit(table, who, brings, damage=8 * POINT, guard=False, side=(0, -2 * M), **more):
    """Something strikes them from the south, announced ahead like any blow."""
    x, y = who.body.x + side[0], who.body.y + side[1]
    guest = table.guest(who.link)
    blow = Threat(9, guest.person.tick + 40, x, y, who.body.z, damage, 0, 12, 40, 3 * M, energy=FORCE, **brings._asdict(), **more)
    guest.person.warn(len(guest.told) + 1, blow)
    guest.hear(blow)
    table.pass_time(who, ticks=2 * TICKS, wish=(0, 0, 0, False, False, False, True) if guard else STILL)


def alike(table, who):
    quiet(table, who)
    server = table.guest(who.link).person
    assert who.link.refused == 0 and server.life == who.life and (server.body.x, server.body.y) == (who.body.x, who.body.y)


def test_every_row_spends_all_of_it_and_every_weapon_has_one():
    assert all(sum(row[:4]) == 100 for row in HITS.values()) and set(IN_HAND) <= set(HITS) and len(HITS) == blows.POINT + 2
    assert all(kind.hit in HITS and kind.weighs > 0 for kind in KINDS)
    assert (SKELETON.hit, WOLF.hit, RABBIT.hit) == (CLAWS, FANGS, HORN)


def test_what_a_weapon_is_good_at():
    sword, dagger, great, crush = (marks(each, 10 * POINT) for each in (SWORDS, DAGGERS, GREATSWORD, CRUSH))
    assert dagger.gouges > 5 * sword.gouges and dagger.push < sword.push < great.push < crush.push
    assert dagger.breaks == 0 < sword.breaks < great.breaks < crush.breaks
    assert marks(5, 40 * POINT, HEAT) == marks(5, POINT, HEAT) == Marks(84)  # a flame weighs nothing, however hot
    assert marks(blows.BLOWN, 40 * POINT, BLAST).push > marks(5, 40 * POINT, HEAT).push


def test_push_goes_by_weight_and_has_an_end():
    assert blows.speed(150, 75) == 2 * M and blows.speed(150, 300) == M and blows.speed(0, 75) == 0
    assert blows.speed(10**9, 75) == blows.FASTEST and blows.slides(blows.FASTEST) == 9 * M // 2
    life, way = Life(shoved_x=-3 * M, shoved_y=0), 0
    for _ in range(TICKS):
        way += blows.on(life, True)[0]
    assert life.shoved_x == 0 and abs(-way - blows.slides(3 * M)) < M // 8


@pytest.mark.parametrize("lag", [0.0, 0.12])
def test_a_shove_is_the_same_on_both_sides_and_a_shield_does_not_stop_it(lag):
    went = []
    for guard in (False, True):
        table = Table(lag)
        who, _ = table.sit()
        table.pass_time(who, ticks=32)
        y = who.body.y
        hit(table, who, Marks(300), guard=guard)
        alike(table, who)
        went.append(who.body.y - y)
        assert who.life.shoved_y == 0
    assert went[0] == pytest.approx(blows.slides(blows.speed(300, 75)), abs=M // 5) and went[1] == pytest.approx(went[0], abs=M // 5)


def test_one_player_shoves_another_with_a_real_swing():
    from test_combat import Tame
    table = Table()
    table.server.wild = Tame(table.server._ground, random.Random(1))  # others are sent along with what lives near
    table.server.wild._settle = lambda people: None
    table.server.pvp, table.server.haven = True, ()
    (me, link), (her, other) = table.sit(), table.sit(2 * M)
    for who in (me, her):
        who.pvp = table.guest(who.link).person.pvp = True
    for each in both(table, me):
        each.life.held = GREATSWORD
    table.pass_time(me, her, ticks=32)
    x, vigour = her.body.x, her.life.vigour
    look = (LOOK, 0, 0)
    assert hold_back(me, *look) and swing(me, link.beat, *look)
    table.pass_time(me, her, ticks=2 * TICKS)
    alike(table, her)
    assert her.body.x > x + M // 10 and her.life.vigour < vigour and link.refused == other.refused == 0


def test_a_shove_takes_no_swing_away():
    table = Table()
    who, link = table.sit()
    table.pass_time(who, ticks=32)
    ready = who.ready
    hit(table, who, Marks(600))
    assert who.ready == ready and injuries.hands(who.life) == 100
    assert hold_back(who, *NORTH) and swing(who, link.beat, *NORTH)


def test_who_carries_much_stands_firm():
    went = []
    for load in ((), ((things.STONE, 400),)):
        table = Table()
        who, _ = table.sit()
        give(table, who, *load)
        y = who.body.y
        hit(table, who, Marks(300))
        went.append(who.body.y - y)
    assert went[1] < went[0] // 2


def test_metal_stops_a_cut_better_than_a_crushing_blow():
    steel, leather = Life(worn=(gear(COAT, 4),)), Life(worn=(gear(COAT, 1),))
    assert lands(steel, FORCE, 20 * POINT, breaks=80) > lands(steel, FORCE, 20 * POINT)
    assert lands(leather, FORCE, 20 * POINT, breaks=80) == lands(leather, FORCE, 20 * POINT)


def test_gouges_add_up_and_a_common_cut_does_not_bleed():
    life = Life()
    assert injuries.gouge(life, 4 * POINT, 70) and not injuries.gouge(life, 4 * POINT, 70)
    one = 4 * POINT * 70 * injuries.GOUGED // (100 * life.most_vigour)
    assert life.bleeding == 2 * one > 0
    for _ in range(100):
        injuries.gouge(life, 9 * POINT, 100)
    assert life.bleeding == injuries.BLEEDS
    assert not injuries.gouge(Life(), POINT, 0)


def test_only_a_heavy_blow_for_the_bones_breaks_any_and_not_twice_at_once():
    life = Life()
    most = life.most_vigour
    assert not injuries.broken(life, most // 5, 90, 1000, 7) and not injuries.broken(life, most // 3, 5, 1000, 7)
    assert injuries.broken(life, most // 3, 90, 1000, 7) and not injuries.broken(life, most // 3, 90, 1000 + injuries.STEADY - 1, 7)
    found = [injuries.broken(Life(), most // 3, 90, tick, 7) for tick in range(1000, 3000)]
    assert set(found) == {"arm", "leg", "head"} and all(found.count(each) > 400 for each in set(found))


def test_a_crushing_blow_leaves_the_same_on_both_sides():
    seen = set()
    for wait in range(8, 72, 8):
        table = Table()
        who, _ = table.sit()
        table.pass_time(who, ticks=wait)
        hit(table, who, Marks(0, 0, 90), damage=who.life.most_vigour // 2)
        alike(table, who)
        life = who.life
        assert bool(life.arm) + bool(life.leg) + bool(life.concussed) == 1 and not life.bleeding
        seen.add((bool(life.arm), bool(life.leg)))
    assert len(seen) > 1


def test_broken_arms_slow_hands_and_legs_slow_feet():
    who = someone(arm=9)
    assert injuries.hands(who.life) == 150 and injuries.pace(who.life) == 10_000 and injuries.gathered(who.life, 60) == 40
    assert injuries.pace(someone(leg=9).life) == 5_000 < injuries.pace(someone(sprain=9).life)
    assert injuries.pace(someone(leg=9, numb=injuries.SLOWEST_AFTER, concussed=3, reels=9).life) >= 100 * injuries.LEAST


def test_a_slow_hand_draws_a_bow_later():
    powers = []
    for arm in (0, 100):
        table = Table()
        who, _ = table.sit()
        for each in both(table, who):
            each.life.held, each.life.arm = BOW, arm
        assert hold_back(who, *NORTH)
        for _ in range(DRAW):
            who.tick += 1
        cast = kindle(who, NORTH, 20 * M)
        powers.append(cast.power)
    assert powers[0] == 256 and powers[1] == DRAW * 100 // 150 * 256 // DRAW


def test_a_splint_sets_one_thing_and_the_worst_first():
    who = someone(sprain=9, leg=9, arm=9)
    who.life.bag = things.with_more(who.life.bag, SPLINT, 3)
    for left in ((9, 0, 9), (9, 0, 0), (0, 0, 0)):
        assert needs.tend(who, SPLINT) and (who.life.sprain, who.life.leg, who.life.arm) == left
        who.tick = who.ready
    assert not needs.tend(who, SPLINT)


def test_heads_get_worse_and_pass_but_the_worst_wants_rest():
    life, tick = Life(), 1000
    for level in (1, 2, 3, 3):
        assert injuries.daze(life, tick) == level and injuries.daze(life, tick + 1) == 0
        tick += injuries.STEADY
    assert injuries.hands(life) == 135 and injuries.pace(life) == 8_000
    for _ in range(1000):
        injuries.second(life, False)
    assert life.concussed == 3
    life.sitting = 1
    seconds = 0
    while life.concussed:
        injuries.second(life, False)
        seconds += 1
    assert seconds == sum(injuries.REELS) // injuries.RESTS and life.reels == 0
    life = Life(concussed=1, reels=injuries.REELS[1])
    for _ in range(injuries.REELS[1]):
        injuries.second(life, False)
    assert life.concussed == 0


def test_a_red_draught_takes_one_level_away():
    who = someone(concussed=3, reels=480)
    who.life.bag = things.with_more(who.life.bag, things.RED, 1)
    assert drink(who, things.RED) and (who.life.concussed, who.life.reels) == (2, injuries.REELS[2])


def test_falling_very_far_breaks_a_leg():
    from test_survival import drop, peaceful
    table = peaceful()
    who, _ = table.sit()
    drop(table, who, 25)
    assert who.life.leg and not who.life.sprain and who.link.refused == 0


def test_creatures_are_shoved_lamed_and_bleed():
    table = Table()
    table.server.wild = wild = Wild(table.server._ground, random.Random(1))
    who, _ = table.sit()
    wolf = wild.add(KINDS.index(WOLF), who.body.x + 5 * M, who.body.y)
    x, health = wolf.x, wolf.health
    wild.shake(wolf.number, 2 * POINT, (3, 0), 500, 70, 0)
    assert any(wolf.drift) and wolf.bleeding and not wolf.lamed
    wild.shake(wolf.number, wolf.most // 2, (0, 0), 0, 0, 80)
    assert wolf.lamed and wolf.slow
    before = wolf.bleeding
    for _ in range(24):
        if any(wolf.drift):
            wild._drift(wolf)
    far = blows.slides(blows.speed(500, WOLF.weighs * wolf.size // WOLF.size))
    assert wolf.x - x == pytest.approx(far, abs=M // 10) and before == 2 * POINT * 70 // 300 and wolf.health == health
    bones = wild.add(KINDS.index(SKELETON), who.body.x + 5 * M, who.body.y)
    wild.shake(bones.number, 9 * POINT, (1, 0), 100, 100, 0)
    assert not bones.bleeding


def test_a_wounded_deer_bleeds_until_it_is_over():
    wild = Wild(Table().server._ground, random.Random(1))
    deer = wild.add(KINDS.index(DEER), 0, 0)
    wild.shake(deer.number, 12 * POINT, (0, 0), 0, 90, 0)
    owed, health = deer.bleeding, deer.health
    for beat in range(400):
        wild.step(beat, {})
        if deer.number not in wild.creatures:
            break
    assert owed > 3 * POINT and (deer.number not in wild.creatures or health - deer.health == pytest.approx(owed, abs=8))


def test_the_wire_takes_it_along():
    blow = Threat(9, 40, 1, 2, 3, 4, 0, push=300, gouges=20, breaks=30)
    assert unpack(pack(blow)) == blow


def test_what_is_said_of_a_weapon():
    assert blows.told(DAGGERS) == "Cuts 30 %, gouges 65 %, shoves 5 %" and "breaks bones 15 %" in blows.told(GREATSWORD)
