"""Critical hits, Power, and what the unique runes do."""

import math
import random

import pytest

from world_base.tests.test_fiends import live, table_with
from world_base.tests.test_mods import fighter, holding, number, piece
from world_base.tests.test_needs import same_life
from world_base.world import elites, gems, mods, needs, runes, things
from world_base.world.body import TICKS
from world_base.world.combat import Blow, Threat, turned_back
from world_base.world.crafts import why_not_infuse
from world_base.world.energy import BLAST, FORCE, HEAT
from world_base.world.life import POINT, Life, asks
from world_base.world.mods import FLAT, INCREASED, MODS, MORE, MYTHICAL, SINGULAR, SUFFIX, Mod
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.things import (AMBER, BEADS, BOOTS, BOW, COAT, DAGGERS, FISTS, GREATSWORD, HELM, LEGGINGS, MAGICAL, MOSS_STAFF, MYTHIC, QUARTZ, RARE, RUNE, SHIELD, SWORD, TIDE_STAFF, UNIQUE, WAND,
                                     Make, Set, gear, make_of, real)
from world_base.world.works import SLAB

UP, STILL = (0, 0, 0, True, False, False, False), (0, 0, 0, False, False, False, False)


def with_rune(family, word, roll=64, quality=UNIQUE, tier=3):
    return piece(family, tier, quality, number(word, FLAT, SINGULAR), roll=roll)


def skilled(life, level, name="attacking"):
    setattr(life, name, asks(name, level) * POINT)
    return life


def jewelled(thing, effect, many=3, power=8):
    gem = gems.BY_THING[QUARTZ]
    return make_of(thing)._replace(slots=3, gems=(Set(gem + 1, gems.could(gem, thing).index(effect), power),) * many).number


def test_a_weapon_brings_less_than_a_percent_and_bare_hands_nothing():
    def chance(family, tier):
        life = holding(*(() if family == FISTS else (gear(family, tier),)), held=family)
        return mods.critical(life).chance

    for tier in range(6):
        blades = {chance(family, tier) for family in (SWORD, GREATSWORD, DAGGERS)}
        assert len(blades) == 1 and 300 <= min(blades) <= 500  # thousandths of a percent
        assert max(chance(MOSS_STAFF, tier), chance(TIDE_STAFF, tier), chance(BEADS, tier)) <= chance(WAND, tier) < chance(BOW, tier) < min(blades)
    assert chance(SWORD, 5) == 500 and chance(WAND, 5) == 200 and chance(BEADS, 5) == 100 and chance(WAND, 0) == 0
    assert mods.critical(Life(held=SWORD)) == (380, 0, 100, 380, 200)  # what the tutorial lends is bronze
    worn = jewelled(piece(COAT, 5, RARE, number("critical", INCREASED, SUFFIX)), "eye")
    assert mods.critical(skilled(holding(held=FISTS, worn=(worn,)), 500)).chance == 0  # however much of nothing


def test_increases_add_up_on_the_value_and_more_multiplies_what_comes_of_it():
    word = number("critical", FLAT), number("critical", INCREASED), number("critical", MORE, MYTHICAL)
    sword = jewelled(piece(SWORD, 5, MYTHIC, *word), "critical")
    assert real(sword)
    life = skilled(holding(sword), 40)
    sums, found = mods.total(life, "critical"), mods.critical(life)
    assert found.base == 500 + sums.flat * 10 and found.increased == 40 + sums.increased + gems.sum_of(life, "critical") and found.more == sums.more > 100
    assert found.chance == found.base * (100 + found.increased) * found.more // 10_000
    # one more increase adds the same however many there are, and one more of `more` the more, the more there is
    coat = piece(COAT, 5, RARE, number("critical", INCREASED, SUFFIX))
    adds = mods.critical(skilled(holding(gear(SWORD, 5), worn=(coat,)), 0)).chance - 500
    assert abs(mods.critical(skilled(holding(gear(SWORD, 5), worn=(coat,)), 200)).chance - mods.critical(skilled(holding(gear(SWORD, 5)), 200)).chance - adds) <= 1


