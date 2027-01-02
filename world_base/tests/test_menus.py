"""Pages, keys, pictures, and what the hands are aimed at. None of it needs a window."""

from types import SimpleNamespace

import pytest

from world_base.tests.test_confirm import Table
from world_base.tests.test_things import give, near_plant, put, settle
from world_base.view.board import Board, Column, Entry, Tab
from world_base.view.hands import Aim, aimed, hint, planned
from world_base.view.keys import DOES, Keys, spelled
from world_base.view.kit import Kit
from world_base.view.pictures import picture
from world_base.world import weather
from world_base.world import things
from world_base.world.body import EYE
from world_base.world.confirm import ICONS
from world_base.world.magic import LOOK
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.works import BY_NAME, PIECES


def test_a_click_does_what_it_says(tmp_path):
    board, done = Board(Kit(tmp_path / "none")), []
    rows = tuple(Entry(f"row {i}", do=lambda i=i: done.append(i), thing=things.WOOD) for i in range(60))
    tabs, columns = (Tab("One", lambda: done.append("tab")),), (Column("Left", 1.0, rows), Column("Right", 1.0, (Entry("words"),)))
    board.paint(tabs, columns, "", (0, 0), 1.0)
    assert board.click((40, 25)) and done == ["tab"]
    assert board.click((60, 95)) and done[-1] == 0
    assert not board.click((900, 95))
    board.wheel((60, 95), -5)
    board.paint(tabs, columns, "", (0, 0), 1.0)
    assert board.click((60, 95)) and done[-1] > 3
    board.wheel((60, 95), -1000)
    board.paint(tabs, columns, "", (0, 0), 1.0)
    assert board.click((60, 660)) and done[-1] == 59


def test_the_same_page_is_painted_once(tmp_path):
    board, done = Board(Kit(tmp_path / "none")), []
    for i in range(3):
        board.paint((), (Column("", 1.0, (Entry("same", do=lambda i=i: done.append(i)),)),), "", (0, 0), 1.0)
    assert board.version == 1 and board.click((60, 70)) and done == [2]  # but it does what it now stands for


def test_everything_has_a_picture():
    for thing in range(1, things.gear(things.BOOTS, 5) + 1):
        if things.real(thing):
            assert picture(thing, 26).getbbox() and things.called(thing)
    from world_base.view.board import badge
    assert all(badge(name, 24).getbbox() for name in ICONS)


def test_keys_change_places(tmp_path):
    keys = Keys(tmp_path)
    old = keys["counter"]
    keys.change("counter", keys["use"])
    assert keys["use"] == old and Keys(tmp_path)["counter"] == keys["counter"]
    assert len(set(keys.now.values())) == len(DOES) and all(spelled(key) for key in keys.now.values())
    (tmp_path / "keys.json").write_text("[1, 2")
    assert Keys(tmp_path)["counter"] == old


def test_hands_find_what_the_eye_is_on():
    table = Table()
    who, _ = table.sit()
    plant = near_plant(who, "herb", "bush", "flax", "stone")
    put(table, who, plant.x, plant.y - M)
    eye = who.body.x, who.body.y, who.body.z + EYE
    down = 0, LOOK * 60 // 100, -LOOK * 79 // 100
    assert aimed(who, eye, down).plant == plant and "[use]" in hint(who, aimed(who, eye, down))
    assert aimed(who, eye, (0, -LOOK, 0)).plant != plant
    assert hint(who, aimed(who, eye, (0, 0, LOOK))) == ""


def test_a_piece_hangs_where_it_can_be_put():
    from world_base.world.crafts import bring, outline
    table = Table()
    who, _ = table.sit()
    eye = who.body.x, who.body.y, who.body.z + EYE
    look = 0, LOOK * 9 // 10, -LOOK * 43 // 100
    spot, good = planned(who, eye, look, BY_NAME["chest"], 1, 0)
    assert good and outline(who, *spot) and not planned(who, eye, look, BY_NAME["chest"], 1, 0)[1]
    settle(table, who)
    work = next(iter(who.ground.works.all.values()))
    put(table, who, work.x, work.y - 2 * M)
    eye = who.body.x, who.body.y, who.body.z + EYE
    at = aimed(who, eye, look)
    assert at.work == work and "needs" in hint(who, at)
    give(table, who, *PIECES[work.kind].of)
    assert bring(who, work.number)
    assert "look inside" in hint(who, aimed(who, eye, look))
    assert not planned(who, eye, (0, 0, LOOK), BY_NAME["wall"], 0, 0)[1]  # nothing is built on air


