"""A swing is two looks and a time. What it meets must be what a blade would meet."""

import math
import random

import pytest

from world_base.tests import test_combat
from world_base.tests.test_combat import Meadow, Tame
from world_base.view.grip import Grip, way_of
from world_base.world.actions import counter, hold_back, swing
from world_base.world.blade import FULL_PACE, LOOK, Arc, length, meets, throw
from world_base.world.body import EYE, TICKS
from world_base.world.creatures import Mood, worth
from world_base.world.life import POINT
from world_base.world.planet import apart
from world_base.world.ring import STEPS_PER_M as M


@pytest.fixture(autouse=True)
def tame(monkeypatch):
    monkeypatch.setattr(test_combat, "Wild", Tame)


def turned(yaw, pitch=0.0):
    return way_of(math.radians(yaw), math.radians(pitch))


def test_far_and_fast_is_hard():
    force = lambda degrees, ticks: throw(turned(-degrees / 2), turned(degrees / 2), ticks).force
    assert force(80, 18) >= 250 and force(80, 80) < 70 and force(20, 4) < 80
    assert force(120, 10) == force(80, 10) == force(80, 1)  # there is a hardest
    assert force(80, 18) > force(80, 30) > force(80, 60) and force(80, 20) > force(50, 20) > force(20, 20)
    assert throw(turned(0), turned(2), 5).stab and not throw(turned(0), turned(10), 5).stab
    assert throw(turned(0), turned(178), 9) is None
    assert FULL_PACE > 0


def test_it_carries_on_past_where_it_was_aimed():
    soft, hard = (throw(turned(0), turned(60), ticks).end for ticks in (200, 5))
    past = lambda end: math.degrees(math.atan2(end[0], end[1]))
    assert 60 <= past(soft) < 62 < 66 < past(hard) < 80 and abs(length(hard) - LOOK) <= 3


def test_it_meets_what_a_blade_would_meet():
    """Against the slow way: walk the blade along its arc and see how close it comes."""
    dice, agreed, met = random.Random(3), 0, 0
    for _ in range(1500):
        a, b = ((dice.uniform(-1.2, 1.2), dice.uniform(-1.0, 0.6)) for _ in range(2))
        arc = throw(way_of(*a), way_of(*b), 10)
        if arc.stab:
            continue
        to = way_of(dice.uniform(-2, 2), dice.uniform(-1.2, 0.8))
        far, ball = dice.uniform(1.5, 3.5), dice.uniform(0.3, 1.2)
        place = tuple(round(part / LOOK * far * M) for part in to)
        nearest, when = math.inf, 0
        for step in range(101):
            way = [s + (e - s) * step / 100 for s, e in zip(arc.start, arc.end)]
            long = math.sqrt(sum(p * p for p in way))
            along = sum(p * q for p, q in zip(way, place)) / long
            if along > 0:
                gap = math.sqrt(max(sum(p * p for p in place) - along * along, 0)) / M
                if gap < nearest:
                    nearest, when = gap, step
        found = meets(arc, place, round(ball * M))
        if abs(nearest - ball) > 0.35:  # near misses are a matter of taste: its corners are square
            assert (found is not None) == (nearest < ball)
            agreed += 1
            if found is not None:
                met += 1
                assert abs(found / 1024 - when / 100) < 0.35
    assert agreed > 700 and met > 100


def row(table, me, sizes, far=2 * M):
    """Slimes in a half ring, left to right."""
    table.wild._hunt = lambda c, people: None
    made = []
    for i, size in enumerate(sizes):
        turn = math.radians(-50 + 100 * i / max(len(sizes) - 1, 1))
        made.append(table.wild.add(1, me.body.x + round(math.sin(turn) * far), me.body.y + round(math.cos(turn) * far),
                                   me.body.z, size=size))
    table.pass_time(me, ticks=24)
    return made


def cut_across(table, me, link, start=-60, end=60, ticks=16, low=-35):
    assert hold_back(me, *turned(start, low))
    table.pass_time(me, ticks=ticks)
    return swing(me, link.beat, *turned(end, low))


