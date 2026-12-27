"""Orbs that fly a blimp, and those who sleep in the world while they do not play."""

import math
import random

import pytest

from world_base.tests.test_confirm import LAND, Table
from world_base.tests.test_rides import EAST, STILL, flyer, pass_time
from world_base.tests.test_things import give, put, quiet, settle
from world_base.world import needs, orbs, rides, things, wagons
from world_base.world.actions import walk
from world_base.world.body import TICKS, UNIT, Body
from world_base.world.confirm import SLEEPS, Server, enter
from world_base.world.life import Life
from world_base.world.planet import apart
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store
from world_base.world.things import BLIMP, LAMP, LEGENDARY, MAGICAL, MYTHIC, ORB, RARE, SPIRIT_LAMP, Make, count, gear

KM = 1000 * M


def orb(quality):
    return Make(gear(ORB, 0), quality).number


def pilot(quality, lamps=20, away=0, high=2000):
    """Aboard, with an orb that is full, or as full as the lamps make it."""
    who = flyer(tuple(part for each in sorted({BLIMP: 1, SPIRIT_LAMP: lamps, orb(quality): 1}.items()) for part in each))
    assert rides.launch(who) and rides.set_orb(who, orb(quality))
    while rides.charge(who):
        pass
    who.body.z = who.ground.top(who.body.x, who.body.y) + high * M
    if away:
        assert rides.bind(who, who.body.x + away, who.body.y)
    return who


