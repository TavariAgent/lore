"""What others see of a weapon: held back, thrown along the arc that hits, and taken down again."""

import math
import random

import pytest

from world_base.view import poses
from world_base.view.people import _Actor
from world_base.world import net
from world_base.world.actions import hold_back, lower, swing
from world_base.world.blade import LOOK, angles
from world_base.world.body import TICKS
from world_base.world.combat import BOW, SWORDS
from world_base.world.confirm import SHOWN
from world_base.world.creatures import Wild
from world_base.world.wire import pack, unpack

from test_confirm import Table


def way(yaw, pitch=0.0):
    yaw, pitch = math.radians(yaw), math.radians(pitch)
    return round(math.sin(yaw) * math.cos(pitch) * LOOK), round(math.cos(yaw) * math.cos(pitch) * LOOK), round(math.sin(pitch) * LOOK)


def turn(degrees):
    return round(degrees / 360 * 65536) % 65536


@pytest.fixture
def two():
    table = Table()
    table.server.wild = Wild(table.server._ground, random.Random(3))
    (me, link), (her, _) = table.sit(), table.sit(2048)
    table.pass_time(me, her, ticks=16)

    def seen():
        return next(each for each in table.server._crowd(her.link.number) if each.number == link.number)
    return table, me, her, seen


def test_angles_are_those_of_the_way():
    for yaw, pitch in ((0, 0), (90, 0), (200, 30), (359, -60)):
        got = angles(way(yaw, pitch))
        assert abs(math.remainder(got[0] - turn(yaw), 65536)) <= 2 and abs(got[1] - round(pitch / 360 * 65536)) <= 2


def test_others_see_a_weapon_held_back_and_taken_down(two):
    table, me, her, seen = two
    assert seen().held_at == () == seen().stroke
    assert hold_back(me, *way(40, 10)) and not lower(her)
    table.pass_time(me, her, ticks=16)
    assert abs(seen().held_at[0] - turn(40)) <= 2
    assert lower(me) and not lower(me)
    table.pass_time(me, her, ticks=16)
    assert seen().held_at == () == seen().stroke and not me.link.refused


def test_others_see_the_very_arc_that_hits_for_a_moment(two):
    table, me, her, seen = two
    assert hold_back(me, *way(-50))
    table.pass_time(me, her, ticks=16)
    assert swing(me, me.link.beat, *way(30))
    table.pass_time(me, her, ticks=16)
    passer, life = seen(), table.guest(me.link).person.life
    tick, *start, east, up, force = passer.stroke
    assert tick == life.swung and force == life.force and not passer.held_at
    assert abs(math.remainder(start[0] - turn(-50), 65536)) <= 2 and (east, up) == angles((life.to_x, life.to_y, life.to_z))
    assert unpack(pack(passer)) == passer and net
    table.pass_time(me, her, ticks=SHOWN)
    assert seen().stroke == () and not me.link.refused


def test_a_body_plays_a_swing_once_and_the_short_way_round(two):
    table, me, her, seen = two
    actor, plain = _Actor(), seen()
    assert actor.wields(plain, 0.0, 1.0) is None
    from dataclasses import replace
    thrown = replace(plain, held=SWORDS, stroke=(70, turn(350), 0, turn(20), 0, 200))
    first = actor.wields(thrown, 0.0, 5.0)
    assert first[0] == pytest.approx(-10, abs=0.1)
    ends = actor.wields(thrown, 0.0, 5.0 + 10 / TICKS)
    assert ends[0] == pytest.approx(20, abs=0.1) and ends[2] == 1
    assert actor.wields(replace(plain, held=SWORDS), 0.0, 5.0 + 20 / TICKS)[2] < 1  # on its way home, though it is no longer told
    assert actor.wields(thrown, 0.0, 9.0) is None  # the same one is not played again
    assert actor.wields(replace(thrown, stroke=(170, turn(0), 0, turn(20), 0, 200)), 0.0, 9.0) is not None


def test_a_blade_held_points_where_it_does_whichever_way_they_look(two):
    from dataclasses import replace
    *_, seen = two
    actor, held = _Actor(), replace(seen(), held=SWORDS, held_at=(turn(90), 0))
    assert actor.wields(held, math.radians(60), 1.0)[:2] == pytest.approx((30, 0), abs=0.1)
    assert actor.wields(held, math.radians(60), 2.0)[2] == 1.0
    assert actor.wields(replace(held, held=BOW), math.radians(60), 2.0)[:2] == (0.0, 4.0)


def test_ones_own_swing_and_everybody_elses_are_one_curve():
    assert poses.flown((0.0, 0.0), (1.0, 0.0), 4.0) is None
    curve = [poses.flown((3.0, 0.2), (-3.0, 0.0), i / TICKS)[0] for i in range(11)]
    assert all(a < b for a, b in zip(curve, curve[1:], strict=False)) and curve[-1] == pytest.approx(math.degrees(2 * math.pi - 3.0))