def test_fifteen_percent_is_what_somebody_at_level_250_has_to_work_for():
    flat, more, hawk = number("critical", FLAT), number("critical", INCREASED), number("critical", INCREASED, SUFFIX)
    worn = tuple(sorted(jewelled(piece(family, 5, RARE, hawk, roll=55), "eye", 2) for family in (COAT, HELM, LEGGINGS, BOOTS)))
    plain = mods.critical(skilled(holding(gear(SWORD, 5)), 250)).chance
    rare = mods.critical(skilled(holding(jewelled(piece(SWORD, 5, RARE, flat, more, roll=55), "critical"), worn=worn), 250)).chance
    singular = number("critical", MORE, MYTHICAL), number("critical", MORE, SINGULAR)
    mythic = mods.critical(skilled(holding(jewelled(piece(SWORD, 5, MYTHIC, flat, more, *singular), "critical"), worn=worn), 250)).chance
    assert 1500 < plain < 2000 and 4500 < rare < 9000 and 10_000 < mythic < 19_000
    assert mods.critical(skilled(holding(jewelled(piece(SWORD, 5, MYTHIC, flat, more, *singular, roll=127), "critical", power=15), worn=worn), 10_000)).chance == mods.SUREST


def test_a_critical_blow_doubles_and_its_harm_can_be_raised_too():
    flat, more = number("ruin", FLAT, SUFFIX), number("ruin", INCREASED)
    plain, worse = mods.critical(holding(gear(SWORD, 3))).harm, mods.critical(holding(piece(SWORD, 3, RARE, flat, more))).harm
    sums = mods.total(holding(piece(SWORD, 3, RARE, flat, more)), "ruin")
    assert plain == 200 and worse == 100 + (100 + sums.flat) * (100 + sums.increased) // 100 > 250


def test_monsters_strike_critical_blows_and_those_with_a_name_far_more_often():
    dice = random.Random(5)

    def often(danger, named, level):
        found = [elites.savage(dice, danger, named, level) for _ in range(20_000)]
        assert min(found) == 100 and max(found) >= 200
        return sum(each > 100 for each in found) / len(found)

    meadow, jungle = often(0, 0, 0), often(8, 0, 0)
    named = [often(4, name, 20) for name in range(8)]
    assert 0.002 < meadow < 0.009 < jungle < 0.05 and min(named) > meadow * 3 and often(4, 3, 400) > often(4, 3, 20) * 2
    assert all(elites.traits(name, 1)[0] in elites.SHARP and len(set(elites.traits(name, 700))) == 4 for name in range(0, 1 << 16, 997))
    assert not elites.traits(5, 0) and elites.traits(5, 300)[:2] == elites.traits(5, 60)


def test_power_is_in_everything_a_player_does_harm_with():
    amber = gems.BY_THING[AMBER] + 1
    mighty = Make(gear(SWORD, 3), RARE, 3, (Set(amber, 0, 15),) * 3).number
    table = table_with(night=False)
    me = fighter(table, gear(SWORD, 3))
    threat = Threat(1, me.tick, 0, 0, 0, 20 * POINT, 4)
    given = turned_back(me, threat, 0)
    me.life.bag = holding(mighty).bag
    assert turned_back(me, threat, 0) == given * 130 // 100 and mods.mighty(me.life, 1000) == 1300


