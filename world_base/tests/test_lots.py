"""A home and a square kilometre of land for everybody."""

import time
from dataclasses import replace

import pytest

from world_base.host import SEED
from world_base.world import crafts, lots, wards
from world_base.world.actions import dig
from world_base.world.blade import LOOK
from world_base.world.body import Body
from world_base.world.confirm import Server, enter
from world_base.world.crafts import batter, gather, keep, mow, outline, use, welcome_in
from world_base.world.ground import Ground
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.starts import starts
from world_base.world.store import Store
from world_base.world.things import PLANK, with_more
from world_base.world.wire import pack, unpack
from world_base.world.works import BY_NAME, PIECES, Grant, Lot, Mark, numbered, settled, solid_boxes

LAND = Ground(SEED)
START = tuple((each.x, each.y) for each in starts(SEED))[:2]
DOWN = 0, 0, -LOOK


class World:
    def __init__(self, store=None, homes=START, pvp=True):
        self.now = 0.0
        self.server = Server(LAND.twin(), clock=lambda: self.now, store=store, homes=homes, pvp=pvp)

    def comes(self, name, at=START[0]):
        body = Body(*at, LAND.height(*at))
        who, link = enter(self.server, body, LAND.twin(), clock=lambda: self.now, name=name)
        return who

    def goes_on(self, *people, seconds=1.0):
        """Everything done so far is sent, and answered."""
        self.now += seconds
        for _ in range(3):
            for who in people:
                who.link.send()
                who.link.listen()

    def theirs(self, who):
        return self.server.guests[who.number].person


@pytest.fixture
def world():
    return World()


def moved(world, who, x, y):
    """Set down there, on both sides, once all they did before is answered."""
    world.goes_on(who)
    for each in (who, world.theirs(who)):
        each.body.x, each.body.y, each.body.z = x, y, LAND.height(x, y)
    who.link.listen()


def rested(world, *people):
    world.goes_on(*people)
    for who in people:
        for each in (who, world.theirs(who)):
            each.tick = each.ready = max(each.tick, each.ready)


def begun(ground, lot):
    return ground.lots.put_up[lot.key]


def piece(ground, lot, name):
    return next(work for work in begun(ground, lot).values() if work.piece.name == name)


def test_a_newcomer_stands_before_their_own_house_and_everybody_has_the_same_one(world):
    a = world.comes("Ada")
    b = world.comes("Bo")
    lot, other = a.ground.lots.of(a.mark), b.ground.lots.of(b.mark)
    assert lot.key != other.key and max(abs(lot.across), abs(lot.along)) == max(abs(other.across), abs(other.along)) == 2
    assert max(abs(a.body.x - lot.x), abs(a.body.y - lot.y)) < 10 * M and a.ground.lots.at(a.body.x, a.body.y, a.body.z) == lot
    here = world.server._ground
    assert begun(a.ground, lot) == begun(here, lot) and len(begun(here, lot)) > 100
    assert all(here.works.all[number] == work and a.ground.works.all[number] == work for number, work in begun(here, lot).items())
    names = [work.piece.name for work in begun(here, lot).values()]
    assert {"bed", "door", "gate", "bench", "campfire"} <= set(names) and names.count("chest") == 7 and names.count("torch") >= 8
    assert names.count("fence") == 31 and names.count("farm sign") == 1
    bed = piece(here, lot, "bed")
    assert (a.life.bed_x, a.life.bed_y) == (bed.x, bed.y)
    world.goes_on(a, b)
    assert a.ground.lots.all == b.ground.lots.all == here.lots.all  # whoever was here already hears of a new home
    assert not a.link.refused


def test_no_two_pieces_of_a_home_flicker(world):
    """Where two that overlap share a face, it has to be clear which of them is seen."""
    from world_base.view.homes import RANKS, rank
    who = world.comes("Ada")
    works = list(begun(who.ground, who.ground.lots.of(who.mark)).values())
    ranks = [rank(work.kind, work.x, work.y, work.z, work.turn) for work in works]
    assert all(0 <= each < RANKS <= 31 for each in ranks)
    boxes = [[tuple(part + at for part, at in zip(box, (work.x, work.y, work.z) * 2, strict=True)) for box in solid_boxes(work.kind, work.turn, False)] for work in works]
    shared = 0
    for n, mine in enumerate(boxes):
        for m in range(n):
            for a in mine:
                for b in boxes[m]:
                    for axis in range(3):
                        others = [i for i in range(3) if i != axis]
                        if (a[axis] == b[axis] or a[axis + 3] == b[axis + 3]) and all(min(a[i + 3], b[i + 3]) > max(a[i], b[i]) for i in others):
                            shared += 1
                            assert ranks[n] != ranks[m], (works[n].piece.name, works[m].piece.name)
    assert shared


