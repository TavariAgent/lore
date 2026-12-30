"""What raises a skill: gear, draughts and a clear head."""

import pytest

from world_base.tests.test_fiends import table_with
from world_base.tests.test_mods import holding, number, piece
from world_base.tests.test_needs import same_life
from world_base.tests.test_things import give
from world_base.world import mods, skills, things, tonics
from world_base.world.bars import FOCUS, MANA
from world_base.world.crafts import able_at, can_make, drink, force
from world_base.world.life import ATTRIBUTES, ENDLESS, POINT, STAGE, Life, asks, easing
from world_base.world.mods import FLAT, MODS, MYTHICAL, PREFIX, SUFFIX
from world_base.world.plants import KINDS, Plant
from world_base.world.things import COAT, HAMMER, HELM, LEGGINGS, MYTHIC, PICK, RARE, RECIPES, SHIELD, SWORD

NAMES = (*ATTRIBUTES, *(skill.name for skill in skills.SKILLS))


def test_levels_past_the_stage_follow_the_curve_of_the_bars_but_not_the_skills_behind_them():
    for name in NAMES:
        for level in (1, 2, STAGE - 1, STAGE, STAGE + 1, 100, 1000):
            assert Life(**{name: asks(name, level) * POINT}).level(name) == level
            assert Life(**{name: asks(name, level) * POINT - 1}).level(name) == level - 1
    assert asks("attacking", 50) == asks("health", 50) == 50_000
    assert (asks("attacking", 100), asks("health", 100)) == (317_500, 200_000) and set(ENDLESS) <= set(NAMES)
    costs = [asks("attacking", level + 1) - asks("attacking", level) for level in range(1, 400)]
    assert all(after > before for before, after in zip(costs, costs[1:], strict=False))  # never a step back, and none that stands out where the stage ends
    assert costs[STAGE] < costs[STAGE - 2] * 3 // 2


def test_a_bar_grows_slower_past_the_stage_and_never_stops():
    assert [easing(level) for level in range(STAGE + 1)] == list(range(STAGE + 1))
    worth = [easing(level) for level in range(3000)]
    assert worth == sorted(worth) and all(level > easing(level) for level in range(STAGE + 1, 3000))
    assert all(easing(2 * level) / easing(level) == pytest.approx(1.68, abs=0.02) for level in range(200, 2000, 50))


def test_gear_adds_levels_to_what_a_skill_does_and_not_to_what_it_allows():
    plain = holding(things.gear(SWORD, 3))
    sharp = holding(piece(SWORD, 3, RARE, number("attacking level", FLAT)), worn=(piece(HELM, 3, RARE, number("attacking level", FLAT)),))
    assert (plain.able("attacking"), sharp.able("attacking"), sharp.level("attacking")) == (0, 10, 0) and sharp.able("defending") == 0
    larger = holding(worn=(piece(LEGGINGS, 3, RARE, number("health level", FLAT, SUFFIX)),))
    assert larger.most_vigour == Life().most_vigour + 25 * POINT  # a level is 5 health
    every = holding(worn=(piece(COAT, 3, MYTHIC, number("every level", FLAT, MYTHICAL)),))
    assert {every.able(name) for name in NAMES} == {3}


def test_a_tool_is_better_at_its_own_work_and_a_hammer_at_the_anvil():
    ore = Plant((0, 0, 0), next(i for i, kind in enumerate(KINDS) if kind.name == "coal"), 0, 0, 0, 0, 0, ())
    plain, better = holding(things.gear(PICK, 3)), holding(piece(PICK, 3, RARE, number("mining level", FLAT, SUFFIX)))
    assert force(better, ore) > force(plain, ore) and better.able("mining") == 0
    smith = holding(piece(HAMMER, 3, RARE, number("smithing level", FLAT, SUFFIX)))
    assert able_at(smith, "smithing") == 9 and able_at(smith, "crafting") == 0


def test_no_skill_is_raised_by_more_than_a_few_pieces():
    """A whole suit of one thing would be worth more than all somebody ever learned."""
    rows = [kind for kind in MODS if kind.word.endswith(" level") and kind.word != "every level"]
    assert len(rows) == 13 and {kind.word.removesuffix(" level") for kind in rows} <= set(ATTRIBUTES)
    for kind in rows:
        at_once = sum(family in things.ARMOUR for family in kind.fits) + (SHIELD in kind.fits) + any(family not in things.ARMOUR and family != SHIELD for family in kind.fits)
        assert at_once <= 2 and at_once * mods.worth(kind, mods.USUAL, MYTHIC) <= 20


@pytest.mark.parametrize("draught", tonics.RAISES)
def test_a_draught_raises_its_skills_for_a_while_on_both_sides(draught):
    table = table_with(night=False)
    who, _ = table.sit()
    other = next(each for each in tonics.RAISES if each != draught)
    give(table, who, (draught, 2), (other, 1))
    assert drink(who, draught)
    raised = {name for name in NAMES if who.life.able(name)}
    assert raised == set(tonics.RAISES[draught]) and all(who.life.able(name) == tonics.MORE for name in raised)
    assert same_life(table, who) and not who.link.refused and things.count(who.life.bag, draught) == 1
    who.life.lived += tonics.LASTS
    assert not any(who.life.able(name) for name in NAMES)
    who.life.lived, who.ready = 0, 0
    assert drink(who, other) and {name for name in NAMES if who.life.able(name)} == set(tonics.RAISES[other])  # only the last one


def test_a_recipe_asks_for_what_was_learned():
    hard = next(recipe for recipe in RECIPES if recipe.skill == "smithing" and recipe.level == tonics.MORE - 1)
    table = table_with(night=False)
    who, _ = table.sit()
    who.life.tonic, who.life.tonic_to = things.FORGE_DRAUGHT, who.life.lived + 60
    assert who.life.able("smithing") >= hard.level and can_make(who, hard) == f"smithing {hard.level}"


def test_every_draught_can_be_brewed():
    made = {recipe.makes: recipe for recipe in RECIPES}
    assert all(made[each].at == "cauldron" and made[each].skill == "alchemy" and made[each].level <= 1 for each in tonics.RAISES)


def test_a_clear_head_makes_wise_until_it_is_spent():
    life = Life(stillness=30 * 64, wisdom=asks("wisdom", 20) * POINT)
    assert skills.level(life, skills.WISDOM) == skills.learned(life, skills.WISDOM) == 21
    dull = MANA.most(life)
    life.focus = FOCUS.most(life)
    assert life.able("wisdom") == 30 and skills.learned(life, skills.WISDOM) == 21 and MANA.most(life) > dull
    life.focus //= 2
    assert life.able("wisdom") == 25
    life.focus = 0
    assert life.able("wisdom") == 20 and MANA.most(life) == dull
    assert Life(focus=5 * POINT).able("wisdom") == 0  # asleep, there is nothing to be clear about
