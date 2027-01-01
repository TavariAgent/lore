"""Leather from a rack, cloth from a loom, robes, cotton and sheep."""

import math

import pytest

from world_base.tests.test_confirm import LAND, Table
from world_base.tests.test_herds import FAR, alone, run, stand
from world_base.tests.test_things import give, put, settle
from world_base.world import bars, crafts, energy, herds, needs, plants, things, wagons
from world_base.world.body import TICKS
from world_base.world.creatures import BEATS, Mood
from world_base.world.life import POINT, Life
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.things import BOOTS, CLOTH, COAT, CORD, COTTON, FIBRE, HELM, HIDE, LEATHER, LEGGINGS, RECIPES, SWORD, WOOL, count, gear
from world_base.world.works import BY_NAME, Mark, Work, numbered, settled

ROBE = tuple(gear(family, 0) for family in (HELM, COAT, LEGGINGS, BOOTS))


def stands(table, who, name):
    x, y, z = settled(who.body.x + M, who.body.y, who.body.z)
    kind = BY_NAME[name]
    for ground in (who.ground, table.server._ground):
        ground.works.put(numbered(kind, x, y, z, 0), Work(numbered(kind, x, y, z, 0), kind, x, y, z, 0, who.mark, (), True))


def recipe(makes, first=None):
    return next(i for i, each in enumerate(RECIPES) if each.makes == makes and first in (None, each.of[0][0]))


def test_leather_wants_a_rack_and_cloth_a_loom():
    table = Table()
    who, link = table.sit()
    give(table, who, (HIDE, 2), (FIBRE, 20), (COTTON, 3), (WOOL, 2), (CORD, 4), (CLOTH, 14))
    assert not crafts.craft(who, recipe(LEATHER)) and crafts.can_make(who, RECIPES[recipe(LEATHER)]) == "a tanning rack beside you"
    stands(table, who, "tanning rack")
    assert crafts.craft(who, recipe(LEATHER)) and not crafts.craft(who, recipe(CLOTH, COTTON))
    settle(table, who, ticks=2 * TICKS)
    stands(table, who, "loom")
    for which in (recipe(CLOTH, COTTON), recipe(CLOTH, WOOL), recipe(things.CANVAS) if who.life.level("crafting") else recipe(CLOTH, FIBRE), recipe(ROBE[1])):
        assert crafts.craft(who, which)
        settle(table, who, ticks=2 * TICKS)
    assert count(who.life.bag, LEATHER) == 1 and count(who.life.bag, COTTON) == 0 and any(things.is_cloth(thing) for thing, _ in things.pairs(who.life.bag))
    assert who.life.bag == table.guest(link).person.life.bag and not link.refused


def test_nothing_made_of_leather_is_out_of_reach():
    """The rack and the loom come from what lies about, and no recipe asks for a place that nobody can build."""
    from world_base.world.works import PIECES
    places = {piece.station for piece in PIECES}
    assert {each.at for each in RECIPES} <= places
    for name in ("tanning rack", "loom"):
        assert {thing for thing, _ in PIECES[BY_NAME[name]].of} <= {things.STICK, CORD, things.PLANK}
    assert crafts.mends_at(ROBE[1]) == ("loom", CLOTH) and crafts.mends_at(gear(COAT, 1)) == ("bench", LEATHER)


def test_robes_are_light_warm_and_good_for_the_mind():
    assert [things.called(thing) for thing in ROBE] == ["Cloth hood", "Cloth robe", "Cloth skirt", "Cloth shoes"]
    plain = Life(stillness=99 * 64, wisdom=400 * POINT, meditation=400 * POINT)
    robed, mailed, hided = (Life(stillness=plain.stillness, wisdom=plain.wisdom, meditation=plain.meditation, worn=tuple(gear(family, tier) for family in (HELM, COAT, LEGGINGS, BOOTS))) for tier in (0, 3, 1))
    assert bars.most_mana(plain) and bars.most_mana(robed) == bars.most_mana(plain) * 120 // 100 and bars.most_focus(robed) == bars.most_focus(plain) * 120 // 100
    assert bars.most_mana(mailed) == bars.most_mana(hided) == bars.most_mana(plain)
    worn_out = tuple(things.make_of(thing)._replace(wear=things.lasts(thing)).number for thing in ROBE)
    assert bars.most_mana(Life(stillness=plain.stillness, wisdom=plain.wisdom, worn=worn_out)) == bars.most_mana(plain)
    blow = 30 * POINT
    assert energy.lands(mailed, energy.FORCE, blow) < energy.lands(hided, energy.FORCE, blow) < energy.lands(robed, energy.FORCE, blow) < blow
    assert needs.comfort(hided)[0] < needs.comfort(robed)[0] < needs.comfort(mailed)[0] < needs.comfort(plain)[0]
    assert wagons.weight((ROBE[1], 1)) < wagons.weight((gear(COAT, 1), 1)) < wagons.weight((gear(COAT, 3), 1))


def test_cotton_grows_where_it_is_warm_and_moves_nothing():
    from world_base.world.biomes import Biome
    from world_base.world.plants import _SMALL, _pick
    assert {biome for biome, row in _SMALL.items() if "cotton" in dict(row)} == {Biome.SAVANNA, Biome.GRASSLAND}
    for row in _SMALL.values():
        assert sum(chance for _, chance in row) <= 256
        old = tuple(each for each in row if each[0] != "cotton")
        assert all(_pick(row, luck) == _pick(old, luck) for luck in range(256) if _pick(old, luck))
    assert plants.KINDS[-1].name == "cotton" and things.GIVES["cotton"][0][0] == COTTON


