"""Guardians: how they come, what they do, and that nobody can wish for one."""

import json
import math
from random import Random

import pytest

from world_base.tests import test_combat
from world_base.tests.test_combat import Meadow, Tame
from world_base.tests.test_spirits import Luckless, follow, honest, rested, wait
from world_base.world import guardians as g
from world_base.world.actions import LOOK, sit, summon
from world_base.world.bars import reckon
from world_base.world.beasts import BEASTS, FACES, spirit
from world_base.world.combat import Event, set_on
from world_base.world.kinds import KINDS, PULLS, opposite
from world_base.world.life import KEPT, POINT, Life
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store


@pytest.fixture(autouse=True)
def tame(monkeypatch):
    monkeypatch.setattr(test_combat, "Wild", Tame)


def both(table, me, link, **values):
    for who in (me, table.guest(link).person):
        for name, value in values.items():
            setattr(who.life, name, value)


def with_one(kind, rank):
    life = Life()
    g.swear(life, g.Oath(0, kind, rank))
    return life


def test_the_chance_is_nothing_then_grows_and_then_is_certain():
    assert g.chance(98, 99) == 0 < g.chance(99, 100 + 1) and g.chance(49_999, 50_000) == 1
    # As likely between 100 and 200 as between 10,000 and 20,000, for someone still waiting at the start.
    def by(start, end):
        waiting = 1.0
        for at in range(start, end):
            waiting *= 1 - g.chance(at, at + 1)
        return 1 - waiting
    whole = math.log(500)
    assert by(100, 200) == pytest.approx(math.log(2) / whole, abs=0.002)
    assert (1 - by(100, 10_000)) * by(10_000, 20_000) == pytest.approx(math.log(2) / whole, abs=0.002)


def test_beasts_come_early_and_myths_late():
    dice = Random(3)
    def share(summed, rank):
        return sum(g.rank_for(summed, dice) == rank for _ in range(4000)) / 4000
    assert share(150, 0) > 0.95 and share(45_000, 2) > 0.8 and share(45_000, 0) < 0.01
    myths = [share(at, 2) for at in (500, 5_000, 15_000, 45_000)]
    assert myths == sorted(myths) and all(share(at, 3) == 0 for at in (100, 50_000))


def test_only_the_kinds_that_can_bear_each_other_walk_together():
    life = with_one(g.EMBER, 1)
    assert not g.welcome(life, g.TIDE, 2)
    assert not g.welcome(life, g.EMBER, 1) and g.welcome(life, g.EMBER, 2)
    assert g.welcome(life, g.DUSK, 0)
    for kind in (g.GALE, g.DAWN):
        g.swear(life, g.Oath(0, kind, 0))
    assert [each.name for each in g.guardians(life)] == ["Lion", "Hare", "Hound"]


@pytest.mark.parametrize("lag", [0.0, 0.1])
def test_one_comes_at_the_same_tick_for_both_sides(lag):
    table = Meadow(lag)
    me, link = rested(table, **{name: 49_990 for name in PULLS})
    table.server.dice = Random(1)
    follow(table, me, 10)
    kind = me.life.leaning - 1
    table.pass_time(me, ticks=100)
    assert me.life.sworn == 1 and [each.kind for each in g.guardians(me.life)] == [kind]
    assert g.pull(me.life, kind) < 100  # back to nothing, and what was touched since
    assert g.pull(me.life, opposite(kind)) == 49_990
    assert any(felt.what == Event.SWORN for felt in me.felt)
    assert table.guest(link).person.life.sworn == 1
    honest(table, link)


def test_nobody_can_help_themselves_to_one():
    """Neither the guardian nor the sum: every number of a life is under the seal."""
    for name, value in (("ally_0", 3), ("ember", 49_999), ("bound", 1), ("met_0", 999_999), ("low_0", -9), ("over_mana", 10**6), ("lived", 1000)):
        table = Meadow()
        me, link = table.sit()
        table.pass_time(me, ticks=64)
        setattr(me.life, name, value + getattr(me.life, name))
        table.pass_time(me, ticks=64)
        assert link.refused == 1 and table.guest(link).flags
        assert getattr(me.life, name) != value


def test_a_guardian_takes_its_share_and_dies_of_it_for_good():
    life = with_one(g.DAWN, 0)
    left, lost = g.stand_between(life, 80 * POINT)
    assert left == 70 * POINT and not lost and g.guardians(life)[0].vigour == 30 * POINT
    left, lost = g.stand_between(life, 800 * POINT)
    assert left == 770 * POINT and [each.name for each in lost] == ["Hound"]
    assert not g.guardians(life) and life.mourned == 1 and not g.pull(life, g.DAWN)
    moss, other = with_one(g.MOSS, 2), with_one(g.DAWN, 2)
    assert g.stand_between(moss, 1000)[0] < g.stand_between(other, 1000)[0]


