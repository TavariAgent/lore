"""Boats and engines, on both sides at once."""

import itertools
import math
from types import SimpleNamespace

from world_base.tests.test_confirm import HEATH, HOME, LAND, Table
from world_base.tests.test_lakes import NEAR
from world_base.tests.test_things import give, put, settle, way
from world_base.world import rides, things
from world_base.world.actions import fill_lamp, sit, walk
from world_base.world.body import AFLOAT, TICKS, UNIT, Body
from world_base.world.confirm import BUNDLE, Person, enter
from world_base.world.crafts import discard
from world_base.world.creatures import Wild
from world_base.world.life import Life
from world_base.world.planet import FACE_STEPS, apart
from world_base.world.ring import QUAD_BITS
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.rides import HELM, ABOARD, IN_BLIMP, IN_BOAT, ON_ENGINE, ON_FOOT, PUSHED, SPIRIT_FAR, alight, board, carried, join_ride, launch, ride_near, way_of
from world_base.world.winds import wind
from world_base.world.terrain import NORTH, POLE_SEA
from world_base.world.things import BOAT, ENGINE, LAMP, SPIRIT_LAMP, count
from world_base.world.works import BY_NAME, Work, numbered, settled

LAKE = next(each for each in NEAR if each.sort == 1)
EAST, STILL = (UNIT, 0, 0, False, False, False, False), (0, 0, 0, False, False, False, False)


