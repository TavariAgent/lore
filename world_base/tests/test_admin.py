"""An admin can skip to anything. Nobody else can, whatever their own game believes."""

import random

import pytest

from world_base.tests.test_combat import Meadow, Tame
from world_base.tests.test_confirm import LAND, Table, BUNDLE
from world_base.view import console
from world_base.view.console import COMMANDS, Console
from world_base.world import admin, bars, skills
from world_base.world.actions import blast, walk
from world_base.world.admin import order
from world_base.world.biomes import nearest
from world_base.world.combat import _wound
from world_base.world.guardians import LEGEND, guardians
from world_base.world.life import SPECIES
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store, put_aside


def NOWHERE(name):
    return (5, 7, 0) if name == "here" else None


def say(me, words, find=NOWHERE):
    line = Console(open=True, line=words)
    _, orders = line.enter(find)
    return [order(me, *each) for each in orders], line.answer


@pytest.mark.parametrize("words", ["level all 5", "unlock", "fill", "guardian dragon", "go 100 100 50", "spawn slime 3",
                                   "pool", "clear", "safe on", "anew Avian", "give spirit 50", "drawn ember 9", "clicks dusk 9"])
def test_both_sides_agree_on_every_order(words):
    table = Table()
    me, link = table.sit()
    assert say(me, words) == ([True] * (len(admin.LEARNED) if "all" in words else 1), ())
    table.pass_time(me, ticks=3 * BUNDLE)
    link.send()
    link.listen()
    assert link.refused == 0 and table.guest(link).person.state() == me.state()


def test_nobody_makes_themselves_an_admin():
    table = Table()
    table.server._dev = False
    me, link = table.sit()
    assert not me.admin and not order(me, admin.UNLOCK, 0, 0, 0)
    assert not walk(me, 0, 0, 0, False, False, True, False) and not blast(me, 10**8, 0, 0, -1024)
    me.admin = True  # says who?
    before = table.guest(link).person.state()
    assert order(me, admin.LEVEL, 0, 50, 0)
    table.now += 1
    link.send()
    link.listen()
    assert link.refused == 1 and me.life.attacking == 0
    assert table.guest(link).person.state() == before and table.guest(link).flags


def test_levels_and_skills():
    me, _ = Table().sit()
    say(me, "level attacking 12")
    assert me.life.level("attacking") == 12 and skills.level(me.life, skills.WISDOM) == 0
    say(me, "level attacking 250")
    assert me.life.level("attacking") == 250  # past the stage, where each costs more
    say(me, "level wis 7")  # the first letters are enough
    assert skills.level(me.life, skills.WISDOM) == 7 and bars.MANA.most(me.life) > 0
    say(me, "unlock")
    assert all(skills.level(me.life, each) for each in skills.SKILLS)
    say(me, "fill")
    assert all(getattr(me.life, bar.field) == bar.most(me.life) for bar in bars.BARS)
    say(me, "guardian wolf")
    say(me, "guardian dragon")
    assert {(each.kind, each.rank) for each in guardians(me.life)} >= {(5, 1)} and me.life.bound == 1 << 0 and LEGEND == 3


def test_nothing_hurts_while_safe():
    me, _ = Table().sit()
    say(me, "safe on")
    _wound(me, 10**6)
    assert me.life.vigour == me.life.most_vigour
    say(me, "safe off")
    _wound(me, 10**6)
    assert me.life.vigour < me.life.most_vigour


def test_creatures_and_pools_to_order():
    table = Meadow(crowd=True)
    table.wild = table.server.wild = Tame(table.server._ground)
    me, _ = table.sit()
    table.wild.creatures.clear()
    say(me, "spawn slime 5 3")
    table.pass_time(me, ticks=2 * BUNDLE)
    slimes = [c for c in table.wild.creatures.values() if c.kind == 1]
    assert len(slimes) == 5 and all(c.size == 3 * M for c in slimes) and len({c.pack for c in slimes}) == 1
    say(me, "pool 5 600")
    table.pass_time(me, ticks=2 * BUNDLE)
    assert len(table.wild.pools) == 1
    say(me, "clear")
    table.pass_time(me, ticks=2 * BUNDLE)
    assert not [c for c in table.wild.creatures.values() if c.kind == 1] and all(p.over for p in table.wild.pools.values())


def test_a_new_life():
    me, _ = Table().sit()
    say(me, "level all 9")
    say(me, "anew shell")
    assert SPECIES[me.life.species].name == "Shelled" and me.life.attacking == 0 and me.life.vigour == me.life.most_vigour


@pytest.mark.parametrize(("words", "part"), [("levle attacking", "Try help"), ("level strength 3", "There are"), ("level m 3", "Which"),
                                             ("level attacking lots", "whole number"), ("level attacking 99999", "between"),
                                             ("go atlantis", "no atlantis"), ("spawn dragon", "There are"), ("level", "One of")])
def test_what_makes_no_sense_is_answered(words, part):
    me, _ = Table().sit()
    done, answer = say(me, words)
    assert done == [] and any(part in line for line in answer), answer


def test_the_line():
    line = Console(open=True)
    for letter in "guar":
        line.type(letter)
    line.finish()
    assert line.line == "guardian "
    line.line = "unlock"
    line.enter(NOWHERE)
    line.older(1)
    assert line.line == "unlock"
    assert {len(command.usage) > 0 for command in COMMANDS.values()} == {True} and console.OURS


def test_nearest_land_is_what_it_says():
    x, y, dice = 3 * 10**9, 3 * 10**9, random.Random(1)
    for name in ("Jungle", "Desert", "Tundra", "Swamp"):
        found = nearest(LAND.seed, x + dice.randrange(10**8), y, name)
        assert found and LAND.biome(*found) == name


def test_a_world_put_aside_is_kept(tmp_path):
    for name in ("first", "second"):
        store = Store(7, tmp_path)
        assert store.find("first") is None
        me, _ = Table().sit()
        store.leave(name, me.body, me.life)
        store.close()
        put_aside(7, tmp_path)
    kept = list(tmp_path.glob("*.before.db"))
    assert len(kept) == 1
    kept[0].rename(tmp_path / kept[0].name.replace(".before", ""))
    assert Store(7, tmp_path).find("second") is not None


def test_magical_gear_and_a_mine_can_be_asked_for():
    from world_base.view.console import Console
    from world_base.world import things
    console = Console(open=True, line="thing magical iron sword")
    _, orders = console.enter(lambda _: None)
    made = things.make_of(orders[0][1])
    assert (made.plain, made.quality, made.slots) == (things.gear(things.SWORD, 3), things.MAGICAL, 3) and things.real(orders[0][1])
    console.line = "go mine"
    assert console.enter(lambda name: (1, 2, 3) if name == "mine" else None)[1][0][1:] == (1, 2, 3)