def test_the_sign_says_what_is_to_come_and_can_be_read_from_both_sides():
    from world_base.view.homes import FAR, NEAR, _rows
    from world_base.view.skins import LAYER
    kind = BY_NAME["farm sign"]
    assert " ".join(PIECES[kind].says) == "Farms Coming Soon! (0.5.0)" and PIECES[kind].wild
    for how in (NEAR, FAR):
        rows = _rows(kind, how)
        words = rows[rows[:, 7] == LAYER["paint"]]
        assert (words[:, 1].min() < -0.125) and (words[:, 1].max() > 0.125) and abs(words[:, 0]).max() < 14 / 8


def test_one_can_walk_in(world):
    """No step on the way in is too high, wherever the house stands."""
    from world_base.world.actions import UNIT, walk
    who = world.comes("Ada")
    lot, ground = who.ground.lots.of(who.mark), who.ground
    for name in ("door", "gate"):
        door = piece(ground, lot, name)
        moved(world, who, door.x, door.y - 9 * M)
        ground.works.put(door.number, replace(door, open=True))
        world.server._ground.works.put(door.number, replace(door, open=True))
        for _ in range(500):
            walk(who, 0, UNIT, 0, False, False, False, False)
        assert who.body.y > door.y + M and who.body.z >= door.z - M // 8, name


@pytest.mark.parametrize("start", range(2))
def test_there_is_room_for_homes_all_round_a_start(start):
    ground = LAND.twin()
    ground.lots.starts = START
    room = 0
    for square in lots.SQUARES[::20]:
        at = lots.spot(ground, start, *square)
        assert (at is None) == ((start, *square) in ground.lots.barren)
        if at is None:
            continue  # one of the two lies by the sea on the one side, and the other on the other
        room += 1
        found = ground.lots.square(*at)
        assert found[:3] == (start, *square) and found[3] >= lots.ROAD + lots.YARD - 8 * M
        heights = [ground.height(at[0] + dx * M, at[1] + dy * M) for dx in range(-32, 33, 8) for dy in range(-32, 33, 8)]
        assert max(heights) - min(heights) <= lots.LEVEL + M and min(heights) > 0
    assert room > 0.6 * len(lots.SQUARES[::20])


def test_squares_in_the_sea_use_up_nobodys_turn(monkeypatch):
    """However many of them there are, whoever comes in gets the first home there is room for."""
    world, real = World(), lots.spot
    asked = []

    def drowned(ground, start, across, along):
        asked.append((start, across, along))
        if len(set(asked)) <= 150:
            ground.lots.barren.add((start, across, along))
            return None
        return real(ground, start, across, along)
    monkeypatch.setattr(lots, "spot", drowned)
    who = world.comes("Ada")
    assert who.ground.lots.of(who.mark) is not None and len(asked) >= 151
    before = len(asked)
    world.comes("Bo")
    assert not set(asked[before:]) & set(asked[:150])  # each is asked about only once


def test_nobody_changes_anything_on_the_land_of_another(world):
    a, b = world.comes("Ada"), world.comes("Bo")
    lot = a.ground.lots.of(a.mark)
    x, y = lot.x + 40 * M, lot.y
    for who in (a, b):
        moved(world, who, x, y)
    plan = BY_NAME["cube"], *settled(x + 2 * M, y, LAND.height(x + 2 * M, y)), 0
    assert not dig(b, *DOWN) and not outline(b, *plan) and crafts.why_not_here(b, x, y) == "This is Ada's land"
    assert dig(a, *DOWN) and not crafts.why_not_here(a, x, y)
    rested(world, a)
    assert outline(a, *plan)
    world.goes_on(a, b)
    assert not a.link.refused and numbered(*plan) in b.ground.works.all
    chest, bench = piece(a.ground, lot, "chest"), piece(a.ground, lot, "bench")
    for who in (a, b):
        moved(world, who, chest.x, chest.y - M)
        for each in (who, world.theirs(who)):
            each.life.bag = with_more(each.life.bag, PLANK, 5)
    assert not keep(b, chest.number, PLANK, 1) and not batter(b, bench.number) and not use(b, piece(a.ground, lot, "bed").number)
    rested(world, a)
    assert keep(a, chest.number, PLANK, 5)
    world.goes_on(a, b)
    assert b.ground.works.all[chest.number].bag == (PLANK, 5) and not keep(b, chest.number, PLANK, -5) and not a.link.refused


