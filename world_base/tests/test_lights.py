"""The light one carries: what it takes, how long it lasts, and who sees it."""

from types import SimpleNamespace

import pytest

from world_base.tests.test_confirm import Table
from world_base.view.kit import Kit
from world_base.view.pages import Menu, of_metal
from world_base.world import lights, things
from world_base.world.actions import shine
from world_base.world.combat import Event, fall
from world_base.world.confirm import BUNDLE
from world_base.world.figures import dressed
from world_base.world.life import Life
from world_base.world.lights import LIGHTS, TORCH
from world_base.world.things import COTTON, CRYSTAL_LANTERN, EMBER_CRYSTAL, GLASS, HAND_TORCH, JELLY, RECIPES, SLIME_LANTERN, STEEL, count

SLIME, CRYSTAL = 2, 3


def holder(*what):
    life = Life()
    for thing, many in what:
        assert things.receive(life, thing, many) == many
    return life


def burnt(life, most=100_000):
    """Seconds until it goes out."""
    for second in range(most):
        if lights.burn(life):
            return second
    raise AssertionError("it never does")


def seated(*what):
    table = Table()
    who, link = table.sit()
    there = table.guest(link).person
    for each in (who, there):
        for thing, many in what:
            things.receive(each.life, thing, many)
    return table, who, there


def test_they_are_made_as_it_was_asked_for():
    made = {recipe.makes: recipe for recipe in RECIPES if recipe.makes in lights.BY_THING}
    assert {thing for thing, _ in made[HAND_TORCH].of} == {COTTON, JELLY, things.STICK} and made[HAND_TORCH].level == 0 and not made[HAND_TORCH].at
    assert {thing for thing, _ in made[SLIME_LANTERN].of} == {STEEL, GLASS} and (made[SLIME_LANTERN].skill, made[SLIME_LANTERN].level) == ("crafting", 15)
    assert EMBER_CRYSTAL in dict(made[CRYSTAL_LANTERN].of) and (made[CRYSTAL_LANTERN].skill, made[CRYSTAL_LANTERN].level) == ("crafting", 30)
    assert LIGHTS[SLIME - 1].fuel == JELLY and LIGHTS[CRYSTAL - 1].fuel == EMBER_CRYSTAL and LIGHTS[CRYSTAL - 1].lasts == 3600
    assert all(of_metal(recipe) == 0 for recipe in made.values())


@pytest.mark.parametrize("which, what, left", [(TORCH, [(HAND_TORCH, 2)], 1200), (SLIME, [(SLIME_LANTERN, 1), (JELLY, 3)], 900), (CRYSTAL, [(CRYSTAL_LANTERN, 1), (EMBER_CRYSTAL, 2)], 7200)])
def test_it_burns_as_long_as_it_says_and_takes_its_fuel(which, what, left):
    life = holder(*what)
    life.light = which
    assert lights.seconds(life, which) == left == burnt(life)
    assert not life.light and not count(life.bag, LIGHTS[which - 1].fuel) and not lights.could(life, which) and lights.seconds(life, which) == 0
    assert which == TORCH or count(life.bag, LIGHTS[which - 1].thing) == 1


def test_putting_it_out_keeps_what_is_left():
    life = holder((HAND_TORCH, 1))
    life.light = TORCH
    for _ in range(100):
        assert not lights.burn(life)
    life.light = 0
    assert not lights.burn(life) and lights.seconds(life, TORCH) == 500 and count(life.bag, HAND_TORCH) == 1


def test_it_goes_out_without_the_lantern_and_a_torch_in_water():
    life = holder((SLIME_LANTERN, 1), (JELLY, 1), (HAND_TORCH, 1))
    life.light = SLIME
    assert not lights.burn(life, under=True)
    life.light = TORCH
    assert lights.burn(life, under=True) and not life.light
    life.light, life.bag = SLIME, (JELLY, 1)
    assert lights.burn(life) and count(life.bag, JELLY) == 1


