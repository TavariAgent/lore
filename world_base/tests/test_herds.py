"""Deer, wolves, hides, and what finds those who sleep."""

import math
import random

from world_base.tests.test_confirm import LAND, Table
from world_base.tests.test_poles import KM, round_about
from world_base.tests.test_things import give, near_plant, put, quiet, settle
from world_base.world import creatures, elites, fiends, gems, herds, mods, needs, nights, sleepers, things
from world_base.world.body import TICKS, UNIT, Body
from world_base.world.combat import Blow
from world_base.world.confirm import Person, Server, enter
from world_base.world.crafts import craft, gather
from world_base.world.creatures import BEATS, KINDS, Mood, Wild
from world_base.world.energy import SHOCK
from world_base.world.life import POINT, Life
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store
from world_base.world.things import RECIPES, SWORD, Make, count, gear, make_of
from world_base.world.works import BY_NAME, Mark, Work, numbered, settled

HOME = Table().sit()[0].body
FAR = HOME.x + 400 * M, HOME.y + 400 * M  # out of the haven


def alone(seed=1):
    return Wild(LAND.twin(), random.Random(seed))


def stand(x, y, **more):
    return Person(Body(x, y, LAND.height(x, y), grounded=True), LAND, life=Life(**more))


def run(wild, beats, people=None):
    found = []
    for beat in range(beats):
        wild.beat += 1
        found += wild.step(wild.beat * 1 + (wild.beat % BEATS == 0), people or {})
    return found


def test_each_sort_of_deer_lives_where_it_belongs():
    wild = alone()
    assert {herds.kin_at(wild, *FAR) for _ in range(50)} == {herds.EARTHBORN}
    from world_base.world.terrain import volcano
    burns = volcano(LAND.seed)
    assert herds.kin_at(wild, burns.x << 12, (burns.y << 12) + 8 * KM) == herds.INFERNAL
    from world_base.tests.test_poles import POLES
    for pole in POLES:
        assert {herds.kin_at(wild, *pole) for _ in range(300)} == {herds.FROST, herds.SPECTRAL, herds.INFERNAL}


def test_animals_have_levels_everywhere_and_are_the_tougher_for_it():
    wild = alone()
    low, high = elites.fair(wild.ground, *FAR)
    from world_base.tests.test_poles import POLES
    for kind in (herds.DEER, herds.WOLF):
        here = herds.make(wild, kind, *FAR, 0)
        there = herds.make(wild, kind, *POLES[0], 0)
        assert low <= here.level <= high and there.level >= 250 and there.most > 5 * here.most


def test_herds_and_packs_come_by_day_and_never_too_many():
    wild, body = alone(), Body(*FAR, LAND.height(*FAR), grounded=True)
    for _ in range(3000):
        herds.gather(wild, body)
    kinds = [c.kind for c in wild.creatures.values() if creatures.far_from(body, c) < creatures.SEEN]
    assert 1 <= kinds.count(herds.DEER) <= herds.ROOM + 2 and kinds.count(herds.WOLF) <= herds.PACK[1]


def test_packs_are_of_three_to_fifteen_and_stand_well_apart():
    sizes, wides = [], []
    for seed in range(60):
        wild, body = alone(seed), Body(*FAR, LAND.height(*FAR), grounded=True)
        while not any(c.kind == herds.WOLF for c in wild.creatures.values()):
            herds.gather(wild, body)
        pack = [c for c in wild.creatures.values() if c.kind == herds.WOLF]
        assert len({c.pack for c in pack}) == 1
        sizes.append(len(pack))
        wides.append(max(abs(a.x - b.x) for a in pack for b in pack))
    assert max(sizes) >= 12 and 5 < sum(sizes) / len(sizes) < 9 and max(sizes) <= 15 and sum(size < 3 for size in sizes) <= 6  # one that would stand in water stays away
    assert max(wides) > 16 * M


def test_no_pack_comes_to_somebody_near_a_start():
    wild, body = alone(), Body(*FAR, LAND.height(*FAR), grounded=True)
    wild.haven = (FAR,)
    for _ in range(3000):
        herds.gather(wild, body)
    assert {c.kind for c in wild.creatures.values()} == {herds.DEER, herds.SHEEP}