def test_every_page_can_be_painted(tmp_path):
    """With a full bag, in bad air, and worn gear with gems in it."""
    pytest.importorskip("glfw")
    pytest.importorskip("moderngl")
    from world_base.view.__main__ import Game
    from world_base.view.hud import _gauges
    from world_base.view.pages import MEASURED, Menu
    table = Table()
    who, _ = table.sit()
    sword = things.Make(things.gear(things.SWORD, 4), 1, 3, (things.Set(1, 0, 9), things.Set(2, 0, 3)), 30).number
    who.life.bag = tuple(part for thing in (*range(1, len(things.MATERIALS)), things.gear(things.SHOVEL, 2), sword) for part in (thing, 2))
    who.life.found, who.life.emitted, who.life.toxin, who.life.chill = (1 << 100) - 1, (0, 150, 80, 1, 60, 40), 900, -2000
    said = []
    game = SimpleNamespace(me=who, kit=Kit(tmp_path / "none"), name="Ann", breeze=lambda: "3 m/s to the N", hud=SimpleNamespace(plain=lambda words: words), ground=who.ground,
                           link=who.link, body=who.body, over=weather.Sky(200, 60, 80), snows=False,
                           body_colours=lambda: [(0.5, 0.5, 0.5)] * 8, plan=lambda kind: None, leave=lambda: None,
                           sound=SimpleNamespace(play=lambda *_, **__: said.append(1), on=True, both=True, own=False, choose=lambda own: None, most=8, two=False, spread=lambda two: None), shut=lambda: None,
                           measure=SimpleNamespace(cells=lambda: [("Rain", "16.7", "8.0", "3.0", "+1.0", "2", "25,400")], text=lambda: "all of it", about=("A card", "In a window"), told=("Nothing.",), rows=()),
                           gauge=lambda: said.append("gauged"), still=False, keep_still=lambda on: said.append(on), low_end=False, keep_low_end=lambda on: said.append(("low end", on)), copy=lambda words: words == "all of it", riding=None)
    menu = Menu(game)
    for page in ("Yourself", "Condition", "Bag", "Craft", "Build", "Quests", "Looks", "Settings", "Help", MEASURED):
        menu.show(page) if page != menu.open else None
        menu.paint((-1.0, -1.0), 1.0)
        assert menu.board.image and menu.board.image.getbbox()
    entries = [entry for column in menu.columns[MEASURED]() for entry in column.entries]
    assert "A card" in [entry.text for entry in entries] and "+1.0" in [entry.right for entry in entries]
    next(entry for entry in entries if entry.text == "Copy the table").do()
    assert "Copied" in [entry.text for column in menu.columns[MEASURED]() for entry in column.entries]
    next(entry for column in menu.columns["Settings"]() for entry in column.entries if entry.text == "Measure this computer").do()
    assert said[-1] == "gauged"
    next(entry for column in menu.columns["Settings"]() for entry in column.entries if entry.text == "Low-end mode").do()
    assert said[-1] == ("low end", True)
    words = " ".join(entry.text + entry.right for column in menu.columns["Condition"]() for entry in column.entries)
    assert "Strength" in words and "Density" in words and "Toxic" in words and "3 m/s" in words
    assert "Toxic rain" in words and "kcal" in words and "Day 1 of your life" in " ".join(column.title for column in menu.columns["Condition"]())
    menu.chosen = sword
    about = " ".join(entry.text for column in menu.columns["Bag"]() for entry in column.entries)
    assert "Lasts twice as long" in about and "1 of 3 slots free" in about and "Set an emerald, at a bench" in about
    needs, air = Game._needs(SimpleNamespace(me=who))
    assert [need.mark for need in needs] == ["skull", "flake"] and [bad for _, bad in air] == [True, True]
    assert _gauges(needs, air, 1.0).getbbox() and _gauges((), (), 1.0) is None