def test_nothing_runs_out_for_an_admin_who_is_safe():
    life = holder((CRYSTAL_LANTERN, 1), (EMBER_CRYSTAL, 1))
    life.light, life.safe = CRYSTAL, 1
    assert not any(lights.burn(life) for _ in range(5000)) and count(life.bag, EMBER_CRYSTAL) == 1


def test_the_best_is_the_brightest_that_would_burn():
    assert lights.best(holder((CRYSTAL_LANTERN, 1), (SLIME_LANTERN, 1), (JELLY, 1), (HAND_TORCH, 1))) == SLIME
    assert lights.best(holder((CRYSTAL_LANTERN, 1))) == 0 and [each.bright for each in LIGHTS] == sorted(each.bright for each in LIGHTS)


def test_both_sides_burn_it_alike_and_the_others_see_it():
    table, who, there = seated((SLIME_LANTERN, 1), (JELLY, 1))
    for each in (who, there):
        each.life.slime_left = 2  # so the jelly is taken on the way
    assert not shine(who, CRYSTAL) and not shine(who, 9) and not shine(who, -1) and not shine(who, 0)
    assert shine(who, SLIME) and not shine(who, SLIME)
    table.pass_time(who, ticks=5 * 64)
    assert there.life.light == SLIME and table.server._passer(who.number, table.guest(who.link)).light == SLIME
    assert not count(there.life.bag, JELLY) and not count(who.life.bag, JELLY) and who.life.slime_left > 290
    assert not who.link.refused and not table.guest(who.link).flags


def test_it_goes_out_on_both_sides_and_says_so_once():
    table, who, there = seated((SLIME_LANTERN, 1))
    for each in (who, there):
        each.life.slime_left = 2
    assert shine(who, SLIME)
    went = 0
    for _ in range(6 * 64 // BUNDLE):
        table.pass_time(who, ticks=BUNDLE)
        went += sum(each.what == Event.DARK for each in who.felt)
        who.felt.clear()
    assert went == 1 and not who.life.light and not there.life.light
    assert not who.link.refused and not table.guest(who.link).flags


def test_whoever_changed_their_game_gets_no_light_for_nothing():
    table, who, there = seated()
    who.life.bag = (SLIME_LANTERN, 1, JELLY, 50)
    assert shine(who, SLIME)
    table.pass_time(who, ticks=4 * BUNDLE)
    assert not there.life.light


def test_a_fall_puts_it_out():
    _, who, _ = seated((HAND_TORCH, 1))
    assert shine(who, TORCH)
    fall(who)
    assert not who.life.light


@pytest.mark.parametrize("held, shield", [(0, 2), (0, -1), (3, -1), (9, -1)])
def test_it_is_to_be_seen_on_them(held, shield):
    plain = dressed(0, held, 2, shield, ())
    for which in range(1, len(LIGHTS) + 1):
        lit = dressed(0, held, 2, shield, (), (), which)
        assert lit != plain and len(lit.palette) == len(plain.palette) and len({part.name for part in lit.parts}) == len(lit.parts)


def test_it_is_lit_from_the_bag(tmp_path):
    _, who, _ = seated((HAND_TORCH, 2), (SLIME_LANTERN, 1))
    game = SimpleNamespace(me=who, kit=Kit(tmp_path / "none"), name="Ann", totem=0, sound=SimpleNamespace(play=lambda *a: None), light_up=lambda which: shine(who, which))
    menu = Menu(game)

    def entries(thing):
        menu.chosen = thing
        return [entry for column in menu._bag() for entry in column.entries]
    assert not any(entry.text == "Light it" for entry in entries(SLIME_LANTERN)) and any(entry.right == "nothing to burn" for entry in entries(SLIME_LANTERN))
    assert any(entry.right == "20 min" for entry in entries(HAND_TORCH))
    next(entry for entry in entries(HAND_TORCH) if entry.text == "Light it").do()
    assert who.life.light == TORCH
    next(entry for entry in entries(HAND_TORCH) if entry.text == "Put it out").do()
    assert not who.life.light