def test_a_server_believes_nobody_who_says_otherwise(world):
    a, b = world.comes("Ada"), world.comes("Bo")
    lot = a.ground.lots.of(a.mark)
    moved(world, b, lot.x + 40 * M, lot.y)
    b.ground.lots.all.clear()  # their own machine would let them
    before = len(world.server.news)
    assert dig(b, *DOWN)
    world.goes_on(b)
    assert b.link.refused == 1 and len(world.server.news) == before


def test_plants_belong_to_the_land_and_none_grow_in_the_yard(world):
    a, b = world.comes("Ada"), world.comes("Bo")
    lot = a.ground.lots.of(a.mark)
    assert not a.ground.plants_near(lot.x, lot.y, lots.YARD - 5 * M)
    found = [plant for plant in a.ground.plants_near(lot.x, lot.y, 300 * M) if a.ground.lots.at(plant.x, plant.y) == lot and crafts.force(a.life, plant)]
    assert found
    plant = found[0]
    for who in (a, b):
        moved(world, who, plant.x + M, plant.y)
    assert not gather(b, *plant.name) and gather(a, *plant.name)
    patch = next((i, j) for i in range(lot.x + 60 * M >> 11, lot.x + 200 * M >> 11) for j in range(lot.y >> 11, lot.y + 60 * M >> 11) if a.ground.grass(i, j) >= 128)
    for who in (a, b):
        moved(world, who, (patch[0] << 11) + M, (patch[1] << 11) + M)
    rested(world, a)
    assert not mow(b, *patch) and mow(a, *patch)


def test_a_friend_may_do_what_the_owner_does_until_they_no_longer_may(world):
    a, b = world.comes("Ada"), world.comes("Bo")
    lot = a.ground.lots.of(a.mark)
    moved(world, b, lot.x + 40 * M, lot.y)
    assert not dig(b, *DOWN)
    assert welcome_in(a, b.mark) and not welcome_in(a, a.mark)
    world.goes_on(a, b)
    assert b.ground.lots.at(b.body.x, b.body.y).friends == (b.mark,) and dig(b, *DOWN)
    world.goes_on(b)
    assert not b.link.refused and welcome_in(a, b.mark)
    world.goes_on(a, b)
    rested(world, b)
    assert not dig(b, *DOWN) and not a.link.refused


def test_the_land_ends_somewhere_and_between_two_there_is_a_road(world):
    a, b = world.comes("Ada"), world.comes("Bo")
    here, lot = a.ground.lots, a.ground.lots.of(a.mark)
    middle = START[0][0] + lot.across * lots.SIDE, START[0][1] + lot.along * lots.SIDE
    edge = lots.SIDE // 2 - lots.ROAD
    assert here.at(middle[0] + edge - M, middle[1]) == lot and here.at(middle[0] + edge + M, middle[1]) is None
    assert here.at(*middle, lot.z - lots.DEEP + M) == lot and here.at(*middle, lot.z - lots.DEEP - M) is None and here.at(*middle, lot.z + lots.DEEP + M) is None
    road = middle[0] + edge + 8 * M, middle[1]
    assert not crafts.may_build(b, *road) and not crafts.may_build(a, *road)  # nobody bars a road


def test_what_is_kept_for_homes_can_be_dug_but_not_built_on_and_the_wilds_are_free(world):
    who = world.comes("Ada")
    across, along = lots.SQUARES[150]
    x, y = START[0][0] + across * lots.SIDE, START[0][1] + along * lots.SIDE
    moved(world, who, x, y)
    assert not crafts.may_build(who, x, y) and "kept for homes" in crafts.why_not_built(who, x, y) and dig(who, *DOWN)
    far = START[0][0] + (lots.RINGS + 2) * lots.SIDE
    free = next(at for at in ((far + n * 64 * M, START[0][1]) for n in range(30)) if not crafts.why_not_built(who, *at))
    assert crafts.may_build(who, *free) and who.ground.lots.at(*free) is None


