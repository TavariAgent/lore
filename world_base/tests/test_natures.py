"""What the metals do by themselves: how much of it, on both sides, and nothing where there is none."""

from types import SimpleNamespace

import pytest

from world_base.tests.test_confirm import Table
from world_base.view.kit import Kit
from world_base.view.pages import Menu
from world_base.world import bars, energy, injuries, metals, mods, things
from world_base.world.body import TICKS
from world_base.world.combat import Threat, harm, shove, struck
from world_base.world.confirm import BUNDLE
from world_base.world.energy import FORCE, HEAT
from world_base.world.life import POINT, Life, asks
from world_base.world.things import ARMOUR, HELM, SHIELD, SWORD, TIERS, Make, Mod, gear

TIER = {name: i for i, name in enumerate(TIERS)}


def suit(name, pieces=4):
    return tuple(gear(family, TIER[name]) for family in ARMOUR)[:pieces]


def clad(name, pieces=4):
    """Somebody in it, and the same somebody in steel would be 0 everywhere."""
    table = Table()
    who, link = table.sit()
    for each in (who, table.guest(link).person):
        each.life.survival = True
        each.life.worn = suit(name, pieces)
        each.life.bag = tuple(part for thing in sorted(suit(name, pieces)) for part in (thing, 1))
        each.life.wisdom = each.life.meditation = asks("wisdom", 20) * POINT
        each.life.stillness = 10**7  # and so they are awake
        each.life.heal_fully()
        each.life.mana, each.life.focus = bars.MANA.most(each.life), bars.FOCUS.most(each.life)
    return table, who


def threat(who, harm_=20 * POINT, **more):
    return Threat(1, who.tick + 30, who.body.x + 1000, who.body.y, who.body.z, harm_, 0, **more)


def test_the_rating_is_written_as_it_was_asked_for():
    assert metals.says(gear(HELM, TIER["orichalcum"]))[0] == "Magic Diffusion Rating: 2.5%"
    assert metals.whole(suit("orichalcum"))[0] == "Magic Diffusion Rating: 10%"
    assert metals.DIFFUSION == metals.gives(suit("orichalcum"), "diffusion") == 100
    assert not metals.says(things.WOOD) and not metals.says(gear(HELM, TIER["mithril"])) and not metals.whole(())


@pytest.mark.parametrize("pieces, left", [(0, 1000), (1, 975), (2, 950), (4, 900)])
def test_a_piece_brings_a_quarter(pieces, left):
    assert metals.less(suit("orichalcum", pieces), "diffusion", 1000) == left


def test_a_worn_out_piece_does_nothing():
    thing = gear(HELM, TIER["orichalcum"])
    assert not metals.gives((Make(thing, wear=things.lasts(thing)).number,), "diffusion")


def test_magic_is_diffused_and_fire_is_not(monkeypatch):
    def lost(magic, name):
        _, who = clad(name)
        began = who.life.vigour
        struck(who, 30 * POINT, HEAT, magic)
        return began - who.life.vigour
    plain, spell = lost(False, "orichalcum"), lost(True, "orichalcum")
    assert abs(spell / plain - 0.9) < 0.01
    assert lost(False, "mithril") == lost(True, "mithril")


def test_orichalcum_takes_from_the_pools():
    _, heavy = clad("orichalcum")
    _, other = clad("mithril")
    for bar in (bars.MANA, bars.FOCUS):
        assert abs(bar.most(heavy.life) / bar.most(other.life) - 0.6) < 0.01
    assert bars.HEALTH.most(heavy.life) == bars.HEALTH.most(other.life)


@pytest.mark.parametrize("name", ["instral", "mistral"])
def test_a_shove_goes_less_far(name):
    def slid(each):
        _, who = clad(each)
        who.life.bag = ()  # so that what they weigh is the same
        shove(who, threat(who, push=900))
        return who.life.shoved_x ** 2 + who.life.shoved_y ** 2  # how far one slides goes by the square of how fast
    assert abs(slid(name) / slid("mithril") - 0.6) < 0.02


def test_instral_keeps_bones_whole_and_takes_a_little_off_everything():
    life, other = Life(worn=suit("instral")), Life(worn=suit("instral"))
    for kind in range(5):
        with_ = energy.lands(life, kind, 400 * POINT)
        metals._given.cache_clear()
        saved, metals.NATURES[TIER["instral"]] = metals.NATURES[TIER["instral"]], ()
        try:
            without = energy.lands(other, kind, 400 * POINT)
        finally:
            metals.NATURES[TIER["instral"]] = saved
            metals._given.cache_clear()
        assert 0.94 < with_ / without < 0.96
    assert metals.less(life.worn, "bones", 50) == 30
    hard = Life().most_vigour  # a blow of all they have, and just so much of it into the bones as breaks one
    assert injuries.broken(Life(), hard, injuries.CRACKS, 10**6, 1)
    assert not injuries.broken(Life(), hard, metals.less(life.worn, "bones", injuries.CRACKS), 10**6, 1)


