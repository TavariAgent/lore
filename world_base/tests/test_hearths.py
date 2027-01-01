"""The fire in a furnace: what is laid in it, what smelting takes out of it, and that it goes out."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from world_base.tests.test_confirm import Table
from world_base.tests.test_things import M, give, settle
from world_base.view.hands import Aim, hint
from world_base.view.kit import Kit
from world_base.view.pages import Menu
from world_base.world import crafts
from world_base.world.body import TICKS
from world_base.world.confirm import BUNDLE
from world_base.world.crafts import bring, burns_for, can_make, craft, hearth, outline, stoke
from world_base.world.life import POINT
from world_base.world.store import Store
from world_base.world.things import BRONZE, BURNS, CHARCOAL, COAL, COPPER, COPPER_ORE, FUEL, GLASS, MOLTEN, MOST_FIRE, RECIPES, STONE, TIN_ORE, WOOD, count
from world_base.world.works import BY_NAME, Lot, Work, looks_the_same, numbered, settled


def which(makes):
    return next(i for i, recipe in enumerate(RECIPES) if recipe.makes == makes)


def built(table, who):
    give(table, who, (STONE, 14))
    at = settled(who.body.x, who.body.y + 2 * M, who.body.z)
    assert outline(who, BY_NAME["furnace"], *at, 0)
    settle(table, who, ticks=TICKS)
    number = numbered(BY_NAME["furnace"], *at, 0)
    assert bring(who, number)
    settle(table, who, ticks=TICKS)
    return number


def both(table, who, number):
    here, there = who.ground.works.all[number], table.server._ground.works.all[number]
    return here.fire, there.fire


def test_wood_makes_bronze():
    """No charcoal needed: two logs and two more, and the ore."""
    table = Table()
    who, _ = table.sit()
    number = built(table, who)
    give(table, who, (WOOD, 6), (COPPER_ORE, 4), (TIN_ORE, 2))
    for person in (who, table.guest(who.link).person):
        person.life.smithing = 100 * POINT
    bronze = RECIPES[which(BRONZE)]
    assert can_make(who, bronze) == "more fire in the furnace" and not craft(who, which(BRONZE)) and not who.ground.works.all[number].glow
    assert stoke(who, number, WOOD, 5)
    settle(table, who, ticks=TICKS)
    assert count(who.life.bag, WOOD) == 1 and who.ground.works.all[number].glow == 9 and both(table, who, number)[1] > 0
    twin = replace(who.life)
    twin.learn("smithing", (4 + 3 + 2 * 8) * POINT)  # as when two charcoal went in with the six ores
    learned, taught = who.life.smithing, twin.smithing - who.life.smithing
    assert not can_make(who, bronze) and craft(who, which(BRONZE))
    settle(table, who, ticks=TICKS)
    assert count(who.life.bag, BRONZE) == 3 and who.life.smithing - learned == taught
    here, there = both(table, who, number)
    assert here == there <= 5 * FUEL[WOOD] - bronze.heat


def test_what_does_not_go_in():
    table = Table()
    who, _ = table.sit()
    number = built(table, who)
    give(table, who, (WOOD, 60), (COAL, 11), (STONE, 3))
    for thing, many in ((STONE, 1), (WOOD, 0), (WOOD, -3), (WOOD, 61), (WOOD, 1 << 70), (CHARCOAL, 1), (COAL, 11)):  # the last is more than it holds
        assert not stoke(who, number, thing, many)
    assert not stoke(who, number + 1, WOOD, 1)
    assert stoke(who, number, COAL, 10) and who.ground.works.all[number].fire == MOST_FIRE
    settle(table, who, ticks=TICKS)
    assert MOST_FIRE - 2 * BURNS <= both(table, who, number)[1] <= MOST_FIRE


def test_it_burns_down_and_goes_out():
    """By the server's clock, for everybody, and with it go the light and the warmth."""
    table = Table()
    who, _ = table.sit()
    other, _ = table.sit(2 * M)
    number = built(table, who)
    give(table, who, (WOOD, 1))
    assert stoke(who, number, WOOD, 1)
    settle(table, who, other, ticks=TICKS)
    assert other.ground.works.all[number].glow
    settle(table, who, other, ticks=(FUEL[WOOD] + 2 * BURNS) * TICKS)
    for person in (who, other):
        assert person.ground.works.all[number].fire == 0 and not person.ground.works.all[number].glow
    assert number not in table.server._burning


def test_what_is_hot_already_needs_none():
    table = Table()
    who, _ = table.sit()
    number = built(table, who)
    give(table, who, (MOLTEN, 1))
    assert craft(who, which(GLASS)) and not who.ground.works.all[number].fire


def test_on_somebody_elses_land_the_fire_is_theirs(monkeypatch):
    table = Table()
    who, _ = table.sit()
    number = built(table, who)
    give(table, who, (WOOD, 9), (COPPER_ORE, 2))
    assert stoke(who, number, WOOD, 4) and hearth(who, 60)
    who.admin = False
    monkeypatch.setattr(crafts, "barring", lambda who, work: Lot(0, 1, 1, who.mark + 1, "Eve", work.x, work.y, work.z))
    assert hearth(who) is None and not stoke(who, number, WOOD, 1) and can_make(who, RECIPES[which(COPPER)]) == "more fire in the furnace"


