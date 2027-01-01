"""What is carried, made, worn, built, locked and stolen, on both sides at once."""

import pytest

from world_base.tests.test_confirm import LAND, Table, holes
from world_base.view.hands import planned
from world_base.world import crafts, gems, mods, net, ruins, things
from world_base.world.actions import dig, flame_blast, hold_back, swing, walk, wield
from world_base.world.body import EYE, TICKS, UNIT, Body
from world_base.world.combat import BOW, DAGGERS, FISTS, GREATSWORD, MOSS_STAFF, Event, fall
from world_base.world.confirm import BUNDLE, HAVEN, News, enter
from world_base.world.creatures import FLUIDS, Wild
from world_base.world.crafts import (batter, become, bring, craft, discard, drink, gather, keep, lock, outline, rob, unlock, use, wear)
from world_base.world.magic import LOOK
from world_base.world.plants import KINDS
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store
from world_base.world.things import (ARROW, CORD, IRON, MOST, PLANK, RECIPES, RED, STICK, STONE, STUFF, WOOD, count, gear, pairs, real,
                                     softened, with_more)
from world_base.world.works import BY_NAME, LOCK, PIECES, numbered, settled, solid_boxes
from world_base.world.wire import Garbled, pack, unpack


def way(east, north, up=0):
    """A direction as the actions take it."""
    long = (east * east + north * north + up * up) ** 0.5
    return tuple(round(part * LOOK / long) for part in (east, north, up))


def quiet(table, *people):
    """Wait until nothing is on its way any more, so that both sides stand at the same moment."""
    for who in people:
        who.link.send()
    for _ in range(20):
        table.now += 0.02
        table.server.live()
        for who in people:
            who.link.listen()
    assert all(table.guest(who.link).person.tick == who.tick for who in people)


def give(table, who, *what):
    """Put things in a bag on both sides, as if they had been come by."""
    quiet(table, who)
    for person in (who, table.guest(who.link).person):
        for thing, many in what:
            assert things.receive(person.life, thing, many) == many


