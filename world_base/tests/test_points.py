"""The end of a blade that is held out: see points.py. And what is too heavy to be quick."""

import math

import pytest


from test_duelists import ring, tough
from test_fiends import STILL, live, quiet, same_life, table_with
from world_base.world import blows, combat, duelists, fiends, points, things
from world_base.world.actions import hold_back, swing, to_hand, walk, wield
from world_base.world.blade import LOOK, throw
from world_base.world.body import UNIT
from world_base.world.combat import FISTS, GREATSWORD, MELEE, SWORDS, Threat
from world_base.world.creatures import KINDS, RABBIT, Mood, heft
from world_base.world.life import POINT, Life
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.things import WAR_HAMMER

NORTH, SOUTH, EAST = (0, LOOK, 0), (0, -LOOK, 0), (LOOK, 0, 0)
RUNS, WALKS = (0, UNIT, 0, False, True, False, False), (0, UNIT, 0, False, False, False, False)
BACK = (0, -UNIT, 0, False, True, False, False)


@pytest.fixture(autouse=True)
def calm(monkeypatch):
    monkeypatch.setattr(fiends, "gather", lambda *_: None)


def pair(far=9, lag=0.0):
    """Two players, the second so many metres north of the first."""
    table = table_with(lag=lag)
    (me, _), (you, _) = table.sit(), table.sit()
    server = table.guest(you.link).person
    for each in (you, server):
        each.body.y += far * M
        each.body.z = table.server._ground.footing(each.body.x, each.body.y, each.body.z + M)
    quiet(table, me, you)
    return table, me, you


def beats(table, *moves, ticks=48):
    """Everybody goes their own way, and the server looks on."""
    for tick in range(ticks):
        table.now += 1 / 64
        for who, wish in moves:
            assert walk(who, *wish)
            who.link.listen()
        if tick % 4 == 0:
            table.server.live()


def told(table, who):
    return [news.what for news in table.guest(who.link).told if isinstance(news.what, Threat) and news.what.arm]


def test_the_sum():
    sprint, walk_ = 9 * M, 5 * M
    assert points.runs_through((75, 0), (75, walk_)) == 0  # nobody is hurt by walking into a friend
    one, both = points.runs_through((75, 0), (75, sprint)), points.runs_through((75, sprint), (75, sprint))
    assert 17 * POINT < one < 21 * POINT and abs(both - 2 * one) <= 2 and both <= points.MOST
    assert points.runs_through((75, sprint), (75, 0)) == one  # whoever runs, it is the same joules
    assert points.runs_through((75, 0), (150, sprint)) == pytest.approx(2 * one, abs=2)  # and a load makes it worse
    assert points.runs_through((10_000, 100 * M)) == points.MOST
    assert points.closing((0, 10 * M), (0, sprint), (0, sprint)) == (0, 0)  # one behind the other
    assert points.closing((0, 10 * M), (0, sprint), (0, 2 * M)) == (7 * M, 0)
    assert points.closing((0, 10 * M), (0, 0), (0, -sprint)) == (0, sprint)