def test_a_deer_runs_and_never_hurts_anyone():
    wild, who = alone(), stand(*FAR)
    deer = herds.make(wild, herds.DEER, FAR[0] + 6 * M, FAR[1], LAND.height(FAR[0] + 6 * M, FAR[1]))
    start = creatures.far_from(who.body, deer)
    for _ in range(4 * BEATS):
        assert herds.live(wild, deer, {1: who}) is None
    assert creatures.far_from(who.body, deer) > start + 20 * M


def test_a_wolf_leaves_people_alone_and_goes_for_what_hunts_them():
    wild, who = alone(), stand(*FAR)
    x, y = FAR
    wolf = herds.make(wild, herds.WOLF, x + 12 * M, y, LAND.height(x + 12 * M, y))
    for _ in range(10 * BEATS):
        assert herds.live(wild, wolf, {1: who}) is None
    ghoul = fiends.make(wild, fiends.GHOUL, wolf.x + 10 * M, wolf.y, LAND.height(wolf.x + 10 * M, wolf.y))
    before = ghoul.health
    for _ in range(12 * BEATS):
        herds.live(wild, wolf, {})
        wolf.beats += 1
    assert ghoul.health < before and ghoul.foe == wolf.number
    bitten = wolf.health
    ghoul.until = 1 << 60
    for _ in range(8 * BEATS):
        if ghoul.mood == Mood.DOWN:
            break
        ghoul.beats += 1
        fiends.live(wild, ghoul, {})
    assert wolf.health < bitten or ghoul.mood == Mood.DOWN  # it does not just stand there


def test_whoever_strikes_a_wolf_has_its_pack_to_deal_with_for_a_while():
    wild, who = alone(), stand(*FAR)
    pack = [herds.make(wild, herds.WOLF, FAR[0] + i * 2 * M, FAR[1] + 3 * M, LAND.height(FAR[0] + i * 2 * M, FAR[1] + 3 * M), pack=77) for i in (0, 1)]
    wild.hurt(pack[0].number, 5 * POINT, by=1)
    assert all(each.sore and each.grudge == 1 for each in pack)
    threats = [found for _ in range(3 * BEATS) for each in pack if (found := herds.live(wild, each, {1: who}))]
    assert threats and threats[0][0] == 1 and threats[0][1].fiend
    for each in pack:
        each.sore, each.mood = 0, Mood.GRAZE
        assert herds.live(wild, each, {1: who}) is None


def test_what_deer_leave():
    wild = alone()
    for kin, hide in ((0, things.HIDE), *creatures.HIDES.items()):
        deer = herds.make(wild, herds.DEER, *FAR, 0, kin=kin)
        assert set(wild._crystals(deer)) == {hide} and hide in (things.HIDE, *things.LININGS)


def test_a_hide_worked_into_a_piece_makes_it_magical_more_often_and_of_its_kind():
    plain, dice = gear(SWORD, 2), random.Random(3)
    usual = sum(make_of(gems.forged(plain, 0, dice)).quality > 0 for _ in range(1500)) / 1500
    for hide, tag in ((things.SPECTRAL_HIDE, "shock"), (things.FROST_HIDE, "cold"), (things.INFERNAL_HIDE, "fire")):
        made = [make_of(gems.forged(plain, 0, dice, hide)) for _ in range(1500)]
        magical = [each for each in made if each.quality]
        assert len(magical) / 1500 > usual + 0.3
        assert all(things.real(each.number) and any(tag in mods.MODS[mod.which - 1].tags for mod in each.mods) for each in magical)
    coat = [make_of(gems.forged(gear(things.COAT, 1), 0, dice, things.SPECTRAL_HIDE)) for _ in range(400)]
    assert any(mods.MODS[mod.which - 1].word == "ward shock" for each in coat for mod in each.mods)