def test_a_home_is_never_sent_and_what_became_of_it_is(tmp_path):
    store = Store(SEED, tmp_path)
    world = World(store)
    a = world.comes("Ada")
    lot = a.ground.lots.of(a.mark)
    fire, bench = piece(a.ground, lot, "campfire"), piece(a.ground, lot, "bench")
    moved(world, a, fire.x, fire.y - M)
    assert batter(a, fire.number)
    moved(world, a, bench.x, bench.y - M)
    chest = piece(a.ground, lot, "chest")
    for each in (a, world.theirs(a)):
        each.life.bag = with_more(each.life.bag, PLANK, 5)
    moved(world, a, chest.x, chest.y - M)
    assert keep(a, chest.number, PLANK, 5)
    world.goes_on(a)
    assert not a.link.refused
    said = world.server.join("Cy", Body(*START[0], 0))
    assert [work.number for work in said.works] == [chest.number] and said.razed == (fire.number,) and len(pack(said.lots)) < 400
    assert store.razed() == {fire.number} and len(store.works()) == 1
    world.server.leave(a.number)
    again = World(store)
    assert again.server._ground.lots.all == world.server._ground.lots.all
    here = again.server._ground.works.all
    assert here[chest.number].bag == (PLANK, 5) and fire.number not in here and here[bench.number] == bench
    back = again.comes("ADA", START[1])  # the same person, whatever start they name
    assert back.ground.lots.of(back.mark) == lot and fire.number not in back.ground.works.all and back.ground.works.all[chest.number].bag == (PLANK, 5)
    store.close()


def test_a_home_far_away_is_put_up_once_one_comes_near(world):
    a, b = world.comes("Ada"), world.comes("Bo", START[1])
    lot = a.ground.lots.of(a.mark)
    world.goes_on(a, b)
    assert b.ground.lots.all[lot.key] == lot and lot.key not in b.ground.lots.put_up
    bench = piece(a.ground, lot, "bench")
    moved(world, a, bench.x, bench.y - M)
    assert batter(a, bench.number)
    world.goes_on(a, b)
    moved(world, b, lot.x, lot.y)
    here = world.server._ground.works.all
    assert lot.key in b.ground.lots.put_up and bench.number not in b.ground.works.all
    assert {number: work for number, work in here.items() if number in begun(a.ground, lot)} == {number: work for number, work in b.ground.works.all.items() if number in begun(a.ground, lot)}


def test_a_home_that_nobody_ever_touched_goes_to_the_next(tmp_path):
    store = Store(SEED, tmp_path)
    world = World(store)
    a, b = world.comes("Ada"), world.comes("Bo")
    first, second = a.ground.lots.of(a.mark), b.ground.lots.of(b.mark)
    bench = piece(b.ground, second, "bench")
    moved(world, b, bench.x, bench.y - M)
    assert batter(b, bench.number)
    world.goes_on(b)
    for who in (a, b):
        world.server.leave(who.number)
    c = world.comes("Cy")
    assert c.ground.lots.of(c.mark).key not in (first.key, second.key)  # they may come back
    with store._db:
        store._db.execute("UPDATE people SET left = ?", (time.time() - lots.AWAY - 60,))
    d = world.comes("Di")
    assert d.ground.lots.of(d.mark).key == first.key and world.server._ground.lots.of(b.mark) == second and world.server._ground.lots.of(a.mark) is None
    world.goes_on(c, d)
    assert c.ground.lots.all == world.server._ground.lots.all and store.lots() and not {lot.owner for lot in store.lots()} & {a.mark}
    store.close()


