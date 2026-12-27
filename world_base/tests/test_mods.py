"""Modifiers, crystals and runes."""

import math
import random

import pytest

from world_base.tests.test_fiends import live, table_with
from world_base.tests.test_needs import same_life
from world_base.tests.test_things import give, quiet
from world_base.world import mods, runes, things
from world_base.world.actions import flame_blast, hold_back, strike, swing, wield
from world_base.world.blade import LOOK, length
from world_base.world.crafts import infuse, lay, wear, why_not_forge, why_not_infuse
from world_base.world.creatures import CRYSTALS, KINDS
from world_base.world.energy import FORCE, lands
from world_base.world.life import POINT, Life
from world_base.world.mods import FLAT, INCREASED, MODS, MORE, MYTHICAL, PREFIX, ROOM, SINGULAR, SUFFIX, Mod
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.things import (BOW, BRONZE, COAT, EMBER_CRYSTAL, FROST_CRYSTAL, HAMMER, IRON, LEGENDARY, MYTHIC, RARE, RUNE, SHIELD, SWORD, UNIQUE, Make, gear, make_of,
                                     pairs, real)
from world_base.world.wire import pack, unpack
from world_base.world.works import BY_NAME, Mark, Work, numbered

ALL = range(1, len(MODS) + 1)


def number(word, how, place=PREFIX):
    return mods.NUMBER[word, how, place]


def piece(family, tier, quality, *which, roll=64):
    made = Make(gear(family, tier), quality, 1, (), 0, tuple(Mod(each, roll) for each in sorted(which))).number
    assert real(made), which
    return made


def holding(*things_, held=SWORD, worn=()):
    bag = tuple(part for each in sorted((*things_, *worn)) for part in (each, 1))
    return Life(bag=bag, held=held, worn=tuple(sorted(worn)), survival=1)


def test_a_piece_is_still_one_number_with_everything_in_it():
    dice = random.Random(1)
    for quality in range(1, 6):
        for family in range(len(things.FAMILIES)):
            if family in (things.FISTS, RUNE, things.ORB):
                continue
            for _ in range(25):
                made = things_forged(family, quality, dice)
                assert real(made) and make_of(make_of(made).number) == make_of(made) and unpack(pack(made)) == made
                worn = make_of(made)._replace(wear=7).number
                assert things.unworn(worn) == made and make_of(worn).mods == make_of(made).mods and real(worn)
                for place, most in enumerate(ROOM[quality]):
                    assert sum(MODS[mod.which - 1].place == place for mod in make_of(made).mods) <= most
                if quality == MYTHIC:
                    assert 1 <= sum(MODS[mod.which - 1].place == MYTHICAL for mod in make_of(made).mods) <= 3
    assert not real(piece(SWORD, 3, RARE, 1) | 5 << 200) and not real(Make(gear(SWORD, 3), 1, 0, (), 0, (Mod(1, 9), Mod(2, 9))).number)  # no room for two
    assert not real(gear(RUNE, 3)) and not real(Make(gear(COAT, 3), 5, 0, (), 0, (Mod(1, 5),)).number)


def things_forged(family, quality, dice):
    from world_base.world.gems import forged_as
    return forged_as(gear(family, 3), quality, dice)


def test_every_kind_of_gear_can_have_something_mythical():
    for family in range(len(things.FAMILIES)):
        if family not in (things.FISTS, RUNE, things.ORB):
            assert mods.pool(Make(gear(family, 3), MYTHIC).number, MYTHICAL) and mods.pool(Make(gear(family, 3), MYTHIC).number, SUFFIX), things.FAMILIES[family]
    assert len({(kind.word, kind.how, kind.place) for kind in MODS}) == len(MODS) < 128
    for kind in MODS:
        assert mods.shown(kind, 10) and kind.fits and (kind.tags or kind.place in (MYTHICAL, SINGULAR))


