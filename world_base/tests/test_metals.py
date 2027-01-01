"""The metals of the deep: what each is made of, and that none is taken for better than it is."""

import math
import random
from dataclasses import replace
from types import SimpleNamespace

import pytest

from world_base.tests.test_confirm import Table
from world_base.tests.test_hearths import built, which
from world_base.tests.test_things import give, settle
from world_base.view.kit import Kit
from world_base.view.pages import Menu
from world_base.view.pictures import picture
from world_base.world import duelists, elites, energy, mods, needs, runes, things, wagons, wards
from world_base.world.body import TICKS
from world_base.world.crafts import craft, mends_at
from world_base.world.figures import PLATE, STUFFS, dressed
from world_base.world.life import Life, asks
from world_base.world.things import (ARMOUR, ASTRAL, DARKSTEEL, FAMILIES, FISTS, HELM, INSTRAL, MISTRAL, MITHRIL, ORB, ORICHALCUM, ORTHRALITE, PICK, RANK, RECIPES,
                                     RESONIUM, RUNE, STEEL, STUFF, SWORD, TIERS, VOID_CRYSTAL, VOID_DUST, WORTH, chosen, count, gear, pairs)

NEW = range(6, len(TIERS))
TIER = {name: i for i, name in enumerate(TIERS)}


def test_the_order_is_the_one_that_was_asked_for():
    ranks = [RANK[TIER[name]] for name in ("mithril", "orthralite", "instral", "mistral", "resonium")]
    assert ranks == sorted(set(ranks))
    assert RANK[TIER["mistral"]] == RANK[TIER["orichalcum"]] and RANK[TIER["resonium"]] == RANK[TIER["astral-steel"]] == max(RANK)
    assert RANK[TIER["darksteel"]] == RANK[TIER["steel"]] and WORTH[TIER["darksteel"]] == WORTH[TIER["steel"]]
    for one in range(len(TIERS)):
        for other in range(len(TIERS)):
            assert RANK[one] >= RANK[other] or WORTH[one] < WORTH[other]


def test_every_recipe_from_before_is_where_it_was():
    """A recipe goes over the line as its place in the row."""
    old = [recipe for recipe in RECIPES if recipe.makes < things.ORTHRALITE_ORE or things.GEAR <= recipe.makes and things.tier_of(recipe.makes) < 6]
    assert tuple(old) == RECIPES[:len(old)]


def test_everything_that_is_made_of_metal_is_made_of_these_too():
    made = {recipe.makes for recipe in RECIPES}
    for family in range(len(FAMILIES)):
        if family not in (FISTS, RUNE, ORB):
            assert all(gear(family, tier) in made for tier in NEW), FAMILIES[family]
    for tier in NEW:
        assert STUFF[tier] in made and mends_at(gear(SWORD, tier)) == mends_at(gear(HELM, tier)) == ("anvil", STUFF[tier])
        assert runes.made(tier, 1, 3, 0, random.Random(1)) and things.real(gear(HELM, tier))
        assert (wards.hours(STUFF[tier]) is None) == (STUFF[tier] != DARKSTEEL)  # that rusts like the steel it is


def test_alloys_come_out_of_the_fire():
    table = Table()
    who, _ = table.sit()
    there = table.guest(who.link).person
    number = built(table, who)
    oven = replace(who.ground.works.all[number], fire=things.MOST_FIRE)
    begin = ((STEEL, 2), (MITHRIL, 1), (things.ORTHRALITE_ORE, 3), (things.INSTRAL_ORE, 6), (ASTRAL, 2), (things.RESONIUM_ORE, 4), (VOID_DUST, 1))
    for each in (who, there):
        each.life.survival = True
        each.life.smithing = asks("smithing", 90) * 64
        for thing, many in begin:
            assert things.receive(each.life, thing, many) == many
    for thing in (ORTHRALITE, INSTRAL, INSTRAL, MISTRAL, ORICHALCUM, RESONIUM, things.ASTRAL_STEEL, DARKSTEEL):
        for ground in (who.ground, there.ground):  # somebody keeps the fire up
            ground.works.put(number, oven)
        assert craft(who, which(thing)), things.called(thing)
        settle(table, who, ticks=TICKS)
    assert dict(pairs(who.life.bag)) == dict(pairs(there.life.bag)) == {MISTRAL: 2, ORICHALCUM: 2, RESONIUM: 1, things.ASTRAL_STEEL: 1, DARKSTEEL: 1}


def test_one_takes_the_better_piece_and_not_the_higher_number():
    def holds(*tiers):
        return Life(bag=tuple(part for tier in sorted(tiers) for part in (gear(PICK, tier), 1)), survival=True)
    assert things.best(holds(TIER["mithril"], TIER["darksteel"]), PICK) == TIER["mithril"]
    assert things.best(holds(TIER["iron"], TIER["darksteel"]), PICK) == TIER["darksteel"]
    assert things.best(holds(*range(len(TIERS))), PICK) in (TIER["resonium"], TIER["astral-steel"])
    fine = things.Make(gear(PICK, TIER["mistral"]), things.MAGICAL, 1).number
    life = Life(bag=(gear(PICK, TIER["orichalcum"]), 1, fine, 1), survival=True)
    assert chosen(life, PICK) == fine  # equally high, so what is in it decides