def test_it_has_to_point_at_them():
    assert points.faces(NORTH, (M // 2, 3 * M, 0)) and not points.faces(NORTH, (3 * M, 3 * M, 0)) and not points.faces(NORTH, (0, -M, 0))


@pytest.mark.parametrize("held, is_one", [(SWORDS, True), (GREATSWORD, True), (WAR_HAMMER, False), (FISTS, False), (combat.WAND, False), (combat.BOW, False)])
def test_only_a_blade_has_a_point(held, is_one):
    life = Life(held=held, cocked=0, stamina=POINT)
    assert points.out(life, points.SETS) == is_one and not points.out(life, points.SETS - 1)
    life.winded = 1
    assert not points.out(life, points.SETS)


@pytest.mark.parametrize("lag", [0.0, 0.08])
def test_who_runs_onto_a_blade_does_it_to_themselves(lag):
    table, me, you = pair(lag=lag)
    assert hold_back(me, *NORTH)
    before = you.life.vigour
    beats(table, (me, STILL), (you, BACK), ticks=80)
    assert len(told(table, you)) == 1 and before - you.life.vigour > 12 * POINT and you.life.bleeding
    beats(table, (me, STILL), (you, RUNS), ticks=40)
    beats(table, (me, STILL), (you, BACK), ticks=64)
    assert len(told(table, you)) == 1  # once for each time it is held back
    beats(table, (me, STILL), (you, STILL), ticks=40)
    same_life(table, you)
    assert not me.link.refused and not you.link.refused


@pytest.mark.parametrize("what", ["walks", "away", "lowered", "hammer"])
def test_and_nobody_else_is_hurt(what):
    table, me, you = pair()
    if what == "hammer":
        for each in (me, table.guest(me.link).person):
            each.life.held = WAR_HAMMER
    if what != "lowered":
        assert hold_back(me, *(EAST if what == "away" else NORTH))
    before = you.life.vigour
    beats(table, (me, STILL), (you, (0, -UNIT, 0, False, what != "walks", False, False)), ticks=100)
    assert not told(table, you) and you.life.vigour == before


def test_whoever_stops_in_time_is_not_on_it():
    table, me, you = pair()
    assert hold_back(me, *NORTH)
    before, tick = you.life.vigour, 0
    while not told(table, you) and tick < 100:
        beats(table, (me, STILL), (you, BACK), ticks=4)
        tick += 4
    beats(table, (me, STILL), (you, RUNS), ticks=40)
    assert told(table, you) and you.life.vigour == before


def test_one_who_charges_with_a_blade_out_brings_the_joules_along():
    table, me, you = pair(far=12)
    assert hold_back(me, *NORTH)
    before = you.life.vigour
    beats(table, (me, RUNS), (you, STILL), ticks=100)
    one = before - you.life.vigour
    table, me, you = pair(far=16)
    assert hold_back(me, *NORTH)
    beats(table, (me, RUNS), (you, BACK), ticks=90)
    assert 12 * POINT < one < before - you.life.vigour


def test_holding_it_costs_a_little_breath():
    table = table_with()
    me, _ = table.sit()
    quiet(table, me)
    before = me.life.stamina
    assert hold_back(me, *NORTH)
    table.pass_time(me, ticks=points.SETS - 1)
    assert me.life.stamina == before
    table.pass_time(me, ticks=128)
    assert before - 3 * POINT < me.life.stamina < before - POINT


@pytest.mark.parametrize("held_out", [NORTH, SOUTH])
def test_what_leaps_lands_on_it(held_out):
    table = table_with()
    me, link = table.sit()
    quiet(table, me)
    c = table.server.wild.add(KINDS.index(RABBIT), me.body.x, me.body.y + 4 * M, me.body.z)
    assert hold_back(me, *held_out)
    table.pass_time(me, ticks=24)
    guest = table.guest(link)
    blow = Threat(c.number, guest.person.tick + 40, c.x, c.y, c.z, 5 * POINT, 0, weighs=40)
    guest.person.warn(len(guest.told) + 1, blow)
    guest.hear(blow)
    before, mine = c.health, me.life.vigour
    table.pass_time(me, ticks=64)
    assert (c.health < before or c.mood == Mood.DOWN) == (held_out == NORTH) and me.life.vigour < mine and not link.refused  # and it lands all the same


def test_everything_that_leaps_says_what_it_weighs():
    wild = table_with().server.wild
    assert all(heft(wild.add(which, 0, 0, 0)) > 0 for which in range(len(KINDS)))
    small, large = wild.add(1, 0, 0, 0), wild.add(1, 0, 0, 0)
    small.size, large.size = M, 2 * M
    assert heft(large) == 8 * heft(small)


def test_a_good_skeleton_holds_its_blade_out_before_who_runs(monkeypatch):
    table, me, c = ring(rating=10, far=12)
    tough(table, me)
    monkeypatch.setattr(duelists, "RANKS", tuple(rank._replace(guards=100) for rank in duelists.RANKS))
    c.fights.rest = 200
    before, out = me.life.vigour, False
    for _ in range(30):
        live(table, me, ticks=8, wish=RUNS)
        out |= duelists.kit(c)[4] == duelists.DRAWN
    assert out and me.life.vigour < before and not me.link.refused


def test_and_a_bad_one_does_not_know_that():
    table, me, c = ring(rating=2, far=12)
    c.fights.rest = 10_000
    for _ in range(20):
        live(table, me, ticks=8, wish=RUNS)
        assert duelists.kit(c)[4] != duelists.DRAWN


# The hammer.


def test_a_hammer_gathers_its_force_while_it_is_held_back():
    heft_ = MELEE[WAR_HAMMER].heft
    wide = (round(LOOK * math.sin(1.4)), round(LOOK * math.cos(1.4)), 0)
    forces = [throw(NORTH, wide, ticks, heft_).force for ticks in (0, heft_ // 2, heft_, 10 * heft_)]
    assert forces[0] == 0 < forces[1] < forces[2] == forces[3] == 256
    assert throw(NORTH, NORTH, 0, heft_).force == 0 and throw(NORTH, NORTH, heft_, heft_).force == 128 == throw(NORTH, NORTH, 0).force
    assert throw(NORTH, wide, 10).force > throw(NORTH, wide, 100).force  # a sword is the other way round


def test_a_hammer_breaks_and_shoves_and_never_cuts():
    row, sword = blows.HITS[WAR_HAMMER], blows.HITS[GREATSWORD]
    assert (row.cuts, row.gouges) == (0, 0) and row.breaks > 3 * sword.breaks and row.pushes > 2 * sword.pushes
    assert blows.told(WAR_HAMMER) == "breaks bones 55 %, shoves 45 %"
    assert blows.marks(WAR_HAMMER, 24 * POINT).breaks == 100


def test_bones_do_not_like_it():
    table, me, c = ring(rating=1, far=2)
    before = c.health
    table.server.wild.hurt(c.number, 5 * POINT, me.link.number, True, (0, 1))
    cut = before - c.health
    table.server.wild.hurt(c.number, 5 * POINT, me.link.number, True, (0, 1), breaks=100)
    assert before - cut - c.health > cut * 3 // 2


def test_it_can_be_made_held_and_swung():
    recipe = next(each for each in things.RECIPES if each.makes == things.gear(WAR_HAMMER, 2))
    assert recipe.at == "anvil" and things.called(recipe.makes) == "Bronze war hammer" and things.real(recipe.makes)
    table, me, c = ring(rating=1, far=2)
    for each in (me, table.guest(me.link).person):
        each.life.countered = 1
    assert WAR_HAMMER in to_hand(me.life) and wield(me, WAR_HAMMER)
    table.pass_time(me, ticks=20)
    before = c.health
    assert hold_back(me, *EAST)
    table.pass_time(me, ticks=48)
    table.server.live()
    me.link.listen()
    assert swing(me, me.link.beat, round(-LOOK * math.sin(0.3)), round(LOOK * math.cos(0.3)), 0)
    table.pass_time(me, ticks=16)
    assert c.health < before and me.life.force > 200 and not me.link.refused
    assert me.ready - me.tick > 40  # and it takes its time to come back


def test_a_fighter_with_one_hits_hard_and_slowly():
    which = next(i for i, each in enumerate(duelists.STYLES) if each.held == WAR_HAMMER)
    table, me, c = ring(style=which, rating=5, far=3)
    sword = table.server.wild.add(2, 0, 0, 0)
    duelists.ready(sword, duelists.built(0, 5, 1))
    assert duelists.harms(c) > duelists.harms(sword) and duelists._windup(c, c.fights) > duelists._windup(sword, sword.fights)
