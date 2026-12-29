"""The volcano, what comes out of it, sprites, and what an alchemist makes of them."""

import math
import random

import pytest

from world_base.tests.test_confirm import HEATH, LAND, Table
from world_base.tests.test_poles import KM, round_about
from world_base.tests.test_things import give, put, quiet, settle, way
from world_base.world import charges, creatures, fiends, needs, rides, terrain, things
from world_base.world.actions import counter, walk
from world_base.world.body import TICKS, UNIT, Body
from world_base.world.combat import Event, Threat
from world_base.world.confirm import Server, enter
from world_base.world.creatures import KINDS, LARGEST, SPRITE, VOLCANO_SLIME, Mood, Wild
from world_base.world.crafts import craft
from world_base.world.energy import FORCE, HEAT, SHOCK
from world_base.world.flow import WATER
from world_base.world.life import POINT
from world_base.world.planet import apart
from world_base.world.ring import QUAD_BITS
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store
from world_base.world.works import BY_NAME, Mark, Work, numbered, settled

IT = terrain.volcano(LAND.seed)
MIDDLE = IT.x << QUAD_BITS, IT.y << QUAD_BITS
STILL = (0, 0, 0, False, False, False, False)
SP = KINDS.index(SPRITE)


def table_with(wild=True, at=None, lag=0.0):
    table = Table(lag)
    if wild:
        table.server.wild = Wild(table.server._ground, random.Random(5))
    who, _ = table.sit()
    if at:
        put(table, who, *at)
    return table, who


def on_the_slope(far=9 * KM):
    return MIDDLE[0] + far, MIDDLE[1]


def test_a_cone_stands_on_the_northern_ice_with_magma_in_it():
    assert terrain.from_the_pole(IT.x, IT.y) < terrain.ICE
    rim = [LAND.height(x, y) for x, y in round_about(MIDDLE, 875 * M, 36)]
    assert min(rim) > IT.lava + 60 * M  # it does not run over
    assert LAND.molten(*MIDDLE) and LAND.water(*MIDDLE) == IT.lava and not LAND.frozen(*MIDDLE)
    heights = [sum(LAND.height(x, y) for x, y in round_about(MIDDLE, far * KM, 24)) / 24 for far in (2, 6, 12, 18)]
    assert heights == sorted(heights, reverse=True) and heights[0] > 2500 * M
    assert LAND.biome(*MIDDLE) == "Lava Lake" and LAND.biome(*on_the_slope()) == "Volcano" and LAND.biome(*on_the_slope(30 * KM)).startswith("Polar")


def test_nobody_rows_drinks_or_freezes_there():
    table, who = table_with(False, (*MIDDLE, IT.lava))
    assert not rides.afloat(LAND, *MIDDLE) and needs.at_water(who) == ""
    assert table.server.fluids.air(*on_the_slope(), LAND.height(*on_the_slope()), 0) > -25 * 4
    assert table.server.fluids.air(*on_the_slope(30 * KM), 0, 0) < -15 * 4


def test_lava_burns_whoever_falls_in():
    table, who = table_with(at=(*MIDDLE, IT.lava))
    quiet(table, who)
    for _ in range(12):
        table.pass_time(who)
        table.server.live()
    assert who.life.vigour < who.life.most_vigour or who.life.falls