def pass_time(table, who, seconds, wish):
    for _ in range(round(seconds * TICKS) // 8):
        table.pass_time(who, wish=wish)
        table.server.live()


def same(table, who):
    settle(table, who, ticks=16 * TICKS)  # until it has come to rest
    other = table.guest(who.link).person
    assert who.link.refused == 0 and (other.body.x, other.body.y, other.body.z) == (who.body.x, who.body.y, who.body.z)
    assert all(getattr(other.life, name) == getattr(who.life, name) for name in (
        "bag", "steam", "riding", "drift_x", "drift_y", "pace", "way_x", "way_y"))


def test_a_boat_crosses_a_lake_and_stops_at_the_shore():
    table = Table()
    who, _ = table.sit()
    x, y = LAKE.x << QUAD_BITS, LAKE.y << QUAD_BITS
    put(table, who, x, y, LAKE.level + AFLOAT)
    assert not board(who)  # what in?
    give(table, who, (BOAT, 1))
    assert board(who) and who.life.riding == IN_BOAT
    pass_time(table, who, 6, EAST)
    gone = apart(x, y, who.body.x, who.body.y)[0]
    assert 6 * 5 * M < gone < 6 * 9 * M and who.body.z == LAKE.level + rides._FLOOR
    drifting = who.life.drift_x
    pass_time(table, who, 0.5, STILL)
    assert 0 < who.life.drift_x < drifting  # it glides on for a while
    pass_time(table, who, 60, EAST)
    assert who.life.drift_x == 0 and who.life.riding == IN_BOAT  # aground
    assert rides.afloat(who.ground, who.body.x, who.body.y)
    same(table, who)
    assert alight(who) and count(who.life.bag, BOAT) == 1
    pass_time(table, who, 6, EAST)
    assert who.ground.height(who.body.x, who.body.y) >= LAKE.level  # and out on foot
    same(table, who)


def drive(table, *what):
    who, _ = table.sit()
    put(table, who, *HEATH)
    give(table, who, (ENGINE, 1), *what)
    assert board(who) and who.life.riding == ON_ENGINE and not board(who)
    return who


def test_an_engine_burns_spirits_and_without_one_pushes():
    table = Table()
    who = drive(table)
    start = who.body.x
    pass_time(table, who, 6, EAST)
    pushed = who.body.x - start
    assert 4 * M < pushed < 6 * 3 * M
    settle(table, who, ticks=TICKS)
    give(table, who, (SPIRIT_LAMP, 1))
    pass_time(table, who, 12, EAST)
    assert who.body.x - start - pushed > 120 * M
    assert count(who.life.bag, SPIRIT_LAMP) == 0 and count(who.life.bag, LAMP) == 1 and SPIRIT_FAR - 400 * M < who.life.steam < SPIRIT_FAR
    same(table, who)
    assert who.life.pace == 0 and who.life.riding


def test_it_floats_a_metre_over_whatever_there_is():
    table = Table()
    who = drive(table, (SPIRIT_LAMP, 3))
    gaps, along = [], who.body.x
    for _ in range(60):
        pass_time(table, who, 0.5, (UNIT, 0, 0, False, True, False, False))
        gaps.append(who.body.z - who.ground.top(who.body.x, who.body.y))
    assert min(gaps) > M // 5 and sorted(gaps)[len(gaps) * 3 // 4] < 4 * M  # over a tree now and then, and down again
    assert who.body.x - along > 500 * M
    same(table, who)


def test_it_crosses_water():
    table = Table()
    who, _ = table.sit()
    put(table, who, (LAKE.x - LAKE.wide * 2) << QUAD_BITS, LAKE.y << QUAD_BITS)
    give(table, who, (ENGINE, 1), (SPIRIT_LAMP, 1))
    assert board(who)
    over = 0
    for _ in range(80):
        pass_time(table, who, 0.5, EAST)
        water = who.ground.water(who.body.x, who.body.y)
        if who.ground.height(who.body.x, who.body.y) < water:
            over += 1
            assert water < who.body.z < water + 6 * M
    assert over > 10
    same(table, who)


def test_one_steers_and_brakes_and_turns_round():
    table = Table()
    who = drive(table, (SPIRIT_LAMP, 2))
    pass_time(table, who, 6, EAST)
    fast = who.life.pace
    pass_time(table, who, 6, (0, UNIT, 0, False, False, False, False))
    assert who.life.way_y > 9 * abs(who.life.way_x)  # round to the north, and not at once
    pass_time(table, who, 0.75, (0, -UNIT, 0, False, False, False, False))
    assert who.life.pace < fast * 9 // 10 and who.life.way_y > 0  # it brakes first
    pass_time(table, who, 9, (0, -UNIT, 0, False, False, False, False))
    assert who.life.way_y < 0 and who.life.pace > fast // 2
    same(table, who)


def test_meditating_at_the_helm_drives_it():
    table = Table()
    who = drive(table)
    assert walk(who, *STILL) and sit(who, True, *way(1, 0)[:2])
    start = who.body.x
    pass_time(table, who, 20, EAST)
    assert who.life.sitting and who.life.steam >= 0 and who.life.vigour == who.life.most_vigour
    assert who.body.x - start > 20 * (HELM - 5) * M  # near enough what sitting is good for
    settle(table, who, ticks=TICKS)
    assert sit(who, False, *way(1, 0)[:2])
    pass_time(table, who, 30, EAST)
    assert who.life.steam == 0 and who.life.pace <= PUSHED * 11 // 10  # nobody feeds it now
    same(table, who)


def test_a_chain_near_by_feeds_it_more():
    table = Table()
    who = drive(table)
    who.life.sitting, who.life.harmony, who.life.joined = 1, 10, who.tick + 1000
    rides._stoke(who, False)
    more = who.life.steam
    who.life.steam = who.life.harmony = 0
    rides._stoke(who, False)
    assert more > who.life.steam > 0


def test_a_wall_is_climbed_and_not_gone_through():
    table = Table()
    who = drive(table, (SPIRIT_LAMP, 1))
    x, y = who.body.x + 30 * M, who.body.y
    for n in range(-3, 4):
        spot = settled(x, y + n * 3 * M, LAND.height(x, y))
        work = Work(numbered(BY_NAME["stone wall"], *spot, 1), BY_NAME["stone wall"], *spot, 1, 1, stands=True)
        for ground in (table.server._ground, who.ground):
            ground.works.put(work.number, work)
    highest = 0
    for _ in range(80):
        pass_time(table, who, 0.125, EAST)
        if abs(who.body.x - x) < M:
            highest = max(highest, who.body.z - LAND.height(x, y))
    assert highest > 2 * M and who.body.x > x + 5 * M
    same(table, who)


def test_what_is_thrown_away_is_not_ridden():
    table = Table()
    who, _ = table.sit()
    give(table, who, (ENGINE, 1))
    assert board(who) and discard(who, ENGINE, 1)
    pass_time(table, who, 1, STILL)
    assert not who.life.riding
    same(table, who)


def test_a_spirit_fills_one_lamp():
    table = Table()
    who, _ = table.sit()
    fill_lamp(who.life)
    assert who.life.bag == ()
    things.receive(who.life, LAMP, 2)
    fill_lamp(who.life)
    assert count(who.life.bag, LAMP) == 1 and count(who.life.bag, SPIRIT_LAMP) == 1


def test_others_see_what_one_rides():
    from world_base.world.confirm import DRIVES, SAILS
    table = Table()
    a, _ = table.sit()
    b, _ = table.sit(east=3 * M)
    give(table, a, (ENGINE, 1))
    assert board(a)
    settle(table, a, b, ticks=TICKS)
    seen, = table.server._crowd(b.link.number)
    assert seen.doing & DRIVES and not seen.doing & SAILS


def test_one_may_sit_in_a_boat():
    table = Table()
    who, _ = table.sit()
    put(table, who, LAKE.x << QUAD_BITS, LAKE.y << QUAD_BITS, LAKE.level + AFLOAT)
    give(table, who, (BOAT, 1))
    assert board(who) and walk(who, *STILL) and sit(who, True, *way(1, 0)[:2])
    pass_time(table, who, 2, STILL)
    assert who.life.sitting and who.life.riding == IN_BOAT
    same(table, who)


def test_winds_turn_with_height_and_are_the_same_for_all():
    x, y = HOME
    at = [wind(LAND.seed, x, y, z * M, z * M) for z in range(200, 1500, 150)]
    assert all(2 * M // 3 < math.hypot(*each) < 16 * M for each in at)
    turns = [math.remainder(math.atan2(*b) - math.atan2(*a), math.tau) for a, b in itertools.pairwise(at)]
    assert all(0.6 < turn < 1.0 for turn in turns)  # an eighth, to the right
    assert math.hypot(*wind(LAND.seed, x, y, 500 * M, 0)) < 2
    near = [wind(LAND.seed, x + i * 40 * M, y, 500 * M, 500 * M) for i in range(200)]
    assert max(math.dist(a, b) for a, b in itertools.pairwise(near)) < M


def flyer(bag=(things.BLIMP, 1), **has):
    who = Person(Body(*HOME, LAND.height(*HOME), grounded=True), LAND.twin(), life=Life(bag=bag, **has))
    return who


def test_a_blimp_rises_drifts_with_the_wind_and_lands():
    who = flyer()
    assert launch(who) and who.life.riding == IN_BLIMP
    start, low = (who.body.x, who.body.y), who.body.z
    for _ in range(10 * TICKS):
        walk(who, 0, 0, 0, False, False, False, False)
    assert (who.body.x, who.body.y) == start  # tied to the ground
    for _ in range(60 * TICKS):
        walk(who, 0, 0, UNIT, True, False, False, False)
    up = who.body.z - low
    assert 600 * M < up < 900 * M
    before = who.body.x, who.body.y
    for _ in range(20 * TICKS):
        walk(who, 0, 0, 0, False, False, False, False)
    went = who.body.x - before[0], who.body.y - before[1]
    blows = wind(LAND.seed, *before, who.body.z, up)
    assert math.hypot(*went) > 20 * M and abs(math.remainder(math.atan2(*went) - math.atan2(*blows), math.tau)) < 0.5
    for _ in range(120 * TICKS):
        walk(who, 0, 0, -UNIT, False, False, False, False)
    assert who.body.z - who.ground.top(who.body.x, who.body.y) <= 2 * M


def test_a_spirit_drives_it_through_the_wind():
    still, driven = flyer(), flyer((things.BLIMP, 1, things.SPIRIT_LAMP, 1) if things.BLIMP < things.SPIRIT_LAMP else (things.SPIRIT_LAMP, 1, things.BLIMP, 1))
    for who in (still, driven):
        launch(who)
        for _ in range(20 * TICKS):
            walk(who, 0, 0, UNIT, True, False, False, False)
        for _ in range(20 * TICKS):
            walk(who, UNIT, 0, 0, False, True, False, False)
    assert driven.body.x - still.body.x > 150 * M and things.count(driven.life.bag, things.LAMP) == 1


def friends():
    table = Table(0.04)
    table.server.wild = Wild(table.server._ground)
    one, _ = table.sit()
    two, _ = enter(table.server, Body(one.body.x + M, one.body.y, one.body.z, grounded=True), LAND.twin(), 0.04, table.clock, "Pip")
    settle(table, one, two, ticks=64)
    return table, one, two


def test_a_friend_rides_along_and_gets_off():
    table, one, two = friends()
    give(table, one, (things.ENGINE, 1), (things.SPIRIT_LAMP, 1))
    assert board(one)
    settle(table, one, two, ticks=64)
    found = ride_near(two)
    assert found and found[0].number == one.link.number
    assert join_ride(two, found[0].number, found[1], max(two.crowds)) and not join_ride(two, found[0].number, 1, max(two.crowds))
    start = two.body.x, two.body.y
    for _ in range(8 * TICKS // BUNDLE):
        for _ in range(BUNDLE):
            walk(one, 0, UNIT, 0, False, False, False, False)
        carried(two, max(two.crowds))
        for _ in range(BUNDLE):
            walk(two, 0, 0, 0, False, False, False, False)
        table.now += BUNDLE / TICKS
        table.server.live()
        assert one.link.listen() and two.link.listen()
    assert two.body.y - start[1] > 60 * M and abs(two.body.y - one.body.y) < 20 * M
    assert two.life.riding == ABOARD and not two.link.refused and not table.guest(two.link).flags
    assert alight(one)
    settle(table, one, two, ticks=64)
    assert carried(two, max(two.crowds)) and two.life.riding == ON_FOOT and not two.life.host
    settle(table, one, two, ticks=128)
    assert not two.link.refused and not one.link.refused


def test_nobody_gets_into_a_ride_that_is_not_there():
    table, one, two = friends()
    assert ride_near(two) is None and not join_ride(two, one.link.number, 0, max(two.crowds))
    assert not join_ride(two, 99, 0, max(two.crowds)) and not carried(two, max(two.crowds))
    ways = [way_of(turn) for turn in range(0, 65536, 997)]
    assert all(1000 < math.hypot(*way) < 1050 for way in ways)
    for turn, way in zip(range(0, 65536, 997), ways, strict=True):
        assert abs(math.remainder(math.atan2(*way) - turn / 65536 * math.tau, math.tau)) < 0.08


def test_two_who_sit_down_at_once_sort_it_out():
    table, one, two = friends()
    three, _ = enter(table.server, Body(one.body.x - M, one.body.y, one.body.z, grounded=True), LAND.twin(), 0.04, table.clock, "Pop")
    settle(table, one, two, three, ticks=64)
    give(table, one, (things.ENGINE, 1))
    assert board(one)
    settle(table, one, two, three, ticks=64)
    for who in (two, three):
        assert join_ride(who, one.link.number, 0, max(who.crowds))
    for _ in range(12):
        settle(table, one, two, three, ticks=16)
        assert all(carried(who, max(who.crowds)) for who in (two, three))
    assert (two.life.seat, three.life.seat) == (0, 1) and not two.link.refused and not three.link.refused


def test_whoever_left_as_a_passenger_comes_back_on_foot(tmp_path):
    table, one, two = friends()
    give(table, one, (things.ENGINE, 1))
    assert board(one)
    settle(table, one, two, ticks=64)
    assert join_ride(two, one.link.number, 3, max(two.crowds))
    settle(table, one, two, ticks=64)
    kept = table.guest(two.link).person.life
    table.server._store = SimpleNamespace(find=lambda name: (two.body, kept), leave=lambda *_: None, fates=lambda name: [0] * 6, style=lambda name: ("", ""))
    welcome = table.server.join("Pip", two.body)
    assert not welcome.life.riding and not welcome.life.host and not welcome.life.seat


def _fastest(who, seconds, wish):
    most, x, y = 0.0, who.body.x, who.body.y
    for _ in range(seconds * 2):
        for _ in range(TICKS // 2):
            assert walk(who, *wish)
        dx, dy = apart(x, y, who.body.x, who.body.y)
        most, x, y = max(most, math.hypot(dx, dy) * 2 / M * 3.6), who.body.x, who.body.y
    return most


def test_a_blimp_reaches_a_thousand_and_not_more():
    who = flyer(tuple(part for each in sorted({things.BLIMP: 1, SPIRIT_LAMP: 9}.items()) for part in each))
    assert launch(who)
    low = _fastest(who, 6, (UNIT, 0, 0, False, True, False, False))
    assert low < 250  # there is too much in the way down here
    who.body.z = who.ground.top(who.body.x, who.body.y) + 2500 * M
    assert 900 < _fastest(who, 60, (UNIT, 0, 0, False, True, False, False)) < 1010
    assert not who.life.winded  # nobody rows it


def test_the_land_ahead_is_read_in_good_time_and_not_after_a_hop():
    ground, read = LAND.twin(), []
    ground.top = lambda x, y: read.append((x, y)) or 0
    ground.scout(*HOME, 278 * M, 0)
    assert 30 < len(read) < 200 and min(x for x, _ in read) == HOME[0] + 3 * 278 * M
    read.clear()
    ground.scout(*HOME, 3_800_000 * M, 0)  # an admin went to a pole
    assert not read


def test_an_engine_reaches_750_over_open_water_and_not_more():
    who = flyer()
    who.life.bag = (ENGINE, 1, SPIRIT_LAMP, 9) if ENGINE < SPIRIT_LAMP else (SPIRIT_LAMP, 9, ENGINE, 1)
    who.body.x, who.body.y = 2 * FACE_STEPS * NORTH + FACE_STEPS // 2 + ((POLE_SEA[0] + POLE_SEA[1]) // 2 << QUAD_BITS), FACE_STEPS // 2
    who.body.z = who.ground.top(who.body.x, who.body.y) + M
    assert board(who) and who.life.riding == ON_ENGINE
    assert 650 < _fastest(who, 80, (0, UNIT, 0, False, True, False, False)) < 760
