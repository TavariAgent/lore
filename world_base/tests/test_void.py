"""The void: where its crystals are, what they draw, and what that does."""

from random import Random

import pytest

from world_base.tests.test_blade import Meadow, cut_across, row, tame  # noqa: F401
from world_base.tests.test_confirm import Table
from world_base.world import bars, energy, fiends, metals, mods, plants, things, veins
from world_base.world.combat import struck
from world_base.world.creatures import KINDS, RABBIT, SKELETON, SLIME, Mood, Wild
from world_base.world.life import POINT, Life, asks
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.things import (ARMOUR, BOOTS, COAT, GREATSWORD, HELM, MAGICAL, MYTHIC, RUNE, SHIELD, SWORD, TIERS, VOID_CRYSTAL, VOID_DUST, Make, Mod, gear, make_of)

TIER = {name: i for i, name in enumerate(TIERS)}
WHICH = {kind.word: i for i, kind in enumerate(mods.MODS, 1) if "void" in kind.tags}


def piece(family, tier, word, roll=mods.USUAL, quality=MAGICAL):
    return Make(gear(family, TIER[tier]), quality, 1, mods=(Mod(WHICH[word], roll),)).number


def suit(tier, word, roll=mods.USUAL, quality=MAGICAL):
    return tuple(piece(family, tier, word, roll, quality) for family in ARMOUR)


def wearing(*worn):
    return Life(worn=worn, bag=tuple(part for thing in sorted(worn) for part in (thing, 1)))


def test_its_crystal_draws_only_what_is_of_the_void():
    assert set(WHICH) == {"unseen", "drinks", "diffusion"}
    dice = Random(3)
    for family in (*ARMOUR, SHIELD, SWORD, GREATSWORD):
        row = (VOID_CRYSTAL, 4, VOID_DUST, 2)
        tags, much = mods.drawn(row)
        assert tags == {"void": 50} and much == 50
        for _ in range(20):
            found = make_of(mods.infused(gear(family, TIER["steel"]), row, 10, dice)).mods
            assert any("void" in mods.MODS[mod.which - 1].tags for mod in found)


def test_no_other_crystal_draws_it():
    assert [thing for thing, (tags, _) in mods.REAGENTS.items() if "void" in tags] == [VOID_CRYSTAL, VOID_DUST]
    one, dust = mods.REAGENTS[VOID_CRYSTAL][1], mods.REAGENTS[VOID_DUST][1]
    assert dust < one <= 2 * dust  # grinding one gives two, and is no loss


def test_on_mistral_it_is_twice_as_strong_and_nothing_else_is():
    for word in ("unseen", "diffusion"):
        mod = Mod(WHICH[word], mods.USUAL)
        assert mods.amount(piece(HELM, "mistral", word), mod) == 2 * mods.amount(piece(HELM, "resonium", word), mod)
    mod = Mod(WHICH["drinks"], mods.USUAL)
    assert mods.amount(piece(SWORD, "mistral", "drinks"), mod) == 2 * mods.amount(piece(SWORD, "steel", "drinks"), mod)
    hale = Mod(next(i for i, kind in enumerate(mods.MODS, 1) if kind.word == "health" and kind.how == mods.FLAT), 64)
    assert mods.amount(gear(HELM, TIER["mistral"]), hale) == mods.amount(gear(HELM, TIER["steel"]), hale)
    rune = Make(gear(RUNE, TIER["mistral"]), mods=(Mod(WHICH["unseen"], 64),)).number
    assert mods.amount(rune, Mod(WHICH["unseen"], 64)) == 9
    assert "Void modifiers on it are 100% stronger" in metals.says(gear(COAT, TIER["mistral"]))