def test_they_strike_what_is_being_fought_and_then_rest():
    table = Meadow(0.05)
    me, link = table.sit()
    both(table, me, link, ally_2=1 + g.DUSK * 4 + 1, hale_2=90 * POINT)
    creature = table.rabbit(east=2 * M) if hasattr(table, "rabbit") else 7
    set_on(me, creature)
    assert me.blows[-1].damage == 9 * POINT and not me.blows[-1].sword
    me.blows.clear()
    set_on(me, creature)
    assert not me.blows


def test_being_hurt_sets_them_on_the_attacker_and_all_agree():
    table = Meadow(0.05)
    me, link = table.sit()
    both(table, me, link, ally_0=1 + g.EMBER * 4 + 2, hale_0=180 * POINT)
    threat = table.attack(link, 20 * POINT, x=M)
    table.until(me, threat.at + 2)
    assert me.life.hale_0 < 180 * POINT and me.life.vigour > 100 * POINT - 20 * POINT
    assert me.life.pounced == threat.at
    table.pass_time(me, ticks=32)
    honest(table, link)


def test_they_mend_while_their_player_sits():
    table = Meadow()
    me, link = table.sit()
    both(table, me, link, ally_1=1 + g.GALE * 4 + 2, hale_1=10 * POINT)
    assert sit(me, True, LOOK, 0)
    table.pass_time(me, ticks=64 * 70)
    assert me.life.hale_1 == g.most(me.life, 2)
    honest(table, link)


def test_a_life_is_counted_by_the_second():
    life = Life(stillness=30 * 64)
    life.stamina = 0
    life.mana = 40 * POINT
    for _ in range(10):
        reckon(life)
    assert (life.lived, life.over_health, life.over_stamina, life.over_mana, life.over_focus) == (10, 10, 0, 10, 0)
    table = Meadow()
    me, link = table.sit()
    table.pass_time(me, ticks=64 * 5)
    assert me.life.lived == 5 == table.guest(link).person.life.lived


def test_guardians_and_sums_are_saved(tmp_path):
    life = with_one(g.TIDE, 2)
    g.swear(life, g.Oath(0, g.DAWN, g.LEGEND))
    life.met_4, life.low_1 = 777, 5000
    life.moss, life.lived = 1234, 99
    table = Meadow()
    me, _ = table.sit()
    Store(1, tmp_path).leave("joe", me.body, life)
    _, again = Store(1, tmp_path).find("joe")
    assert g.guardians(again) == g.guardians(life) and (again.moss, again.lived) == (1234, 99)
    assert (again.met_4, again.low_1, again.bound) == (777, 5000, 1 << g.DAWN)
    # Someone from before any of this simply starts at nothing.
    store = Store(1, tmp_path)
    old = json.dumps({name: getattr(life, name) for name in KEPT if name not in (*PULLS, "ally_0", "hale_0", "lived", "walks", "bound")})
    store._db.execute("UPDATE people SET life = ?", (old,))
    assert not g.guardians(store.find("joe")[1])


def test_every_beast_has_a_body_that_can_be_drawn():
    from world_base.view.bodies import MOST_PARTS, pose_matrices, standing
    names = [name for kind in KINDS for name in kind.beasts]
    assert len(names) == len(set(names)) == 24
    for row in BEASTS:
        assert len(row) == 4
        for beast in row:
            parts = [part.name for part in beast.figure.parts]
            assert len(parts) == len(set(parts)) <= MOST_PARTS and 0.3 < beast.tall < 3
            pose_matrices(beast.figure, {}, standing(beast.figure, 0, 0, 0, 0))
    assert len({face for face in FACES}) == len(KINDS)
    assert spirit(2, 3).parts == spirit(2, 2).parts and spirit(2, 3).palette == spirit(3, 3).palette


# Legends.