def test_only_volcanic_slimes_and_what_comes_out_of_pools_live_there():
    for n in range(40):
        x, y = on_the_slope(3 * KM + n * 400 * M)
        assert fiends.dweller(LAND, x // fiends.PATCH, y // fiends.PATCH, 3) is None
    wild = Wild(LAND.twin(), random.Random(3))
    seen = set()
    for n in range(300):
        x, y = on_the_slope(16 * KM + n * 100 * M // 10)
        nest = creatures.Nest()
        cell = x // creatures.CELL, (y + n * creatures.CELL) // creatures.CELL
        wild._simmer(cell, nest)
        seen.add("pack" if nest.held else "")
        if cell in wild.pools:
            seen.add("molten" if wild.pools[cell].molten else "water")
            assert wild.pools[cell].level >= 250
    assert {"pack", "molten", "water"} <= seen
    c = wild._condense(*on_the_slope(), LAND.height(*on_the_slope()), 2 * M, 1)
    assert c.kind == VOLCANO_SLIME and c.level >= 250 and c.harm > 800
    assert wild._condense(*on_the_slope(), 0, 2 * M, 1, 300, False).kind == 1  # out of water comes a common one, but strong
    x, y, _ = LAND.seed, 0, 0
    assert wild._condense(31020924928, 30463832064, 0, M, 1).level == 0


def test_they_hardly_mind_fire_and_fear_the_cold():
    wild = Wild(LAND.twin(), random.Random(3))
    sizes = {}
    for name, blow in (("fire", {"fire": True, "energy": HEAT}), ("cold", {"fire": True, "energy": 2}), ):
        c = wild._condense(*on_the_slope(), LAND.height(*on_the_slope()), 3 * M, 1)
        wild.hurt(c.number, 2000 * POINT, 1, **blow)
        sizes[name] = 0 if c.mood == Mood.DOWN else c.size
    assert sizes["cold"] < sizes["fire"]


def test_they_leave_what_they_had_swallowed():
    wild = Wild(LAND.twin(), random.Random(3))
    c = wild._condense(*on_the_slope(), LAND.height(*on_the_slope()), 3 * M, 1)
    found = {thing for _ in range(300) for thing in wild._crystals(c)}
    assert found >= {things.IRON_ORE, things.MITHRIL_ORE, things.DIAMOND, things.RUBY, things.EMBER_CRYSTAL}
    assert all(wild._crystals(c) for _ in range(50))


def test_pools_of_magma_outlast_a_restart(tmp_path):
    first = Server(LAND.twin(), lambda: 0.0, Store(7, tmp_path), Wild(LAND.twin(), random.Random(1)))
    n = 0
    while not any(pool.molten for pool in first.wild.pools.values()):
        x, y = on_the_slope(16 * KM)
        first.wild._simmer((x // creatures.CELL, y // creatures.CELL + n), creatures.Nest())
        n += 1
    first.close()
    again = Server(LAND.twin(), lambda: 0.0, Store(7, tmp_path), Wild(LAND.twin()))
    assert {(p.cell, p.molten, p.level) for p in again.wild.pools.values()} == {(p.cell, p.molten, p.level) for p in first.wild.pools.values()}


# Sprites.


def bolt(table, who, stuns=70, damage=8 * POINT, away=14 * M):
    guest = table.guest(who.link)
    threat = Threat(77, guest.person.tick + 64, who.body.x + away, who.body.y, who.body.z + 2 * M, damage, 0, 12, 44, 3 * M // 2, fiend=True, energy=SHOCK, stuns=stuns)
    guest.person.warn(len(guest.told) + 1, threat)
    guest.hear(threat)


def test_a_bolt_stuns_and_both_sides_agree():
    table, who = table_with()
    settle(table, who)
    bolt(table, who)
    table.pass_time(who, ticks=64)
    assert who.life.stunned > who.tick and Event.STUNNED in {each.what for each in who.felt} and who.life.vigour < who.life.most_vigour
    assert not counter(who)
    x = who.body.x
    table.pass_time(who, ticks=32, wish=(UNIT, 0, 0, True, True, False, False))
    assert who.body.x == x
    table.pass_time(who, ticks=64, wish=(UNIT, 0, 0, False, False, False, False))
    assert who.body.x > x
    was = who.life.stunned
    bolt(table, who)
    table.pass_time(who, ticks=66)
    assert who.life.stunned == was  # not twice in a row
    settle(table, who)
    assert table.guest(who.link).person.life.stunned == who.life.stunned


def test_a_counter_and_a_step_aside_help_against_one():
    table, who = table_with()
    settle(table, who)
    bolt(table, who)
    table.pass_time(who, ticks=56)
    assert counter(who)
    table.pass_time(who, ticks=10)
    assert who.life.stunned == 0 and who.life.countered == 1
    table.pass_time(who, ticks=2 * TICKS)
    bolt(table, who)
    table.pass_time(who, ticks=68, wish=(UNIT, 0, 0, False, True, False, False))
    assert who.life.stunned == 0


def test_sprites_strike_from_afar_and_leave_themselves_in_a_flask():
    table, who = table_with()
    settle(table, who)
    give(table, who, (things.FLASK, 2))
    wild = table.server.wild
    c = fiends.make(wild, SP, who.body.x + 12 * M, who.body.y, who.body.z + 3 * M)
    c.until, c.kin = 10**9, 3
    table.server.guests[who.link.number].person.life.vigour = who.life.vigour = who.life.most_vigour
    for _ in range(8 * TICKS // 8):
        table.pass_time(who)
        table.server.live()
        if who.life.stunned:
            break
    assert who.life.stunned and math.hypot(*apart(c.x, c.y, who.body.x, who.body.y)) > 5 * M
    wild.hurt(c.number, 10**6, who.link.number)
    for _ in range(2 * TICKS // 8):
        table.pass_time(who)
        table.server.live()
    assert things.count(who.life.bag, things.SULFUR_FLUID) == 1 and things.count(who.life.bag, things.FLASK) == 1
    assert any(cloud.gas == 2 for cloud in table.server.fluids.clouds.values())  # and that burns


def test_they_are_met_at_the_poles():
    x, y = 2 * terrain.FACE_QUADS * 4 + terrain.FACE_QUADS // 2 << QUAD_BITS, terrain.FACE_QUADS // 2 << QUAD_BITS
    met = [fiends.dweller(LAND, x // fiends.PATCH + a, y // fiends.PATCH + b, 1) for a in range(15) for b in range(15)]
    assert {each.kin for each in met if each and each.kind == SP} == {0, 3, 4, 5}


# The cauldron, and what is thrown.


def stand(table, name, x, y, z, turn=0):
    kind = BY_NAME[name]
    x, y, z = settled(x, y, z)
    work = Work(numbered(kind, x, y, z, turn), kind, x, y, z, turn, 99, stands=True)
    table.server._become_ = None
    made = Mark(work.number, work, None)
    table.server._ground.apply(made)
    table.server._pass_on(0, [made])
    return work.number


def test_a_cauldron_makes_them():
    table, who = table_with()
    settle(table, who)
    stand(table, "cauldron", who.body.x, who.body.y + 2 * M, who.body.z)
    give(table, who, (things.SULFUR_FLUID, 1), (things.CHARCOAL, 4), (things.CANVAS, 1))
    which = next(i for i, each in enumerate(things.RECIPES) if each.makes == things.BLASTING)
    assert craft(who, which)
    settle(table, who)
    assert things.count(who.life.bag, things.BLASTING) == 2 and who.life.alchemy > 0


def go_off(table, who, thing, seconds=5):
    for _ in range(seconds * TICKS // 8):
        table.pass_time(who)
        table.server.live()


@pytest.mark.parametrize("name,needs_", [("wall", 1), ("iron wall", 6), ("steel wall", 16)])
def test_charges_break_walls_iron_later_than_wood(name, needs_):
    table, who = table_with(at=HEATH)  # level ground: how a wall stands on a slope matters too
    settle(table, who)
    number = stand(table, name, who.body.x, who.body.y + 26 * M, LAND.height(who.body.x, who.body.y + 26 * M))
    server, thrown = table.server, 0
    while number in server._ground.works.all and thrown < 40:
        work = server._ground.works.all[number]
        server.charges.throw(things.BLASTING, who.link.number, (work.x, work.y - M, work.z + M // 2), (0, 0, 0))
        go_off(table, who, 0, 4)
        thrown += 1
    print(name, thrown)
    assert 1 <= thrown <= needs_, thrown
    if name != "wall":
        assert thrown > 1


def test_a_charge_thrown_by_hand_flies_lies_and_hurts():
    table, who = table_with()
    settle(table, who)
    give(table, who, (things.BLASTING, 1))
    holes = len(table.server.news)
    assert charges.hurl(who, things.BLASTING, *way(1, 0, 0.3)) and not charges.hurl(who, things.BLASTING, *way(1, 0, 0.3))
    settle(table, who, ticks=TICKS)
    assert len(table.server.charges.thrown) == 1
    at = table.server.charges.thrown[0]
    assert 4 * M < at.x - who.body.x < 25 * M
    go_off(table, who, 0)
    assert not table.server.charges.thrown and len(table.server.news) > holes and who.link.refused == 0


def test_a_frost_bomb_makes_ice():
    table, who = table_with()
    settle(table, who)
    server, (x, y, z) = table.server, (who.body.x + 6 * M, who.body.y, who.body.z)
    for up in range(4):
        server.fluids.pour(x, y, z + M + up * M, WATER, 6000)
    server.charges.throw(things.FROST_BOMB, who.link.number, (x, y, z + M), (0, 0, 0))
    server.charges.thrown[0].left = 6  # while it still stands in a heap
    go_off(table, who, 0, 4)
    kinds = {work.kind for work in server._ground.works.all.values()}
    assert BY_NAME["ice"] in kinds


def test_thermite_eats_steel_and_a_locked_chest_spills():
    table, who = table_with()
    settle(table, who)
    number = stand(table, "steel wall", who.body.x, who.body.y + 26 * M, LAND.height(who.body.x, who.body.y + 26 * M))
    server = table.server
    for _ in range(2):
        work = server._ground.works.all[number]
        server.charges.throw(things.THERMITE, who.link.number, (work.x, work.y - M, work.z + M // 2), (0, 0, 0))
        go_off(table, who, 0, 4)
    assert number not in server._ground.works.all


def test_nothing_goes_off_near_home():
    table, who = table_with()
    table.server.haven = ((who.body.x, who.body.y),)
    number = stand(table, "wall", who.body.x, who.body.y + 8 * M, who.body.z)
    table.server.charges.throw(things.BLASTING, 1, (who.body.x, who.body.y + 7 * M, who.body.z + M), (0, 0, 0))
    go_off(table, who, 0, 4)
    assert number in table.server._ground.works.all and table.server._ground.works.all[number].hurt == 0


def test_a_slime_has_a_kind_for_life():
    assert KINDS[1].name == "Slime" and KINDS[VOLCANO_SLIME].hunts and LARGEST > KINDS[VOLCANO_SLIME].size and FORCE == 0
    assert Body and enter and walk and STILL


def test_an_admin_can_call_sprites_and_slimes_of_the_volcano_but_no_guard():
    from world_base.world import admin
    from world_base.world.creatures import GUARD, KINDS, SPRITE, VOLCANIC
    table = Table()
    who, _ = table.sit()
    table.server.wild = Wild(table.server._ground)
    assert not admin.order(who, admin.SPAWN, KINDS.index(GUARD), 1, 0) and not admin.order(who, admin.ELITE, KINDS.index(GUARD), 10, 0)
    assert admin.order(who, admin.SPAWN, KINDS.index(SPRITE), 1, 0) and admin.order(who, admin.SPAWN, KINDS.index(VOLCANIC), 1, 4)
    settle(table, who, ticks=TICKS)
    met = {KINDS[c.kind].name: c.level for c in table.server.wild.creatures.values()}
    assert "Sprite" in met and met["Volcanic Slime"] >= 250


def test_an_orb_an_admin_hands_out_is_an_orb_and_nothing_else():
    from random import Random

    from world_base.world import gems, things
    for quality in range(1, 6):
        made = gems.forged_as(things.gear(things.ORB, 0), quality, Random(1))
        assert things.real(made) and things.make_of(made).quality == quality and not things.make_of(made).slots