def test_what_somebody_looks_like_goes_by_the_better_piece():
    figure = dressed(0, SWORD, 2, -1, (gear(HELM, TIER["darksteel"]), gear(things.COAT, TIER["resonium"])))
    assert figure.palette[PLATE] == STUFFS[TIER["resonium"]]
    assert dressed(0, SWORD, 2, TIER["mithril"], (gear(HELM, TIER["darksteel"]),)).palette[PLATE] == STUFFS[TIER["mithril"]]


def test_no_two_metals_look_alike():
    assert len(STUFFS) == len(TIERS)
    for one in range(len(TIERS)):
        for other in range(max(one + 1, 6), len(TIERS)):
            assert math.dist(STUFFS[one], STUFFS[other]) > 0.2, (TIERS[one], TIERS[other])
    assert len({picture(STUFF[tier], 26).tobytes() for tier in range(2, len(TIERS))}) == len(TIERS) - 2


def test_each_step_up_protects_more():
    def left(tier):
        return energy.lands(Life(worn=tuple(gear(family, tier) for family in ARMOUR)), energy.FORCE, 100 * 64)
    steps = [left(TIER[name]) for name in ("mithril", "orthralite", "instral", "mistral", "orichalcum", "resonium")]
    assert steps == sorted(steps, reverse=True) and len(set(steps)) == 6 and left(TIER["darksteel"]) == left(TIER["steel"])


@pytest.mark.parametrize("tier", NEW)
def test_everything_that_asks_what_gear_is_made_of_knows_these(tier):
    thing = gear(SWORD, tier)
    life = Life(bag=(thing, 1), worn=(gear(HELM, tier),), held=SWORD, survival=True)
    assert 0 < wagons.weight((thing, 1)) < 60 and needs.comfort(life) and mods.critical(life).chance < 1000
    assert things.worth(life, SWORD) == WORTH[tier] and things.lasts(thing) < 2400
    three = things.Make(thing, things.MAGICAL, 3, (things.Set(1, 0, 3),) * 3).number
    worn = things.make_of(three)._replace(wear=things.lasts(three)).number
    assert things.broken(worn) and things.make_of(worn).plain == thing  # so much wear has room in the number


def test_nobody_else_carries_what_has_to_be_made():
    dice = random.Random(3)
    for level in (5, 60, 150, 400):
        for thing, _ in (pair for _ in range(60) for pair in pairs(elites.prize(level, elites.BOSS, dice))):
            assert thing < things.GEAR or things.rank_of(thing) <= things.FOUND_MOST
    assert all(things.rank_of(thing) <= things.FOUND_MOST for rating in range(1, 11) for seed in range(8) for thing in duelists.built(0, rating, seed).things)


def test_void_crystals_are_ground_to_dust():
    recipe = RECIPES[which(VOID_DUST)]
    assert recipe.of == ((VOID_CRYSTAL, 1),) and recipe.many == 2 and count(Life(bag=(VOID_DUST, 2)).bag, VOID_DUST) == 2


def page_of(who, at, tmp_path):
    menu = Menu(SimpleNamespace(me=who, kit=Kit(tmp_path / "none"), sound=SimpleNamespace(play=lambda *a: None)))
    menu.at = at
    return menu, lambda: [entry for entry in menu._craft()[1].entries if entry.text]


@pytest.mark.parametrize("at", ["anvil", "bench"])
def test_an_anvil_shows_one_metal_at_a_time(at, tmp_path):
    table = Table()
    who, _ = table.sit()
    who.life.found = (1 << len(things.MATERIALS)) - 1
    menu, shown = page_of(who, at, tmp_path)
    every = {recipe.makes for recipe in RECIPES if recipe.at == at}
    seen, metals = set(), [entry for entry in shown() if entry.do and entry.text in {*(name.capitalize() for name in TIERS), "Everything else", "Wood", "Stone and leather"}]
    assert len(metals) == (11 if at == "anvil" else 14)
    for metal in metals:
        metal.do()
        rows = shown()
        things_ = {entry.thing for entry in rows if entry.do and entry.text not in {each.text for each in metals}}
        assert things_ and not things_ & seen and len(rows) <= 36, metal.text  # which is what the page holds without scrolling
        assert sum(entry.on for entry in rows) == 1
        seen |= things_
    assert seen == every


def test_an_anvil_begins_with_the_best_metal_one_has(tmp_path):
    table = Table()
    who, _ = table.sit()
    who.life.found = (1 << len(things.MATERIALS)) - 1
    give(table, who, (STEEL, 2), (DARKSTEEL, 3), (ORTHRALITE, 1))
    menu, shown = page_of(who, "anvil", tmp_path)
    assert next(entry.text for entry in shown() if entry.on) == "Orthralite"
    menu._stand("bench")
    assert next(entry.text for entry in shown() if entry.on) == "Everything else"


def test_whoever_knows_one_metal_has_nothing_to_choose(tmp_path):
    table = Table()
    who, _ = table.sit()
    who.life.found = 1 << things.BRONZE
    _, shown = page_of(who, "anvil", tmp_path)
    assert shown() and all(entry.thing >= things.GEAR or entry.thing == things.ENGINE for entry in shown())