def test_every_place_in_the_range_is_as_likely_as_any_other():
    places = [g.place(1, draw) for draw in range(0, g.TOP, 997)]
    assert places[0] == 1 and max(places) <= g.TOP and len(set(places)) == len(places)
    assert sorted(places)[len(places) // 4] == pytest.approx(250_000, rel=0.01)
    # A higher beginning pushes every place along, and none comes before it.
    assert all(g.place(300_000, draw) >= max(300_000, g.place(1, draw)) for draw in range(0, g.TOP, 9973))


def test_one_wrong_touch_and_many_right_ones():
    life = Life()
    g.shift(life, 0, g.CROSSED)
    assert g.low(life, 0) == 1 + g.CROSSED
    for _ in range(g.CROSSED // g.SPARED):
        g.shift(life, 0, -g.SPARED)
    assert g.low(life, 0) == 1
    g.shift(life, 0, -g.SPARED)
    assert g.low(life, 0) == 1  # and not below it
    g.shift(life, 0, g.TOP)
    g.shift(life, 0, -g.TOP)
    assert g.low(life, 0) == g.TOP  # once turned away it does not turn back


@pytest.mark.parametrize("lag", [0.0, 0.1])
def test_a_legend_comes_at_its_place_whatever_the_dice_say(lag):
    table = Meadow(lag)
    table.server.dice = Luckless()
    me, link = rested(table)
    table.guest(link).fates[:] = [4] * 6  # of a million: the fifth click
    follow(table, me, 3)
    wait(table, me, 16)
    assert not me.life.bound
    follow(table, me, 6)
    kind = me.life.leaning - 1
    wait(table, me, 100)
    assert me.life.bound == 1 << kind and [each.rank for each in g.guardians(me.life)] == [g.LEGEND]
    assert me.life.sworn == 1
    follow(table, me, 3)  # and only once
    wait(table, me, 100)
    assert me.life.sworn == 1
    honest(table, link)


def test_a_legend_cannot_die():
    life = Life()
    g.swear(life, g.Oath(0, g.EMBER, 1))
    g.swear(life, g.Oath(0, g.TIDE, g.LEGEND))  # which does not ask who else is there
    assert [each.name for each in g.guardians(life)] == ["Lion", "Leviathan"]
    _, lost = g.stand_between(life, 10**6 * POINT)
    assert [each.name for each in lost] == ["Lion", "Leviathan"]
    assert not g.guardians(life) and life.bound and life.mourned == 1
    assert not g.call_up(life, -1)  # there is no way round it
    life.lived += g.AWAY - 1
    assert not g.recover(life)
    life.lived += 1
    assert g.recover(life) and g.guardians(life)[0].vigour == g.most(life, g.LEGEND)


def test_choosing_between_legends_heals_nothing():
    table = Meadow()
    me, link = table.sit()
    both(table, me, link, bound=0b101, walks=1, hale_3=7 * POINT)
    assert not summon(me, g.TIDE) and summon(me, g.MOSS)
    assert [(each.name, each.vigour) for each in g.guardians(me.life)] == [("Behemoth", 7 * POINT)]
    assert summon(me, -1) and not g.guardians(me.life)
    table.pass_time(me, ticks=16)
    honest(table, link)


def test_legends_from_before_are_bound_now():
    life = Life(ally_1=1 + g.GALE * 4 + 3, hale_1=5)
    g.settle(life)
    assert life.bound == 1 << g.GALE and not life.ally_1 and g.guardians(life)[0].name == "Pegasus"


def test_whoever_crosses_all_the_time_is_turned_away_and_looked_at(tmp_path, capsys):
    from world_base import review
    table = Meadow()
    store = table.server._store = Store(review.SEED, tmp_path)
    me, link = rested(table)
    both(table, me, link, **{f"low_{kind}": g.TOP - 100 for kind in range(6)})
    table.guest(link).fates[:] = [0] * 6
    follow(table, me, 4)
    kind = me.life.leaning - 1
    assert g.low(me.life, kind) < g.TOP
    follow(table, me, 1, which=1)
    wait(table, me, 16)
    assert g.low(me.life, kind) == g.TOP
    follow(table, me, 3)
    wait(table, me, 100)
    assert not me.life.bound
    honest(table, link)  # it is no crime, only something to look at
    [found] = store.reviews()
    assert (found.name, found.kind, found.crossed) == ("player", kind, 1)
    store.leave("player", me.body, me.life)
    store.close()
    review.main([], tmp_path)
    assert KINDS[kind].name in capsys.readouterr().out
    review.main(["--pardon", "player", KINDS[kind].name.lower()], tmp_path)
    review.main([], tmp_path)
    assert "Nobody is waiting" in capsys.readouterr().out
    again = Store(review.SEED, tmp_path)
    assert g.low(again.find("player")[1], kind) == 1 and not again.reviews()


def test_fates_are_drawn_once(tmp_path):
    first = Store(1, tmp_path).fates("joe")
    assert first == Store(1, tmp_path).fates("joe") != Store(1, tmp_path).fates("ann")
    assert len(first) == 6 and all(0 <= draw < g.TOP for draw in first)


def test_bots_climb_and_people_do_not():
    """Where the range begins after many touches, by how often someone falls for which."""
    dice = Random(9)

    def after(cross, fool, touches=60_000):
        life = Life()
        for _ in range(touches):
            masked = dice.random() < 0.137  # as often as they come late in a chain
            wrong = dice.random() < (fool if masked else cross)
            g.shift(life, 0, (g.FOOLED if masked else g.CROSSED) if wrong else -(g.SAW_THROUGH if masked else g.SPARED))
        return g.low(life, 0)
    assert after(0.02, 0.10) < 10_000 and after(0.04, 0.20) < 20_000 and after(0.07, 0.30) < 60_000
    assert after(0.0, 0.5) == after(0.2, 0.2) == g.TOP  # sees only colours; sees nothing
