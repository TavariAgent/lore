"""Building: where pieces join, how an outline goes away again, and that neither takes long."""

import math
import random
import time

import pytest

from world_base.tests.test_confirm import LAND, Table
from world_base.tests.test_things import give, put, quiet, settle
from world_base.view import joints
from world_base.view.hands import planned, taken
from world_base.view.joints import period, sort_of
from world_base.view.plans import SLIP, WARNS, Plans, marked, own
from world_base.world import crafts, ruins, things
from world_base.world.body import EYE, TICKS
from world_base.world.confirm import enter
from world_base.world.crafts import MOST_GONE, batter, bring, lock, outline, unlock, unplan
from world_base.world.magic import LOOK
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.things import MOST, PLANK, count
from world_base.world.works import BY_NAME, PIECES, Work, numbered, settled

E8 = M // 8
FREE = {"bench", "furnace", "anvil", "chest", "bed", "torch", "campfire", "brazier", "cauldron", "hand cart", "spring cart", "air screw", "tanning rack", "loom"}  # these stand where one likes


def eye_of(who):
    return who.body.x, who.body.y, who.body.z + EYE


def look_at(who, x, y, z):
    """The way from somebody's eye to a place."""
    way = [to - at for to, at in zip((x, y, z), eye_of(who), strict=True)]
    long = math.sqrt(sum(part * part for part in way))
    return tuple(round(part * LOOK / long) for part in way)


def lay(who, name, x, y, z, turn=0, stands=False, owner=None):
    """Something that is there already, on this side alone."""
    kind = BY_NAME[name]
    number = numbered(kind, x, y, z, turn)
    who.ground.works.put(number, Work(number, kind, x, y, z, turn, who.mark if owner is None else owner, stands=stands))
    return who.ground.works.all[number]


def level(who, up=0):
    """The nearest place on the grid under somebody, a little over the ground, so that no slope is in the way."""
    x, y, z = settled(who.body.x, who.body.y, who.body.z + up)
    return x, y, z


def hang(who, name, at, turn=0, lift=0, **more):
    return planned(who, eye_of(who), look_at(who, *at), BY_NAME[name], turn, lift, **more)