def test_flat_comes_first_increases_add_up_and_more_multiplies():
    flat, inc, whole, more = number("force", FLAT), number("force", INCREASED), number("harm", INCREASED), number("harm", MORE)
    base = 10 * POINT

    def does(*which):
        return sum(mods.honed(holding(piece(SWORD, 2, LEGENDARY, *which)), base, FORCE))

    def much(which):
        return mods.amount(piece(SWORD, 2, LEGENDARY, which), Mod(which, 64))

    assert sum(mods.honed(holding(gear(SWORD, 2)), base, FORCE)) == base
    assert does(flat) == base + much(flat) * POINT // 10
    assert does(inc, whole) == base * (100 + much(inc) + much(whole)) // 100
    assert does(inc, more) == base * (100 + much(inc)) // 100 * (100 + much(more)) // 100
    assert does(flat, inc) == (base + much(flat) * POINT // 10) * (100 + much(inc)) // 100
    fire = mods.honed(holding(piece(SWORD, 2, LEGENDARY, number("fire", FLAT), number("fire", INCREASED))), base, FORCE)
    assert fire[0] == base and fire[1] > 5 * POINT and not fire[2]  # and fire is fire: it has nothing to do with how sharp the blade is


def test_a_better_piece_makes_more_of_the_same():
    amounts = [mods.worth(MODS[0], 64, quality) for quality in range(1, 6)]
    assert amounts == sorted(amounts) and amounts[-1] > amounts[0] * 3 // 2


def test_armour_with_modifiers_is_a_larger_life_and_a_smaller_wound():
    plain, hale = gear(COAT, 3), piece(COAT, 3, LEGENDARY, number("health", FLAT), number("ward force", FLAT, SUFFIX), number("speed", INCREASED, SUFFIX))
    a, b = holding(worn=(plain,)), holding(worn=(hale,))
    assert b.most_vigour - a.most_vigour > 30 * POINT and mods.unique(b, "ward force") > 14 and mods.total(b, "speed").of(100) > 108
    guard = holding(worn=(piece(COAT, 3, LEGENDARY, number("guard", INCREASED)),))
    assert lands(guard, FORCE, 100 * POINT) < lands(a, FORCE, 100 * POINT)
    broken = make_of(hale)._replace(wear=things.lasts(hale)).number
    assert holding(worn=(broken,)).most_vigour == a.most_vigour


def turned(yaw, pitch):
    return tuple(round(LOOK * part) for part in (math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), math.sin(pitch)))


def fighter(table, *what, held=SWORD):
    me, _ = table.sit()
    give(table, me, *((each, 1) for each in what))
    for person in (me, table.guest(me.link).person):
        person.life.held, person.life.wisdom, person.life.stillness, person.life.rested, person.life.casts, person.life.countered = held, 10**6, 10**5, 10**5, 5, 5
        person.life.mana = 60 * POINT
    return me


def test_a_blade_that_throws_fire_only_does_with_a_hard_swing_and_mana():
    table = table_with(night=False)
    me = fighter(table, piece(SWORD, 3, UNIQUE, number("throws fire", FLAT, SINGULAR)))
    live(table, me, ticks=32)
    thrown = 0
    for way in (0.9, -0.9):
        assert hold_back(me, *turned(way, 0.0))
        table.pass_time(me, ticks=12)
        assert swing(me, 0, *turned(-way, 0.0))
        thrown += len(me.lit)
        me.lit.clear()
        live(table, me, ticks=64)
    assert thrown == 2 and me.life.mana <= 60 * POINT - 2 * 4 * POINT and me.link.refused == 0 and same_life(table, me)


def test_a_bow_that_splits_lets_three_fly():
    table = table_with(night=False)
    me = fighter(table, piece(BOW, 3, UNIQUE, number("splits", FLAT, SINGULAR)), held=BOW)
    live(table, me, ticks=32)
    assert hold_back(me, *turned(0.0, 0.1))
    table.pass_time(me, ticks=50)
    assert flame_blast(me, *turned(0.0, 0.1), 20 * M)
    assert len(me.lit) == 3 and all(abs(length(cast.way) - LOOK) < 40 for cast in me.lit) and me.lit[1].hurt < me.lit[0].hurt
    live(table, me, ticks=64)
    assert me.link.refused == 0


def test_a_coat_that_will_not_let_go_does_so_once():
    from world_base.tests.test_fiends import hit
    table = table_with(night=False)
    coat = piece(COAT, 3, UNIQUE, number("last breath", FLAT, SINGULAR))
    me = fighter(table, coat)
    assert wear(me, coat, True)
    live(table, me, ticks=64)
    hit(table, me, 10**7)
    live(table, me, ticks=192)
    assert me.life.falls == 0 and 0 < me.life.vigour <= 80 * POINT
    hit(table, me, 10**7)
    live(table, me, ticks=192)
    assert me.life.falls == 1 and me.link.refused == 0