def test_a_tool_that_is_missing_is_named():
    table = Table()
    who, _ = table.sit()
    tree = near_plant(who, "oak")
    assert hint(who, Aim(plant=tree)) == "Oak: it takes an axe"
    who.life.bag = (things.gear(things.AXE, 0), 1)
    assert "[use] take it" in hint(who, Aim(plant=tree)) and "no" not in hint(who, Aim(water="salt")).split()
    assert "drink" in hint(who, Aim(water="fresh")) if who.life.watered < 6000 else not hint(who, Aim(water="fresh"))


def test_skins_have_relief_and_the_shader_has_room_for_them():
    pytest.importorskip("moderngl")
    from world_base.view.shaders import WOOD_FRAGMENT
    from world_base.view.skins import FINE, FORMS, SKINS, pages
    from world_base.world.plants import KINDS
    from world_base.world.shapes import shapes
    colours, reliefs, suits = pages()
    assert len(colours) == len(reliefs) == len(SKINS) * FINE * FINE * 4 and len(suits) == 64 * 12 and "suits[64]" in WOOD_FRAGMENT and len(SKINS) <= 64
    assert set(FORMS) <= set(SKINS) and {piece.skin for piece in PIECES} <= set(SKINS)
    assert all(shape.skin in SKINS for kind in KINDS for shape in shapes(kind.name))


def test_what_a_quest_brings_waits_until_it_is_taken(tmp_path):
    from world_base.view.hud import quest_lines
    from world_base.view.pages import Menu
    from world_base.world.crafts import claim
    from world_base.world.quests import QUESTS, waiting
    table = Table()
    who, _ = table.sit()
    life, which = who.life, next(i for i, quest in enumerate(QUESTS) if quest.name == "A Place to Be")
    assert not claim(who, which) and not claim(who, 999)  # not done yet
    life.building, before = 1, life.bag
    said = []
    menu = Menu(SimpleNamespace(me=who, kit=Kit(tmp_path / "none"), hud=SimpleNamespace(plain=lambda words: words), sound=SimpleNamespace(play=lambda *_: None), say=lambda *words: said.append(words)))
    menu.tick()
    assert life.bag == before and QUESTS[which] in waiting(life) and any("take what it brings" in line[0] for line in quest_lines([], life))
    take = [entry for column in menu.columns["Quests"]() for entry in column.entries if entry.text == "Take it"]
    assert len(take) == len(waiting(life)) and "267 kg" in [entry.right for entry in take]
    life.bag = tuple(part for thing in range(1, 101) for part in (things.gear(things.SWORD, 0) + thing, 1))
    full = life.bag
    menu._claim(which)
    assert life.bag == full and not life.claimed >> which & 1 and said  # no room: nothing is lost
    life.bag = before
    menu._claim(which)
    assert all(things.count(life.bag, thing) == many for thing, many in QUESTS[which].brings)
    assert not claim(who, which) and QUESTS[which] not in waiting(life)  # once
    life.claimed, life.survival = 0, 1
    assert not waiting(life) and not claim(who, which)


def test_stock_gives_all_the_gear_and_no_tons():
    from world_base.view.console import COMMANDS, GOODS
    from world_base.world import admin, wagons
    who, _ = Table().sit()
    orders = COMMANDS["stock"].means(["mithril"], None)
    assert all(admin.order(who, *each) for each in orders)
    assert things.count(who.life.bag, things.gear(things.WAR_HAMMER, 5)) == 1 and wagons.weight(who.life.bag) < 1500 * 2
    assert {each[1] for each in COMMANDS["stock"].means(["materials"], None)} == {thing for thing in range(1, things.GEAR) if things.real(thing)}
    assert {recipe.makes for recipe in things.RECIPES} <= set(GOODS)  # the last family is in the list as well


def test_bars_end_before_the_weapons():
    pytest.importorskip("moderngl")
    from world_base.view.hud import longest
    for wide, tall in ((1597, 898), (1024, 768), (1920, 1080), (2560, 1440)):
        scale = tall / 900
        assert 120 < longest(wide, tall, 10) and (28 + longest(wide, tall, 10)) * scale < (wide - 10 * 54 * scale) / 2
    assert longest(400, 900, 10) == 120  # a window too narrow for both