def test_how_far_each_goes():
    assert [orbs.reach(orb(each)) // KM for each in (MAGICAL, RARE, LEGENDARY, MYTHIC)] == [10, 100, 1000, 10_000]
    assert orbs.reach(gear(ORB, 0)) == 0 and not orbs.fine(gear(ORB, 0))
    who = pilot(MAGICAL)
    assert who.life.charge == 10 * KM and count(who.life.bag, LAMP) == 1
    assert not rides.bind(who, who.body.x + 11 * KM, who.body.y) and rides.bind(who, who.body.x + 9 * KM, who.body.y)
    who = pilot(MYTHIC)
    assert who.life.charge == 10_000 * KM and count(who.life.bag, LAMP) == 15


def test_only_a_mythic_one_gets_over_the_sea_round_a_pole():
    from world_base.world.ring import QUAD_BITS
    from world_base.world.terrain import POLE_SEA
    wide = POLE_SEA[1] - POLE_SEA[0] << QUAD_BITS
    assert orbs.reach(orb(LEGENDARY)) < wide < orbs.reach(orb(MYTHIC))


def test_what_comes_of_making_one():
    dice = random.Random(1)
    found = [things.make_of(orbs.made(gear(ORB, 0), 10, dice)).quality for _ in range(20_000)]
    parts = [found.count(each) / len(found) for each in (MAGICAL, RARE, LEGENDARY, MYTHIC)]
    assert sum(parts) == 1 and parts == sorted(parts, reverse=True) and 0.001 < parts[3] < 0.01
    assert things.called(orb(MYTHIC)) == "Mythic navigation orb"


def test_it_flies_there_by_itself_and_waits():
    who = pilot(RARE, away=30 * KM)
    start = who.body.x
    for _ in range(420 * TICKS):
        assert walk(who, 0, 0, 0, False, False, False, False)
        if who.life.course == orbs.WAITING:
            break
    assert who.life.course == orbs.WAITING
    assert abs(who.body.x - start - 30 * KM) < 60 * M
    used = 100 * KM - who.life.charge
    assert 30 * KM <= used < 34 * KM
    at = who.body.x, who.body.y
    for _ in range(100 * TICKS):
        walk(who, 0, 0, 0, False, False, False, False)
    assert max(map(abs, apart(who.body.x, who.body.y, *at))) < 40 * M  # no wind takes it
    assert who.body.z - who.ground.top(who.body.x, who.body.y) < 100 * M


def test_never_farther_than_it_holds():
    who = pilot(RARE, away=60 * KM)
    who.life.charge = 12 * KM
    start = who.body.x
    for _ in range(200 * TICKS):
        walk(who, 0, 0, 0, False, False, False, False)
    assert who.life.charge == 0 and who.body.x - start <= 13 * KM
    assert rides.charge(who) and who.life.charge == 100 * KM


def test_a_hand_on_the_helm_goes_first():
    who = pilot(RARE, away=30 * KM)
    for _ in range(10 * TICKS):
        walk(who, 0, UNIT, 0, False, False, False, False)
    assert who.life.way_y > abs(who.life.way_x) and who.life.course == orbs.GOING
    for _ in range(20 * TICKS):
        walk(who, 0, 0, 0, False, False, False, False)
    assert who.life.way_x > 60_000


def test_both_sides_agree_on_it():
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    give(table, who, (BLIMP, 1), (SPIRIT_LAMP, 3), (orb(RARE), 1))
    assert rides.launch(who) and rides.set_orb(who, orb(RARE)) and rides.charge(who) and rides.bind(who, who.body.x + 5 * KM, who.body.y)
    pass_time(table, who, 30, STILL)
    quiet(table, who)
    other = table.guest(who.link).person
    assert (other.body.x, other.life.charge, other.life.course) == (who.body.x, who.life.charge, who.life.course) and who.link.refused == 0


# Those who sleep.


def leave(table, who):
    quiet(table, who)
    table.server.leave(who.link.number)


def other(table, who, name="Sly", east=2 * M):
    return enter(table.server, Body(who.body.x + east, who.body.y, who.body.z, grounded=True), LAND.twin(), 0, table.clock, name)[0]


def wait(table, *people, seconds=1):
    for _ in range(seconds * 8):
        table.pass_time(*people)
        table.server.live()


def table_with_wild():
    from world_base.world.creatures import Wild
    table = Table()
    table.server.wild = Wild(table.server._ground, random.Random(5))
    return table


def test_whoever_leaves_lies_there_and_can_be_seen():
    table = table_with_wild()
    who, _ = table.sit()
    sly = other(table, who)
    number, at = who.link.number, (who.body.x, who.body.y)
    leave(table, who)
    wait(table, sly, seconds=2)
    seen = {each.number: each for each in sly.crowds[max(sly.crowds)]}
    assert number in seen and seen[number].doing & SLEEPS and (seen[number].x, seen[number].y) == at
    assert sly.link.known[number].asleep
    back, _ = table.sit()
    assert back.link.number == number and (back.body.x, back.body.y) == at
    wait(table, sly, back, seconds=1)
    assert not sly.link.known[number].asleep and not table.server.asleep.all


def test_a_sleeper_can_be_robbed_of_everything():
    table = table_with_wild()
    who, _ = table.sit()
    settle(table, who)
    give(table, who, (things.IRON, 7))
    sly = other(table, who)
    leave(table, who)
    wait(table, sly, seconds=2)
    number = who.link.number
    asleep = table.server.asleep.all[number].person
    table.server._fight(sly.link.number, number, 10_000 * 64, (sly.body.x, sly.body.y, sly.body.z))
    assert asleep.life.falls == 1 and not count(asleep.life.bag, things.IRON)
    wait(table, sly, seconds=1)
    assert any(count(work.bag, things.IRON) == 7 for work in sly.ground.works.all.values())
    back, _ = table.sit()
    assert back.life.falls == 1 and not back.life.bag


def test_nobody_is_hurt_in_a_haven_or_a_peaceful_world():
    for peaceful in (False, True):
        table = table_with_wild()
        who, _ = table.sit()
        sly = other(table, who)
        table.server.pvp = not peaceful
        table.server.haven = () if peaceful else ((who.body.x, who.body.y),)
        leave(table, who)
        wait(table, sly)
        table.server._fight(sly.link.number, who.link.number, 10_000 * 64, (0, 0, 0))
        assert table.server.asleep.all[who.link.number].person.life.falls == 0


def test_a_blimp_flies_on_while_its_owner_sleeps(tmp_path):
    table = table_with_wild()
    server = table.server = Server(LAND.twin(), table.clock, Store(7, tmp_path), table.server.wild, dev=True)
    who, _ = table.sit()
    settle(table, who)
    give(table, who, (BLIMP, 1), (SPIRIT_LAMP, 3), (orb(LEGENDARY), 1))
    friend = other(table, who, "Fay")
    wait(table, who, friend)
    assert rides.launch(who) and rides.set_orb(who, orb(LEGENDARY)) and rides.charge(who) and rides.charge(who) and rides.bind(who, who.body.x + 600 * KM, who.body.y)
    wait(table, who, friend)
    found = rides.ride_near(friend)
    assert found and rides.join_ride(friend, found[0].number, found[1], max(friend.crowds))
    wait(table, who, friend)
    start, number, passenger = who.body.x, who.link.number, friend.link.number
    leave(table, who)
    leave(table, friend)
    assert friend.life.riding == rides.ABOARD
    for _ in range(300):  # five minutes, with nobody there
        table.now += 1
        server.live()
        server.live()
    asleep = server.asleep.all[number].person
    assert asleep.body.x - start > 40 * KM
    aboard = server.asleep.all[passenger].person
    assert math.hypot(*apart(asleep.body.x, asleep.body.y, aboard.body.x, aboard.body.y)) < 10 * M and abs(aboard.body.z - asleep.body.z) < 5 * M
    server.close()
    again = Server(LAND.twin(), table.clock, Store(7, tmp_path), None)
    assert len(again.asleep.all) == 2
    one, two = (again.asleep.all[again.asleep.of(name)].person for name in ("player", "Fay"))
    assert one.body.x == asleep.body.x and one.life.riding == rides.IN_BLIMP and one.life.course == orbs.GOING
    assert two.life.riding == rides.ABOARD and two.life.host == again.asleep.of("player")
    back, _ = enter(again, one.body, LAND.twin(), 0, table.clock, "player")
    assert back.life.riding == rides.IN_BLIMP and back.life.charge == asleep.life.charge


def test_a_changed_profile_does_not_fit_its_seal(tmp_path):
    store = Store(7, tmp_path)
    store.leave("Ann", Body(1, 2, 3), Life(bag=(1, 5)))
    store.leave("Bob", Body(1, 2, 3), Life(bag=(1, 5)))
    assert len(store.everyone()) == 2 and not store.broken
    with store._db:
        store._db.execute("UPDATE people SET life = replace(life, '[1, 5]', '[1, 5000]') WHERE name = 'Bob'")
    store.close()
    again = Store(7, tmp_path)
    assert len(again.everyone()) == 2 and again.broken == ["Bob"]


def test_a_save_from_before_has_no_seals_and_opens(tmp_path):
    store = Store(7, tmp_path)
    store.leave("Ann", Body(1, 2, 3), Life(bag=(1, 5)))
    with store._db:
        store._db.execute("ALTER TABLE people DROP COLUMN seal")
        store._db.execute("ALTER TABLE people DROP COLUMN host")
    store.close()
    again = Store(7, tmp_path)
    assert again.everyone()[0][2].bag == (1, 5) and not again.broken


# Physique.


def body_with(**has):
    who = flyer((things.STONE, 25), **has)
    return who


def seconds(who, many):
    for _ in range(many):
        who.tick += 64
        who.body.x += M
        who.life.fed, who.life.watered = max(who.life.fed, 1), max(who.life.watered, 1)
        needs.live(who)
        who.life.vigour = who.life.most_vigour


def test_a_load_and_a_full_belly_make_one_stronger():
    who = body_with()
    assert 2 * wagons.weight(who.life.bag) > wagons.carries(who.life)
    seconds(who, 100)
    assert who.life.physique == 100
    who.life.bag = (things.STONE, 5)  # less than half
    seconds(who, 100)
    assert who.life.physique == 100
    who.life.bag, who.life.riding = (things.STONE, 25), 3  # something else carries it
    seconds(who, 100)
    assert who.life.physique == 100


def test_an_hour_of_it_is_a_percent_of_load_and_of_harm():
    from world_base.world import mods
    who = body_with()
    who.life.held = 9
    was, hit = wagons.carries(who.life), sum(mods.honed(who.life, 64_000, 0))
    who.life.physique = 50 * 3600
    assert who.life.brawn == 50 and wagons.carries(who.life) == was * 150 // 100
    assert sum(mods.honed(who.life, 64_000, 0)) == hit * 150 // 100
    who.life.held = 1  # a wand does not care
    wand = sum(mods.honed(who.life, 64_000, 1))
    who.life.physique = 0
    assert sum(mods.honed(who.life, 64_000, 1)) == wand


def test_hunger_eats_it_slowly():
    who = body_with()
    who.life.physique, who.life.fed = 100 * 3600, 0
    seconds(who, 3600 // 10)
    assert 100 * 3600 * 97 // 100 < who.life.physique < 100 * 3600
    assert EAST and pytest and put