def test_a_shield_that_mirrors_gives_some_back():
    from world_base.tests.test_combat import GUARD
    from world_base.world import fiends
    table = table_with(night=False)
    me = fighter(table, piece(SHIELD, 3, UNIQUE, number("mirror", FLAT, SINGULAR)))
    c = fiends.make(table.server.wild, 2, me.body.x + 3 * M, me.body.y, me.body.z)
    c.until, had = 10**9, c.health
    for _ in range(40):
        live(table, me, ticks=16, wish=GUARD)
        if me.life.blocked:
            break
    live(table, me, ticks=32, wish=GUARD)
    assert me.life.blocked and c.health < had and me.link.refused == 0


# Crystals.


def test_crystals_draw_what_is_in_them_and_many_make_it_better():
    dice = random.Random(4)

    def qualities(many):
        found = [mods.infused(gear(SWORD, 3), (EMBER_CRYSTAL, many), 5, dice) for _ in range(300)]
        assert all(real(each) for each in found)
        return found

    few, lots = qualities(1), qualities(60)
    assert sum(make_of(each).quality for each in lots) > 2 * sum(make_of(each).quality for each in few)
    assert all(any(mod.which in {number("fire", FLAT), number("fire", INCREASED), number("harm", INCREASED)} for mod in make_of(each).mods) for each in few)
    both = mods.infused(gear(SWORD, 3), (EMBER_CRYSTAL, 40, FROST_CRYSTAL, 40), 5, random.Random(1))
    words = {MODS[mod.which - 1].word for mod in make_of(both).mods}
    assert {"fire", "cold"} <= words and make_of(both).quality >= RARE


def test_throwing_more_at_it_never_makes_it_worse():
    dice, thing = random.Random(8), gear(COAT, 3)
    for _ in range(60):
        was, thing = make_of(thing), mods.infused(thing, (dice.choice(mods.CRYSTALS), dice.randint(1, 30)), 10, dice)
        now = make_of(thing)
        assert real(thing) and now.quality >= was.quality and len(now.mods) >= len(was.mods)
        for place in (PREFIX, SUFFIX):
            rolls = [[mod.roll for mod in each.mods if MODS[mod.which - 1].place == place] for each in (was, now)]
            assert sum(rolls[1]) >= sum(rolls[0])


def beside(table, who, name):
    kind = BY_NAME[name]
    x, y, z = who.body.x + 2 * M, who.body.y, who.body.z
    work = Work(numbered(kind, x, y, z, 0), kind, x, y, z, 0, 1, stands=True)
    made = Mark(work.number, work, None)
    table.server._ground.apply(made)
    table.server._pass_on(0, [made])
    quiet(table, who)


def test_a_piece_is_infused_beside_an_anvil():
    table = table_with(night=False)
    me = fighter(table, gear(SWORD, 3), gear(COAT, 3))
    give(table, me, (EMBER_CRYSTAL, 50), (FROST_CRYSTAL, 5))
    assert "anvil" in why_not_infuse(me, gear(SWORD, 3), (EMBER_CRYSTAL, 3)) and not infuse(me, gear(SWORD, 3), EMBER_CRYSTAL, 3)
    beside(table, me, "anvil")
    assert why_not_infuse(me, gear(SWORD, 3), (EMBER_CRYSTAL, 51)) and why_not_infuse(me, gear(SWORD, 3), (things.WOOD, 1))
    assert infuse(me, gear(SWORD, 3), EMBER_CRYSTAL, 50, FROST_CRYSTAL, 5)
    live(table, me, ticks=128)
    now = next(thing for thing, _ in pairs(me.life.bag) if things.family_of(thing) == SWORD)
    assert make_of(now).mods and not things.count(me.life.bag, EMBER_CRYSTAL) and me.link.refused == 0 and same_life(table, me)


def test_creatures_leave_crystals_behind():
    from world_base.world import fiends
    assert {name for name in CRYSTALS} <= {kind.name for kind in KINDS}
    table = table_with(night=False)
    me = fighter(table)
    live(table, me, ticks=32)
    for i in range(40):
        c = fiends.make(table.server.wild, 2, me.body.x + 5 * M, me.body.y, me.body.z)
        c.kin = 1 + i % 2
        table.server.wild.hurt(c.number, 10**7, me.link.number, sword=True)
        live(table, me, ticks=16)
    live(table, me, ticks=64)
    got = [things.count(me.life.bag, each) for each in (things.BONE_CRYSTAL, EMBER_CRYSTAL, FROST_CRYSTAL)]
    assert all(got) and me.life.laid == 40 and me.link.refused == 0 and same_life(table, me)