def settle(table, *people, ticks=4 * TICKS):
    for _ in range(ticks // BUNDLE):
        table.pass_time(*people)
        table.server.live()
    assert all(who.link.refused == 0 for who in people)


def near_plant(who, *names):
    """The nearest of these that grow round here, and its place."""
    body = who.body
    found = [plant for i in range(-2, 3) for j in range(-2, 3)
             for plant in who.ground.grown((body.x >> 17) + i, (body.y >> 17) + j).values() if KINDS[plant.kind].name in names]
    return min(found, key=lambda each: abs(each.x - body.x) + abs(each.y - body.y))


def put(table, who, x, y, z=None):
    """Stand somewhere else, on both sides, and at the same tick: a life remembers where it was just now."""
    quiet(table, who)
    for person in (who, table.guest(who.link).person):
        person.body.x, person.body.y = person.life.pace_x, person.life.pace_y = x, y
        person.body.z = person.ground.footing(x, y, 1 << 60) if z is None else z
        person.body.grounded = True


NOT_YET = {things.ORTHRALITE_ORE, things.INSTRAL_ORE, things.ASTRAL, things.RESONIUM_ORE, things.VOID_CRYSTAL}  # they come with the deep caves, and then this has to be empty


def test_every_recipe_can_be_made_from_what_the_world_holds():
    have = {thing for gives in things.GIVES.values() for thing, _, _ in gives} | {things.HIDE, things.BONE, things.JELLY, things.EARTH, things.MOLTEN, things.RAW_MEAT, things.ICE, things.WOOL}
    have |= {*FLUIDS, *mods.REAGENTS, *(gem.thing for gem in gems.GEMS), things.SPIRIT_LAMP}  # what creatures, stones and spirits leave
    assert not have & NOT_YET
    have |= NOT_YET
    left = list(RECIPES)
    while True:
        ready = [recipe for recipe in left if all(thing in have for thing, _ in recipe.of)]
        if not ready:
            break
        have |= {recipe.makes for recipe in ready}
        left = [recipe for recipe in left if recipe not in ready]
    assert not left, [things.called(recipe.makes) for recipe in left]
    assert set(things.GIVES) == {kind.name for kind in KINDS} - {"timber", "rail", "lantern"}
    assert all(real(recipe.makes) and recipe.at in ("", *(piece.station for piece in PIECES)) for recipe in RECIPES)
    assert len({recipe.makes for recipe in RECIPES if recipe.makes >= things.GEAR}) == len(things.TIERS) * 19 - 6 + 4 + 1  # an orb, no fists, armour of cloth in place of wood, and a smith's hammers only of metal


def test_bags():
    bag = with_more((), WOOD, 5)
    assert bag == (WOOD, 5) and count(bag, WOOD) == 5
    assert with_more(bag, WOOD, -6) is None and with_more(bag, WOOD, -5) == () and with_more(bag, WOOD, MOST) is None
    assert things.without(bag, ((WOOD, 2), (STONE, 1))) is None


def test_gathering_is_the_same_on_both_sides():
    table = Table()
    who, link = table.sit()
    plant = near_plant(who, "flax", "herb", "bush")
    put(table, who, plant.x, plant.y)
    for _ in range(3):
        gather(who, *plant.name)
        settle(table, who, ticks=TICKS)
    assert plant.name in who.ground.taken and plant.name in table.server._ground.taken
    assert who.life.bag and who.life.bag == table.guest(link).person.life.bag
    assert not gather(who, *plant.name)  # it is gone


def test_a_newcomer_sees_what_was_taken_and_built():
    table = Table()
    who, _ = table.sit()
    plant = near_plant(who, "flax", "herb", "stone", "bush")
    put(table, who, plant.x, plant.y)
    while plant.name not in who.ground.taken:
        gather(who, *plant.name)
        settle(table, who, ticks=TICKS)
    spot = settled(who.body.x + 2 * M, who.body.y, who.body.z + M // 4)
    assert outline(who, BY_NAME["post"], *spot, 0)
    settle(table, who)
    late, _ = table.sit()
    assert plant.name in late.ground.taken and late.ground.works.all == who.ground.works.all and late.ground.works.all


def test_there_are_numbers_for_many_more_materials():
    """Five hundred kinds of things and more, and no piece of gear is taken for one of them, nor the other way round."""
    assert things.GEAR >= 500 and len(things.MATERIALS) < things.GEAR
    every = [gear(family, tier) for family in range(len(things.FAMILIES)) for tier in range(things.STUFFS_MOST)]
    assert len(set(every)) == len(every) and min(every) == things.GEAR
    assert all((things.family_of(thing), things.tier_of(thing), things.plain(thing)) == (*divmod(thing - things.GEAR, things.STUFFS_MOST), thing) for thing in every)
    assert things.STUFFS_MOST >= len(things.TIERS) + 7  # for what comes after mithril
    assert not any(real(thing) for thing in range(len(things.MATERIALS), things.GEAR))  # nothing there yet
    last, life = things.GEAR - 1, things.Life()
    assert things.receive(life, last, 3) == 3 and things.family_of(last) == -1 and life.found >> last & 1 and unpack(pack(life)) == life  # whoever found the last of them still gets through the door
    with pytest.raises(Garbled, match="too large"):
        unpack(pack(1 << 8 * 126))


def test_a_wall_goes_up_and_stops_people():
    table = Table()
    who, _ = table.sit()
    x, y, z = settled(who.body.x, who.body.y + 3 * M, who.body.z)
    number = numbered(BY_NAME["wall"], x, y, z, 0)
    assert outline(who, BY_NAME["wall"], x, y, z, 0)
    assert not outline(who, BY_NAME["wall"], x, y, z, 0)
    settle(table, who, ticks=TICKS)
    assert not bring(who, number)  # with nothing in the bag
    give(table, who, (PLANK, 5))
    assert bring(who, number)
    settle(table, who, ticks=TICKS)
    assert who.ground.works.all[number].lacks() == ((PLANK, 3),)
    give(table, who, (PLANK, 10))
    assert bring(who, number)
    settle(table, who, ticks=TICKS)
    work = table.server._ground.works.all[number]
    assert work.stands and count(who.life.bag, PLANK) == 7
    settle(table, who, ticks=1)
    table.pass_time(who, ticks=4 * TICKS, wish=(0, UNIT, 0, False, False, False, False))
    assert who.link.refused == 0
    assert who.body.y < y  # it holds
    assert who.ground.solid(x, y, z + M) and not who.ground.earth(x, y, z + M)


def test_a_piece_teaches_the_same_however_it_is_brought():
    """Once, when it stands. An outline that is filled, taken away and filled again teaches nothing."""
    table = Table()
    who, _ = table.sit()
    kind = BY_NAME["chest"]
    x, y, z = settled(who.body.x, who.body.y + 3 * M, who.body.z)
    number, cost = numbered(kind, x, y, z, 0), dict(PIECES[kind].of)

    def build(*loads):
        before = who.life.building
        assert outline(who, kind, x, y, z, 0)
        settle(table, who, ticks=TICKS)
        for n, load in enumerate(loads):
            assert who.life.building == before, f"it taught something before load {n}"
            give(table, who, *load)
            assert bring(who, number)
            settle(table, who, ticks=TICKS)
        return who.life.building - before

    half = [(thing, 1) for thing in cost]
    rest = [(thing, many - 1) for thing, many in cost.items() if many > 1]
    assert build(half) == 0 and crafts.unplan(who, number)
    settle(table, who, ticks=TICKS)
    assert all(count(who.life.bag, thing) == many for thing, many in half)  # it all came back
    at_once = build(rest)
    assert at_once > 0
    x, y, z = settled(who.body.x + 3 * M, who.body.y, who.body.z)
    number = numbered(kind, x, y, z, 0)
    one_by_one = [[(thing, 1)] for thing, many in cost.items() for _ in range(many)]
    assert rest and len(one_by_one) > 2 and build(*one_by_one) == at_once and who.link.refused == 0


def test_a_floor_carries_and_stairs_climb():
    table = Table()
    who, _ = table.sit()
    x, y, z = settled(who.body.x, who.body.y + 4 * M, who.body.z)
    give(table, who, (PLANK, 25))
    assert outline(who, BY_NAME["stairs"], x, y, z, 0)
    settle(table, who, ticks=TICKS)
    put(table, who, x, y - 2 * M - M // 2)
    assert bring(who, numbered(BY_NAME["stairs"], x, y, z, 0))
    settle(table, who, ticks=TICKS)
    before, top = who.body.z, 0
    for _ in range(4 * TICKS // 8):
        table.pass_time(who, wish=(0, UNIT, 0, False, False, False, False))
        top = max(top, who.body.z)
    assert who.link.refused == 0 and top > max(before, z) + 3 * M // 2


def test_nobody_builds_where_a_ruin_will_stand(monkeypatch):
    """Neither the rules nor the outline one sees before let them, but an admin may, and digging is no building."""
    table = Table()
    who, link = table.sit()
    twin = table.guest(link).person
    x, y, z = settled(who.body.x + 2 * M, who.body.y, who.body.z)
    eye, look, post = (who.body.x, who.body.y, who.body.z + EYE), (0, LOOK * 9 // 10, -LOOK * 43 // 100), BY_NAME["post"]
    asked = []
    monkeypatch.setattr(ruins, "site", lambda seed, *at: asked.append((seed, *at)) or ruins.Site(x, y, 30 * M, 0, 0))
    who.admin = twin.admin = False  # at this table everyone is one
    assert not crafts.may_build(who, x, y) and asked == [(who.ground.seed, x, y)]
    assert not outline(who, post, x, y, z, 0) and not planned(who, eye, look, post, 0, 0)[1]
    assert dig(who, 0, 19661, -62517)
    settle(table, who)
    who.admin = twin.admin = True
    assert planned(who, eye, look, post, 0, 0)[1] and outline(who, post, x, y, z, 0)
    settle(table, who)
    who.admin = twin.admin = False
    monkeypatch.setattr(ruins, "site", lambda seed, *at: None)
    assert outline(who, post, *settled(x + 2 * M, y, z), 0)
    settle(table, who)
    assert len(table.server._ground.works.all) == 2


def test_a_player_who_is_no_admin_makes_a_home():
    """All of it by hand, a little way out from where everyone arrives, and they wake there after a fall."""
    table = Table()
    who, link = table.sit()
    twin = table.guest(link).person
    x, y = who.body.x, who.body.y
    for ground in (who.ground, twin.ground):
        ground.commons = ((x, y),)
    who.admin = twin.admin = False  # at this table everyone is one
    bed = BY_NAME["bed"]
    assert not outline(who, bed, *settled(x, y, who.body.z), 0)  # this is everyone's
    put(table, who, x + 60 * M, y)
    give(table, who, (WOOD, 4), (things.HIDE, 2), (things.FIBRE, 4), (things.STICK, 8), (things.CORD, 3))
    rack = BY_NAME["tanning rack"]  # leather begins with one
    x, y, z = settled(who.body.x - M, who.body.y, who.body.z)
    z = settled(x, y, who.ground.footing(x, y, who.body.z + 2 * M))[2]
    assert outline(who, rack, x, y, z, 0)
    settle(table, who, ticks=TICKS)
    assert bring(who, numbered(rack, x, y, z, 0))
    settle(table, who, ticks=TICKS)
    assert who.ground.works.all[numbered(rack, x, y, z, 0)].stands
    for made, times in ((PLANK, 2), (things.LEATHER, 2)):
        for _ in range(times):
            if count(who.life.bag, made) < {PLANK: 4, things.LEATHER: 2}[made]:
                assert craft(who, next(i for i, recipe in enumerate(RECIPES) if recipe.makes == made))
                settle(table, who, ticks=2 * TICKS)
    x, y, z = settled(who.body.x + M, who.body.y, who.body.z)
    z = settled(x, y, who.ground.footing(x, y, who.body.z + 2 * M))[2]
    assert outline(who, bed, x, y, z, 0)
    settle(table, who, ticks=TICKS)
    number = numbered(bed, x, y, z, 0)
    assert bring(who, number)
    settle(table, who, ticks=TICKS)
    assert twin.ground.works.all[number].stands and use(who, number)
    settle(table, who, ticks=TICKS)
    assert (who.life.bed_x, who.life.bed_y) == (twin.life.bed_x, twin.life.bed_y) == (x, y)
    before = who.life.falls
    for person in (who, twin):
        person.life.vigour = 1
        fall(person)
    assert who.life.falls == before + 1 and (who.body.x, who.body.y) == (x, y)


def test_plans_can_be_robbed_until_they_are_locked():
    table = Table()
    builder, _ = table.sit()
    thief, _ = enter(table.server, builder.body.__class__(builder.body.x + M, builder.body.y, builder.body.z, grounded=True), LAND.twin(), 0, table.clock, "Sly")
    x, y, z = settled(builder.body.x, builder.body.y + 2 * M, builder.body.z)
    number = numbered(BY_NAME["wall"], x, y, z, 0)
    give(table, builder, (PLANK, 6))
    assert outline(builder, BY_NAME["wall"], x, y, z, 0)
    settle(table, builder, thief, ticks=TICKS)
    assert bring(builder, number)
    settle(table, builder, thief, ticks=TICKS)
    assert not lock(thief, number, 0, 1, 2, 3, 4)  # not his
    assert lock(builder, number, 0, 1, 2, 3, 4)
    settle(table, builder, thief, ticks=TICKS)
    assert thief.ground.works.all[number].locked and not rob(thief, number) and not batter(thief, number)
    assert unlock(thief, number, 5, 5, 5, 5, 5)
    settle(table, builder, thief, ticks=3 * TICKS)
    assert not rob(thief, number)
    assert unlock(thief, number, 0, 1, 2, 3, 4)
    settle(table, builder, thief, ticks=3 * TICKS)
    assert number in thief.life.keys and rob(thief, number)
    settle(table, builder, thief, ticks=TICKS)
    assert count(thief.life.bag, PLANK) == 6 and not builder.ground.works.all[number].bag


def test_a_lock_goes_deaf():
    table = Table()
    builder, _ = table.sit()
    thief, link = enter(table.server, builder.body.__class__(builder.body.x + M, builder.body.y, builder.body.z, grounded=True), LAND.twin(), 0, table.clock, "Sly")
    spot = settled(builder.body.x, builder.body.y + 2 * M, builder.body.z)
    number = numbered(BY_NAME["chest"], *spot, 0)
    assert outline(builder, BY_NAME["chest"], *spot, 0)
    settle(table, builder, thief, ticks=TICKS)
    assert lock(builder, number, 0, 1, 2, 3, 4)
    settle(table, builder, thief, ticks=TICKS)
    for _ in range(5):
        assert unlock(thief, number, 5, 5, 5, 5, 5)
        settle(table, builder, thief, ticks=3 * TICKS)
    assert unlock(thief, number, 0, 1, 2, 3, 4)  # right, and too late
    settle(table, builder, thief, ticks=3 * TICKS)
    assert number not in thief.life.keys
    assert all("01234" not in repr(news) for news in link._post.__dict__.values())


def test_chests_doors_and_breaking():
    table = Table()
    who, link = table.sit()
    x, y, z = settled(who.body.x + 2 * M, who.body.y, who.body.z)
    give(table, who, (PLANK, 20), (CORD, 4), (WOOD, 9))
    for name in ("chest", "door"):
        assert outline(who, BY_NAME[name], x, y, z, 0)
        settle(table, who, ticks=TICKS)
        assert bring(who, numbered(BY_NAME[name], x, y, z, 0))
        settle(table, who, ticks=TICKS)
    chest, door = (numbered(BY_NAME[name], x, y, z, 0) for name in ("chest", "door"))
    assert keep(who, chest, WOOD, 9) and not keep(who, chest, WOOD, 1)
    settle(table, who, ticks=TICKS)
    assert dict(pairs(table.server._ground.works.all[chest].bag)) == {WOOD: 9}
    assert keep(who, chest, WOOD, -4) and count(who.life.bag, WOOD) == 4
    assert use(who, door) and who.ground.works.all[door].open
    settle(table, who, ticks=TICKS)
    planks = count(who.life.bag, PLANK)
    assert batter(who, chest)  # our own comes apart whole
    settle(table, who, ticks=TICKS)
    assert count(who.life.bag, PLANK) == planks + 6 and count(who.life.bag, WOOD) == 9 and chest not in table.server._ground.works.all


def test_a_forged_deed_is_undone():
    """Someone who builds without paying sees it vanish."""
    table = Table()
    who, link = table.sit()
    spot = settled(who.body.x + 2 * M, who.body.y, who.body.z)
    number = numbered(BY_NAME["wall"], *spot, 0)
    assert outline(who, BY_NAME["wall"], *spot, 0)
    settle(table, who, ticks=TICKS)
    who.life.bag = (PLANK, 8)  # out of thin air
    assert bring(who, number)
    table.pass_time(who, ticks=2 * TICKS)
    assert link.refused == 1 and not who.ground.works.all[number].stands and not who.life.bag
    assert who.ground.works.all == table.server._ground.works.all


def test_works_outlive_the_server(tmp_path):
    table = Table()
    table.server._store = store = Store(2026, tmp_path)
    who, _ = table.sit()
    spot = settled(who.body.x + 2 * M, who.body.y, who.body.z)
    number = numbered(BY_NAME["chest"], *spot, 0)
    assert outline(who, BY_NAME["chest"], *spot, 0)
    settle(table, who, ticks=TICKS)
    assert lock(who, number, 1, 2, 3, 4, 5)
    settle(table, who, ticks=TICKS)
    assert store.works() == [who.ground.works.all[number]] and number in store.codes()
    store.take((1, 2, 0), 5.0)
    assert store.taken() == {(1, 2, 0): 5.0}
    store.take((1, 2, 0), None)
    assert not store.taken()
    table.server.close()


def test_crafting_wearing_and_drinking():
    table = Table()
    who, _ = table.sit()
    who.life.vigour = table.guest(who.link).person.life.vigour = 50
    plank = next(i for i, recipe in enumerate(RECIPES) if recipe.makes == PLANK)
    bronze = next(i for i, recipe in enumerate(RECIPES) if recipe.makes == gear(things.COAT, 2))
    assert not craft(who, plank)
    give(table, who, (WOOD, 2), (things.BRONZE, 6), (things.LEATHER, 1), (RED, 1), (gear(things.HELM, 3), 1))
    assert not craft(who, bronze)  # no anvil
    settle(table, who, ticks=TICKS)
    assert craft(who, plank)
    settle(table, who, ticks=TICKS)
    assert count(who.life.bag, PLANK) == 2
    assert wear(who, gear(things.HELM, 3), True) and not wear(who, gear(things.COAT, 3), True)
    assert softened(who.life, 1000) < 1000
    settle(table, who, ticks=TICKS)
    assert drink(who, RED) and who.life.vigour == who.life.most_vigour
    settle(table, who)
    assert discard(who, gear(things.HELM, 3), 1) and not who.life.worn
    settle(table, who)


def test_survival_starts_with_bare_hands():
    table = Table()
    table.server._survival = True
    who, _ = table.sit()
    assert who.life.held == FISTS and not wield(who, 0)
    give(table, who, (gear(things.SWORD, 0), 1))
    settle(table, who, ticks=TICKS)
    assert wield(who, 0)
    settle(table, who, ticks=TICKS)


def test_another_kind_only_at_first():
    table = Table()
    who, _ = table.sit()
    assert become(who, 2) and who.life.species == 2
    settle(table, who)
    for person in (who, table.guest(who.link).person):
        person.life.attacking, person.admin = 1 << 30, False
    assert not become(who, 1)


def duel(table, apart_by, held=0):
    """Two players face to face, with creatures about so that the world has beats."""
    table.server.wild = Wild(table.server._ground)
    a, _ = table.sit()
    b, _ = enter(table.server, Body(a.body.x, a.body.y + apart_by, LAND.height(a.body.x, a.body.y + apart_by), grounded=True), LAND.twin(), 0, table.clock, "Sly")
    for who in (a, b):
        for person in (who, table.guest(who.link).person):
            person.life.countered, person.life.wisdom, person.life.casts = 1, 100 * 256, 5
            person.life.mana = 100 * 256
            person.life.held = held
    settle(table, a, b, ticks=2 * TICKS)
    return a, b


@pytest.mark.parametrize("held", [0, DAGGERS, GREATSWORD, FISTS])
def test_blades_reach_other_players(held):
    table = Table()
    a, b = duel(table, 3 * M // 2, held)
    before = b.life.vigour
    assert hold_back(a, *way(-1, 2))
    settle(table, a, b, ticks=TICKS)
    assert swing(a, a.link.beat, *way(1, 2))
    settle(table, a, b, ticks=2 * TICKS)
    assert b.life.vigour < before and b.life.vigour == table.guest(b.link).person.life.vigour
    assert any(felt.what is Event.HURT for felt in b.felt)


@pytest.mark.parametrize("held", [1, BOW, MOSS_STAFF])
def test_what_flies_reaches_other_players(held):
    table = Table()
    a, b = duel(table, 9 * M, held)
    before = b.life.vigour
    dz = b.body.z + M - a.body.z - 1741  # from eye to chest
    look = way(0, 9 * M, dz)
    assert hold_back(a, *look)
    settle(table, a, b, ticks=2 * TICKS)
    assert flame_blast(a, *look, 9 * M)
    settle(table, a, b)
    assert b.life.vigour < before


def test_there_is_peace_where_it_is_asked_for():
    table = Table()
    a, b = duel(table, 3 * M // 2)
    table.server.haven = ((a.body.x, a.body.y),)
    before = b.life.vigour
    assert hold_back(a, *way(-1, 2))
    settle(table, a, b, ticks=TICKS)
    swing(a, a.link.beat, *way(1, 2))
    settle(table, a, b, ticks=2 * TICKS)
    assert b.life.vigour == before and HAVEN > 10 * M


def test_arrows_run_out_in_survival():
    table = Table()
    table.server._survival = True
    who, _ = table.sit()
    give(table, who, (gear(things.BOW, 0), 1), (ARROW, 1))
    assert wield(who, BOW)
    settle(table, who, ticks=TICKS)
    for _ in range(2):
        hold_back(who, *way(0, 9, 4))
        settle(table, who, ticks=2 * TICKS)
        flame_blast(who, *way(0, 9, 4), 20 * M)
        settle(table, who, ticks=TICKS)
    assert not count(who.life.bag, ARROW)


def test_shapes_of_pieces():
    assert len(PIECES) == len(BY_NAME) and LOCK == 5
    for i, piece in enumerate(PIECES):
        assert all(thing < things.GEAR and many > 0 for thing, many in piece.of)
        for turn in range(4):
            assert all(a < d and b < e and c < f for a, b, c, d, e, f in solid_boxes(i, turn, False))
    assert STUFF[3] == IRON and STICK


def test_deeds_travel():
    from world_base.world.works import Mark, Taken, Work
    for what in (Mark(5, Work(5, 1, 2, 3, 4, 0, 9, (1, 2)), None), Taken(1, 2, 0, True)):
        assert unpack(pack(News(1, what))) == News(1, what)


assert holes and walk and net


def test_two_who_clear_the_same_outline_agree_that_it_is_gone():
    table = Table(0.08)
    one, _ = table.sit()
    two, _ = enter(table.server, Body(one.body.x + M, one.body.y, one.body.z, grounded=True), LAND.twin(), 0.08, table.clock, "Sly")
    settle(table, one, two, ticks=TICKS)
    x, y, z = settled(one.body.x, one.body.y + 2 * M, one.body.z)
    assert outline(one, BY_NAME["wall"], x, y, z, 0)
    settle(table, one, two, ticks=TICKS)
    number = numbered(BY_NAME["wall"], x, y, z, 0)
    assert number in two.ground.works.all
    done = [batter(who, number) for who in (one, two)]  # both at once: only one of them was first
    assert all(done) and number not in one.ground.works.all and number not in two.ground.works.all
    for _ in range(3 * TICKS // BUNDLE):
        table.pass_time(one, two)
        table.server.live()
    assert one.link.refused + two.link.refused == 1
    assert not any(number in ground.works.all for ground in (one.ground, two.ground, table.server._ground))
    assert not table.guest(one.link).flags and not table.guest(two.link).flags


def test_a_sword_left_with_the_body_is_not_in_the_hand():
    table = Table()
    who, _ = table.sit()
    twin = table.guest(who.link).person
    sword = things.gear(things.SWORD, 2)
    for person in (who, twin):
        person.life.survival, person.life.held = 1, things.FISTS
        assert things.receive(person.life, sword, 1)
        person.life.held = things.SWORD
        fall(person)
        assert person.life.held == things.FISTS and things.in_arms(person.life)[0] == 0
        person.life.survival, person.life.held = 0, things.SWORD
        fall(person)
        assert person.life.held == things.SWORD  # the tutorial lends one, bag or no bag


def test_why_nothing_comes_off_a_body():
    from world_base.world.crafts import strip, unmoved
    from world_base.world.wards import heap
    table = Table()
    who, _ = table.sit()
    heap_ = heap((things.STONE, 5), who.body.x, who.body.y, who.body.z, who.tick, 0)
    who.ground.works.all[heap_.number] = heap_.now
    who.life.winded = 1
    assert unmoved(who, heap_.number, 0) == "You are out of breath" and not strip(who, heap_.number, 0)
    who.life.winded, who.ready = 0, who.tick + 5
    assert unmoved(who, heap_.number, 0) == "" and not strip(who, heap_.number, 0)  # in a moment
    who.ready = 0
    who.body.x += 9 * M
    assert unmoved(who, heap_.number, 0) == "That is too far away" and not strip(who, heap_.number, 0)
    who.body.x -= 9 * M
    who.life.bag = (things.STONE, things.MOST)
    assert unmoved(who, heap_.number, 0) == "Your bag is full" and not strip(who, heap_.number, 0)
    assert unmoved(who, 12345, 0) == ""
