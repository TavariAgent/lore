"""Safer starts, arrows that fall, wounds that last, and what the cold and the heat do to whoever stays out in them. On both sides at once."""

import math

import pytest

from world_base.tests.test_combat import Meadow
from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.tests.test_fiends import live, table_with
from world_base.tests.test_needs import pass_seconds, someone
from world_base.tests.test_things import give, put, quiet
from world_base.world import fiends, injuries, needs, things
from world_base.world.air import DEGREE
from world_base.world.blade import LOOK
from world_base.world.body import SPRINT, TICKS, UNIT, WALK
from world_base.world.combat import WARNING, Threat, fall
from world_base.world.creatures import Mood, Wild
from world_base.world.energy import FORCE, HEAT
from world_base.world.ground import HAVEN
from world_base.world.life import POINT, born
from world_base.world.magic import ARROW_KIND, FALLS, LIMP, Flame, fallen, fly
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.things import BANDAGE, CORD, FIBRE, RECIPES, SPLINT, STICK, WOOD, count
from world_base.world.weather import Omen

STILL = (0, 0, 0, False, False, False, False)
NORTH = (0, UNIT, 0, False, False, False, False)
RUN = (0, UNIT, 0, False, True, False, False)


class Peace(Wild):
    """Nothing lives here but what we put there."""

    __slots__ = ()

    def _settle(self, people):
        pass


def peaceful():
    table = Table()
    table.server.wild = Peace(table.server._ground)
    return table


def both(table, who):
    return who, table.guest(who.link).person


def alike(table, who):
    quiet(table, who)
    mine, theirs = both(table, who)
    return mine.life == theirs.life and mine.body == theirs.body and not who.link.refused


# Safer starts.


def havened(**more):
    table = table_with(**more)
    table.server.haven = table.server._ground.commons = (HOME,)
    return table


def test_whoever_falls_near_a_start_keeps_their_bag_and_further_out_does_not():
    for east, keeps in ((0, True), (HAVEN + 5 * M, False)):
        table = havened(night=False)
        who, link = table.sit()
        assert who.ground.commons == (HOME,)  # the player's own machine knows them, too
        give(table, who, (WOOD, 7), (things.gear(things.SWORD, 2), 1))
        put(table, who, HOME[0] + east, HOME[1])
        before = who.life.bag
        table.server._hand(table.guest(link), _blow(table, link))
        live(table, who, ticks=128)
        assert who.life.falls == 1 and alike(table, who)
        assert (who.life.bag == before) == keeps and bool(who.ground.works.all) != keeps
        assert who.ground.works.all.keys() == table.server._ground.works.all.keys()


def _blow(table, link):
    person = table.guest(link).person
    return Threat(99, person.tick + WARNING, person.body.x + 2 * M, person.body.y, person.body.z, 10**7, 0, wide=9 * M)


def test_at_night_nothing_new_comes_for_whoever_is_near_a_start():
    came = []
    for east in (0, HAVEN + 60 * M):
        table = havened()
        who, _ = table.sit()
        put(table, who, HOME[0] + east, HOME[1])
        wild = table.server.wild
        wild.haven = table.server.haven
        for _ in range(60):
            fiends.gather(wild, table.guest(who.link).person, {})
        came.append(sum(fiends.KINDS[c.kind].nightly > 0 for c in wild.creatures.values()))
    assert came[0] == 0 < came[1]


def test_what_prowls_near_a_start_begins_with_nobody_there_unless_they_do(monkeypatch):
    monkeypatch.setattr(fiends, "gather", lambda *_: None)
    table = havened()
    who, _ = table.sit()
    wild = table.server.wild
    ghoul = fiends.make(wild, fiends.GHOUL, HOME[0] + 9 * M, HOME[1], LAND.height(HOME[0] + 9 * M, HOME[1]))
    live(table, who, ticks=6 * TICKS)
    assert ghoul.mood == Mood.GRAZE and who.life.vigour == who.life.most_vigour
    wild.hurt(ghoul.number, POINT, by=table.guest(who.link).person.number)
    live(table, who, ticks=2 * TICKS)
    assert ghoul.mood != Mood.GRAZE


