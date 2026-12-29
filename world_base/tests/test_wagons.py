"""Wagons, and what things weigh, on both sides at once."""

import math
from dataclasses import replace

from world_base.tests.test_confirm import LAND, Table
from world_base.tests.test_lakes import NEAR
from world_base.tests.test_rides import EAST, STILL, pass_time
from world_base.tests.test_things import give, put, quiet, settle
from world_base.world import rides, things, wagons
from world_base.world.actions import walk
from world_base.world.body import AFLOAT, TICKS, Body
from world_base.world.confirm import Server, enter
from world_base.world.crafts import batter, bring, drag, keep, lock, outline
from world_base.world.planet import apart
from world_base.world.ring import QUAD_BITS
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store
from world_base.world.works import BY_NAME, PIECES, settled

HAND, SPRING, SCREW = (BY_NAME[name] for name in ("hand cart", "spring cart", "air screw"))


def build(table, who, kind, aside=2 * M):
    give(table, who, *PIECES[kind].of)
    x, y = who.body.x, who.body.y + aside
    x, y, z = settled(x, y, max(who.ground.footing(x, y, who.body.z + M), who.ground.water(x, y)))
    assert outline(who, kind, x, y, z, 0)
    number = next(number for number, work in who.ground.works.all.items() if work.kind == kind and not work.stands)
    settle(table, who, ticks=TICKS)
    assert bring(who, number)
    settle(table, who, ticks=TICKS)
    return number


def of(who, number):
    return who.ground.works.all[number]


def other(table, who):
    """Somebody else, a metre away."""
    return enter(table.server, Body(who.body.x + M, who.body.y, who.body.z, grounded=True), LAND.twin(), 0, table.clock, "Sly")[0]


def behind(who, number):
    work = of(who, number)
    return math.hypot(*apart(who.body.x, who.body.y, work.x, work.y)) / M


def test_a_wagon_is_built_filled_and_pulled():
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    number = build(table, who, HAND)
    assert of(who, number).stands and of(who, number).open  # one walks through it
    give(table, who, (things.STONE, 200))
    assert keep(who, number, things.STONE, 150) and not keep(who, number, things.STONE, 1)  # 600 kg and no more
    assert drag(who, number)
    start = of(who, number)
    pass_time(table, who, 5, EAST)
    assert behind(who, number) < 3 and apart(start.x, start.y, of(who, number).x, of(who, number).y)[0] > 5 * M
    settle(table, who)
    assert of(who, number) == table.server._ground.works.all[number]


def test_it_has_so_many_slots():
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    number = build(table, who, HAND)
    kinds = [things.WOOD, things.PLANK, things.STICK, things.STONE, things.EARTH, things.BRICK, things.COAL, things.COPPER, things.IRON, things.CORD, things.HERB, things.GLASS, things.ICE]
    give(table, who, *((thing, 1) for thing in kinds))
    done = [keep(who, number, thing, 1) for thing in kinds]
    assert done == [True] * 12 + [False]
    assert keep(who, number, kinds[0], -1)


