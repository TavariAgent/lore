"""The first loop: corner a rabbit, meet its lunge, and learn from it."""

import math
import random

import pytest

from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.world.actions import DIG, LOOK, blast, counter, hold_back, sit, swing, walk, wield
from world_base.world.body import TICKS, UNIT
from world_base.world.combat import BEADS, COUNTERS, DODGE, IN_HAND, KEEN, LEAP, SWORD, SWORDS, WAND, WARNING, WINDUP, Threat, turned_back, window
from world_base.world.confirm import News, Server, Sight, enter
from world_base.world.creatures import BEAT, BEATS, KEEP, RABBIT, Mood, Wild
from world_base.world.life import ATTRIBUTES, KEPT, POINT, SPECIES, Life, born
from world_base.world.planet import FACES, apart
from world_base.world.ring import FACE_STEPS, STEPS_PER_M as M
from world_base.world.body import Body
from world_base.world.store import Store

HUMAN, SHELLED, AVIAN = range(3)
STAND = (0, 0, 0, False, False, False, False)
GUARD = (0, 0, 0, False, False, False, True)


class Meadow(Table):
    """A table with creatures. Only the ones we put there, unless asked."""

    def __init__(self, lag=0.0, crowd=False, seed=1):
        super().__init__(lag)
        self.wild = Wild(self.server._ground, random.Random(seed))
        self.server.wild = self.wild
        if not crowd:
            self.wild._settle = lambda people: None

    def sit(self, east=0, species=HUMAN):
        x, y = HOME[0] + east, HOME[1]
        return enter(self.server, Body(x, y, LAND.height(x, y), grounded=True), LAND.twin(), self.lag, self.clock,
                     species=species)

    def attack(self, link, damage=30 * POINT, x=3 * M):
        """An attack from three metres east, sent the way the server sends one."""
        guest = self.guest(link)
        body = guest.person.body
        threat = Threat(99, guest.person.tick + WARNING, body.x + x, body.y, body.z, damage, 0)
        news = News(len(guest.told) + 1, threat)
        guest.told.append(news)
        guest.person.warn(news.number, threat)
        guest.post.append(news)
        return threat

    def until(self, who, tick, wish=STAND):
        while who.tick < tick:
            self.pass_time(who, ticks=1, wish=wish)


# Wild has slots, so tests swap whole methods through a small subclass.
class Tame(Wild):
    __slots__ = ("__dict__",)


@pytest.fixture(autouse=True)
def tame(monkeypatch):
    monkeypatch.setitem(globals(), "Wild", Tame)


def test_a_late_server_shows_the_newest_and_not_the_past():
    """Whoever is late and makes a picture of every beat they missed is later still. The world goes on for each of them all the same."""
    table = Meadow()
    (me, link), (friend, other) = table.sit(), table.sit(east=5 * M)
    lived, step = [], table.wild.step
    table.wild.step = lambda beat, people: lived.append(beat) or step(beat, people)
    table.pass_time(me, friend, ticks=40)
    lived.clear()
    table.guest(link).post.clear()
    before = table.server.beat
    table.now += 10 * BEAT / TICKS
    table.server.live()
    told = [each.beat for each in table.guest(link).post if isinstance(each, Sight)]
    assert lived == list(range(before + 1, before + 11)) and told == [before + 10]
    link.listen()
    assert link.beat == before + 10 and me.crowds.keys() == table.guest(link).person.crowds.keys()  # both know the same pictures
    for _ in range(80):  # and however few there are, the old ones go
        table.now += 3 * BEAT / TICKS
        table.server.live()
        link.listen()
    assert len(me.crowds) == len(me.sights) <= KEEP // 3 + 1 and [each.number for each in me.crowds[link.beat]] == [other.number]


@pytest.mark.parametrize("lag", [0.0, 0.05, 0.15, 0.25])
def test_a_counter_is_judged_the_same_however_far_the_server_is(lag):
    table = Meadow(lag)
    me, link = table.sit()
    table.pass_time(me, ticks=40)
    at = table.attack(link).at
    table.until(me, at - 6)
    assert me.threats, "the warning must arrive before the blow"
    assert counter(me)
    table.pass_time(me, ticks=60)
    truth = table.guest(link).person.life
    assert link.refused == 0 and not table.guest(link).flags
    assert me.life.countered == truth.countered == 1 and me.life.vigour == me.life.most_vigour
    assert me.life.level("defending") >= 1 and me.life.level("trapping") == 0


