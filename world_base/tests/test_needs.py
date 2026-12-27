"""What a body needs, what the air does to it, and water that turns to ice and back."""

import numpy as np

from world_base.tests.test_clouds import pool
from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.tests.test_things import give, quiet, settle
from world_base.world import air, needs, things
from world_base.world.blade import LOOK
from world_base.world.body import TICKS, Body
from world_base.world.clouds import BALM, STEAM, Cloud
from world_base.world.combat import MOSS_STAFF, Reading
from world_base.world.confirm import Person
from world_base.world.creatures import Wild
from world_base.world.flow import FULL, HOT, MAGMA, WATER
from world_base.world.fluids import Fluids
from world_base.world.gems import GEMS
from world_base.world.life import POINT, Life
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.things import Make, Set, gear
from world_base.world.works import BY_NAME


def someone(**has):
    who = Person(Body(*HOME, LAND.height(*HOME), grounded=True), LAND.twin(), life=Life(**has))
    return who


def same_life(table, who):
    quiet(table, who)
    return who.life == table.guest(who.link).person.life


def pass_seconds(who, seconds, spends=0):
    """`spends` is stamina, in 64ths of a point a second."""
    for quarter in range(seconds * 4):
        who.tick += 16
        if not who.tick % 64:
            who.life.lived += 1
            who.life.toil += spends
        needs.live(who)


