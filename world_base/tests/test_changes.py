"""What changes at the other end of the planet is none of our business, and a cart that is pulled changes nothing at all."""

from dataclasses import replace

from world_base.tests.test_confirm import HOME, LAND
from world_base.view.grass import FAR, Grass
from world_base.view.homes import Homes
from world_base.world import grass, things
from world_base.world.cells import Removal
from world_base.world.changes import KEPT, Changes, Watch
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.works import BY_NAME, Mark, Taken, Work

X, Y = HOME[0], HOME[1]


def piece(name, x, y, number=5, **more):
    return Work(number, BY_NAME[name], x, y, LAND.height(x, y), 0, 1, stands=True, **more)


def test_a_log_says_where_unless_too_much_has_happened():
    log = Changes()
    near, far = Watch(log), Watch(log)
    assert near.look(X, Y, 9 * M) == 1 and far.look(X + 900 * M, Y, 9 * M) == 1  # nobody has looked yet
    was = log.count
    log.note((X + M, Y))
    assert log.since(was) == [(X + M, Y)] and log.since(log.count) == []
    assert near.look(X, Y, 9 * M) == 2 == near.look(X, Y, 9 * M) and far.look(X + 900 * M, Y, 9 * M) == 1
    log.note()
    assert log.since(was) is None and far.look(X + 900 * M, Y, 9 * M) == 2
    was = log.count
    for _ in range(KEPT + 1):
        log.note((X, Y))
    assert log.since(was) is None and log.since(was + 1) == [(X, Y)] * KEPT


def test_a_cart_that_is_pulled_and_a_chest_that_is_filled_change_nothing():
    ground = LAND.twin()
    cart, chest = piece("hand cart", X, Y), piece("chest", X + 9 * M, Y, 6)
    ground.apply(Mark(5, cart, None))
    ground.apply(Mark(6, chest, None))
    was = ground.changes, ground.works.version
    for n in range(40):
        now = replace(cart, x=cart.x + M // 2)
        ground.apply(Mark(5, now, cart))
        cart = now
        full = replace(chest, bag=(things.PLANK, n + 1))
        ground.apply(Mark(6, full, chest))
        chest = full
    ground.undo(Mark(6, chest, replace(chest, bag=())))
    assert (ground.changes, ground.works.version) == was
    assert ground.works.all[5].x == X + 20 * M and not ground.works.all[6].bag and list(ground.works.rolling) == [5]
    ground.apply(Mark(6, None, chest))
    ground.apply(Mark(5, None, cart))
    assert ground.changes == was[0] + 2 and not ground.works.rolling


def test_grass_is_only_asked_again_round_what_changed():
    ground, blades = LAND.twin(), object.__new__(Grass)
    i, j = X >> grass.BITS, Y >> grass.BITS
    blades._ground, blades._deeds, blades._digs, blades._doubt, blades._at = ground, ground.changes, ground.field.digs, set(), (i, j, 1)
    blades._known = {(i + a, j + b): (0,) * 7 for a in range(-FAR, FAR + 1) for b in range(-FAR, FAR + 1)}
    ground.apply(Taken((X + 3000 * M) >> 13, Y >> 13, 0))
    ground.apply(Mark(5, piece("block", X + 500 * M, Y), None))
    ground.field.remove(Removal(X + 500 * M, Y, LAND.height(X + 500 * M, Y), M))
    blades._hear()
    assert not blades._doubt and blades._at[2] == 1  # all of that is far away
    ground.apply(Taken(i, j, grass.PLACE))
    blades._hear()
    assert (i, j) in blades._doubt and len(blades._doubt) < 200 and blades._at[2] == -1
    blades._doubt.clear()
    ground.field.remove(Removal(X + 20 * M, Y, LAND.height(X + 20 * M, Y), M))
    blades._hear()
    assert (i + 10, j) in blades._doubt and (i, j) not in blades._doubt


def test_what_is_built_far_away_is_not_gathered_again():
    ground, asked = LAND.twin(), []
    homes = object.__new__(Homes)
    homes._ground, homes._was, homes._watch, homes._count = ground, None, Watch(ground.works.log), 0
    ground.works.in_sight = lambda *at: asked.append(at) or []
    homes.update(X, Y, None)
    ground.apply(Mark(5, piece("block", X + 900 * M, Y), None))
    homes.update(X, Y, None)
    assert len(asked) == 1
    ground.apply(Mark(6, piece("block", X + 90 * M, Y, 6), None))
    homes.update(X, Y, None)
    assert len(asked) == 2