@pytest.mark.parametrize("before, lands", [(0, False), (1, True), (COUNTERS[SWORDS].window, True), (COUNTERS[SWORDS].window + 1, False)])
def test_the_window_is_exact(before, lands):
    table = Meadow()
    me, link = table.sit()
    table.pass_time(me)
    table.until(me, table.attack(link).at - before)
    assert counter(me)
    table.pass_time(me, ticks=before + 4)
    assert me.life.countered == lands and (me.life.vigour < me.life.most_vigour) == (not lands)


def armed(table, held, east=0):
    """Someone with this in hand, and nothing else about them any different."""
    me, link = table.sit(east=east)
    for each in (me, table.guest(link).person):
        each.life.stillness, each.life.best = 30 * 64, 5
    if held != SWORDS:
        assert wield(me, held)
    table.pass_time(me, ticks=40)
    return me, link


def test_everything_in_hand_has_a_counter():
    assert len(COUNTERS) == len(IN_HAND)
    assert all(each.window + 16 < WARNING and each.gives > 0 and each.about for each in COUNTERS.values())


@pytest.mark.parametrize("lag", [0.0, 0.15])
@pytest.mark.parametrize("held", [SWORDS, WAND, BEADS])
def test_each_counter_turns_a_blow_back_in_its_own_way(held, lag):
    table = Meadow(lag)
    me, link = armed(table, held)
    threat = table.attack(link)
    table.until(me, threat.at - 6)
    assert counter(me)
    table.pass_time(me, ticks=80)
    truth = table.guest(link).person.life
    assert link.refused == 0 and me.life.countered == truth.countered == 1 and me.life.vigour == me.life.most_vigour
    assert (me.life.spirit > 0) == (truth.spirit > 0) == (held == BEADS)
    whole = me.life
    whole.held = SWORDS
    most = turned_back(me, threat, 0)
    whole.held = held
    assert turned_back(me, threat, 0) == most * COUNTERS[held].gives >> 8


@pytest.mark.parametrize(("held", "early", "lands"), [(SWORDS, 20, False), (WAND, 20, True), (WAND, 28, True), (WAND, 29, False),
                                                      (BEADS, 16, True), (BEADS, 17, False)])
def test_a_bubble_stays_up_the_longest(held, early, lands):
    table = Meadow()
    me, link = armed(table, held)
    table.until(me, table.attack(link).at - early)
    assert counter(me)
    table.pass_time(me, ticks=early + 4)
    assert me.life.countered == lands


def test_a_counter_goes_down_with_what_raised_it():
    """Or one could raise the long one and be holding the strong one when the blow lands."""
    table = Meadow()
    me, link = armed(table, WAND)
    table.until(me, table.attack(link).at - 20)
    assert counter(me) and wield(me, SWORDS)
    table.pass_time(me, ticks=24)
    assert me.life.countered == 0 and link.refused == 0


def test_better_timing_and_better_defence_turn_more_back():
    table = Meadow()
    me, _ = table.sit()
    blow = lambda early, defence: turned_back(me, Threat(1, 0, 0, 0, 0, 30 * POINT, defence), early) / POINT
    assert blow(KEEN, 0) == blow(0, 0) == 60  # all of it, doubled
    assert blow(0, 0) > blow(10, 0) > blow(window(me), 0) == 45
    assert blow(0, 0) > blow(0, 4) > blow(0, 40) > 30
    assert min(blow(early, 0) for early in range(window(me) + 1)) > RABBIT.health / POINT  # a rabbit never survives one
    weak = blow(8, 10)
    me.life.defending = 20 * 25 * POINT
    assert blow(8, 10) > weak and window(me) == COUNTERS[SWORDS].window + 5


