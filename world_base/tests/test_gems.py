"""Gear that wears out, comes out magical and takes gems; what lies in rock; and the mines that somebody left."""

from random import Random

from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.tests.test_things import give, settle
from world_base.world import gems, things, veins
from world_base.world.actions import dig, lucky
from world_base.world.blade import LOOK
from world_base.world.crafts import craft, force, gather, inlay, mend, prefer
from world_base.world.creatures import Wild
from world_base.world.ground import Ground
from world_base.world.life import POINT, Life
from world_base.world.plants import KINDS, PLACES
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.works import BY_NAME, Work, numbered, settled
from world_base.world.things import AXE, COAT, DIAMOND, EMERALD, MOSS_STAFF, PICK, RUBY, SAPPHIRE, SHOVEL, SWORD, Make, Set, called, gear, lasts, make_of, real


def stand(table, who, name):
    """Have a piece stand beside somebody, on both sides."""
    kind, spot = BY_NAME[name], settled(who.body.x + 2 * M, who.body.y, who.body.z)
    number = numbered(kind, *spot, 0)
    for ground in (who.ground, table.server._ground):
        ground.works.put(number, Work(number, kind, *spot, 0, 0, stands=True))


def test_a_number_holds_all_of_a_piece():
    sword = Make(gear(SWORD, 4), 1, 3, (Set(1, 0, 15), Set(2, 2, 7)), 321)
    assert make_of(sword.number) == sword and real(sword.number) and sword.number < 1 << 100
    assert called(sword.number) == "Magical steel sword" and things.tier_of(sword.number) == 4 and things.family_of(sword.number) == SWORD
    assert things.unworn(sword.number) == sword._replace(wear=0).number
    assert make_of(gear(SWORD, 4)) == Make(gear(SWORD, 4)) and called(gear(SWORD, 4)) == "Steel sword"
    assert not real(Make(gear(SWORD, 4), 1, 1, (Set(1, 0, 0), Set(1, 0, 0))).number)  # more gems than slots
    assert not real(1 << 90) and not real(Make(gear(SWORD, 4), 7).number) and not real(1 << 12 | 5)