def test_the_rating_adds_up_and_has_an_end():
    assert mods.diffusion(Life()) == 0
    assert mods.diffusion(wearing(piece(HELM, "steel", "diffusion"))) == 40  # 4%
    both = wearing(piece(HELM, "orichalcum", "diffusion"), *(gear(family, TIER["orichalcum"]) for family in list(ARMOUR)[1:]))
    assert mods.diffusion(both) == metals.DIFFUSION + 40 and metals.whole(both.worn, mods.diffusion(both))[0] == "Magic Diffusion Rating: 14%"
    assert metals.whole(wearing(piece(HELM, "steel", "diffusion")).worn, 40) == ["Magic Diffusion Rating: 4%"]
    assert mods.diffusion(wearing(*suit("mistral", "diffusion", mods.BEST, MYTHIC))) == mods.MOST_DIFFUSED


def test_it_takes_magic_off_and_nothing_else():
    def lost(magic, worn):
        table = Table()
        who, _ = table.sit()
        who.life.worn, who.life.bag = worn.worn, worn.bag
        began = who.life.vigour
        struck(who, 30 * POINT, energy.HEAT, magic)
        return began - who.life.vigour
    worn = wearing(piece(HELM, "steel", "diffusion"), piece(BOOTS, "steel", "diffusion"))
    assert abs(lost(True, worn) / lost(False, worn) - 0.92) < 0.01


def test_a_blade_gives_mana_back():
    life = Life(wisdom=asks("wisdom", 20) * POINT, stillness=10**7, held=SWORD)
    thing = piece(SWORD, "steel", "drinks")
    life.bag = (thing, 1)
    assert bars.MANA.most(life) > 0 and mods.unique(life, "drinks") == 40
    assert mods.does(thing)[0][1] == "Gives back 4% of its harm as mana"


def test_hiding_helps_until_they_are_after_somebody():
    assert mods.unseen(wearing(*suit("steel", "unseen"))) == 36 and mods.unseen(wearing(*suit("mistral", "unseen", mods.BEST, MYTHIC))) == mods.MOST_UNSEEN
    table = Table()
    wild = Wild(table.server._ground)
    wild.faint = {1: 36}
    assert wild.notices(100, 1) == 64 and wild.notices(100, 2) == 100


@pytest.mark.parametrize("kind", [RABBIT, SKELETON, SLIME], ids=lambda kind: kind.name)
def test_a_creature_lets_whoever_is_faded_come_nearer(kind):
    def noticed(faint):
        table = Table()
        who, _ = table.sit()
        wild = table.server.wild = Wild(table.server._ground, Random(1))
        wild.creatures.clear()
        wild.faint = {who.number: faint}
        c = wild.add(KINDS.index(kind), who.body.x + kind.wary * 9 // 10, who.body.y)
        people = {who.number: who}
        for _ in range(3):
            fiends.live(wild, c, people) if kind.manner else wild._live(c, people) if kind is RABBIT else wild._hunt(c, people)
        return c.mood
    assert noticed(0) != Mood.GRAZE and noticed(36) == Mood.GRAZE


def test_its_crystals_lie_deep_and_take_a_good_pick():
    kind = plants.KINDS[plants.BY_NAME["void"]]
    assert kind.tool == "pick" and kind.needs == 3 and things.GIVES["void"][0][0] == VOID_CRYSTAL
    row = {name: (chance, least) for name, chance, least in veins._KINDS}
    assert sum(chance for chance, _ in row.values()) == 256 and row["void"][1] >= row["diamond"][1]
    names = [name for name, _, _ in veins._KINDS]
    assert names[names.index("void") + 1] == "coal"  # higher up there is coal in its place, so all that lay there still does


def test_a_swing_with_a_hollow_blade_gives_mana_on_both_sides():
    table = Meadow()
    who, link = table.sit()
    there = table.guest(link).person
    thing = piece(SWORD, "steel", "drinks")
    for each in (who, there):
        each.life.wisdom, each.life.stillness, each.life.bag, each.life.mana = asks("wisdom", 20) * POINT, 10**7, (thing, 1), 0
    row(table, who, [3 * M // 2] * 3)
    assert cut_across(table, who, link)
    assert who.life.cuts == 3 and who.life.mana > 0
    table.pass_time(who, ticks=64)
    assert there.life.cuts == 3 and there.life.mana > 0 and not link.refused and not table.guest(link).flags