def test_blocked_dodged_and_hurt():
    def meet(wish, species=HUMAN, dodge=False):
        table = Meadow(0.05)
        me, link = table.sit(species=species)
        table.pass_time(me, ticks=16)
        at = table.attack(link).at
        table.until(me, at - LEAP, wish)
        table.until(me, at + 1, (0, UNIT, 0, False, True, False, False) if dodge else wish)
        table.pass_time(me, ticks=32)
        assert link.refused == 0
        return me.life

    hurt, blocked, dodged = meet(STAND), meet(GUARD), meet(STAND, dodge=True)
    assert hurt.vigour == 70 * POINT and hurt.level("health") == 1  # pain teaches
    assert blocked.vigour == 100 * POINT - (1200 - 240) * POINT // 40 // 5 and blocked.blocked == 1
    assert dodged.vigour == dodged.most_vigour and dodged.countered == dodged.blocked == 0
    assert hurt.cornered == blocked.cornered == dodged.cornered == 1


def test_gifts():
    def hold(species):
        table = Meadow()
        me, _ = table.sit(species=species)
        table.pass_time(me, ticks=5 * TICKS, wish=GUARD)
        return me.life.stamina, me.life.most_stamina

    assert hold(SHELLED)[0] == hold(SHELLED)[1] and hold(HUMAN)[0] < hold(HUMAN)[1]

    def leap(species):
        table = Meadow()
        me, link = table.sit(species=species)
        table.pass_time(me)
        at = table.attack(link).at
        table.until(me, at - 20)
        table.pass_time(me, ticks=16, wish=(0, 0, 0, True, False, False, False))
        assert counter(me)
        table.pass_time(me, ticks=8)
        assert me.life.countered == 1 and not me.body.grounded
        x, aloft = me.body.x, 0
        while not me.body.grounded:
            table.pass_time(me, ticks=1, wish=(UNIT, 0, 0, False, False, False, False))
            aloft += 1
        assert link.refused == 0
        return aloft, me.body.x - x

    human, avian = leap(HUMAN), leap(AVIAN)
    assert avian[0] > 1.5 * human[0] and avian[1] > 2 * human[1]


def test_nothing_comes_back_by_itself():
    table = Meadow()
    me, link = table.sit()
    run = (UNIT, 0, 0, False, True, False, False)
    start = me.body.x
    table.pass_time(me, ticks=42 * TICKS, wish=run)
    fast = me.body.x - start
    assert me.life.winded and me.life.stamina == 0 and me.life.level("endurance") == 1
    start = me.body.x
    table.pass_time(me, ticks=TICKS, wish=run)
    assert me.body.x - start < fast // 60  # walking now, whatever the keys say
    table.pass_time(me, ticks=30 * TICKS)
    assert me.life.stamina == 0 and me.life.winded  # standing about is not rest
    assert sit(me, True, LOOK, 0) and not sit(me, True, LOOK, 0)
    table.pass_time(me, ticks=16 * TICKS)
    assert not me.life.winded and me.life.stamina == me.life.most_stamina and me.life.rested == 15 * TICKS
    table.pass_time(me, ticks=1, wish=(UNIT, 0, 0, False, False, False, False))
    assert not me.life.sitting and not me.life.mana and link.refused == 0


def test_a_fall_wakes_you_in_bed_worn_out():
    """It is not a way to get well."""
    table = Meadow(0.05)
    me, link = table.sit()
    table.pass_time(me, ticks=2 * TICKS, wish=(UNIT, 0, 0, False, False, False, False))
    table.attack(link, damage=500 * POINT)
    table.pass_time(me, ticks=2 * TICKS)
    assert me.life.falls == 1 and me.life.vigour == me.life.most_vigour // 4 and link.refused == 0
    assert abs(me.body.x - HOME[0]) < M


@pytest.mark.parametrize("cheat", [
    lambda who: setattr(who.life, "defending", 9999 * POINT),
    lambda who: setattr(who.life, "attacking", 9999 * POINT),
    lambda who: setattr(who.life, "species", SHELLED),
    lambda who: who.blows.append((1, 9999 * POINT)),
    lambda who: setattr(who, "threats", {}),
])
def test_nobody_gives_themselves_anything(cheat):
    table = Meadow(0.02)
    me, link = table.sit()
    table.pass_time(me, ticks=16)
    rabbit = table.wild.add(0, me.body.x + 60 * M, me.body.y)
    table.attack(link)
    table.pass_time(me, ticks=16)
    cheat(me)
    table.pass_time(me, ticks=120)
    truth = table.guest(link).person.life
    assert link.refused >= 1 and table.guest(link).flags
    assert me.life == truth and rabbit.health == RABBIT.health
    assert truth.species == HUMAN and truth.attacking == 0