def put_down(table, who, name, at, turn=0, **more):
    spot, good = hang(who, name, at, turn, **more)
    assert good and outline(who, *spot), (name, spot)
    settle(table, who, ticks=TICKS // 4)
    return spot


# ---- taking outlines away


def two(east=M):
    table = Table()
    one, _ = table.sit()
    other, _ = enter(table.server, one.body.__class__(one.body.x + east, one.body.y, one.body.z, grounded=True), LAND.twin(), 0, table.clock, "Sly")
    for who in (one, other):
        who.admin = table.guest(who.link).person.admin = False
    return table, one, other


def planted(table, who, name, east, north, *others):
    x, y, z = settled(who.body.x + east, who.body.y + north, who.body.z)
    assert outline(who, BY_NAME[name], x, y, z, 0)
    settle(table, who, *others, ticks=TICKS // 2)
    return numbered(BY_NAME[name], x, y, z, 0)


def test_an_outline_goes_from_as_far_off_as_it_came():
    table, who, other = two()
    far, near = planted(table, who, "wall", 0, 13 * M, other), planted(table, who, "post", 2 * M, 0, other)
    assert not batter(who, far)  # too far for hands
    assert not unplan(other, far) and not unplan(other, near)  # not theirs
    assert unplan(who, far)
    settle(table, who, other, ticks=TICKS)
    assert far not in other.ground.works.all and far not in table.server._ground.works.all and near in who.ground.works.all
    put(table, who, who.body.x, who.body.y - 16 * M)
    assert not unplan(who, near)  # farther than one may put one down
    table.guest(other.link).person.admin = other.admin = True
    assert unplan(other, near)
    settle(table, who, other, ticks=TICKS)
    assert not who.ground.works.all and not table.server._ground.works.all


def test_what_stands_never_goes_that_way():
    table, who, other = two()
    number = planted(table, who, "post", 2 * M, 0, other)
    give(table, who, (PLANK, 2))
    assert bring(who, number)
    settle(table, who, other, ticks=TICKS)
    table.guest(who.link).person.admin = who.admin = True
    assert who.ground.works.all[number].stands and not unplan(who, number)


def test_what_was_brought_comes_back_and_nothing_is_lost_or_doubled():
    table, who, friend = two()
    number = planted(table, who, "wall", 0, 2 * M, friend)
    give(table, who, (PLANK, 3))
    give(table, friend, (PLANK, 2))
    for each in (who, friend):
        assert bring(each, number)
        settle(table, who, friend, ticks=TICKS)
    twin = table.guest(who.link).person
    for bag, fits in (((PLANK, MOST - 4), False), (tuple(part for thing in range(1000, 1100) for part in (thing, 1)), False), ((PLANK, MOST - 5), True)):
        quiet(table, who, friend)
        who.life.bag = twin.life.bag = bag
        assert ("no room" in crafts.why_not_unplan(who, who.ground.works.all[number])) is not fits
        if not fits:
            assert not unplan(who, number) and who.life.bag == bag and count(who.ground.works.all[number].bag, PLANK) == 5
    assert unplan(who, number) and not unplan(who, number)
    settle(table, who, friend, ticks=TICKS)
    assert who.life.bag == twin.life.bag == (PLANK, MOST) and not friend.life.bag and not table.server._ground.works.all


def test_nobody_empties_an_outline_from_afar():
    """What lies in one may be somebody else's by now, so whoever wants it has to come for it, like any thief."""
    table, who, friend = two(9 * M)
    number, bare = planted(table, who, "wall", 9 * M, 2 * M, friend), planted(table, who, "wall", 9 * M, 4 * M, friend)
    give(table, friend, (PLANK, 5))
    assert bring(friend, number)
    settle(table, who, friend, ticks=TICKS)
    assert "Step up" in crafts.why_not_unplan(who, who.ground.works.all[number]) and not unplan(who, number) and not unplan(who, bare, number)
    assert bare in who.ground.works.all and not who.life.bag  # all of them or none
    here, stay = own(who)
    assert [work.number for work in here] == [bare] and stay == 1
    table.guest(who.link).person.admin = who.admin = True
    assert not unplan(who, number)  # nor does an admin
    put(table, who, who.body.x + 8 * M, who.body.y)
    assert unplan(who, number, bare)
    settle(table, who, friend, ticks=TICKS)
    assert who.life.bag == table.guest(who.link).person.life.bag == (PLANK, 5) and not table.server._ground.works.all


def test_a_lock_holds_and_nonsense_does_nothing():
    table, who, other = two()
    number = planted(table, who, "chest", 0, 2 * M, other)
    assert lock(who, number, 0, 1, 2, 3, 4)
    settle(table, who, other, ticks=TICKS)
    assert unlock(other, number, 0, 1, 2, 3, 4)
    settle(table, who, other, ticks=3 * TICKS)
    assert number in other.life.keys and not unplan(other, number)  # a key opens it, but it is still not theirs
    for numbers in ((), (number, number), (number, 5), (-1,), tuple(range(MOST_GONE + 1))):
        assert not unplan(who, *numbers)
    assert unplan(who, number)
    settle(table, who, other, ticks=TICKS)
    assert not table.server._ground.works.all and not table.server._codes


@pytest.mark.parametrize("first", ("who brings", "who takes away"))
def test_a_race_for_an_outline_ends_the_same_on_both_sides(first):
    """Somebody brings planks in the moment another takes the outline away. The later one is refused, and no plank is lost."""
    table, who, friend = two()
    number = planted(table, who, "wall", 0, 2 * M, friend)
    give(table, friend, (PLANK, 5))
    quiet(table, who, friend)
    assert bring(friend, number) and unplan(who, number)
    order = (friend, who) if first == "who brings" else (who, friend)
    for _ in range(6):
        table.pass_time(*order)
        table.server.live()
    assert [each.link.refused for each in order] == [0, 1]
    assert not who.life.bag and count(friend.life.bag, PLANK) == (0 if first == "who brings" else 5)
    left = {ground.works.all[number].bag if number in ground.works.all else None for ground in (who.ground, friend.ground, table.server._ground)}
    assert left == ({(PLANK, 5)} if first == "who brings" else {None})


def test_a_press_takes_one_and_only_a_long_one_takes_all():
    table, who, other = two()
    mine = [planted(table, who, "block", (i % 5 - 2) * M, (2 + i // 5) * M, other) for i in range(20)]
    theirs = planted(table, other, "post", 3 * M, 0, who)
    plans = Plans()
    work = who.ground.works.all[mine[7]]

    def hold(ticks, held=True):
        gone, said = [], []
        for _ in range(ticks):
            table.pass_time(who, other, ticks=1)
            works, words = plans.hold(who, held)
            gone += works
            said += [words] if words[0] else []
        return gone, said

    plans.see(who, eye_of(who), look_at(who, work.x, work.y, work.z + M // 8))
    first = plans.marked
    assert first is not None and first.number in mine and "[unbuild]" in plans.lines(who, (0, *level(who), 0), True, 0)[-1][0]
    assert plans.press() == ""
    gone, _ = hold(SLIP + WARNS - 4)
    assert gone == [first] and len(plans.going) == 19 and theirs not in plans.going  # it shows what would go
    assert "All 19" in plans.lines(who, (0, *level(who), 0), True, 0)[0][0]
    assert hold(3 * TICKS, held=False) == ([], []) and not plans.going  # let go in time, and all of it stays
    assert sum(number in who.ground.works.all for number in mine) == 19
    plans.see(who, eye_of(who), (0, 0, LOOK))
    assert plans.marked is None and plans.press()
    gone, said = hold(SLIP + WARNS + TICKS)
    assert len(gone) == 19 and said == [("19 outlines gone", "")]
    assert hold(TICKS, held=False) == ([], [])  # and it is said once
    settle(table, who, other, ticks=TICKS)
    assert list(table.server._ground.works.all) == [theirs] and who.link.refused == 0


def test_the_one_that_goes_is_the_one_looked_at():
    table, who, other = two()
    x, y, z = level(who)
    near, far = lay(who, "wall", x, y + 3 * M, z), lay(who, "wall", x, y + 8 * M, z)
    look = look_at(who, x, y + 3 * M, z + 2 * M)
    assert marked(who, eye_of(who), look) == near
    who.ground.works.put(near.number, Work(near.number, near.kind, near.x, near.y, near.z, 0, other.mark))
    assert marked(who, eye_of(who), look) == far  # through somebody else's
    who.ground.works.put(near.number, Work(near.number, near.kind, near.x, near.y, near.z, 0, who.mark, stands=True))
    assert marked(who, eye_of(who), look) is None  # but not through a wall
    assert marked(who, eye_of(who), look_at(who, x, y + 3 * M, z - 3 * M)) is None


# ---- joints


def test_what_a_piece_is_follows_from_its_boxes():
    sorts = {name: {PIECES[kind].name for kind in range(len(PIECES)) if sort_of(kind) == name} for name in ("floor", "wall", "roof", "stairs", "post", "block", "leaf", "torch", "")}
    assert sorts[""] == FREE | {piece.name for piece in PIECES if piece.wild}
    assert sorts["floor"] == {"floor", "stone floor", "volcanic floor", "glass floor", "iron floor"}
    assert sorts["wall"] == {*(f"{of}{name}" for of in ("", "stone ") for name in ("wall", "window", "doorway", "half wall", "beam", "gable")), "fence", "volcanic wall", "glass wall", "glass window", "ice wall",
                             "iron wall", "steel wall", "earth wall", "rubble wall"}
    assert sorts["leaf"] == {"door", "gate", "iron door", "steel door"} and sorts["torch"] == {"wall torch"} and sorts["roof"] == {"roof"}
    assert sorts["stairs"] == {"stairs", "stone stairs"} and sorts["post"] == {"post", "stone post"}
    assert sorts["block"] == {"block", "stone block", "cube", "stone cube", "volcanic rock", "glass block", "glass cube", "ice", "earth block", "earth cube", "rubble block"}


BASE = {"floor": "floor", "wall": "floor", "roof": "wall", "stairs": "floor", "post": "floor", "block": "same", "leaf": "doorway", "torch": "wall"}  # what each looks for first


@pytest.mark.parametrize("turned", range(4))
def test_every_kind_joins_whichever_way_it_and_the_other_are_turned(turned):
    """All that join do, at every place they have, and the rules take each. What stands and what is only an outline count alike."""
    table = Table()
    who, _ = table.sit()
    x, y, z = level(who, M // 2)
    works = who.ground.works
    for kind, piece in enumerate(PIECES):
        if not sort_of(kind):
            continue
        base = piece.name if BASE[sort_of(kind)] == "same" else BASE[sort_of(kind)]
        for stands in (False, True):
            old = lay(who, base, x + 5 * M // 2, y + 4 * M, z, turned, stands)  # aslant, so that no wall is seen from its end
            table_ = joints._table(kind, old.kind, turned)
            assert len(table_), piece.name
            for turn in range(4):
                found = set()
                for looks_x, looks_y, looks_z, *_ in table_.tolist():
                    look = look_at(who, old.x + looks_x, old.y + looks_y, old.z + looks_z)
                    spot, good = planned(who, eye_of(who), look, kind, turn, 0)
                    if good and any(tuple(row[3:6]) == (spot[1] - old.x, spot[2] - old.y, spot[3] - old.z) and (row[6] - spot[4]) % period(kind) == 0 for row in table_.tolist()):
                        found.add(spot)
                        assert crafts.outline.__wrapped__(who, *spot), (piece.name, spot)  # the rule itself
                        works.put(numbered(*spot), None)
                        who.deeds.clear()
                        who.ready = 0
                assert found, (piece.name, base, turned, turn, stands)
            works.put(old.number, None)


@pytest.mark.parametrize("name", sorted(FREE))
def test_furniture_stands_where_one_looks(name):
    table = Table()
    who, _ = table.sit()
    x, y, z = level(who)
    lay(who, "floor", x, y + 3 * M, z)
    for east in range(-2, 3):
        at = x + east * M // 2, y + 3 * M, z
        on, off = hang(who, name, at), hang(who, name, at, snap=False)
        assert on[1] and max(abs(on[0][1] - at[0]), abs(on[0][2] - at[1])) <= M // 2 and on[0][1:3] == off[0][1:3]


def test_whatever_hangs_there_in_blue_goes_down():
    """However one looks, builds and turns: if the outline says it may, the rules say so too, and no two are in one place."""
    dice, table = random.Random(5), Table()
    who, link = table.sit()
    who.admin = table.guest(link).person.admin = False
    kinds, laid = [kind for kind, piece in enumerate(PIECES) if not piece.wild], 0
    for _ in range(500):
        look = look_at(who, who.body.x + dice.randint(-7 * M, 7 * M), who.body.y + dice.randint(-7 * M, 7 * M), who.body.z + dice.randint(-M, 5 * M))
        kind = dice.choice(kinds)
        spot, good = planned(who, eye_of(who), look, kind, dice.randrange(4), dice.choice((0, 0, 0, M // 4, -M // 4, M)), dice.random() < 0.9, dice.random() < 0.2)
        if good:
            assert spot[1:4] == settled(*spot[1:4]) and outline(who, *spot), spot
            laid += 1
            if laid == crafts.MOST_PLANS:
                break
            settle(table, who, ticks=TICKS // 8)
    assert laid == crafts.MOST_PLANS and crafts.crowded(who, who.body.x, who.body.y)
    settle(table, who, ticks=TICKS)
    assert not outline(who, BY_NAME["post"], *level(who), 0) and link.refused == 0
    seen = set()
    for work in table.server._ground.works.all.values():
        name = work.kind, work.x, work.y, work.z, work.turn % period(work.kind)
        assert name not in seen
        seen.add(name)


def test_a_small_house_is_laid_out_without_fiddling():
    """A floor, four walls with a doorway, its door, a roof and a second room. One stands still, looks about and clicks: no key turns or lifts anything."""
    table = Table()
    who, _ = table.sit()
    x, y, z = level(who)
    y += 3 * M
    floor = put_down(table, who, "floor", (x, y, z))
    x, y, z = floor[1:4]
    half = 3 * M // 2
    turn, walls = 0, []
    for name, east, north in (("wall", 0, half), ("wall", half, 0), ("wall", -half, 0), ("doorway", 0, -half)):  # look near the middle of each edge, not at it
        spot = put_down(table, who, name, (x + east * 3 // 4, y + north * 3 // 4, z), turn)
        assert spot[1:4] == (x + east, y + north, z) and spot[4] % 2 == (east != 0), (name, spot)
        turn = spot[4]
        walls.append(spot)
    door = put_down(table, who, "door", (x, y - half, z + M), turn)
    assert door[1:4] == walls[3][1:4]
    roof = put_down(table, who, "roof", (x, y, z + 3 * M), 0)
    assert roof[1:4] == (x, y, z + 3 * M)
    beside = put_down(table, who, "floor", (x + 2 * half, y, z), 0)
    assert beside[1:4] == (x + 2 * half, y, z)
    on = put_down(table, who, "wall", (x + 2 * half, y + half, z), 0)  # and on in line
    assert on[1:4] == (x + 2 * half, y + half, z)
    settle(table, who, ticks=TICKS)
    assert len(table.server._ground.works.all) == 9 and who.link.refused == 0
    assert not taken(who, (BY_NAME["wall"], x, y, z, 0)) and taken(who, (BY_NAME["window"], *walls[0][1:]), strictly=False)


def test_what_goes_where_a_builder_looks():
    table = Table()
    who, _ = table.sit()
    x, y, z = level(who, M // 4)
    y += 4 * M
    half = 3 * M // 2
    lay(who, "floor", x, y, z)
    assert hang(who, "post", (x + half, y + half, z))[0][1:4] == (x + half, y + half, z)
    wall = lay(who, "wall", x, y + half, z)
    top = z + 3 * M
    assert hang(who, "wall", (x, y + half, top))[0][1:4] == (x, y + half, top)  # on top of it
    assert hang(who, "wall", (x + half, y + half, z + half), 0)[0][1:] == (x + 2 * half, y + half, z, 0)  # on in line
    assert hang(who, "wall", (x + half, y + half, z + half), 1)[0][1:] == (x + half, y, z, 1)  # or round the corner, where the floor is
    assert hang(who, "floor", (x, y + half // 2, top))[0][1:4] == (x, y, top)  # level with the wall, for the next ones to stand on
    assert hang(who, "beam", (x, y + half, top))[0][1:4] == (x, y + half, top)
    for turn in range(4):
        assert hang(who, "roof", (x, y + half // 2, top), turn)[0][1:] == (x, y, top, turn)  # it climbs the way one turned it
    torch = hang(who, "wall torch", (x + M, y + half, z + M))[0]
    assert torch[2] == wall.y - M // 2 and torch[4] == 0  # on our side of it, and its back to it
    stairs = hang(who, "stairs", (x, y, z), 0)[0]
    assert stairs[1:] == (x, y, z, 0)
    laid = lay(who, "stairs", *stairs[1:])
    assert hang(who, "stairs", (x, laid.y + half, laid.z + 2 * M), 0)[0][1:4] == (x, y + 3 * M, z + 2 * M)


def test_a_roof_finds_its_other_half():
    table = Table()
    who, _ = table.sit()
    x, y, z = level(who, 2 * M)
    roof = lay(who, "roof", x, y + 4 * M, z, 1)  # it climbs to the west
    ridge = x - 3 * M // 2, y + 4 * M, z + 18 * E8
    assert hang(who, "roof", ridge, 3, firm=True)[0][1:] == (x - 3 * M, roof.y, z, 3)
    assert hang(who, "roof", ridge, 1, firm=True)[0][1:] == (x - 3 * M, roof.y, z + 18 * E8, 1)


def test_turning_by_hand_and_going_without():
    table = Table()
    who, _ = table.sit()
    x, y, z = level(who)
    y += 3 * M
    lay(who, "floor", x, y, z)
    edge = x + 5 * M // 4, y, z
    plans = Plans()
    spot, _ = hang(who, "wall", edge, 0)
    assert spot[4] == 1 and spot[1] == x + 3 * M // 2  # it turned by itself
    turned = plans.turn(who, spot, 0)
    assert turned == 2 and plans.firm
    assert hang(who, "wall", edge, turned, firm=True)[0][4] == 2  # and now it is as we turned it
    loose, good = hang(who, "wall", (x + M, y, z), 0, snap=False)
    assert good and loose[1:] == (x + M, y, z, 0)
    lifted, _ = hang(who, "wall", edge, 0, lift=M // 2)
    assert lifted[1:4] == (*spot[1:3], z + M // 2)
    way = lay(who, "doorway", x, y - 3 * M // 2, z)
    door = BY_NAME["door"], way.x, way.y, way.z, 0
    assert plans.turn(who, door, 0) == 2  # the other way round in its frame, not across it


def test_the_rules_come_before_the_joints(monkeypatch):
    table = Table()
    who, link = table.sit()
    who.admin = False
    x, y, z = level(who)
    lay(who, "floor", x, y + 3 * M, z)
    at = x, y + 3 * M + 5 * M // 4, z
    assert hang(who, "wall", at)[1]
    for ground in (who.ground,):
        ground.commons = ((x, y),)
    assert not hang(who, "wall", at)[1]
    assert "everyone's" in Plans().lines(who, hang(who, "wall", at)[0], False, 0)[1][0]
    who.ground.commons = ()
    monkeypatch.setattr(ruins, "site", lambda seed, *at: ruins.Site(x, y, 30 * M, 0, 0))
    assert not hang(who, "wall", at)[1]
    assert "ruin" in Plans().lines(who, hang(who, "wall", at)[0], False, 0)[1][0]


def test_an_upper_floor_that_is_only_planned_carries():
    """One looks down on it from above, and what goes there stands on it, not on the ground below."""
    table = Table()
    who, _ = table.sit()
    x, y, z = level(who, 3 * M)
    lay(who, "floor", x, y + 2 * M, z)
    who.body.z = z + M // 2
    spot, good = hang(who, "chest", (x, y + 2 * M, z))
    assert good and spot[3] == z
    assert hang(who, "chest", (x, y + 2 * M, z), snap=False)[0][3] < z


def test_it_takes_no_time_with_much_around():
    """Two hundred pieces, and a look round. Far more than it takes, so that a busy computer does not matter."""
    table = Table()
    who, _ = table.sit()
    x, y, z = level(who)
    for i in range(200):
        lay(who, ("floor", "wall", "window", "stairs")[i % 4], x + (i // 4 % 7 - 3) * 3 * M, y + (i // 28 - 3) * 3 * M, z + i % 3 * 3 * M, i % 2, i % 3 > 0)
    spent = []
    for i in range(300):
        way = look_at(who, x + round(6 * M * math.sin(i / 20)), y + round(6 * M * math.cos(i / 20)), z)
        began = time.perf_counter()
        planned(who, eye_of(who), way, BY_NAME["wall"], 0, 0)
        spent.append(time.perf_counter() - began)
    assert sorted(spent)[150] < 0.002