def test_a_fire_is_drawn_when_it_goes_on_or_out_and_not_in_between():
    """Or all that stands near would be laid out anew every ten seconds."""
    oven = Work(7, BY_NAME["furnace"], 1, 2, 3, 0, 9, (), True)
    assert not looks_the_same(oven, replace(oven, fire=30)) and not looks_the_same(replace(oven, fire=10), oven)
    assert looks_the_same(replace(oven, fire=30), replace(oven, fire=20)) and not looks_the_same(replace(oven, fire=30), replace(oven, fire=20, hurt=5))
    torch = Work(8, BY_NAME["torch"], 1, 2, 3, 0, 9, (), True)
    assert torch.glow == 7 and not replace(torch, stands=False).glow and not replace(oven, fire=30, stands=False).glow


def test_it_is_still_burning_after_a_night(tmp_path):
    store, oven = Store(2026, tmp_path), Work(7, BY_NAME["furnace"], 1, 2, 3, 0, 9, (), True, fire=340)
    store.build(7, oven)
    store.close()
    again = Store(2026, tmp_path)
    assert again.works() == [oven]
    again.close()


@pytest.mark.parametrize(("fire", "says"), [(0, "cold"), (30, "burns for 30 s"), (120, "burns for 2 min"), (MOST_FIRE, "burns for 20 min")])
def test_it_says_how_long(fire, says):
    table = Table()
    who, _ = table.sit()
    oven = Work(7, BY_NAME["furnace"], who.body.x, who.body.y, who.body.z, 0, who.mark, (), True, fire=fire)
    assert burns_for(fire) == says and hint(who, Aim(work=oven)) == f"Furnace: {says}  [use] {'work' if fire else 'light it'}"


def test_everything_made_at_a_furnace_wants_fire_and_nothing_else_does():
    assert all(bool(recipe.heat) == (recipe.at == "furnace" and recipe.makes != GLASS) for recipe in RECIPES)
    assert max(recipe.heat for recipe in RECIPES) <= MOST_FIRE and FUEL[WOOD] < FUEL[CHARCOAL] < FUEL[COAL]


def test_the_page_of_the_furnace_lights_it_and_makes_as_many_as_it_says(tmp_path):
    table = Table()
    who, _ = table.sit()
    number = built(table, who)
    give(table, who, (CHARCOAL, 4), (COPPER_ORE, 12))
    menu = Menu(SimpleNamespace(me=who, kit=Kit(tmp_path / "none"), hud=SimpleNamespace(plain=str), sound=SimpleNamespace(play=lambda *_: None)))
    menu.at, menu.recipe = "furnace", which(COPPER)

    def rows():
        return {entry.text: entry for column in menu._craft() for entry in column.entries}

    assert rows()["The fire"].right == "cold" and "It takes more fire in the furnace." in rows()
    rows()["Lay in 4"].do()
    settle(table, who, ticks=TICKS)
    most = who.ground.works.all[number].fire // 60
    assert f"Make {most}" in rows() and f"Make {most + 1}" not in rows() and "Lay in 1 charcoal" not in rows()
    rows()[f"Make {most}"].do()
    for _ in range(4 * most):
        menu.tick()
        settle(table, who, ticks=TICKS // 4)
    assert count(who.life.bag, COPPER) == most and count(who.life.bag, COPPER_ORE) == 12 - 2 * most


def test_who_smelts_while_it_burns_down_hears_how_much_is_left():
    """The news of a fire that went down crosses what they smelt. Without a word about it they would see too much fire, and what they smelt next would be refused as if they had cheated."""
    table = Table()
    who, _ = table.sit()
    number = built(table, who)
    give(table, who, (WOOD, 6), (COPPER_ORE, 6))
    assert stoke(who, number, WOOD, 5)
    settle(table, who, ticks=TICKS)
    table.server._burn_down()  # and before they have heard of it
    assert craft(who, which(COPPER))
    for _ in range(TICKS // BUNDLE):  # no time for another ten seconds
        table.pass_time(who)
        table.server.live()
    here, there = both(table, who, number)
    assert here == there < 90 and not table.guest(who.link).flags


def test_an_honest_smelter_is_never_refused():
    """With a line that takes its time, and a fire that goes down again and again meanwhile. Only the very last of it may turn out to be gone already, and that is nobody's fault."""
    table = Table(lag=0.08)
    who, link = table.sit()
    number = built(table, who)
    give(table, who, (WOOD, 60), (COPPER_ORE, 200))
    assert stoke(who, number, WOOD, 40)
    made = 0
    for turn in range(260):
        table.pass_time(who)
        if turn % 5 == 0:
            table.server._burn_down()
        made += can_make(who, RECIPES[which(COPPER)]) == "" and craft(who, which(COPPER))
        table.server.live()
    table.pass_time(who, ticks=TICKS)
    guest = table.guest(link)
    assert made >= 8 and link.refused <= 1 and not guest.flags and count(who.life.bag, COPPER) == count(guest.person.life.bag, COPPER) >= made - 1
    here, there = both(table, who, number)
    assert here == there < 60


def test_nobody_gains_by_saying_there_is_more_fire():
    table = Table()
    who, link = table.sit()
    number = built(table, who)
    give(table, who, (COPPER_ORE, 2))
    oven = who.ground.works.all[number]
    who.ground.works.put(number, replace(oven, fire=MOST_FIRE))
    assert craft(who, which(COPPER))
    for _ in range(TICKS // BUNDLE):
        table.pass_time(who)
    assert link.refused == 1 and not count(who.life.bag, COPPER) and count(who.life.bag, COPPER_ORE) == 2 and table.guest(link).flags == ["craft: not possible"]