def look_at(who, glimpse):
    dx, dy = apart(who.body.x, who.body.y, glimpse.x, glimpse.y)
    dz = glimpse.z + glimpse.size // 2 - who.body.z - 17 * M // 10
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    return tuple(round(at * LOOK / length) for at in (dx, dy, dz))


def stab(who, beat, look):
    """Click twice in one place."""
    return hold_back(who, *look) and swing(who, beat, *look)


def test_a_swing_lands_where_the_player_saw_it():
    table = Meadow(0.12)
    me, link = table.sit()
    rabbit = table.wild.add(0, me.body.x + 2 * M, me.body.y)
    table.wild._live = lambda c, people: None
    table.pass_time(me, ticks=40)
    seen = me.sights[link.beat][0]
    assert not swing(me, link.beat, *look_at(me, seen))  # nothing was held back
    # It is long gone by the time the server hears of it. The player still hit what they saw.
    rabbit.x += 30 * M
    assert stab(me, link.beat, look_at(me, seen)) and not stab(me, link.beat, look_at(me, seen))
    table.pass_time(me, ticks=40)
    assert RABBIT.health - 13 * POINT // 2 < rabbit.health <= RABBIT.health - 6 * POINT and link.refused == 0  # and the cut bleeds a little


# Living rabbits.


def chase(table, who, seconds, stop=lambda: False):
    """Run at the nearest rabbit, as a player would."""
    for _ in range(seconds * TICKS):
        seen = who.sights.get(who.link.beat, ())
        near = [each for each in seen if each.mood != Mood.DOWN]
        wish = STAND
        if near:
            dx, dy = min((apart(who.body.x, who.body.y, e.x, e.y) for e in near), key=lambda at: math.hypot(*at))
            far = math.hypot(dx, dy)
            if far > 2.5 * M:
                wish = (int(dx / far * UNIT), int(dy / far * UNIT), 0, False, True, False, False)
        table.pass_time(who, ticks=1, wish=wish)
        if stop():
            return True
    return False


def test_a_rabbit_runs_from_you_and_never_attacks_in_the_open():
    table = Meadow()
    me, _ = table.sit()
    rabbit = table.wild.add(0, me.body.x + 7 * M, me.body.y)
    for _ in range(10):
        table.pass_time(me, ticks=TICKS)
        assert not me.threats and rabbit.mood in (Mood.GRAZE, Mood.FLEE)
    dx, dy = apart(me.body.x, me.body.y, rabbit.x, rabbit.y)
    assert math.hypot(dx, dy) > 11 * M


def test_run_down_a_rabbit_and_counter_it():
    """The whole tutorial, start to end, as a player with some lag."""
    table = Meadow(0.05)
    me, link = table.sit()
    rabbit = table.wild.add(0, me.body.x + 9 * M, me.body.y)
    assert chase(table, me, 40, lambda: bool(me.threats)), "it was never cornered"
    (threat,) = me.threats.values()
    assert threat.at - me.tick > WINDUP  # there is time to see it coming
    table.until(me, threat.at - 5)
    assert counter(me)
    table.pass_time(me, ticks=TICKS)
    assert me.life.countered == me.life.cornered == 1 and link.refused == 0
    assert rabbit.mood == Mood.DOWN
    table.pass_time(me, ticks=3 * TICKS)
    assert not table.wild.creatures


def test_a_pit_is_a_trap():
    """Break the ground around a rabbit and it has nowhere to go."""
    table = Meadow()
    me, link = table.sit()
    x, y = me.body.x + 5 * M, me.body.y
    assert blast(me, 10**8 * 3, *look_down(me, x, y))
    table.pass_time(me, ticks=16)
    hole = table.server.news[0]
    rabbit = table.wild.add(0, hole.x, hole.y, hole.z - hole.radius + M)
    full = rabbit.breath
    table.pass_time(me, ticks=3 * BEATS * BEAT)
    assert rabbit.mood in (Mood.BAY, Mood.LUNGE, Mood.SPENT) and rabbit.breath > full // 2 or me.life.cornered


def look_down(who, x, y):
    dx, dy, dz = x - who.body.x, y - who.body.y, LAND.height(x, y) - who.body.z - 17 * M // 10
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    return tuple(round(at * LOOK / length) for at in (dx, dy, dz))


