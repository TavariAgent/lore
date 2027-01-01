"""Taking things up from the bag, with the button that stands on them."""

from types import SimpleNamespace

import pytest

from world_base.tests.test_confirm import Table
from world_base.view import console
from world_base.view.kit import Kit
from world_base.view.pages import Menu
from world_base.world import things
from world_base.world.actions import to_hand
from world_base.world.admin import order
from world_base.world.combat import fall
from world_base.world.confirm import BUNDLE
from world_base.world.things import BOW, DAGGERS, FISTS, SWORD, WEAPONS, Make, gear


def sit(tmp_path, survival=False):
    table = Table()
    who, link = table.sit()
    there = table.guest(link).person
    for each in (who, there):
        each.admin = True
        each.life.survival = int(survival)
    said = []
    game = SimpleNamespace(me=who, kit=Kit(tmp_path / "none"), name="Ann", totem=0, sound=SimpleNamespace(play=lambda *a: None), say=lambda *a, **b: said.append(a[0]))
    return table, who, there, Menu(game), said


def press(menu, thing, text="Hold"):
    menu.chosen = thing
    next(entry for column in menu._bag() for entry in column.entries if entry.text == text and entry.do).do()


@pytest.mark.parametrize("survival", [False, True])
def test_everything_in_stock_can_be_held(tmp_path, survival):
    """What an admin does in a world to throw away: take one of everything, and try each."""
    table, who, there, menu, said = sit(tmp_path, survival)
    for what in console._stock(["mithril"], None):
        assert order(who, *what)
    table.pass_time(who, ticks=BUNDLE)
    for family in WEAPONS:
        if family == FISTS:
            continue
        press(menu, gear(family, 5))
        assert who.life.held == family and things.best(who.life, who.life.held) == 5
        table.pass_time(who, ticks=BUNDLE)
        assert there.life.held == family
    assert not said and not who.link.refused and not table.guest(who.link).flags and who.life == there.life


def test_it_takes_the_piece_that_was_clicked(tmp_path):
    table, who, there, menu, _ = sit(tmp_path)
    for tier in (3, 6):
        for each in (who, there):
            assert things.receive(each.life, gear(SWORD, tier), 1)
    assert who.life.held == SWORD and things.chosen(who.life, SWORD) == gear(SWORD, 6)
    for tier in (3, 6, 6):  # and a second click lets it be
        press(menu, gear(SWORD, tier))
        assert things.chosen(who.life, SWORD) == gear(SWORD, tier)
    table.pass_time(who, ticks=3 * BUNDLE)
    assert not who.link.refused and who.life.picked == there.life.picked and who.life.bag == there.life.bag


def test_what_is_worn_out_says_so(tmp_path):
    _, who, _, menu, said = sit(tmp_path)
    thing = Make(gear(BOW, 3), wear=things.lasts(gear(BOW, 3))).number
    things.receive(who.life, thing, 1)
    press(menu, thing)
    assert said == ["Worn out"] and who.life.held == SWORD


def test_the_tutorial_lends_as_before_and_a_fall_takes_what_was_theirs(tmp_path):
    _, who, _, menu, _ = sit(tmp_path)
    assert to_hand(who.life) == (SWORD,)
    things.receive(who.life, gear(DAGGERS, 3), 1)
    press(menu, gear(DAGGERS, 3))
    assert to_hand(who.life) == (SWORD, DAGGERS) and who.life.held == DAGGERS
    fall(who)
    assert who.life.held in to_hand(who.life)