def test_a_full_one_is_slower_and_a_spring_cart_less_so():
    paces = {}
    for kind in (0, HAND, SPRING):
        table = Table()
        who, _ = table.sit()
        settle(table, who)
        if kind:
            number = build(table, who, kind)
            much = PIECES[kind].bears * 10 // wagons.WEIGHS[things.STONE]
            for _ in range(much // 100):
                give(table, who, (things.STONE, 100))
                assert keep(who, number, things.STONE, 100)
            assert drag(who, number)
        x = who.body.x, who.body.y
        pass_time(table, who, 4, EAST)
        paces[kind] = apart(*x, who.body.x, who.body.y)[0]
    assert paces[HAND] < 0.75 * paces[0] and paces[HAND] < paces[SPRING] < paces[0]


def test_what_one_carries_weighs():
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    assert wagons.burden(who.life) == 100
    give(table, who, (things.STONE, 120))
    assert 25 < wagons.burden(who.life) < 60
    x = who.body.x, who.body.y
    pass_time(table, who, 4, EAST)
    slow = apart(*x, who.body.x, who.body.y)[0]
    assert 0 < slow < 14 * M
    settle(table, who)
    give(table, who, (things.STONE, 800))
    assert wagons.burden(who.life) == wagons.SLOWEST
    assert all(each >= 0 for each in wagons.WEIGHS.values()) and wagons.weight((things.BLIMP, 1)) == 0


def test_a_locked_one_goes_nowhere_with_a_stranger():
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    number = build(table, who, HAND)
    thief = other(table, who)
    settle(table, who, thief)
    assert lock(who, number, 1, 2, 3, 4, 5)
    settle(table, who, thief)
    assert not drag(thief, number) and drag(who, number)


def test_everybody_sees_who_pulls():
    """Their hands are on the shafts then: see poses.py."""
    from world_base.world.confirm import PULLS
    from world_base.world.wire import pack, unpack
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    number = build(table, who, HAND)
    friend = other(table, who)
    for pulls in (True, False):
        assert drag(who, number if pulls else 0)
        settle(table, who, friend)
        seen, = table.server._crowd(friend.link.number)
        assert bool(seen.doing & PULLS) is pulls and unpack(pack(seen)) == seen


def test_it_comes_along_in_a_boat_and_out_of_it_again():
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    number = build(table, who, HAND)
    give(table, who, (things.WOOD, 5), (things.BOAT, 1))
    assert keep(who, number, things.WOOD, 5) and drag(who, number)
    lake = next(each for each in NEAR if each.sort == 1)
    quiet(table, who)
    x, y = lake.x << QUAD_BITS, lake.y << QUAD_BITS
    put(table, who, x, y, lake.level + AFLOAT)
    for ground in {id(each): each for each in (who.ground, table.server._ground)}.values():  # the wagon too
        ground.works.put(number, replace(of(who, number), x=x, y=y, z=lake.level))
    who.life.dragging = table.guest(who.link).person.life.dragging = number
    assert rides.board(who)
    pass_time(table, who, 1, STILL)
    assert of(who, number).aboard and who.life.hitched == number and not who.life.dragging
    assert not keep(who, number, things.WOOD, -1)  # out of reach
    pass_time(table, who, 4, EAST)
    assert rides.alight(who)
    pass_time(table, who, 1, STILL)
    assert not of(who, number).aboard and behind(who, number) < 3 and who.life.dragging == number and of(who, number).bag == (things.WOOD, 5)
    settle(table, who)
    assert of(who, number) == table.server._ground.works.all[number]


def test_an_air_screw_goes_over_water():
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    number = build(table, who, SCREW)
    assert drag(who, number)
    pass_time(table, who, 3, EAST)
    work = of(who, number)
    assert work.z - who.ground.footing(work.x, work.y, work.z) >= wagons.HOVERS - M // 2 and behind(who, number) < 3


def test_where_it_got_to_is_written_down(tmp_path):
    table = Table()
    table.server = Server(LAND.twin(), table.clock, Store(7, tmp_path), dev=True)
    who, _ = table.sit()
    settle(table, who)
    number = build(table, who, HAND)
    assert drag(who, number)
    pass_time(table, who, 4, EAST)
    settle(table, who, ticks=3 * TICKS)
    table.server.close()
    kept = Store(7, tmp_path).works()[0]
    assert kept == of(who, number) and kept.x > 0


def test_metal_stops_an_axe_for_long_and_earth_costs_only_digging():
    named = {piece.name: piece for piece in PIECES}
    assert named["steel wall"].hale > named["iron wall"].hale > 5 * named["stone wall"].hale
    assert not named["iron wall"].burns and not named["earth wall"].burns and not named["hand cart"].burns
    assert named["earth block"].of == ((things.EARTH, 1),)
    assert [PIECES[i].name for i in range(BY_NAME["ghost slab"] + 1)][-1] == "ghost slab"  # a save knows them by number


def test_one_hears_somebody_break_a_wall():
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    build(table, who, BY_NAME["iron wall"])
    thief = other(table, who)
    settle(table, who, thief)
    number = next(iter(who.ground.works.all))
    assert batter(thief, number)
    settle(table, who, thief)
    assert [work.number for work in who.link.battered] == [number] and not thief.link.battered


def test_whoever_loses_a_cart_is_told():
    """Flying lets go of it. Nothing said so, and one walked on with swinging arms."""
    from world_base.view.hands import slipped
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    number = build(table, who, HAND)
    assert drag(who, number) and slipped(of(who, number), who.life, False) is None
    assert walk(who, 0, 0, 0, False, False, True, False) and not who.life.dragging
    assert slipped(of(who, number), who.life, True) == ("You let go of the hand cart", "It cannot come along while you fly")
    assert "lost hold of the hand cart" in slipped(of(who, number), who.life, False)[0]
    assert slipped(None, who.life, False)[0] == "You lost hold of it"
    who.life.riding = 1
    assert slipped(of(who, number), who.life, False) is None  # it is stowed, and comes along