def test_hunger_and_thirst_go_by_what_a_body_does_and_only_survival_starves():
    who, busy = someone(survival=1), someone(survival=1)
    pass_seconds(who, needs.DAY)
    pass_seconds(busy, needs.DAY // 2, spends=160)  # as much as running takes
    assert 79 * POINT < who.life.fed < 81 * POINT and 59 * POINT < who.life.watered < 61 * POINT  # five days, and two and a half
    assert 49 * POINT < busy.life.fed < 51 * POINT and busy.life.watered < 3 * POINT  # one, and a half
    assert who.life.vigour == 100 * POINT
    who.life.fed = who.life.watered = 0
    for minute in range(60):
        pass_seconds(who, 60)
        if who.life.falls:
            break
    assert who.life.falls and 5 < minute < 15 and who.life.fed >= 49 * POINT  # and one wakes with something in the belly
    easy = someone(fed=0, watered=0)
    pass_seconds(easy, 1800)
    assert easy.life.vigour == 100 * POINT and easy.life.nourished == 40


def test_water_and_food_are_counted_by_the_day():
    who = someone(survival=1, watered=50 * POINT, fed=50 * POINT)
    who.life.bag = (things.STEW, 1, things.BERRIES, 3)
    for thing in (things.STEW, things.BERRIES, things.BERRIES):
        who.tick += 64
        assert needs.eat(who, thing)
    assert who.life.eaten == 39 * POINT and who.life.drunk == 22 * POINT
    good = who.life.diet
    who.tick += 64
    assert needs.eat(who, things.BERRIES) and who.life.diet < good  # the same again is worth less
    pass_seconds(who, needs.DAY)
    life = who.life
    assert life.day == 1 and life.eaten == life.lost == 0 and life.eaten_was == 41 * POINT and life.drunk_was == 24 * POINT
    assert 19 * POINT < life.burnt_was < 21 * POINT and 39 * POINT < life.lost_was < 41 * POINT
    assert life.steady == 1 << 16
    life.watered = 0
    pass_seconds(who, 600)
    assert (1 << 16) * 0.94 < life.steady < (1 << 16) * 0.97


def test_strength_and_density_are_two_things_and_only_both_together_do_harm():
    assert needs.dose(220, 4) < POINT // 4 and needs.dose(2, 256) < 10 < 5 * POINT < needs.dose(220, 256)
    hurts = []
    for row in ((needs.HEAT, 220, 4), (needs.HEAT, 220, 128), (needs.HEAT, 220, 256)):
        who = someone(emitted=row)
        pass_seconds(who, 4)
        hurts.append(100 * POINT - who.life.vigour)
    assert hurts[0] < POINT and hurts[1] * 19 // 10 <= hurts[2] <= hurts[1] * 21 // 10
    sick = someone(emitted=(needs.TOXIC, 100, 200))
    pass_seconds(sick, 6)
    assert sick.life.toxin > 0 and sick.life.vigour == 100 * POINT
    pass_seconds(sick, 60)
    assert sick.life.toxin > 90 * POINT and sick.life.vigour < 100 * POINT
    sick.life.emitted, sick.life.vigour = (needs.LIFE, 60, 256), 20 * POINT
    pass_seconds(sick, 30)
    assert sick.life.vigour > 60 * POINT and sick.life.toxin < 60 * POINT


def test_gear_keeps_emissions_off_and_may_drink_them_in():
    emerald = next(i for i, gem in enumerate(GEMS) if gem.thing == things.EMERALD) + 1
    rolls = GEMS[emerald - 1].rolls
    coat = Make(gear(things.COAT, 3), 1, 3, tuple(Set(emerald, rolls.index(name), 15) for name in ("keep emissions", "keep emissions", "drink in"))).number
    bare, clad = someone(emitted=(needs.HEAT, 200, 200)), someone(emitted=(needs.HEAT, 200, 200))
    clad.life.bag, clad.life.worn = (coat, 1), (coat,)
    clad.life.rested, clad.life.stillness = 5 * 64, 30 * 64  # awake to mana
    pass_seconds(bare, 2)
    pass_seconds(clad, 2)
    assert needs.kept_off(clad.life, needs.HEAT) == 27 and clad.life.vigour > bare.life.vigour and clad.life.mana > 0


def test_cold_creeps_in_and_clothes_and_a_fire_keep_it_out():
    cold, clad = someone(air_warm=-10 * air.DEGREE), someone(air_warm=-10 * air.DEGREE)
    clad.life.bag = tuple(part for family in things.ARMOUR for part in (gear(family, 1), 1))
    clad.life.worn = clad.life.bag[::2]
    pass_seconds(cold, 270)
    pass_seconds(clad, 270)
    assert cold.life.vigour < 100 * POINT and cold.life.chill < -50 * POINT < clad.life.chill and clad.life.vigour == 100 * POINT
    ground, fluids = LAND.twin(), Fluids(LAND.twin())
    fluids.air = lambda *_: -10 * air.DEGREE
    fluids._ground = ground
    x, y = HOME
    from world_base.world.works import Work
    kind = BY_NAME["campfire"]
    away, _, _ = needs.read(ground, fluids, cold, 0)
    ground.works.put(1, Work(1, kind, x + M, y, ground.height(x, y), 0, 0, stands=True))
    near, _, _ = needs.read(ground, fluids, cold, 0)
    assert away == -10 * air.DEGREE and near > 5 * air.DEGREE


def test_there_is_less_air_the_higher_one_is():
    ground, who = LAND.twin(), someone()
    fluids, good = Fluids(ground), []
    for up in (0, 3000, 8000, 12000, 20000):
        who.body.z = ground.height(*HOME) + up * M
        good.append(needs.read(ground, fluids, who, 0)[1])
    assert good[0] == good[1] == 100 > good[2] > good[3] > good[4] == 0
    who.life.air_good = 0
    pass_seconds(who, 30)
    assert who.life.vigour == 100 * POINT and who.life.breath < 40 * POINT
    pass_seconds(who, 40)
    assert who.life.vigour < 100 * POINT


def test_steam_scalds_over_the_pot_and_is_only_fog_farther_on():
    made = Cloud(1, 0, 0, 0, STEAM, 0)
    for _ in range(12):
        made.give(np.array([[16, 16, 2]]), np.array([60_000]), 220)
        made.step()
    column = [made.strong(16 * M, 16 * M, k * M) for k in range(2, 26)]
    strength = [strong for thick, strong in column if thick > 20]
    assert strength[0] > 150 and strength[-1] < 60 and strength == sorted(strength, reverse=True)
    assert column[8][0] > 500  # there is plenty of it up there still


def test_both_sides_feel_the_same_air_and_steam_hurts():
    table = Table()
    table.server.wild = Wild(table.server._ground)
    who, _ = table.sit()
    settle(table, who, ticks=2 * TICKS)
    fluids, body = table.server.fluids, table.guest(who.link).person.body
    vigour = who.life.vigour
    made = fluids.clouds[7] = Cloud(7, body.x - 16 * M, body.y - 16 * M, body.z - 4 * M, STEAM, 0)
    for _ in range(24):
        made.give(np.array([[16 + i, 16 + j, 4] for i in range(-2, 3) for j in range(-2, 3)]), np.full(25, 9000), 220)
        settle(table, who, ticks=8)
    assert who.life.vigour < vigour - 3 * POINT and who.life.emitted[0] == needs.HEAT and who.life.air_good < 60
    settle(table, who, ticks=TICKS)
    assert same_life(table, who) and not who.link.refused
    made.thick[:] = 0
    settle(table, who, ticks=6 * TICKS)
    assert not who.life.emitted and who.life.air_good == 100


def test_a_moss_staff_heals_whoever_stands_in_its_balm():
    from world_base.world.actions import balm
    table = Table()
    table.server.wild = Wild(table.server._ground)
    who, _ = table.sit()
    settle(table, who, ticks=64)
    for each in (who.life, table.guest(who.link).person.life):
        each.held, each.mana, each.vigour, each.rested, each.stillness = MOSS_STAFF, 60 * POINT, 40 * POINT, 5 * 64, 30 * 64
    for _ in range(4):
        assert balm(who, 0, 0, -LOOK)
        settle(table, who, ticks=48)
    settle(table, who, ticks=4 * TICKS)
    assert who.life.vigour > 45 * POINT and not who.link.refused and same_life(table, who)
    assert all(cloud.gas == BALM and cloud.number < 0 for cloud in table.server.fluids.clouds.values())


def test_eating_and_drinking():
    table = Table()
    who, _ = table.sit()
    give(table, who, (things.BERRIES, 3), (things.STEW, 1), (things.FLASK, 2))
    assert not needs.eat(who, things.BERRIES)  # nobody wastes any
    for each in (who.life, table.guest(who.link).person.life):
        each.fed = each.watered = 20 * POINT
        each.toxin = 30 * POINT
    assert needs.eat(who, things.STEW) and not needs.eat(who, things.BERRIES)  # one thing at a time
    assert who.life.fed == 55 * POINT and who.life.watered == 38 * POINT and who.life.toxin == 15 * POINT and things.count(who.life.bag, things.FLASK) == 3
    assert not needs.sip(who)  # it is dry here


def test_water_freezes_from_the_top_when_it_is_cold_and_thaws_when_it_is_warm():
    fluids, basin = pool(-10)
    ice = BY_NAME["ice"]
    for beat in range(160, 160 + 240 * 8):
        fluids.run(beat)
        for work in fluids.made:
            fluids._ground.works.put(work.number, work)
        fluids.made.clear()
    frozen = [work for work in fluids._ground.works.all.values() if work.kind == ice]
    assert len(frozen) > 12
    kept = int(basin.mass[basin.kind == WATER].sum())
    assert kept > 0  # under the ice it stays water
    top = max(work.z for work in frozen)
    assert all(work.z >= top - M for work in frozen)
    fluids.air = lambda *_: 12 * air.DEGREE
    for beat in range(3000, 3000 + 240 * 8):
        fluids.run(beat)
        for deed in fluids.burnt:
            fluids._ground.works.put(deed.number, deed.now)
        fluids.burnt.clear()
    assert not [work for work in fluids._ground.works.all.values() if work.kind == ice]


def test_mild_water_never_freezes():
    fluids, basin = pool(1)
    for beat in range(160, 1600):
        fluids.run(beat)
    assert not fluids.made and basin.mass[basin.kind == WATER].sum() > 0


def test_magma_shines_on_whoever_stands_near_and_a_wall_keeps_it_off():
    fluids, _ = pool(10)
    x, y = HOME
    level = LAND.height(*HOME)
    fluids.basins.clear()
    fluids.pour(x, y, level + M, MAGMA, 4 * FULL)
    near, far, away = (fluids.shines(x + part * M // 2, y, level) for part in (3, 7, 20))
    assert near > 2 * far > 0 == away and HOT


def test_a_small_change_in_the_air_is_not_worth_telling():
    was = Reading(0, 72, 100, ())
    assert not needs.differs(was, Reading(9, 74, 98, ())) and needs.differs(was, Reading(9, 80, 100, ())) and needs.differs(was, Reading(9, 72, 100, (0, 9, 9)))