def test_whoever_was_hunted_before_they_got_there_still_is(monkeypatch):
    monkeypatch.setattr(fiends, "gather", lambda *_: None)
    table = havened()
    who, _ = table.sit()
    put(table, who, HOME[0] + HAVEN + 5 * M, HOME[1])
    at = HOME[0] + HAVEN + 20 * M, HOME[1]
    ghoul = fiends.make(table.server.wild, fiends.GHOUL, *at, LAND.height(*at))
    live(table, who, ticks=TICKS // 2)
    assert ghoul.mood == Mood.HUNT
    put(table, who, HOME[0] + HAVEN - 5 * M, HOME[1])
    live(table, who, ticks=TICKS)
    assert ghoul.mood != Mood.GRAZE


# Arrows.


def shot(power, ticks=60, kind=ARROW_KIND):
    x, y = HOME
    flame = Flame(1, 1, x, y, LAND.height(x, y) + 900 * M, (0, LOOK, 0), power, 0, kind=kind)
    assert fly(flame, LAND, [], ticks) is None
    return flame


def test_an_arrow_falls_and_more_so_from_a_weak_draw():
    full, half, weak = (shot(power) for power in (256, 128, 0))
    start = full.start[2]
    drops = [start - each.z for each in (full, half, weak)]
    assert full.y == half.y == weak.y and 0 < drops[0] < drops[1] < drops[2] == LIMP * drops[0]
    seconds = 60 / TICKS
    assert drops[0] == pytest.approx(FALLS * M * seconds ** 2 / 2, rel=0.01)
    assert shot(0, kind=1).z == start  # a flame does not
    assert [fallen(256, 2 * round(far / 56 * TICKS)) / M for far in (20, 40)] == pytest.approx([0.38, 1.5], abs=0.08)


def test_an_arrow_flies_the_same_however_its_time_is_cut_up():
    one, many = shot(77, 60), None
    x, y = HOME
    many = Flame(1, 1, x, y, LAND.height(x, y) + 900 * M, (0, LOOK, 0), 77, 0, kind=ARROW_KIND)
    for _ in range(15):
        assert fly(many, LAND, [], 4) is None
    assert (one.x, one.y, one.z) == (many.x, many.y, many.z) and all(isinstance(part, int) for part in (one.x, one.y, one.z))


# Wounds.


def test_a_heavy_blow_bleeds_until_it_is_bound_and_a_light_one_does_not():
    table = peaceful()
    who, link = table.sit()
    Meadow.attack(table, link, damage=10 * POINT)
    table.pass_time(who, ticks=80)
    assert not who.life.bleeding and who.life.vigour < who.life.most_vigour
    Meadow.attack(table, link, damage=40 * POINT)
    table.pass_time(who, ticks=80)
    assert injuries.BLEEDS - 3 < who.life.bleeding <= injuries.BLEEDS
    before = who.life.vigour
    table.pass_time(who, ticks=10 * TICKS)
    assert who.life.vigour == before - 10 * (who.life.most_vigour // injuries.DRIPS)
    assert not needs.tend(who, BANDAGE)  # there is none
    give(table, who, (BANDAGE, 2), (SPLINT, 1))
    assert not needs.tend(who, SPLINT) and needs.tend(who, BANDAGE) and not needs.tend(who, BANDAGE)
    before = who.life.vigour
    table.pass_time(who, ticks=5 * TICKS)
    assert not who.life.bleeding and who.life.vigour == before and count(who.life.bag, BANDAGE) == 1 and alike(table, who)


def test_a_shield_and_a_burn_do_not_bleed_and_the_tutorial_never_ends_anybody():
    who = someone()
    assert injuries.heavy(who.life, 30 * POINT, FORCE) and not injuries.heavy(who.life, 30 * POINT, HEAT)
    for survival in (0, 1):
        who = someone(survival=survival, vigour=5 * POINT, bleeding=injuries.BLEEDS)
        pass_seconds(who, injuries.BLEEDS + 1)
        assert who.life.falls == survival and not who.life.bleeding


def drop(table, who, metres):
    for person in both(table, who):
        person.body.z += metres * M
        person.body.grounded = False
    table.pass_time(who, ticks=4 * TICKS)


def test_a_long_fall_sprains_and_a_short_one_does_not():
    table = peaceful()
    who, link = table.sit()
    drop(table, who, 4)
    assert who.body.grounded and not who.life.sprain
    table.pass_time(who, ticks=2 * TICKS, wish=RUN)
    drop(table, who, 12)
    assert who.life.sprain > injuries.SPRAINED - 5
    y = who.body.y
    table.pass_time(who, ticks=TICKS, wish=RUN)
    assert who.body.y - y == pytest.approx(WALK * injuries.LIMPS // 100, rel=0.02)  # no running on it
    give(table, who, (SPLINT, 1))
    assert needs.tend(who, SPLINT)
    y = who.body.y
    table.pass_time(who, ticks=TICKS, wish=RUN)
    assert who.body.y - y == pytest.approx(SPRINT, rel=0.02) and alike(table, who)


def test_water_breaks_a_fall_and_a_glide_does():
    from world_base.world.body import Body
    lake = _lake()
    level = LAND.water(*lake)
    assert not injuries.lands_hard(Body(*lake, level - M, grounded=True), LAND, -30 * M)
    assert injuries.lands_hard(Body(*HOME, LAND.height(*HOME), grounded=True), LAND, -injuries.HARD)
    assert not injuries.lands_hard(Body(*HOME, LAND.height(*HOME), grounded=True), LAND, -3 * M // 2)


def _lake():
    for far in range(0, 6000, 60):
        for turn in range(16):
            x, y = HOME[0] + round(math.sin(turn / 2.546) * far * M), HOME[1] + round(math.cos(turn / 2.546) * far * M)
            if LAND.height(x, y) < LAND.water(x, y) - 3 * M and not LAND.frozen(x, y):
                return x, y
    raise AssertionError("no water anywhere near")


def test_a_night_of_sleep_or_a_fall_leaves_nothing_of_it():
    who = someone(bleeding=9, sprain=9, numb=900)
    fall(who)
    assert not (who.life.bleeding or who.life.sprain or who.life.numb)


def test_the_cures_are_made_by_hand_from_what_grows():
    made = {recipe.makes: recipe for recipe in RECIPES}
    assert made[BANDAGE].of == ((FIBRE, 4),) and made[SPLINT].of == ((STICK, 2), (CORD, 1)) and made[BANDAGE].at == made[SPLINT].at == ""


# Cold and heat.


def test_somebody_in_the_snow_gets_slower_and_a_fire_has_them_back_at_full_pace():
    table = peaceful()
    who, link = table.sit()
    warmth = [-1 * DEGREE]
    table.server.fluids.air = lambda *_: warmth[0]
    table.server.omen = Omen(0, *HOME, 10**12, 0, 10**12)  # a clear sky, so that it stays as cold as it is

    def stroll():
        y = who.body.y
        table.pass_time(who, ticks=TICKS, wish=NORTH)
        table.server.live()
        assert not link.refused
        return who.body.y - y

    def wait(seconds):
        for second in range(seconds):  # to and fro, or they would be in a lake by the end
            table.pass_time(who, ticks=TICKS, wish=(UNIT if second % 2 else -UNIT, 0, 0, False, False, False, False))
            for _ in range(8):
                table.server.live()

    wait(3)
    full = stroll()
    wait(injuries.SLOWS_AFTER - 20)
    assert not injuries.chilled(who.life) and stroll() == pytest.approx(full, rel=0.01)
    wait(30)
    assert injuries.chilled(who.life) == injuries.FIRST_SLOW and stroll() == pytest.approx(full * 0.9, rel=0.02)
    wait(injuries.SLOWEST_AFTER - injuries.SLOWS_AFTER)
    assert injuries.chilled(who.life) == injuries.MOST_SLOW and stroll() == pytest.approx(full * 0.6, rel=0.03)
    assert who.life.vigour == who.life.most_vigour  # it slows long before it hurts, if it only just freezes
    warmth[0] = 18 * DEGREE  # a fire
    wait(injuries.SLOWEST_AFTER // injuries.THAWS + 5)
    assert not who.life.numb and stroll() == pytest.approx(full, rel=0.01) and alike(table, who)


def test_warm_clothes_keep_the_cold_out_of_the_legs_and_a_cool_night_does_nothing():
    clad, cool = someone(air_warm=-1 * DEGREE), someone(air_warm=4 * DEGREE)
    clad.life.bag = tuple(part for family in things.ARMOUR for part in (things.gear(family, 1), 1))
    clad.life.worn = clad.life.bag[::2]
    for who in (clad, cool):
        pass_seconds(who, injuries.SLOWS_AFTER + 60)
        assert not who.life.numb


def test_one_floor_holds_for_all_that_slows():
    who = someone(sprain=9, numb=injuries.SLOWEST_AFTER)
    assert injuries.pace(who.life) == 4200 and injuries.pace(who.life, 100, 80) == 3360
    assert injuries.pace(who.life, 50, 25) == 100 * injuries.LEAST
    assert injuries.pace(someone().life) == 10_000


def test_an_admin_out_of_harms_way_feels_none_of_it():
    who = someone(safe=1, bleeding=50, sprain=50, numb=900, air_warm=-20 * DEGREE)
    pass_seconds(who, 5)
    assert not (who.life.bleeding or who.life.sprain or who.life.numb) and who.life.vigour == who.life.most_vigour


def test_work_in_the_heat_dries_one_out_the_faster_the_hotter_it_is():
    def lost(warm, spends):
        who = someone(air_warm=warm * DEGREE, chill=max(warm - 32, 0) * 5 * POINT)
        pass_seconds(who, 60, spends=spends)
        return needs.FULL_OF - who.life.watered
    rest, work = [lost(warm, 0) for warm in (20, 37, 42)], [lost(warm, 160) for warm in (20, 37, 42)]
    assert rest[1] == pytest.approx(2 * rest[0], rel=0.1) and rest[2] == pytest.approx(rest[1], rel=0.1)
    assert work[1] == pytest.approx(2 * work[0], rel=0.1) and work[2] > 2.6 * work[0]
    assert needs.lasts(someone(chill=needs.DRIES).life)[1] == needs.lasts(someone().life)[1] / 2


def test_the_first_time_the_game_says_what_it_is():
    from types import SimpleNamespace

    from world_base.view.__main__ import Game
    said = []
    game = SimpleNamespace(me=SimpleNamespace(life=born(0, (0, 0, 0), True)), warned=set(), say=lambda *words: said.append(words))
    game._once = lambda *what: Game._once(game, *what)
    Game._weathered(game)
    assert not said
    game.me.life.numb, game.me.life.chill = injuries.SLOWS_AFTER, needs.DRIES
    for _ in range(3):
        Game._weathered(game)
    assert [words[0] for words in said] == ["The cold slows you", "The heat dries you out"] and all("U says" in words[1] for words in said)
