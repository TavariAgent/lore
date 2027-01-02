"""Honest players never notice the server. Everyone else is put back."""

import random
from dataclasses import replace

import pytest

from world_base.world.actions import DIG, LOOK, blast, dig, walk
from world_base.world.biomes import find_home
from world_base.world.body import TICKS, UNIT, Body
from world_base.world.cells import Removal
from world_base.world.confirm import BANK, BUNDLE, LocalPost, Person, Server, confirm, enter, seal
from world_base.world.ground import Ground
from world_base.world.ring import STEPS_PER_M as M

SEED = 2026
HOME = 30621687808, 29370327040  # level, dry and open. Not `find_home`, for it rains there, on a slope
HEATH = 30646820864, 29323489280  # open grass with nothing on it, for whoever needs room
LAND = Ground(SEED)
DOWN = (0, 0, -LOOK)


class Table:
    """A server, its players, and a clock that only moves when we say so."""

    def __init__(self, lag=0.0):
        self.now, self.lag = 0.0, lag
        self.server = Server(LAND.twin(), self.clock, dev=True)

    def clock(self):
        return self.now

    def sit(self, east=0):
        x, y = HOME[0] + east, HOME[1]
        return enter(self.server, Body(x, y, LAND.height(x, y), grounded=True), LAND.twin(), self.lag, self.clock)

    def guest(self, link):
        return self.server.guests[link.number]

    def pass_time(self, *people, ticks=BUNDLE, wish=(0, 0, 0, False, False, False, False)):
        for _ in range(ticks):
            self.now += 1 / TICKS
            for who in people:
                assert walk(who, *wish)
                who.link.listen()


def holes(ground):
    return ground.field._removals, ground.field._woken


def test_an_honest_player_is_always_right():
    table, dice = Table(lag=0.08), random.Random(1)
    me, link = table.sit()
    struck = 0
    for turn in range(150):
        table.pass_time(me, ticks=dice.randint(1, 20), wish=(
            dice.randint(-700, 700), dice.randint(-700, 700), 0, dice.random() < 0.3, dice.random() < 0.5, turn % 7 == 0, turn % 5 == 0))
        struck += dig(me, *DOWN) if turn % 2 else blast(me, dice.randint(DIG, 10**9), *DOWN)
    table.pass_time(me, ticks=64)
    guest = table.guest(link)
    assert struck > 50 and len(table.server.news) == struck
    assert link.refused == guest.refused == 0 and link.confirmed > 150 and not guest.flags
    assert holes(me.ground) == holes(table.server._ground)


def test_a_teleport_is_undone_and_flagged():
    table = Table(lag=0.05)
    me, link = table.sit()
    table.pass_time(me)
    me.body.x += 50 * M
    table.pass_time(me, ticks=40)
    assert abs(me.body.x - HOME[0]) < M and link.refused == 1
    assert table.guest(link).flags == ["a different outcome"]
    table.pass_time(me, ticks=64)  # and life goes on
    assert link.refused == 1 and table.guest(link).person.tick > 80


def test_a_hole_nobody_paid_for_is_filled_in_again():
    table = Table()
    me, link = table.sit()
    untouched = holes(LAND.twin())
    me.carve(Removal(HOME[0], HOME[1], me.body.z, 30 * M))
    dig(me, *DOWN)
    table.pass_time(me)
    assert link.refused == 1 and not table.server.news
    assert holes(me.ground) == holes(table.server._ground) == untouched


def test_faster_than_time():
    table = Table()
    me, link = table.sit()
    for _ in range(BANK + 5 * BUNDLE):  # the clock stands still
        walk(me, UNIT, 0, 0, False, True, False, False)
    link.listen()
    guest = table.guest(link)
    assert guest.flags == ["faster than time"] and guest.person.tick == me.tick == BANK