def test_crafting_with_a_hide_costs_it_and_both_sides_agree():
    table = Table()
    who, link = table.sit()
    give(table, who, (things.PLANK, 20), (things.STICK, 5), (things.CORD, 5), (things.FROST_HIDE, 1))
    who.life.found = table.guest(link).person.life.found = (1 << 99) - 1
    settle(table, who, ticks=TICKS)
    which = next(i for i, recipe in enumerate(RECIPES) if recipe.makes == gear(SWORD, 0))
    assert not craft(who, which, things.HIDE) and not craft(who, next(i for i, recipe in enumerate(RECIPES) if recipe.makes == things.CORD), things.FROST_HIDE)
    assert craft(who, which, things.FROST_HIDE)
    settle(table, who, ticks=4 * TICKS)
    assert not count(who.life.bag, things.FROST_HIDE) and not link.refused and who.life.bag == table.guest(link).person.life.bag


def test_lightning_in_a_blade_reaches_the_creature_and_holds_it():
    life = Life(held=0)
    which = mods.NUMBER["shock", mods.FLAT, mods.PREFIX]
    piece = Make(gear(SWORD, 3), 1, 0, (), 0, (things.Mod(which, 60),)).number
    life.bag = (piece, 1)
    force, fire, cold, shock = mods.honed(life, 8 * POINT, 0)
    assert force and not fire and not cold and shock > 3 * POINT
    wild = alone()
    ghoul = fiends.make(wild, fiends.GHOUL, *FAR, LAND.height(*FAR))
    ghoul.until = 1 << 60
    before = ghoul.health
    wild.hurt(ghoul.number, force + shock, 1, parts=(0, 0, shock))
    assert ghoul.health < before - force // 2
    wild.mark(ghoul.number, 1, False, False, True)
    assert ghoul.jolted > 0
    at = ghoul.x, ghoul.y
    who = stand(FAR[0] + 15 * M, FAR[1])
    for _ in range(creatures.JOLT - 1):
        wild.step(1, {1: who})
    assert (ghoul.x, ghoul.y) == at
    for _ in range(12):
        wild.step(1, {1: who})
    assert (ghoul.x, ghoul.y) != at and ghoul.jolted < 0  # and not again at once
    sprite = fiends.make(wild, fiends.SPRITE, *FAR, LAND.height(*FAR))
    health = sprite.health
    wild.hurt(sprite.number, 5 * POINT, 1, parts=(0, 0, 5 * POINT))
    assert sprite.health == health


def test_physique_wants_somebody_to_walk():
    who = stand(*FAR, bag=(things.STONE, 30))
    for _ in range(10):
        needs._train(who)
    still = who.life.physique
    for _ in range(10):
        who.body.x += M
        needs._train(who)
    assert still <= 1 and who.life.physique >= still + 10


def test_greens_and_brambles_grow_and_can_be_eaten():
    for name, gives in (("greens", things.GREENS), ("bramble", things.BERRIES)):
        table = Table()
        who, link = table.sit()
        plant = near_plant(who, name)
        put(table, who, plant.x, plant.y)
        for _ in range(3):
            gather(who, *plant.name)
            settle(table, who, ticks=TICKS)
        assert count(who.life.bag, gives) >= 2
    assert needs.FOODS[things.GREENS].fed > 0


# Those who sleep.


def _bed(table, tmp_path=None, **allies):
    table.server.wild = Wild(table.server._ground, random.Random(5))
    who, link = table.sit()
    put(table, who, *FAR)
    settle(table, who, ticks=TICKS)
    life = table.guest(link).person.life
    for name, value in allies.items():
        setattr(life, name, value)
    number = link.number
    table.server.leave(number)
    return number, table.server.asleep.all[number]


def _walled(ground, x, y, z, kind="wooden wall"):
    for i in range(-2, 3):
        for turn, at in ((0, (x + i * M, y - 3 * M)), (0, (x + i * M, y + 3 * M)), (1, (x - 3 * M, y + i * M)), (1, (x + 3 * M, y + i * M))):
            spot = settled(*at, ground.height(*at))
            work = Work(numbered(BY_NAME[kind], *spot, turn), BY_NAME[kind], *spot, turn, 1, stands=True)
            ground.apply(Mark(work.number, work, None))