def flock(wild, x, y, many=3):
    return [herds.make(wild, herds.SHEEP, x + i * M, y, LAND.height(x + i * M, y), 7) for i in range(many)]


def test_sheep_let_one_near_until_one_of_them_is_struck():
    wild = alone()
    sheep, who = flock(wild, FAR[0], FAR[1]), stand(FAR[0] + 2 * M, FAR[1] + M)
    run(wild, 5 * BEATS, {1: who})
    assert all(c.mood == Mood.GRAZE for c in sheep)
    wild.hurt(sheep[0].number, 3 * POINT, 1)
    run(wild, 4, {1: who})
    assert all(c.mood in (Mood.FLEE, Mood.BAY) and c.level >= 1 for c in sheep)


def test_a_flock_comes_to_where_there_is_grass():
    wild, who = alone(), stand(*FAR)
    assert any(word in LAND.biome(*FAR) for word in herds.PASTURES)
    for _ in range(400):
        herds.gather(wild, who.body)
    many = [c for c in wild.creatures.values() if c.kind == herds.SHEEP]
    assert 1 <= len(many) <= herds.FLOCK[1] and {c.kin for c in many} == {0}


def test_wool_is_shorn_once_and_grows_again():
    table = Table()
    who, link = table.sit()
    wild = table.server.wild = alone()
    x, y = who.body.x + 2 * M, who.body.y
    sheep = herds.make(wild, herds.SHEEP, x, y, LAND.height(x, y))
    assert crafts.shear(who, sheep.number)
    settle(table, who, ticks=2 * TICKS)
    had = count(who.life.bag, WOOL)
    assert had >= 2 and sheep.shorn > wild.beat and count(table.guest(link).person.life.bag, WOOL) == had
    assert next(each for each in wild.near(who.body) if each.creature == sheep.number).bare == 1
    assert crafts.shear(who, sheep.number)
    settle(table, who, ticks=2 * TICKS)
    assert count(who.life.bag, WOOL) == had and not link.refused  # there is none on it
    sheep.shorn, sheep.x = 0, sheep.x + 20 * M
    assert crafts.shear(who, sheep.number)
    settle(table, who, ticks=2 * TICKS)
    assert count(who.life.bag, WOOL) == had  # and that far off, nobody reaches it
    assert herds.shear(wild, 999, who.body) == 0


def test_shears_want_an_edge_where_nothing_is_lent():
    who = stand(*FAR, survival=1)
    assert not crafts.has_edge(who.life) and not crafts.shear(who, 5)
    who.life.bag = (gear(SWORD, 0), 1)
    assert crafts.has_edge(who.life)


def test_what_a_sheep_leaves():
    wild = alone()
    woolly, bare = flock(wild, *FAR, many=2)
    bare.shorn = wild.beat + 100
    assert sorted(wild._crystals(woolly)) == sorted((HIDE, WOOL)) and wild._crystals(bare) == [HIDE]


def test_a_sheep_is_found_by_eye_and_says_what_can_be_done(tmp_path):
    pytest.importorskip("moderngl")
    from world_base.view.hands import Aim, hint, sheep_at
    wild, who = alone(), stand(*FAR)
    sheep = herds.make(wild, herds.SHEEP, FAR[0] + 2 * M, FAR[1], who.body.z)
    eye, near = (*FAR, who.body.z + 3 * M // 2), wild.near(who.body)
    seen = sheep_at(near, eye, (1000, 0, -500))
    assert seen is not None and seen.creature == sheep.number and "shear it" in hint(who, Aim(sheep=seen))
    assert sheep_at(near, eye, (-1000, 0, -500)) is None and sheep_at(near, eye, (1000, 0, 900)) is None
    sheep.shorn = wild.beat + 9
    bare = sheep_at(wild.near(who.body), eye, (1000, 0, -500))
    assert bare is not None and "growing" in hint(who, Aim(sheep=bare))


def test_robes_and_sheep_can_be_drawn():
    from world_base.world.beasts import SHEEP
    from world_base.world.figures import CLOTH as SLOT, dressed
    from world_base.world.figures import BODIES
    names = {part.name for part in BODIES[0].parts}
    for species in range(len(BODIES)):
        figure = dressed(species, 0, 3, 3, ROBE)
        assert {"helm", "coat", "skirt", "skirt_left", "boot_right"} <= {part.name for part in figure.parts} > names - {"sword", "shield"}
        assert dressed(species, 0, 3, 3, ()).palette == figure.palette  # cloth has no metal in it, whatever the shield is of
        assert any(box.slot == SLOT for part in figure.parts if part.name == "coat" for box in part.boxes)
        for tier in (0, 3):  # nothing of the body lies in the plane of the coat
            assert "plate" not in {part.name for part in dressed(species, 0, 3, -1, (gear(COAT, tier),)).parts}
    assert len(SHEEP) == 4 and all(0.5 < beast.tall < 2 for beast in SHEEP.values())
    woolly, bare = (max(math.dist((b.x0, 0), (b.x1, 0)) for p in SHEEP[n, False].figure.parts for b in p.boxes) for n in (0, 1))
    assert woolly > bare