@pytest.mark.parametrize("call, says", [
    (("walk", (5 * UNIT, 0, 0, 0, 0, 0, 0)), "walk: not possible"),
    (("dig", (0, 0, -9 * LOOK)), "dig: not possible"),
    (("dig", (0, 0, LOOK)), "dig: not possible"),  # the sky
    (("blast", (10**15, *DOWN)), "blast: not possible"),
    (("walk", (1, 2)), "walk: makes no sense"),
    (("walk", (1, 2, 3.5, 0, 0, 0, 0)), "walk: makes no sense"),
    (("walk", (10**5000, 0, 0, 0, 0, 0, 0)), "walk: makes no sense"),
    (("fly_to_the_moon", ()), "no such action"),
])
def test_forged_requests(call, says):
    table = Table()
    me, link = table.sit()
    dig(me, *DOWN)
    link.send()
    link.listen()
    guest = table.guest(link)
    before = guest.person.state()
    from world_base.world.confirm import Packet
    assert not table.server.confirm(Packet(link.number, guest.last, 0, (call,), 0))
    assert guest.flags == [says] and guest.person.state() == before


def test_one_strike_per_rest():
    me, _ = Table().sit()
    assert dig(me, *DOWN) and not dig(me, *DOWN)


def test_no_packet_counts_twice():
    table = Table()
    me, link = table.sit()
    kept = []
    honest = LocalPost(table.server, link.number, 0.0, table.clock)
    link._post = type("Tap", (), {"send": lambda _, p: (kept.append(p), honest.send(p))[0],
                                  "collect": lambda _: honest.collect()})()
    dig(me, *DOWN)
    table.pass_time(me)
    state = table.guest(link).person.state()
    assert not table.server.confirm(kept[0]) and not table.server.confirm(replace(kept[0], who=99))
    assert table.guest(link).person.state() == state and len(table.server.news) == 1


def test_digging_the_floor_from_under_someone_is_nobodys_fault():
    table = Table(lag=0.1)
    (me, mine), (you, yours) = table.sit(), table.sit(east=2 * M)
    table.pass_time(me, you)
    assert blast(me, 10**9, *DOWN)
    table.pass_time(me, you, ticks=3 * TICKS)
    guest = table.guest(yours)
    assert yours.refused == guest.refused > 0 and not guest.flags  # put right, not blamed
    assert mine.refused == 0 and me.body.z < LAND.height(*HOME) - 3 * M
    assert holes(me.ground) == holes(you.ground) == holes(table.server._ground)
    assert guest.person.body.z == you.body.z < LAND.height(*HOME) - 2 * M


def test_waiting_on_the_truth():
    table, heard = Table(lag=0.1), []
    me, link = table.sit()
    dig(me, *DOWN)
    link.when_true(lambda: heard.append("dug"))
    table.pass_time(me, ticks=BUNDLE)
    assert heard == []
    table.pass_time(me, ticks=20)
    assert heard == ["dug"]
    me.body.z += 10 * M
    dig(me, *DOWN)
    walk(me, 0, 0, 0, False, False, False, False)
    link.when_true(lambda: heard.append("cheated"))
    table.pass_time(me, ticks=40)
    assert heard == ["dug"] and link.refused == 1


def test_a_latecomer_finds_the_holes():
    table = Table()
    me, _ = table.sit()
    blast(me, 10**8, *DOWN)
    table.pass_time(me)
    you, link = table.sit()
    link.listen()
    assert holes(you.ground) == holes(me.ground)


def test_actions_take_whole_numbers_and_one_name_each():
    me = Person(Body(*HOME, 0), LAND)
    with pytest.raises(TypeError):
        walk(me, 0.5, 0, 0, False, False, False, False)
    with pytest.raises(ValueError):
        confirm(lambda who: True) and confirm(lambda who: True)


def test_a_seal_covers_everything():
    me, link = Table().sit()
    first = seal(1, (("dig", DOWN),), me)
    assert first == seal(1, (("dig", DOWN),), me)
    assert first != seal(2, (("dig", DOWN),), me) and first != seal(1, (), me)
    me.body.z += 1
    assert first != seal(1, (("dig", DOWN),), me)


def test_a_hole_moves_nobody_who_is_not_over_it():
    from world_base.world.impact import crater
    ground = LAND.twin()
    x, y = HOME
    spots = [(x + i * 700, y + j * 900) for i in range(-18, 19, 3) for j in range(-14, 15, 2) if max(abs(i * 700), abs(j * 900)) > 2 * M]
    before = [ground.footing(a, b, ground.height(a, b)) for a, b in spots]
    ground.field.remove(crater(x, y, ground.height(x, y) - 10, 0, DIG))
    assert before == [ground.footing(a, b, ground.height(a, b)) for a, b in spots]