def test_every_diamond_doubles_how_long_a_piece_lasts():
    kinds = [Make(gear(PICK, 3), 1, 3, (Set(1, 2, 0),) * many).number for many in range(4)]
    assert [lasts(thing) // lasts(kinds[0]) for thing in kinds] == [1, 2, 4, 8]
    assert "Doubles" in gems.GEMS[0].promise


def test_gems_only_do_what_fits_and_not_always_the_same():
    dice, seen = Random(4), {}
    for thing in (gear(SWORD, 3), gear(COAT, 3), gear(PICK, 3), gear(MOSS_STAFF, 3), gear(things.SHIELD, 3)):
        empty = Make(thing, 1, 3).number
        for which, gem in enumerate(gems.GEMS):
            for _ in range(40 if gems.could(which, empty) else 0):
                now = gems.inlaid(empty, which, dice)
                (name, much), = gems.does(now)
                assert real(now) and name in gems.could(which, empty) and gems.EFFECTS[name].least <= much <= gems.EFFECTS[name].most
                seen.setdefault((things.family_of(thing), gem.thing), set()).add(name)
    assert seen[SWORD, RUBY] == {"fire", "warm"} and seen[COAT, RUBY] == {"keep fire", "warm"} and seen[COAT, SAPPHIRE] == {"keep cold", "cool"}
    assert seen[MOSS_STAFF, EMERALD] == {"heal"} and seen[COAT, EMERALD] == {"keep emissions", "keep toxic", "drink in"}
    assert seen[SWORD, DIAMOND] == {"keen"} and seen[PICK, DIAMOND] == {"toil"}


def test_magic_is_rare_and_likelier_for_who_knows_the_craft():
    dice = Random(1)
    made = [[gems.forged(gear(SWORD, 3), level, dice) for _ in range(4000)] for level in (0, 40)]
    magic = [sum(make_of(thing).quality == 1 for thing in each) / 4000 for each in made]
    assert 0.15 < magic[0] < 0.25 and 0.5 < magic[1] < 0.7
    slots = [make_of(thing).slots for thing in made[0] if make_of(thing).quality]
    assert set(slots) == {1, 2, 3} and slots.count(1) > slots.count(2) > slots.count(3)
    assert gems.forged(things.PLANK, 90, dice) == things.PLANK


def test_forging_and_inlaying_agree_on_both_sides():
    table = Table(0.05)
    table.server.wild = Wild(table.server._ground)
    table.server.dice = Random(3)
    who, _ = table.sit()
    settle(table, who, ticks=64)
    stand(table, who, "bench")
    which = next(i for i, recipe in enumerate(things.RECIPES) if recipe.makes == gear(SWORD, 0))
    give(table, who, (things.PLANK, 90), (things.STICK, 30), (things.CORD, 30), (RUBY, 3))
    for _ in range(30):
        craft(who, which)
        settle(table, who, ticks=24)
    settle(table, who, ticks=128)
    magical = [thing for thing, _ in things.pairs(who.life.bag) if thing >= things.GEAR and make_of(thing).quality]
    assert magical and who.life.bag == table.guest(who.link).person.life.bag and not who.link.refused
    sword = magical[0]
    assert inlay(who, sword, RUBY) and not inlay(who, sword, RUBY)  # one after another
    assert not gems.does(sword)
    settle(table, who, ticks=192)
    now = next(thing for thing, _ in things.pairs(who.life.bag) if thing >= things.GEAR and make_of(thing).gems)
    assert gems.does(now) and things.count(who.life.bag, RUBY) == 2 and who.life.bag == table.guest(who.link).person.life.bag
    assert prefer(who, now) and things.chosen(who.life, SWORD) == now and prefer(who, now) and not who.life.picked


def test_gear_wears_out_and_is_mended():
    table = Table()
    who, _ = table.sit()
    sword = Make(gear(SWORD, 1), 0, 0, (), lasts(gear(SWORD, 1)) - 2).number
    give(table, who, (sword, 1), (things.STONE, 2))
    life = who.life
    assert things.best(life, SWORD) == 1 and not things.wear_down(life, things.chosen(life, SWORD)) and things.wear_down(life, things.chosen(life, SWORD))
    assert things.best(life, SWORD) == -1 and not things.chosen(life, SWORD)
    dead = next(thing for thing, _ in things.pairs(life.bag) if thing >= things.GEAR)
    assert things.broken(dead) and not mend(who, dead)  # not without a bench
    stand(table, who, "bench")
    assert mend(who, dead) and things.count(life.bag, things.STONE) == 1 and things.chosen(life, SWORD) == gear(SWORD, 1)


def test_a_tree_wants_an_axe_and_ore_a_pick_but_loose_stones_only_hands():
    ground, seen = LAND, {}
    for i in range(-6, 7):
        for j in range(-6, 7):
            for plant in ground.grown((HOME[0] >> 17) + i, (HOME[1] >> 17) + j).values():
                seen.setdefault(KINDS[plant.kind].name, plant)
    hands, axe, pick = Life(), Life(bag=(gear(AXE, 0), 1)), Life(bag=(gear(PICK, 0), 1))
    tree = next(plant for name, plant in seen.items() if plant.is_tree)
    assert not force(hands, tree) and force(axe, tree) and not force(pick, tree)
    assert force(hands, seen["stone"]) and force(hands, seen["branch"])
    for kind in KINDS:
        if kind.tool == "pick":
            assert kind.needs


def test_survival_digs_with_a_shovel_and_through_rock_with_a_pick():
    table = Table()
    who, _ = table.sit()
    for each in (who.life, table.guest(who.link).person.life):
        each.survival = 1
    down = (0, 0, -LOOK)

    def deep(*tools):
        ground = LAND.twin()
        who.ground, who.life.bag, who.ready = ground, tuple(part for tool in tools for part in (gear(tool, 2), 1)), 0
        who.body.z, dug = ground.height(who.body.x, who.body.y), 0
        for _ in range(60):
            who.ready = 0
            who.body.z = ground.footing(who.body.x, who.body.y, who.body.z)
            dug += dig(who, *down)
        assert dug
        top = ground.height(who.body.x, who.body.y)
        return next(part for part in range(1, 40) if ground.earth(who.body.x, who.body.y, top - part * M // 4)) / 4
    hands, shovel, both = deep(), deep(SHOVEL), deep(SHOVEL, PICK)
    assert hands < shovel + 0.6 and shovel < 3.5 and both > shovel + 0.7  # rock stops everything but a pick


def test_deep_rock_has_gems_in_it_and_shallow_rock_has_none():
    shallow = [lucky(1, i << 10, 0, 0, 5 * M) for i in range(20_000)]
    deep = [lucky(1, i << 10, 0, 0, 90 * M) for i in range(20_000)]
    assert not set(shallow) & {DIAMOND, RUBY, SAPPHIRE, EMERALD} and {DIAMOND, RUBY, SAPPHIRE, EMERALD, things.IRON_ORE} <= set(deep)
    assert 40 < sum(thing in (DIAMOND, RUBY, SAPPHIRE, EMERALD) for thing in deep) < 200


def mine():
    ground = Ground(2026)
    return ground, ground.field.caves.nearest_mine(31083741184, 29053329408)  # one with a level way in: in many the floor lies some metres under the doorway


def test_a_mine_can_be_walked_into_and_all_that_was_laid_bare_is_there():
    ground, adit = mine()
    patch = ground.field.caves._under(*adit[:2])
    dug = sum(ground.plant(*cube[:2], PLACES + cube[2]) is None for cube in patch.lodes)  # where a cave runs, nothing is left to mine
    assert len(patch.lodes) > 10 and dug * 50 < len(patch.lodes)
    frames = [prop for prop in patch.props if prop.kind == "timber"]
    assert len(frames) > 40 and all(ground.field.gone(prop.x, prop.y, prop.z + M) for prop in frames)
    # From the way in to the first frames there is a floor to walk on, and room for a head.
    x, y, z = adit
    first = min((frame for frame in frames if abs(frame.z - z) < 2 * M), key=lambda frame: -abs(frame.x - x) - abs(frame.y - y) if 0 else abs(frame.x - x) + abs(frame.y - y))
    for part in range(33):
        px, py = x + (first.x - x) * part // 32, y + (first.y - y) * part // 32
        floor = ground.footing(px, py, z)
        assert abs(floor - z) < 2 * M and ground.fits(px, py, floor)
        z = floor


def test_the_caves_have_the_ore_and_the_open_land_next_to_none():
    """Round the first cave from home: it was 436 pieces in the open and 20 in the walls."""
    ground, ore = Ground(2026), ("coal", "copper", "tin", "iron", "mithril")
    px, py = 32935500047 >> 17, 37637693469 >> 17
    spots = [(px + i, py + j) for i in range(-5, 6) for j in range(-5, 6)]
    lies = [plant for spot in spots for plant in ground.grown(*spot).values() if KINDS[plant.kind].name in ore and plant.z >= 0]
    sits = [plant for spot in spots for plant in ground.veins(*spot).values() if KINDS[plant.kind].name in ore]
    assert 0 < len(lies) < 40 and len(sits) > 2 * len(lies) and all(ground.stands(plant) for plant in sits)


def test_a_vein_in_a_thin_wall_holds():
    ground, adit = mine()
    found = [plant for i in range(-1, 2) for j in range(-1, 2) for plant in ground.veins((adit[0] >> 17) + i, (adit[1] >> 17) + j).values()]
    assert len(found) > 300 and all(ground.stands(plant) and ground.earth(*plant.root) for plant in found)


def test_veins_are_the_same_for_everyone_and_can_be_mined():
    ground, adit = mine()
    plot = adit[0] >> 17, adit[1] >> 17
    found = ground.veins(*plot)
    assert found and found == Ground(2026).veins(*plot)
    for name, plant in found.items():
        assert name[2] >= PLACES and ground.plant(*name) == plant and ground.stands(plant)
        assert ground.earth(*plant.root) and ground.height(plant.x, plant.y) - plant.z > 2 * M
    kinds = {KINDS[plant.kind].name for plant in found.values()}
    assert kinds & {"iron", "coal"} and "stone" not in kinds
    table = Table()
    who, _ = table.sit()
    who.ground = ground
    plant = next(iter(found.values()))
    who.link = None
    who.body.x, who.body.y, who.body.z = plant.x, plant.y, plant.z
    who.life.bag = (gear(PICK, 5), 1)
    for _ in range(80):
        who.ready = 0
        if not gather(who, *plant.name):
            break
    assert plant.name in ground.taken and not ground.stands(plant) and who.life.mining > 0 and make_of(things.chosen(who.life, PICK)).wear > 0
    assert veins.SOME < 256 and POINT