@pytest.mark.parametrize("lag", [0.0, 0.15])
def test_one_swing_cuts_everything_in_its_way(lag):
    table = Meadow(lag)
    me, link = table.sit()
    row(table, me, [M // 2] * 5)
    table.pass_time(me, ticks=16)
    assert cut_across(table, me, link)
    assert me.life.cuts == 5 and me.life.flow == 1
    table.pass_time(me, ticks=64)
    assert link.refused == 0 and not table.guest(link).flags
    assert all(c.mood == Mood.DOWN for c in table.wild.creatures.values())


def test_cutting_takes_the_force_out_of_the_blade():
    table = Meadow()
    me, link = table.sit()
    row(table, me, [3 * M // 2] * 3)
    assert hold_back(me, *turned(-60, -15))
    table.pass_time(me, ticks=16)
    heard = []
    table.wild.hurt = lambda number, blow, *rest, **_: heard.append((number, blow))
    assert swing(me, link.beat, *turned(60, -15))
    table.pass_time(me, ticks=24)
    assert [number for number, _ in heard] == [1, 2, 3]  # in the order it gets to them
    blows = [blow for _, blow in heard]
    assert blows[0] > blows[1] > blows[2] > blows[0] // 4 and blows[0] > 10 * POINT
    assert blows[1] == blows[0] - blows[0] // 3  # these were each worth all of it


def test_a_weak_swing_is_weak_and_an_empty_one_breaks_the_flow():
    def first_blow(ticks):
        table = Meadow()
        me, link = table.sit()
        row(table, me, [M])
        heard = []
        table.wild.hurt = lambda number, blow, *rest, **_: heard.append(blow)
        assert cut_across(table, me, link, -90, 0, ticks)
        table.pass_time(me, ticks=24)
        return heard[0], me.life.most_stamina - me.life.stamina

    assert first_blow(14)[0] > 2 * first_blow(150)[0]

    table = Meadow()
    me, link = table.sit()
    row(table, me, [3 * M] * 2, far=3 * M)
    table.wild.hurt = lambda *_, **__: None
    flows = []
    for start, end in ((-60, 60), (60, -60), (-60, 60), (60, -60), (60, -60)):  # back and forth, then twice one way
        table.pass_time(me, ticks=16)
        assert cut_across(table, me, link, start, end, low=0)
        flows.append(me.life.flow)
    assert flows == [1, 2, 3, 3, 1]
    table.pass_time(me, ticks=30)
    assert cut_across(table, me, link, 170, 100) and me.life.flow == 0  # met nothing
    table.pass_time(me, ticks=16)
    assert link.refused == 0


def test_a_sword_must_be_held_back_first_and_a_counter_lets_go_of_it():
    table = Meadow()
    me, link = table.sit()
    table.pass_time(me, ticks=16)
    assert not swing(me, link.beat, *turned(0)) and not hold_back(me, 5, 5, 5)
    assert hold_back(me, *turned(0)) and counter(me)
    table.pass_time(me, ticks=TICKS)
    assert not swing(me, link.beat, *turned(40))


def test_nobody_swings_faster_than_they_swiped():
    """The time of a swipe is counted in ticks the server has seen go by."""
    table = Meadow(0.02)
    me, link = table.sit()
    row(table, me, [3 * M], far=3 * M)
    assert hold_back(me, *turned(-60))
    table.pass_time(me, ticks=120)
    me.life.cocked = me.tick - 10
    assert swing(me, link.beat, *turned(60)) and me.life.force > 200
    table.pass_time(me, ticks=48)
    assert link.refused >= 1 and table.guest(link).flags


def test_worth_is_what_it_takes():
    table = Meadow()
    me, link = table.sit()
    (slime,) = row(table, me, [M])
    seen = me.sights[link.beat][0]
    assert worth(seen) == 16 * POINT
    table.wild.hurt(slime.number, worth(seen))
    assert slime.mood == Mood.DOWN


# The hand.


def test_both_ways_of_swinging():
    grip = Grip()
    grip.take((1.0, 0.0), 10.0)  # press, swipe, let go
    assert not grip.swipe(0.02, 0.0) and grip.swipe(0.1, 0.0) and not grip.swipe(0.5, 0.0)
    assert grip.let_go(10.2)
    grip.take((1.0, 0.0), 20.0)  # click, swipe, click
    assert not grip.let_go(20.1) and grip.held
    grip.swipe(0.6, 0.1)
    assert not grip.let_go(20.4) and grip.swiped == pytest.approx(math.hypot(0.6, 0.1))
    for _ in range(50):
        grip.swipe(1.0, 1.0)
    assert grip.at[0] == pytest.approx(3.4) and grip.at[1] == 1.55
    assert throw(way_of(*grip.start), way_of(3.4, 0.0), 9) is not None  # the farthest is still one arc


def test_a_blade_can_be_drawn_at_any_moment_of_its_swing():
    """Even one stamped a hair later than the frame that draws it, which once made a complex number."""
    pytest.importorskip("glfw")
    pytest.importorskip("moderngl")
    from types import SimpleNamespace

    from world_base.view.__main__ import Game

    game = SimpleNamespace(me=SimpleNamespace(life=SimpleNamespace(held=0)), grip=Grip(), yaw=0.3, pitch=-0.2, flight=((-0.5, -0.2), (0.7, -0.1), 0.8, 100.0))
    poses = [Game._hold(game, 100.0 + late) for late in (-1e-6, 0.0, 1e-6, 0.05, 0.156, 0.3, 0.46)]
    assert all(isinstance(part, float) and math.isfinite(part) for pose in poses for part in pose)
    assert poses[0] == poses[1] and poses[1][0] < poses[3][0] < poses[4][0]  # left to right
    assert Game._hold(game, 100.5) is None


def test_everything_that_can_be_felt_can_be_shown():
    """Being knocked out and felling a creature once went by the same word."""
    pytest.importorskip("glfw")
    pytest.importorskip("moderngl")
    from types import SimpleNamespace

    from world_base.view.__main__ import ATTRIBUTES, QUESTS, Game, skills
    from world_base.view.kit import SOUNDS
    from world_base.world.combat import Event, Felt
    from world_base.world.life import Life

    said, shown, heard = [], [], []
    life = Life()
    game = SimpleNamespace(
        me=SimpleNamespace(life=life, mark=1, ground=SimpleNamespace(works=SimpleNamespace(in_sight=lambda *_: [])), body=SimpleNamespace(x=0, y=0, z=0), felt=[Felt(what, 7 if what in (Event.CUT, Event.FELLED) else 1) for what in Event]),
        cast=SimpleNamespace(fended=lambda n: False, struck=lambda n, _: shown.append(n), fell=lambda n, _: shown.append(n)),
        sound=SimpleNamespace(play=lambda name, *_, **__: heard.append(name)), sprites=SimpleNamespace(show=lambda *_, **__: None),
        _laugh=lambda _: heard.append("laugh"), ground=SimpleNamespace(seems=lambda *_: 0),
        _spark=lambda *_: None, _ahead=lambda *_: (0, 0, 0), yaw=0.0, pitch=0.0, body=SimpleNamespace(x=0, y=0, z=0),
        moves=SimpleNamespace(counter=0.0, wound=0.0), _in_view=lambda: (0, 0, 0), grip=Grip(held=True), say=lambda words, *_, **__: said.append(words), _once=lambda _, about: about,
        menu=SimpleNamespace(chosen=0), known_levels={name: 0 for name in ATTRIBUTES}, known_quests={quest.name for quest in QUESTS},
        known_skills={skill.name: 0 for skill in skills.SKILLS}, seared=-9.0, stuns=0, fire=SimpleNamespace(throw=lambda *_, **__: None, glow=lambda *_: None))
    Game._feel(game, 5.0)
    assert shown == [7, 7] and {"Knocked out", "Dodged", "Blocked", "Countered!", "Rooster", "Your Rooster is gone", "Bleeding", "You sprained an ankle", "A broken arm", "Dazed"} <= set(said)
    assert set(heard) <= set(SOUNDS) and len(heard) >= len(Event) - 4
    assert not game.me.felt and not game.grip.held and game.moves.wound == 5.0


def test_eyes_are_where_the_swing_is_judged_from():
    assert EYE > M and apart(0, 0, M, 0) == (M, 0) and isinstance(throw(turned(0), turned(9), 1), Arc)
