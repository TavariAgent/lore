"""What hunts people at night, those with a name, and what becomes of the things of the dead."""

import math
import random

import pytest

from world_base.tests.test_combat import GUARD, STAND
from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.tests.test_needs import same_life
from world_base.tests.test_things import give, put, quiet
from dataclasses import replace as things_replace

from world_base.world import admin, elites, energy, fiends, gems, heavens, mods, things, wards
from world_base.world.actions import counter
from world_base.world.blade import LOOK
from world_base.world.body import TICKS, UNIT, Body
from world_base.world.confirm import enter
from world_base.world.crafts import batter, drag, ghost_stairs, keep, strip
from world_base.world.creatures import BEATS, KINDS, Mood, Wild
from world_base.world.energy import BLAST, COLD, FORCE, HEAT
from world_base.world.life import POINT, born
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store
from world_base.world.wards import PILE, spirit_in
from world_base.world.works import BY_NAME, GHOST, Work

SKELETON, GHOUL, BAT, SHARK, GUARDIAN = range(2, 7)
HOUR = round(heavens.DAY / wards.HOURS)  # beats: bodies go by real hours
STILL = (0, 0, 0, False, False, False, False)


def table_with(seed=1, lag=0.0, night=True, store=None):
    table = Table(lag)
    table.server._store = store
    table.server.wild = Wild(table.server._ground, random.Random(seed))
    table.server.since = heavens.until(0, *HOME, 0.0 if night else 0.5)
    return table