def test_resonium_lets_go_of_less():
    _, who = clad("resonium")
    life = who.life
    vigour, stamina, mana, focus, toil = life.vigour, life.stamina, life.mana, life.focus, life.toil
    harm(who, 1000)
    life.spend_magic(1000, 1000)
    life.spend(1000)
    assert vigour - life.vigour == mana - life.mana == focus - life.focus == stamina - life.stamina == 880
    assert life.toil - toil == 1000  # the body pays for all of it in food and water
    harm(who, 1)
    assert vigour - life.vigour == 881  # nothing becomes nothing


def test_resonium_saves_on_what_goes_in_grains_too():
    """Running takes two or three grains in a tick, and 12% of that is none at all."""
    life = Life(worn=suit("resonium"), stamina=10**6)
    for _ in range(1000):
        life.spend(2)
    assert abs((10**6 - life.stamina) - 1760) <= 1


def test_astral_steel_makes_what_is_on_it_stronger():
    hale = next(i for i, kind in enumerate(mods.MODS, 1) if kind.word == "health" and kind.how == mods.FLAT)
    def health(name):
        return mods.amount(Make(gear(HELM, TIER[name]), things.MAGICAL, 1, mods=(Mod(hale, 64),)).number, Mod(hale, 64))
    assert health("astral-steel") == health("resonium") * 3 // 2
    life = Life(worn=(Make(gear(HELM, TIER["astral-steel"]), things.MAGICAL, 1, mods=(Mod(hale, 64),)).number,))
    life.bag = (life.worn[0], 1)
    assert mods.total(life, "health").flat == health("astral-steel")
    rune = Make(gear(things.RUNE, TIER["astral-steel"]), mods=(Mod(hale, 64),)).number
    assert mods.amount(rune, Mod(hale, 64)) < health("astral-steel")  # it is only as strong as it will be elsewhere


def test_no_modifier_on_astral_steel_gets_out_of_hand():
    for which, kind in enumerate(mods.MODS, 1):
        for family in kind.fits:
            thing = Make(gear(family, TIER["astral-steel"]), things.MYTHIC, 1, mods=(Mod(which, mods.BEST),)).number
            much = mods.amount(thing, Mod(which, mods.BEST))
            assert much > 0 and (kind.word != "less" or much < 75) and mods.shown(kind, much)
            assert things.lasts(thing) < 1 << 14


def test_only_astral_steel_shines_and_faintly():
    assert metals.glimmer(suit("astral-steel")) == metals.SHINES < 0.55  # less than an old lantern in a mine
    assert metals.glimmer(suit("astral-steel", 1)) == metals.SHINES / 4
    assert not metals.glimmer(suit("resonium")) and not metals.glimmer((gear(SHIELD, TIER["astral-steel"]),)) and not metals.glimmer(())


@pytest.mark.parametrize("name", ["instral", "mistral", "orichalcum", "resonium", "astral-steel"])
def test_both_sides_reckon_alike(name):
    table, who = clad(name)
    there = table.guest(who.link).person
    for turn in range(12):
        coming = threat(who, 3 * POINT, push=500, breaks=30, magic=turn % 2 == 0, energy=HEAT if turn % 2 == 0 else FORCE)
        for each in (who, there):
            struck(each, coming.damage, coming.energy, coming.magic)
            shove(each, coming)
            each.life.spend_magic(50)
        table.pass_time(who, ticks=BUNDLE, wish=(700, 0, 0, False, True, False, False))
    table.pass_time(who, ticks=TICKS)
    assert not who.link.refused and not table.guest(who.link).flags and who.life == there.life


def test_it_stands_on_the_piece_and_on_the_page(tmp_path):
    _, who = clad("orichalcum")
    menu = Menu(SimpleNamespace(me=who, kit=Kit(tmp_path / "none"), name="Ann", totem=0, sound=SimpleNamespace(play=lambda *a: None)))
    menu.chosen = who.life.worn[0]
    assert any(entry.text == "Magic Diffusion Rating: 2.5%" for column in menu._bag() for entry in column.entries)