def test_amber_makes_every_kind_of_harm_larger_alike():
    amber = gems.BY_THING[AMBER] + 1
    plain, mighty = gear(SWORD, 3), Make(gear(SWORD, 3), RARE, 3, (Set(amber, 0, 15),) * 3).number
    fiery = piece(SWORD, 3, RARE, number("fire", FLAT), number("cold", FLAT))
    both = make_of(fiery)._replace(slots=3, gems=(Set(amber, 0, 15),) * 3).number
    assert mods.power(holding(mighty)) == 30 and real(mighty)
    base = 100 * POINT
    assert sum(mods.honed(holding(mighty), base, FORCE)) == sum(mods.honed(holding(plain), base, FORCE)) * 130 // 100
    for one, more in zip(mods.honed(holding(fiery), base, FORCE)[:3], mods.honed(holding(both), base, FORCE)[:3], strict=True):
        assert one > 0 and abs(more - one * 130 // 100) <= 1
    wand = Make(gear(WAND, 3), RARE, 3, (Set(amber, 0, 15),) * 3).number
    assert mods.honed(holding(wand, held=WAND), base, HEAT)[HEAT] == base * 130 // 100
    worn = Make(gear(COAT, 3), RARE, 1, (Set(amber, 1, 15),)).number
    assert mods.power(holding(plain, worn=(worn,))) == 3
    assert mods.power(holding(with_rune(SWORD, "power"))) == mods.worth(MODS[number("power", FLAT, SINGULAR) - 1], 64, UNIQUE) == 10


@pytest.mark.lucky
def test_only_the_server_knows_which_blow_is_critical_and_tells_everyone():
    table = table_with(night=False)
    me = fighter(table, gear(SWORD, 5))
    wild, server = table.server.wild, table.server
    wild.creatures.clear()
    c = wild.add(0, me.body.x, me.body.y + 2 * M, me.body.z)
    server.dice = random.Random(3)
    worse = sum(server._ruin(table.guest(me.link).person) > 100 for _ in range(100_000))
    assert 400 < worse < 600  # five in a thousand, with mithril
    before = 10**6
    c.health = c.most = before
    wild.hurt(c.number, 150, 1, True, keen=True)
    assert c.health == before - 150 and wild.keen[0].hurt == 150 and wild.keen[0].by == 1
    live(table, me, ticks=16)
    assert me.link.keen and not wild.keen and me.link.refused == 0


def test_a_critical_blow_of_a_player_lands_harder():
    table = table_with(night=False)
    me = fighter(table, gear(SWORD, 5))
    server, wild = table.server, table.server.wild
    for sure, harm in ((True, 200), (False, 100)):
        wild.creatures.clear()
        c = wild.add(0, me.body.x, me.body.y + 2 * M, me.body.z)
        c.health = c.most = 10**6
        server._ruin = lambda _, sure=sure: 200 if sure else 100
        person = table.guest(me.link).person
        person.blows.append(Blow(c.number, 100, 1))
        me.blows.append(Blow(c.number, 100, 1))
        table.pass_time(me, ticks=8)
        assert c.health == 10**6 - harm
    assert me.link.refused == 0


# In the air.


def dressed(table, *worn, **life):
    me = fighter(table, *worn)
    for person in (me, table.guest(me.link).person):
        person.life.worn = tuple(sorted(worn))
        person.life.stamina = 100 * POINT
        for name, much in life.items():
            setattr(person.life, name, much)
    return me


def airborne(table, me, high=30):
    for person in (me, table.guest(me.link).person):
        person.body.z += high * M
        person.body.grounded = False


@pytest.mark.parametrize("lag", (0.0, 0.12))
def test_a_slab_can_be_jumped_off_by_anyone_and_goes_again(lag):
    table = table_with(night=False, lag=lag)
    me = dressed(table, with_rune(BOOTS, "ghost slab", 127))
    live(table, me, ticks=16)
    floor = me.body.z
    table.pass_time(me, ticks=8, wish=UP)  # an ordinary jump, and the key held on: that is no second one
    assert not any(work.kind == SLAB for work in me.ground.works.all.values())
    table.pass_time(me, ticks=16)
    highest, stamina = me.body.z, me.life.stamina
    table.pass_time(me, ticks=8, wish=UP)
    slabs = [work for work in me.ground.works.all.values() if work.kind == SLAB]
    assert len(slabs) == 1 and stamina - me.life.stamina >= 6 * POINT and me.body.z > highest
    top = slabs[0].z + M // 8
    table.pass_time(me, ticks=8)
    live(table, me, ticks=80)
    assert me.body.grounded and me.body.z == top > floor + M // 2  # and one can stand on it
    live(table, me, ticks=80 * TICKS)
    assert not any(work.kind == SLAB for work in me.ground.works.all.values()) and me.body.z == floor
    assert me.link.refused <= 1 and same_life(table, me)


def test_wings_carry_anyone_who_holds_on_and_each_press_lifts_them():
    table = table_with(night=False)
    me = dressed(table, with_rune(COAT, "glide"))
    live(table, me, ticks=16)
    airborne(table, me)
    began, stamina = me.body.z, me.life.stamina
    x = me.body.y
    table.pass_time(me, ticks=TICKS, wish=(0, 1000, 0, True, False, False, False))
    assert me.life.wings and began - me.body.z < 2 * M and 7 * M < me.body.y - x < 12 * M
    glided = stamina - me.life.stamina
    assert 0 < glided < 5 * POINT
    low, was = me.body.z, me.life.stamina
    for _ in range(4):
        table.pass_time(me, ticks=8, wish=(0, 1000, 0, False, False, False, False))
        table.pass_time(me, ticks=8, wish=(0, 1000, 0, True, False, False, False))
    assert me.life.wings and me.body.z > low + 3 * M and was - me.life.stamina > 3 * glided
    table.pass_time(me, ticks=8, wish=(0, 0, -1000, False, False, False, False))  # going down folds them
    assert not me.life.wings and me.link.refused == 0
    live(table, me, ticks=TICKS * 6)
    assert me.body.grounded and same_life(table, me)


def test_wings_fold_when_there_is_no_breath_left_and_nobody_has_them_without_the_rune():
    table = table_with(night=False)
    me = dressed(table, with_rune(COAT, "glide", 1))
    live(table, me, ticks=16)
    airborne(table, me, 200)
    for person in (me, table.guest(me.link).person):
        person.life.stamina = 6 * POINT
    live(table, me, ticks=TICKS * 3, wish=UP)
    assert not me.life.wings and me.life.winded and me.link.refused == 0
    table = table_with(night=False)
    me = dressed(table, gear(COAT, 3), gear(BOOTS, 3))
    live(table, me, ticks=16)
    airborne(table, me)
    table.pass_time(me, ticks=8)
    live(table, me, ticks=TICKS, wish=UP)
    assert not me.life.wings and me.body.rise < -5 * M and me.link.refused == 0


def test_a_stronger_rune_flies_faster_and_costs_less():
    from world_base.world import leaps
    weak, usual, best = (mods.unique(holding(worn=(with_rune(COAT, "glide", roll),)), "glide") for roll in (0, 64, 127))
    assert weak < usual < best and leaps.pace(weak) < 100 < leaps.pace(usual) < leaps.pace(best) <= 200
    assert leaps.cost(leaps.BEAT, weak) > leaps.cost(leaps.BEAT, usual) > leaps.cost(leaps.BEAT, best) > 0


# The infinite ones.


def test_no_blow_gets_past_an_infinite_defence_and_a_small_one_hardly_notices():
    life = holding(worn=(with_rune(COAT, "deflection"),))
    ceiling = mods.CEILING * POINT // mods.unique(life, "deflection")
    lands = [mods.capped(life, "deflection", much * POINT) for much in (1, 5, 20, 100, 1000, 10**6, 10**12)]
    assert lands == sorted(lands) and lands[-1] <= ceiling < 40 * POINT and lands[0] > 60 and lands[1] > 4 * POINT
    assert mods.capped(holding(), "deflection", 500) == 500
    two = holding(worn=(with_rune(COAT, "deflection"), with_rune(BOOTS, "deflection", 127)))
    assert mods.unique(two, "deflection") == mods.unique(holding(worn=(with_rune(BOOTS, "deflection", 127),)), "deflection")  # only the best counts
    best = holding(worn=(with_rune(COAT, "deflection", 127, MYTHIC),))
    assert mods.capped(best, "deflection", 10**12) > 10 * POINT  # never nothing


@pytest.mark.parametrize("word, energy", (("deflection", FORCE), ("suppression", BLAST), ("emission", HEAT)))
def test_each_infinite_rune_keeps_off_its_own_kind_and_no_other(word, energy):
    table = table_with(night=False)
    me = dressed(table, with_rune(COAT, word), vigour=100 * POINT)
    from world_base.world.combat import _wound
    left = {}
    for kind in range(4):
        me.life.vigour, me.life.falls = 100 * POINT, 0
        _wound(me, 90 * POINT, kind)
        left[kind] = me.life.vigour
    assert left[energy] > 65 * POINT and all(left[kind] < 60 * POINT for kind in range(4) if kind != energy and {kind, energy} != {1, 2})


def test_a_strong_suppression_needs_no_breath_and_a_weak_one_less():
    def minute(*worn):
        table = table_with(night=False)
        me = dressed(table, *worn, breath=needs.FULL_OF, survival=1)
        for _ in range(4 * 12):
            me.tick += 16
            needs.live(me, under=True)
        return me.life.breath

    none, some, whole = minute(gear(COAT, 3)), minute(with_rune(COAT, "suppression", 40)), minute(with_rune(COAT, "suppression", 127))
    assert none < some < needs.FULL_OF == whole


def test_a_strong_emission_makes_any_climate_livable():
    life = holding(worn=(with_rune(COAT, "emission"),))
    for warm in (-60, 90):
        life.air_warm = warm * 4
        assert abs(needs._toward(life)) <= needs.SICK
        bare = holding(worn=(gear(COAT, 3),))
        bare.air_warm = warm * 4
        assert abs(needs._toward(bare)) == 100 * POINT


# How they are made.


def test_a_unique_rune_comes_more_often_the_more_is_thrown_on():
    def often(many):
        life, seen = Life(), 0
        for forge in range(1, 1500):
            life.forge, life.brew = forge, (things.BONE_CRYSTAL, many, things.WING_CRYSTAL, many)
            found = runes.offered(life)
            unique = [which for which in found if MODS[which - 1].place == SINGULAR]
            assert len(found) <= runes.OFFERED and len(unique) <= 1 and all(MODS[which - 1].struck for which in unique)
            seen += bool(unique)
        return seen / 1499

    assert 0.01 < often(1) < 0.04 and 0.17 < often(10) < 0.23 and 0.36 < often(500) < 0.44


def test_a_unique_rune_makes_a_piece_unique_and_does_not_push_another_out():
    def rune(word, roll=90):
        made = Make(gear(RUNE, 3), 0, 0, (), 0, (Mod(number(word, FLAT, SINGULAR), roll),)).number
        assert real(made) and "rune of" in things.called(made)
        return made

    dice = random.Random(4)
    for start in (gear(BOOTS, 3), piece(BOOTS, 3, MAGICAL, number("health", FLAT)), piece(BOOTS, 3, RARE, 9, 10, number("speed", INCREASED, SUFFIX), number("rest", INCREASED, SUFFIX))):
        made = mods.infused(start, (rune("ghost slab"), 1), 0, dice)
        assert real(made) and make_of(made).quality == UNIQUE and mods.of_tool(made, "ghost slab").flat
        assert {mod.which for mod in make_of(start).mods} <= {mod.which for mod in make_of(made).mods}
        assert mods.crowded(rune("deflection"), made) and not mods.crowded(rune("ghost slab", 120), made) and mods.crowded(rune("ghost slab", 80), made)
    assert not mods.rune_fits(rune("glide"), gear(BOOTS, 3)) and mods.rune_fits(rune("deflection"), gear(SHIELD, 3))
    stairs = Make(gear(RUNE, 3), 0, 0, (), 0, (Mod(number("ghost stairs", FLAT, SINGULAR), 60),)).number
    assert not real(stairs) and not real(piece_or_none(WAND))


def test_an_admin_can_have_any_rune():
    from world_base.view.console import Console
    for line, word, roll in (("rune wings", "glide", 64), ("rune ghost slab 127", "ghost slab", 127), ("rune infinite suppression 9", "suppression", 9), ("rune heavy", "force", 64)):
        console = Console(open=True, line=line)
        _, ((_, thing, _, _),) = console.enter(lambda *_: None)
        mod = make_of(thing).mods[0]
        assert real(thing) and MODS[mod.which - 1].word == word and mod.roll == roll, console.answer


def piece_or_none(family):
    return Make(gear(family, 3), UNIQUE, 1, (), 0, (Mod(number("ghost stairs", FLAT, SINGULAR), 60),)).number


def test_what_is_in_the_way_of_a_unique_rune_is_said():
    table = table_with(night=False)
    made = Make(gear(RUNE, 3), 0, 0, (), 0, (Mod(number("deflection", FLAT, SINGULAR), 90),)).number
    boots = with_rune(BOOTS, "ghost slab")
    me = dressed(table, boots, made)
    import world_base.world.crafts as crafts
    was, crafts.station_near = crafts.station_near, lambda *_: True
    try:
        assert "unique" in why_not_infuse(me, boots, (made, 1))
    finally:
        crafts.station_near = was


def test_the_new_gems_lie_in_rock_and_are_worth_setting():
    assert {thing for name in ("amber", "quartz") for thing, _, _ in things.GIVES[name]} >= {AMBER, QUARTZ}
    dice = random.Random(2)
    for gem in (AMBER, QUARTZ):
        for family in (SWORD, WAND, COAT):
            made = gems.inlaid(Make(gear(family, 3), MAGICAL, 1).number, gems.BY_THING[gem], dice)
            assert real(made) and gems.does(made)[0][0] in ("power", "aura", "critical", "ruin", "eye")
        assert not gems.could(gems.BY_THING[gem], gear(things.PICK, 3))
    assert math.isclose(sum(chance for _, chance, _ in __import__("world_base.world.veins", fromlist=["x"])._KINDS), 256)