def live(table, *people, ticks=64, wish=STILL):
    for _ in range(ticks // 8):
        table.pass_time(*people, wish=wish)
        table.server.live()


def alone(wild):
    """No more of them come by themselves."""
    wild.haven = ((HOME[0], HOME[1]),)


@pytest.fixture
def calm(monkeypatch):
    monkeypatch.setattr(fiends, "gather", lambda *_: None)


def take_all(table, who, number, *others):
    """Undo everything there is on a body, and say how long it took."""
    began = who.tick
    while (work := who.ground.works.all.get(number)) and work.bag:
        assert who.tick - began < 200 * TICKS
        if who.tick >= who.ready:
            assert strip(who, number, 0)
        table.pass_time(who, *others, ticks=4)
        table.server.live()
    return who.tick - began


def find(nature, tier=3):
    """A mythic piece with a spirit of that nature."""
    dice = random.Random(nature)
    while True:
        piece = gems.forged_as(things.gear(things.SWORD, tier), things.MYTHIC, dice)
        if spirit_in(piece).nature == nature:
            return piece


# Energy.


def test_joules_and_harm_are_two_words_for_one_thing():
    for kind in range(len(energy.KINDS)):
        assert energy.harm(kind, energy.joules(kind, 100 * POINT)) == 100 * POINT
    assert energy.said(950) == "950 J" and energy.said(72_000) == "72 kJ" and energy.said(2_500_000) == "2.5 MJ"


def test_armour_is_good_against_what_it_is_made_for():
    life = born(0, (0, 0, 0))
    assert all(energy.lands(life, kind, 40 * POINT) == 40 * POINT for kind in range(4))
    life.worn = tuple(things.gear(each, 1) for each in things.ARMOUR)
    leather = [energy.lands(life, kind, 40 * POINT) for kind in range(4)]
    life.worn = tuple(things.gear(each, 4) for each in things.ARMOUR)
    steel = [energy.lands(life, kind, 40 * POINT) for kind in range(4)]
    assert leather[HEAT] < leather[FORCE] and leather[COLD] < leather[FORCE] and steel[FORCE] < leather[FORCE] and steel[HEAT] > steel[FORCE]
    # A light blow glances off steel altogether, and a shield turns aside what it can.
    assert energy.lands(life, FORCE, POINT // 2) == 0
    assert energy.lands(life, BLAST, 40 * POINT, braced=True) < steel[BLAST]


def test_bones_mind_a_blast_and_not_a_blade(calm):
    table = table_with()
    wild = table.server.wild

    def left(kind, what):
        c = fiends.make(wild, kind, *HOME, LAND.height(*HOME))
        c.health = c.most = 100 * POINT
        wild.hurt(c.number, 20 * POINT, energy=what)
        return c.health

    assert left(SKELETON, BLAST) < left(SKELETON, FORCE) and left(GHOUL, HEAT) < left(GHOUL, COLD)


# Who comes, and when.


def test_they_come_at_night_and_are_gone_by_day():
    table = table_with()
    me, _ = table.sit()
    met, wild = set(), table.server.wild
    before = set()
    for _ in range(90):
        live(table, me)
        put(table, me, *HOME)
        table.guest(me.link).person.life.vigour = me.life.vigour = me.life.most_vigour
        for number, c in wild.creatures.items():
            if KINDS[c.kind].nightly and number not in before:
                before.add(number)
                met.add(c.kind)
    assert met == {SKELETON, GHOUL, BAT}
    assert sum(c.kind == SKELETON and not c.elite for c in wild.creatures.values()) <= 5
    table.server._turn_to(table.server.since + heavens.until(table.server.age, *HOME, 0.5))
    live(table, me, ticks=2 * TICKS)
    assert not any(KINDS[c.kind].nightly for c in wild.creatures.values())


def test_none_comes_up_beside_a_fire_or_near_where_one_can_see_it():
    table = table_with()
    me, _ = table.sit()
    wild = table.server.wild
    wild.age = table.server.age
    seen = []
    make = fiends.make
    try:
        fiends.make = lambda w, kind, x, y, *rest: (seen.append((x, y)), make(w, kind, x, y, *rest))[1]
        for _ in range(300):
            fiends.gather(wild, me, {1: me})
            wild.creatures.clear()
            wild.elites.clear()
        assert seen and min(math.hypot(x - me.body.x, y - me.body.y) for x, y in seen) > 30 * M
        seen.clear()
        for i in range(-5, 6):
            for j in range(-5, 6):
                x, y = HOME[0] + i * 18 * M, HOME[1] + j * 18 * M
                kind = BY_NAME["campfire"]
                table.server._ground.works.put(1000 + i * 20 + j, Work(1000 + i * 20 + j, kind, x, y, LAND.height(x, y), 0, 1, stands=True))
        for _ in range(100):
            fiends.gather(wild, me, {1: me})
        assert not seen
    finally:
        fiends.make = make


@pytest.mark.parametrize("lag", [0.0, 0.12])
@pytest.mark.parametrize("kind", [SKELETON, GHOUL, BAT])
def test_a_fight_is_the_same_on_both_sides(kind, lag, calm):
    table = table_with(kind, lag)
    me, _ = table.sit()
    live(table, me)
    for i in range(2):
        x, y = me.body.x + (9 + i) * M, me.body.y + i * M
        fiends.make(table.server.wild, kind, x, y, LAND.height(x, y) + 3 * M * (kind == BAT))
    met = 0
    for k in range(25 * TICKS):
        table.pass_time(me, ticks=1, wish=GUARD if k // 640 % 2 else STAND)
        if k % 4 == 0:
            table.server.live()
        due = [t for t in me.threats.values() if 0 <= t.at - me.tick < 8]
        if due and k % 3 == 0:
            met += counter(me)
        if me.life.vigour < 40 * POINT:
            quiet(table, me)
            me.life.vigour = table.guest(me.link).person.life.vigour = me.life.most_vigour
    assert met and me.life.countered + me.life.blocked > 0 and me.life.cornered == 0
    assert me.link.refused == 0 and same_life(table, me)


def test_a_bat_swoops_and_is_off_again(calm):
    table = table_with()
    me, _ = table.sit()
    c = fiends.make(table.server.wild, BAT, me.body.x + 9 * M, me.body.y, me.body.z + 3 * M)
    seen, high = set(), 0
    for _ in range(12 * TICKS // 8):
        live(table, me, ticks=8)
        seen.add(c.mood)
        high = max(high, c.z - me.body.z)
    assert me.life.vigour < me.life.most_vigour and {Mood.HUNT, Mood.LUNGE, Mood.SPENT} <= seen and high > 2 * M and me.link.refused == 0


def test_a_ghoul_drinks_what_it_draws(calm):
    table = table_with()
    me, _ = table.sit()
    c = fiends.make(table.server.wild, GHOUL, me.body.x + 6 * M, me.body.y, me.body.z)
    c.health //= 3
    was = c.health
    for _ in range(12 * 8):
        live(table, me, ticks=8)
        if me.life.vigour < me.life.most_vigour:
            break
    live(table, me, ticks=32)
    assert was < c.health <= c.most and me.link.refused == 0


def test_a_shark_stays_in_deep_water(calm):
    from world_base.tests.test_lakes import NEAR
    from world_base.world import terrain
    import numpy as np
    for lake in NEAR:
        along = np.arange(-lake.reach, lake.reach + 1, 3)
        x, y = np.meshgrid(lake.x + along, lake.y + along)
        land = terrain.grow(2026, x, y)
        deep = np.where(land.water == lake.level, land.water - land.height, 0)
        at = np.unravel_index(deep.argmax(), deep.shape)
        if deep[at] > 8 * M:
            break
    spot = int(x[at]) << 12, int(y[at]) << 12
    table = table_with()
    me, _ = table.sit()
    quiet(table, me)
    water = table.server._ground.water(*spot)
    put(table, me, *spot, water - M)
    wild = table.server.wild
    one = fiends.name(wild, SHARK, spot[0] + 12 * M, spot[1], water - 4 * M, elites.BOSS, 5)
    c = fiends.wake(wild, one)
    hurt = False
    for _ in range(60):
        live(table, me, ticks=32)
        ground = table.server._ground
        assert c.z >= ground.height(c.x, c.y) and c.z < ground.water(c.x, c.y)
        hurt |= me.life.vigour < me.life.most_vigour or me.life.falls > 0
    assert hurt and me.link.refused == 0


# Those with a name.


def test_an_elite_remembers_is_written_down_and_leaves_a_prize(tmp_path, calm):
    store = Store(2026, tmp_path)
    table = table_with(store=store)
    me, _ = table.sit()
    live(table, me)
    assert admin.order(me, admin.ELITE, SKELETON, 12, 0)
    live(table, me, ticks=32)
    wild = table.server.wild
    one = next(iter(wild.elites.values()))
    c = next(c for c in wild.creatures.values() if c.elite)
    glimpse = next(g for g in wild.near(me.body) if g.level)
    assert glimpse.level == 12 and elites.name_of("Skeleton", glimpse.named) and c.most > KINDS[SKELETON].health
    for _ in range(60):  # it gets us, and is the stronger for it
        live(table, me, ticks=32)
        if me.life.falls:
            break
    live(table, me, ticks=64)
    assert me.life.falls == 1 and one.level == 13 and one.falls == 1 and c.level == 13
    assert [each.level for each in store.elites()] == [13]
    wild._settle({})  # nobody near: it is not there, and not gone
    wild.creatures.clear()
    fiends.asleep(wild, c)
    assert wild.elites[one.number].x == c.x
    again = fiends.wake(wild, one)
    again.x, again.y, again.z = me.body.x + 5 * M, me.body.y, me.body.z
    wild.hurt(again.number, 10**7, me.link.number, sword=True)
    live(table, me, ticks=128)
    heaps = [work for work in me.ground.works.all.values() if work.kind == PILE and work.owner == 0]
    assert not wild.elites and not store.elites() and len(heaps) == 1 and me.life.famed == 1
    assert any(things.make_of(thing).quality for thing, _ in things.pairs(heaps[0].bag))
    put(table, me, heaps[0].x, heaps[0].y)
    assert heaps[0].look == 100 + SKELETON
    take_all(table, me, heaps[0].number)
    live(table, me)
    bodies = [work for work in table.server._ground.works.all.values() if work.kind == PILE]
    assert len(bodies) == 2 and not any(work.bag for work in bodies) and all(work.fell for work in bodies)  # its own, and ours, which had nothing on it
    assert me.link.refused == 0 and same_life(table, me)
    table.server._store = None
    store.close()


def test_what_the_named_leave_is_always_worth_something():
    dice, best = random.Random(2), 0
    for level in range(1, 60):
        for rank in (elites.ELITE, elites.BOSS):
            bag = elites.prize(level, rank, dice)
            assert all(things.real(thing) for thing, _ in things.pairs(bag))
            made = [things.make_of(thing) for thing, _ in things.pairs(bag)]
            assert max(each.quality for each in made) >= (things.RARE if rank == elites.BOSS else things.MAGICAL)
            best = max(best, *(each.quality for each in made))
    assert best == things.MYTHIC


# What the dead leave.


def test_everything_falls_but_what_is_mythic_and_anyone_may_take_it():
    table = table_with(night=False)
    me, _ = table.sit()
    thief, _ = enter(table.server, Body(HOME[0] + 2 * M, HOME[1], LAND.height(HOME[0] + 2 * M, HOME[1]), grounded=True), LAND.twin(), 0.0, table.clock, "Sly")
    mine, coat = find(wards.SLEEPS), things.gear(things.COAT, 3)
    give(table, me, (mine, 1), (coat, 1), (things.WOOD, 30))
    for person in (me, table.guest(me.link).person):
        person.life.worn = (coat,)
    x, y = me.body.x, me.body.y
    hit(table, me, 10**7)
    live(table, me, thief, ticks=128)
    assert me.life.falls == 1 and me.life.bag == (mine, 1) and me.life.worn == () and me.link.refused == 0
    heap = next(work for work in thief.ground.works.all.values() if work.kind == PILE)
    assert coat in [things.unworn(thing) for thing, _ in things.pairs(heap.bag)] and things.count(heap.bag, things.WOOD) == 30 and abs(heap.x - x) + abs(heap.y - y) < 2 * M
    assert not batter(thief, heap.number) and not keep(thief, heap.number, things.WOOD, 1) and not keep(thief, heap.number, things.WOOD, -1)
    assert heap.look == 1 + me.life.species and take_all(table, thief, heap.number, me) > 3 * TICKS  # a coat sits tight
    live(table, me, thief, ticks=128)
    assert coat in [things.unworn(thing) for thing, _ in things.pairs(thief.life.bag)] and not any(w.bag for w in me.ground.works.all.values() if w.kind == PILE)
    assert me.link.refused == thief.link.refused == 0 and same_life(table, thief)


def hit(table, who, damage=100 * POINT):
    from world_base.world.combat import WARNING, Threat
    guest = table.guest(who.link)
    body = guest.person.body
    threat = Threat(-guest.person.number, guest.person.tick + WARNING, body.x, body.y, body.z, damage, 0)
    guest.person.warn(len(guest.told) + 1, threat)
    guest.hear(threat)


def test_a_spirit_that_raises_holds_on_to_them():
    table = table_with(night=False)
    me, _ = table.sit()
    mine = find(wards.RAISES)
    give(table, me, (mine, 1), (things.WOOD, 5))
    x, y = me.body.x, me.body.y
    hit(table, me, 10**7)
    live(table, me, ticks=128)
    assert me.life.down and me.life.falls == 1 and (me.body.x, me.body.y) == (x, y)
    assert not counter(me) and not strip(me, next(iter(wards.near_heaps(me))).number, 0)
    hit(table, me, 10**7)  # there is nothing left to do to them
    live(table, me, ticks=192, wish=(0, UNIT, 0, False, True, False, False))
    assert me.life.falls == 1 and (me.body.x, me.body.y) == (x, y)
    live(table, me, ticks=640)
    assert not me.life.down and me.life.vigour >= me.life.most_vigour // 2
    assert not wards.near_heaps(me)[0].look  # nobody lies there
    take_all(table, me, wards.near_heaps(me)[0].number)
    live(table, me)
    hit(table, me, 10**7)  # it has to rest first
    live(table, me, ticks=192)
    assert me.life.falls == 2 and not me.life.down and me.link.refused == 0 and same_life(table, me)


def guarded(table):
    me, _ = table.sit()
    for person in (me, table.guest(me.link).person):
        person.life.bed_x += 400 * M
    give(table, me, (find(wards.GUARDS), 1), (things.WOOD, 5))
    x, y, z = me.body.x, me.body.y, me.body.z
    hit(table, me, 10**7)
    live(table, me, ticks=128)
    assert me.life.falls == 1 and me.body.x != x and not guards(table)  # nobody is there to see it
    thief, _ = enter(table.server, Body(x, y - M, z, grounded=True), LAND.twin(), 0.0, table.clock, "Sly")
    for person in (thief, table.guest(thief.link).person):
        person.life.safe = 1
    live(table, thief, me, ticks=80)
    return me, guards(table)[0], (x, y, z), thief


def guards(table):
    return [c for c in table.server.wild.creatures.values() if c.kind == GUARDIAN and c.mood != Mood.DOWN]


def test_a_guardian_stands_over_the_heap_until_its_owner_is_back():
    table = table_with(night=False)
    me, c, spot, thief = guarded(table)
    live(table, me, thief, ticks=640)
    assert c.number in table.server.wild.creatures and math.hypot(c.x - spot[0], c.y - spot[1]) < 6 * M
    put(table, me, spot[0] + 2 * M, spot[1])
    live(table, me, thief, ticks=128)
    assert not guards(table) and me.life.falls == 1 and me.link.refused == 0
    put(table, me, spot[0] + 200 * M, spot[1])  # and it is back if they leave without their things
    live(table, me, thief, ticks=128)
    assert len(guards(table)) == 1


def test_a_guardian_lets_go_once_the_body_is_bones_or_somebody_beat_it():
    table = table_with(night=False)
    me, c, spot, thief = guarded(table)
    number = c.body
    works = table.server._ground.works
    table.server.since += int(4.9 * HOUR)
    live(table, thief, me, ticks=80)
    assert len(guards(table)) == 1 and wards.stage(works.all[number], table.server.age) == 1
    table.server.since += int(0.2 * HOUR)
    live(table, thief, me, ticks=80)
    assert not guards(table) and wards.stage(works.all[number], table.server.age) == 2 and works.all[number].bag
    take_all(table, thief, number)
    assert things.count(thief.life.bag, things.WOOD) and thief.link.refused == 0

    table = table_with(night=False)
    me, c, spot, thief = guarded(table)
    table.server.wild.hurt(c.number, 10**8, table.guest(thief.link).person.number)
    live(table, thief, me, ticks=320)
    assert not guards(table) and not table.server._ground.works.all[c.body].ward and thief.ground.works.all[c.body].bag


def test_a_guardian_sees_only_what_is_before_it_and_can_be_drawn_away():
    table = table_with(night=False)
    me, c, spot, thief = guarded(table)
    wild, body = table.server.wild, table.guest(thief.link).person.body
    c.x, c.y, c.heading = spot[0], spot[1], 0.0  # it looks north
    body.x, body.y = spot[0], spot[1] + 9 * M
    body.z = LAND.height(body.x, body.y)
    assert fiends._sees(wild, c, body)
    body.y = spot[1] - 9 * M
    body.z = LAND.height(body.x, body.y)
    assert not fiends._sees(wild, c, body)
    # A fire bursts to the north: it goes to look, away from whoever comes from the south.
    wild.noises.append((spot[0], spot[1] + 30 * M))
    fiends._watch(wild, c)
    for _ in range(3 * BEATS):
        wild.noises.clear()
        c.beats += 1
        fiends._watch(wild, c)
    assert c.y > spot[1] + 4 * M and not fiends._sees(wild, c, body)
    for _ in range(12 * BEATS):
        c.beats += 1
        fiends._watch(wild, c)
    assert math.hypot(c.x - spot[0], c.y - spot[1]) < 4 * M


def test_a_body_can_be_dragged_away_and_its_guardian_comes_along():
    table = table_with(night=False)
    me, c, spot, thief = guarded(table)
    number = next(work.number for work in thief.ground.works.all.values() if work.kind == PILE)
    assert drag(thief, number)
    live(table, thief, me, ticks=8 * TICKS, wish=(0, -UNIT, 0, False, True, False, False))
    work = thief.ground.works.all[number]
    assert 15 * M < spot[1] - work.y < 24 * M and abs(thief.body.y - work.y) < 3 * M and work.bag  # and at half the pace
    assert drag(thief, 0) and not drag(thief, 0)
    live(table, thief, me, ticks=6 * TICKS)
    assert c.number in table.server.wild.creatures and math.hypot(c.x - work.x, c.y - work.y) < 7 * M
    assert thief.link.refused == 0 and table.server._ground.works.all[number] == work


def test_a_body_rots_and_what_was_made_to_last_does_not():
    sword, mithril, wooden = things.gear(things.SWORD, 3), things.Make(things.gear(things.SWORD, 5), 1, 1, (things.Set(1, 0, 3),)).number, things.gear(things.SWORD, 0)
    mythic = find(wards.SLEEPS)
    bag = tuple(part for each in sorted(((things.RAW_MEAT, 3), (things.LEATHER, 4), (things.IRON, 5), (things.DIAMOND, 2), (sword, 1), (mithril, 1), (wooden, 1), (mythic, 1))) for part in each)
    body = wards.heap(bag, 0, 0, 0, 5, 1, 1).now
    body = things_replace(body, fell=1)

    def left(hours):
        now = wards.decayed(body, 1 + int(hours * HOUR))
        return now and {thing for thing, _ in things.pairs(now.bag)}

    assert left(0.1) == set(bag[::2]) and things.RAW_MEAT not in left(2)
    assert things.LEATHER not in left(10) and wooden not in left(10) and things.IRON in left(10)
    assert left(500) == {things.DIAMOND, mithril, mythic}  # and there they lie, for whoever finds the bones
    assert [wards.stage(body, 1 + int(hours * HOUR)) for hours in (0.5, 2, 8, 30)] == [0, 1, 2, 3]
    assert wards.decayed(things_replace(body, bag=()), 1 + int(40 * HOUR)) is not None and wards.decayed(things_replace(body, bag=()), 1 + int(60 * HOUR)) is None


def test_the_world_sees_to_it_and_tells_everyone():
    table = table_with(night=False)
    me, _ = table.sit()
    give(table, me, (things.RAW_MEAT, 5), (things.RUBY, 1))
    hit(table, me, 10**7)
    live(table, me, ticks=192)
    server = table.server
    number = wards.near_heaps(me)[0].number
    assert server._ground.works.all[number].fell and me.ground.works.all[number].fell
    server.since += 3 * HOUR
    server._tidy()
    me.link.listen()
    assert me.ground.works.all[number].bag == (things.RUBY, 1) == server._ground.works.all[number].bag


def test_ghost_stairs_are_climbed_and_go_again():
    table = table_with(night=False)
    me, _ = table.sit()
    staff = things.gear(things.TIDE_STAFF, 3)
    staff = mods.with_mod(things.Make(staff, things.UNIQUE, 1).number, things.Mod(mods.NUMBER["ghost stairs", mods.FLAT, mods.SINGULAR], 64))
    give(table, me, (staff, 1))
    for person in (me, table.guest(me.link).person):
        person.life.held, person.life.mana, person.life.wisdom, person.life.stillness, person.life.rested = things.TIDE_STAFF, 60 * POINT, 10**6, 10**5, 10**5
    look = 0, round(math.cos(0.5) * LOOK), round(math.sin(0.5) * LOOK)
    z = me.body.z
    assert ghost_stairs(me, *look)
    steps = [work for work in me.ground.works.all.values() if work.kind == GHOST]
    assert len(steps) >= 12
    live(table, me, ticks=3 * TICKS, wish=(0, UNIT // 2, 0, False, False, False, False))
    assert me.body.z > z + 2 * M and me.link.refused == 0
    table.now += 61
    table.server.live()
    table.server._swept = -99.0
    table.server.live()
    me.link.listen()
    assert not any(work.kind == GHOST for work in me.ground.works.all.values()) and not any(work.kind == GHOST for work in table.server._ground.works.all.values())


def test_mythic_things_are_rare_and_whole():
    dice = random.Random(5)
    sword = things.gear(things.SWORD, 3)
    made = [things.make_of(gems.forged(sword, 5, dice)).quality for _ in range(20000)]
    assert 0 < made.count(things.MYTHIC) < 40
    natures = {spirit_in(gems.forged_as(sword, things.MYTHIC, dice)).nature for _ in range(200)}
    assert natures == {wards.SLEEPS, wards.GUARDS, wards.RAISES} and spirit_in(sword) is None
    piece = gems.forged_as(sword, things.MYTHIC, dice)
    assert things.real(piece) and len(things.make_of(piece).gems) == 3 and wards.says(piece)
    assert spirit_in(things.make_of(piece)._replace(wear=7).number) == spirit_in(piece)  # wear changes nothing about it


@pytest.mark.parametrize("over", [2, 4, 6])
def test_a_bat_hits_whoever_stands_still_below_it(calm, over):
    """However high it circles, it comes down before it leaps, and does not bite the air over them."""
    table = table_with()
    alone(table.server.wild)
    me, _ = table.sit()
    c = fiends.make(table.server.wild, BAT, me.body.x + 3 * M, me.body.y, me.body.z + over * M)
    leapt = []
    for _ in range(20 * TICKS // 8):
        was = c.mood
        live(table, me, ticks=8)
        if c.mood == Mood.LUNGE != was:
            leapt.append(abs(c.z - me.body.z))
    assert len(leapt) > 1 and max(leapt) < 4 * M
    assert me.life.vigour < me.life.most_vigour and me.link.refused == 0


def test_a_bat_comes_down_into_a_ravine(calm, monkeypatch):
    table = table_with()
    alone(table.server.wild)
    me, _ = table.sit()
    real, x0, y0 = table.server._ground.top, me.body.x, me.body.y
    monkeypatch.setattr(table.server._ground, "top", lambda x, y: real(x, y) + (0 if max(abs(x - x0), abs(y - y0)) < 2 * M else 9 * M))
    fiends.make(table.server.wild, BAT, x0 + 4 * M, y0, me.body.z + 11 * M)
    live(table, me, ticks=20 * TICKS)
    assert me.life.vigour < me.life.most_vigour and me.link.refused == 0


def test_whoever_leaves_and_comes_back_is_hunted_again(calm):
    table = table_with()
    me, link = table.sit()
    alone(table.server.wild)
    live(table, me)
    table.server.wild.busy[link.number] = 50_000  # the last blow at them, after a quarter of an hour here
    table.server.leave(link.number)
    me, back = table.sit()
    assert back.number == link.number and me.tick < 100
    x, y = me.body.x, me.body.y + 6 * M
    ghoul = fiends.make(table.server.wild, fiends.GHOUL, x, y, LAND.height(x, y))
    live(table, me, ticks=6 * 64)
    assert link.number in table.server.wild.busy and table.server.wild.busy[back.number] < me.tick + 200