def test_trapping_cuts_off_from_farther():
    def distance(learned):
        table = Meadow()
        me, link = table.sit()
        table.guest(link).person.life.trapping = me.life.trapping = learned
        rabbit = table.wild.add(0, me.body.x + 6 * M, me.body.y)
        rabbit.breath = 0
        table.wild.move = lambda c, speed: None
        table.pass_time(me, ticks=32)
        return rabbit.mood

    assert distance(0) == Mood.FLEE and distance(20 * 64 * POINT) in (Mood.BAY, Mood.LUNGE)


def test_a_meadow_fills_and_empties():
    table = Meadow(crowd=True)
    me, _ = table.sit()
    table.pass_time(me, ticks=30 * TICKS)
    rabbits = [each for each in table.wild.creatures.values() if each.kind == 0]
    assert len(rabbits) == RABBIT.crowd
    for each in rabbits:
        assert LAND.biome(each.x, each.y).split()[0] in RABBIT.homes
    table.guest(me.link).person.body.x += 900 * M
    table.wild._settle(dict([(1, table.guest(me.link).person)]))
    assert all(apart(HOME[0] + 900 * M, HOME[1], c.x, c.y)[0] > -200 * M for c in table.wild.creatures.values())


def test_rabbits_cross_the_edges_of_the_planet():
    ground = LAND
    for face in range(FACES):
        for along in range(FACE_STEPS // 3, FACE_STEPS, 1777 * M):
            x, y = 2 * FACE_STEPS * face + FACE_STEPS - 6 * M, along
            if 10 * M < ground.height(x, y) < 200 * M:
                break
        wild = Tame(ground, random.Random(3))
        rabbit = wild.add(0, x, y)
        rabbit.heading = math.pi / 2
        for _ in range(BEATS * 4):
            wild.move(rabbit, RABBIT.speed)
            wild.settle(rabbit)
        dx, dy = apart(x, y, rabbit.x, rabbit.y)
        assert abs(dx - 32 * M) < 4 * M and abs(dy) < M


# Lives.


def test_levels_cost_more_each_time():
    life = Life()
    got = [life.level("attacking")]
    for _ in range(200):
        life.learn("attacking", POINT)
        got.append(life.level("attacking"))
    assert [got.index(n) for n in (1, 2, 3)] == [16, 64, 144]  # a human learns 1.25 for 1
    assert set(ATTRIBUTES) <= set(KEPT)


def test_a_life_is_kept(tmp_path):
    store = Store(1, tmp_path)
    life = born(AVIAN, (5, 6, 7))
    life.learn("trapping", 999)
    life.countered, life.raised, life.guarding = 4, 77, 1
    store.leave("me", Body(1, 2, 3), life)
    store.leave("me", Body(2, 2, 3))  # a place alone does not wipe a life
    store.close()
    body, again = Store(1, tmp_path).find("me")
    assert body.x == 2 and (again.species, again.trapping, again.countered) == (AVIAN, 999, 4)
    assert (again.bed_x, again.raised, again.guarding) == (5, Life().raised, 0)


def test_a_world_from_before_lives_still_opens(tmp_path):
    import sqlite3

    from world_base.world.surface import GENERATOR_VERSION
    old = sqlite3.connect(tmp_path / f"world_1_v{GENERATOR_VERSION}.db")
    old.execute("CREATE TABLE people (name TEXT PRIMARY KEY, x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL) STRICT")
    old.execute("INSERT INTO people VALUES ('me', 7, 8, 9)")
    old.commit()
    old.close()
    store = Store(1, tmp_path)
    assert store.find("me") == (Body(7, 8, 9), None)
    server = Server(LAND.twin(), lambda: 0.0, store)
    assert server.join("me", Body(0, 0, 0), SHELLED).life.kind == SPECIES[SHELLED]


def test_no_arrow_without_breath():
    from world_base.world.actions import kindle
    from world_base.world.combat import BOW
    table = Table()
    me, _ = table.sit()
    me.life.held, me.life.cocked, me.tick, me.ready = BOW, 0, 200, 0
    assert kindle(me, (0, 1024, 0), 50 * 256) is not None or kindle(me, (0, LOOK, 0), 50 * 256) is not None
    me.life.winded = 1
    assert kindle(me, (0, 1024, 0), 50 * 256) is None and kindle(me, (0, LOOK, 0), 50 * 256) is None