def test_a_home_does_not_wait_long_for_whoever_only_looked_in(tmp_path):
    """Or else names that nobody plays could take all the land there is."""
    store = Store(SEED, tmp_path)
    world = World(store)
    a, b = world.comes("Ada"), world.comes("Bo")
    first, second = a.ground.lots.of(a.mark), b.ground.lots.of(b.mark)
    world.theirs(b).life.lived = lots.VISIT  # and Bo has really played
    for who in (a, b):
        world.server.leave(who.number)

    def ago(seconds):
        with store._db:
            store._db.execute("UPDATE people SET left = ?", (time.time() - seconds,))

    ago(lots.AFTER_VISIT - 60)
    c = world.comes("Cy")
    assert c.ground.lots.of(c.mark).key not in (first.key, second.key)
    ago(lots.AFTER_VISIT + 60)
    d = world.comes("Di")
    held = world.server._ground.lots
    assert d.ground.lots.of(d.mark).key == first.key and held.of(b.mark) == second and held.of(a.mark) is None
    a = world.comes("Ada")  # she comes back after all, and begins at another home, not in the garden of the one who has hers now
    mine = a.ground.lots.of(a.mark)
    bed = lots.bed(begun(a.ground, mine))
    assert mine.key not in (first.key, second.key)
    assert (a.body.x, a.body.y) == lots.doorstep(a.ground, mine)[:2] and (a.life.bed_x, a.life.bed_y) == (bed.x, bed.y)
    world.goes_on(a, d)
    assert a.ground.lots.all == held.all
    store.close()


def test_whoever_only_looked_in_keeps_a_home_they_changed(tmp_path):
    store = Store(SEED, tmp_path)
    world = World(store)
    a = world.comes("Ada")
    lot = a.ground.lots.of(a.mark)
    bench = piece(a.ground, lot, "bench")
    moved(world, a, bench.x, bench.y - M)
    assert batter(a, bench.number)
    world.goes_on(a)
    world.server.leave(a.number)
    with store._db:
        store._db.execute("UPDATE people SET left = ?", (time.time() - lots.AFTER_VISIT - 60,))
    world.comes("Bo")
    assert world.server._ground.lots.of(a.mark) == lot
    store.close()


def test_no_player_hurts_another_on_anybodys_land_nor_from_it(world):
    a, b = world.comes("Ada"), world.comes("Bo")
    lot = a.ground.lots.of(a.mark)
    far = START[0][0] + (lots.RINGS + 3) * lots.SIDE, START[0][1]
    for mine, yours, hurts in (((lot.x, lot.y), (lot.x + M, lot.y), False), (far, (lot.x, lot.y), False), ((lot.x, lot.y), far, False), (far, (far[0] + M, far[1]), True)):
        moved(world, a, *mine)
        moved(world, b, *yours)
        told = len(world.server.guests[b.number].told)
        world.server._fight(a.number, b.number, 100, (a.body.x, a.body.y, a.body.z))
        assert (len(world.server.guests[b.number].told) > told) is hurts


def test_whoever_falls_on_somebodys_land_gets_their_things_back(world):
    a, b = world.comes("Ada"), world.comes("Bo")
    lot = a.ground.lots.of(a.mark)
    at = lot.x + 40 * M, lot.y
    for owner, theirs in ((a.mark, False), (b.mark, True), (0, True)):
        lies = wards.heap((PLANK, 3), *at, LAND.height(*at), 7 + owner % 5, owner).now
        assert (crafts.barring(b, lies) is None) is theirs and crafts.barring(a, lies) is None


def test_a_bang_does_nothing_to_the_land_of_another(world):
    a, b = world.comes("Ada"), world.comes("Bo")
    lot, server = a.ground.lots.of(a.mark), world.server
    wall = piece(a.ground, lot, "wall")
    server._dent(wall, 50, b.number)
    assert server._ground.works.all[wall.number].hurt == 0 and server._spared(wall.x, wall.y, wall.owner, b.mark) and not server._spared(wall.x, wall.y, wall.owner, a.mark)
    server.leave(b.number)
    server._dent(wall, 50, b.number)  # and it is no use to throw something and be gone
    assert server._ground.works.all[wall.number].hurt == 0
    server._dent(wall, 50, a.number)
    assert server._ground.works.all[wall.number].hurt > 0


def test_a_world_without_homes_is_as_it_was():
    world = World(homes=())
    who = world.comes("Ada")
    assert not who.ground.lots.all and (who.body.x, who.body.y) == START[0] and not who.ground.works.all and crafts.may_build(who, *START[0])


def test_what_is_said_of_land_goes_over_the_line():
    lot = Lot(0, 2, -3, 5, "Ada", 1, 2, 3, (7, 8))
    for what in (Grant(lot, None), Grant(None, lot), Grant(replace(lot, friends=()), lot), Mark(1, None, None)):
        assert unpack(pack(what)) == what