def test_walls_keep_out_what_walks():
    from world_base.world.works import PIECES
    kind = next(piece.name for piece in PIECES if "wall" in piece.name)
    ground = LAND.twin()
    z = ground.height(*FAR)
    assert not sleepers.sheltered(ground, *FAR, z)
    _walled(ground, *FAR, z, kind)
    assert sleepers.sheltered(ground, *FAR, z)
    wild = Wild(ground, random.Random(2))
    ghoul = fiends.make(wild, fiends.GHOUL, FAR[0] + 9 * M, FAR[1], ground.height(FAR[0] + 9 * M, FAR[1]))
    ghoul.until = 1 << 60
    wild.abed = {4: stand(*FAR)}
    for _ in range(40 * BEATS):
        ghoul.beats += 1
        fiends.live(wild, ghoul, {})
    assert not wild.mauled and creatures.far_from(wild.abed[4].body, ghoul) > 2 * M


def test_what_hunts_finds_a_sleeper_and_their_guardian_takes_the_blows():
    for ally in (0, 1 + 5 * 4 + 1):
        table = Table()
        number, each = _bed(table, ally_2=ally, hale_2=400 * POINT if ally else 0)
        wild, body = table.server.wild, each.person.body
        health = each.person.life.vigour
        ghoul = fiends.make(wild, fiends.GHOUL, body.x + 8 * M, body.y, LAND.height(body.x + 8 * M, body.y))
        ghoul.until = 1 << 60
        wild.abed = {number: each.person}
        for beat in range(1, 20 * BEATS):
            table.server.beat = wild.beat = beat
            if ghoul.mood != Mood.DOWN:
                ghoul.beats += 1
                fiends.live(wild, ghoul, {})
            table.server._guard_beds(wild)
            if each.person.life.falls:
                break
        if ally:
            assert each.person.life.vigour == health and ghoul.health < ghoul.most
        else:
            assert each.person.life.vigour < health or each.person.life.falls


def test_nights_alone_are_a_risk_outside_and_none_behind_walls_by_a_fire_or_near_a_start():
    table = Table()
    number, each = _bed(table)
    wild, body, dice = table.server.wild, each.person.body, random.Random(1)
    wild.age = next(age for age in range(0, 60_000, 200) if (setattr(wild, "age", age), fiends.dark(wild, body.x, body.y))[1])
    asked = range(0, 16000 * sleepers.ASKS, sleepers.ASKS)
    many, often = len(asked) * sleepers.ASKS / sleepers.A_NIGHT, []
    host = fiends.host_at(wild, body.x, body.y)
    for packs in (nights.FIRST, nights.CROWDED):
        host.packs = dict.fromkeys(range(packs), 0)
        often.append(sum(bool(sleepers.visitor(wild, each, beat - number * 7, number, dice)) for beat in asked) / many)
    assert 0.12 < often[0] < 0.28 and 0.45 < often[1] < 0.75
    from world_base.world.works import PIECES
    _walled(wild.ground, body.x, body.y, body.z, next(piece.name for piece in PIECES if "wall" in piece.name))
    assert not any(sleepers.visitor(wild, each, beat - number * 7, number, dice) for beat in asked)
    wild.ground.works.all.clear()


def test_somebody_who_wakes_hears_what_happened():
    table = Table()
    number, each = _bed(table)
    table.server._hit_asleep(number, 500 * POINT, 0, 0, "Ghoul")
    assert each.person.life.falls == 1 and any("by a ghoul" in line for line in each.tale)
    name = each.name
    table.server.join(name, Body(0, 0, 0))
    said = [getattr(message, "text", "") for message in table.server.guests[number].post]
    assert "While you slept:" in said and any("knocked out in your sleep" in line for line in said)


def test_a_fight_in_the_dark_ends_better_with_a_guardian():
    table = Table()
    _, each = _bed(table)
    wild, dice = table.server.wild, random.Random(4)
    alone_ = [sleepers.fight(wild, each, fiends.GHOUL, dice) for _ in range(50)]
    assert all(2 <= strikes <= 8 and not beaten for strikes, _, beaten in alone_)
    each.person.life.ally_2, each.person.life.hale_2 = 1 + 5 * 4 + 2, 200 * POINT
    assert all(beaten for _, _, beaten in (sleepers.fight(wild, each, fiends.GHOUL, dice) for _ in range(50)))