# Runes.


def aim_at(who, which):
    at = runes.around(who.life).index(which)
    way = runes.here(who.life, who.tick)[at]
    long = length(way)
    return tuple(round(part * LOOK / long) for part in way)


def smith(table, crystals=((EMBER_CRYSTAL, 4), (FROST_CRYSTAL, 4))):
    hammer = piece(HAMMER, 3, RARE, number("smith", INCREASED))
    me = fighter(table, hammer)
    give(table, me, (BRONZE, 4), (IRON, 2), *crystals)
    beside(table, me, "anvil")
    return me


@pytest.mark.parametrize("lag", [0.0, 0.12])
def test_a_rune_is_beaten_and_goes_into_a_sword_as_it_is(lag):
    table = table_with(night=False, lag=lag)
    me = smith(table)
    give(table, me, (gear(SWORD, 3), 1))
    assert "bars" in why_not_forge(me, things.STEEL, (EMBER_CRYSTAL, 4)) and "little" in why_not_forge(me, IRON, ())
    assert lay(me, IRON, 0, LOOK, EMBER_CRYSTAL, 4, FROST_CRYSTAL, 4)
    live(table, me, ticks=96)
    offered = runes.offered(me.life)
    assert 3 <= len(offered) <= runes.OFFERED and me.life.forge and set(runes.around(me.life)) == set(offered)
    wanted = next(which for which in offered if SWORD in MODS[which - 1].fits)
    for _ in range(4000):
        if not me.life.sheet:
            break
        if runes.here(me.life, me.tick) and me.tick - me.life.beat_at >= 12:  # which begins again with each strike
            assert wanted in runes.around(me.life)
            assert strike(me, *aim_at(me, wanted))
        table.pass_time(me, ticks=1)
        if me.tick % 8 == 0:
            table.server.live()
    live(table, me, ticks=128)
    rune = next(thing for thing, _ in pairs(me.life.bag) if things.family_of(thing) == RUNE)
    assert make_of(rune).mods[0].which == wanted and real(rune) and me.link.refused == 0
    assert infuse(me, gear(SWORD, 3), rune, 1)
    live(table, me, ticks=192)
    sword = next(thing for thing, _ in pairs(me.life.bag) if things.family_of(thing) == SWORD)
    assert make_of(sword).mods == make_of(rune).mods and make_of(sword).quality >= 1 and me.link.refused == 0 and same_life(table, me)


def test_wrong_strikes_and_waiting_are_worth_less():
    table = table_with(night=False)
    me = smith(table)
    assert lay(me, BRONZE, 0, LOOK, EMBER_CRYSTAL, 4)
    live(table, me, ticks=64 + runes.FIRST + 64)
    assert not me.life.sheet and not any(things.family_of(thing) == RUNE for thing, _ in pairs(me.life.bag))  # nothing was ever chosen
    assert lay(me, BRONZE, 0, LOOK, FROST_CRYSTAL, 4)
    live(table, me, ticks=96)
    first = runes.offered(me.life)[0]
    assert strike(me, *aim_at(me, first)) and me.life.rune == first and not me.life.struck_true
    live(table, me, ticks=40)
    other = next(which for which in runes.around(me.life) if which != first)
    assert strike(me, *aim_at(me, other)) and me.life.rune == first and not me.life.struck_true
    live(table, me, ticks=2400)
    assert any(things.family_of(thing) == RUNE for thing, _ in pairs(me.life.bag)) and me.link.refused == 0


def test_a_rune_reaches_far_past_what_the_world_makes():
    dice = random.Random(3)
    good = [make_of(runes.made(3, 1, 10, 50, dice)).mods[0].roll for _ in range(400)]
    poor = [make_of(runes.made(3, 1, 0, 0, dice)).mods[0].roll for _ in range(400)]
    assert sum(good) > 1.4 * sum(poor) and min(poor) < 15 and max(good) == mods.BEST and min(good) < 60
    assert sum(each > mods.USUAL for each in good) > 250


