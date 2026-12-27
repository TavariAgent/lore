"""Days, nights and moons, and the weather that everyone works out alike."""

import math

from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.tests.test_needs import someone
from world_base.tests.test_things import quiet, settle
from world_base.world import admin, air, heavens, needs, weather
from world_base.world.fluids import Fluids
from world_base.world.heavens import DAY, MOONS
from world_base.world.life import POINT
from world_base.world.planet import latitude_longitude
from world_base.world.plants import KINDS
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store
from world_base.world.works import BY_NAME, Work
from world_base.world.confirm import Server


def test_the_sun_rises_in_the_east_and_noon_goes_round_the_planet():
    noon = heavens.until(0, *HOME, 0.5)
    assert heavens.sun(noon, *HOME)[2] > 0.7 > 0 > heavens.sun(noon + DAY // 2, *HOME)[2]
    ways = [heavens.sun(noon + part * DAY // 24, *HOME) for part in range(-12, 12)]
    assert all(abs(math.hypot(*way) - 1) < 1e-9 for way in ways)
    up = sum(way[2] > 0 for way in ways)
    assert 12 <= up <= 15  # days are a little longer than nights
    far = HOME[0] + (3 << 33), HOME[1]
    apart = (latitude_longitude(*far)[1] - latitude_longitude(*HOME)[1]) / 360
    assert abs((heavens.hour(0, *far) - heavens.hour(0, *HOME) - apart + 0.5) % 1.0 - 0.5) < 0.001
    assert heavens.clock(0.5) == "12:00" and heavens.clock(0.999) == "23:59"


def test_moons_are_full_opposite_the_sun_and_never_stand_still():
    for moon in MOONS:
        seen = [heavens.full(moon, beat) for beat in range(0, round(DAY * moon.month), DAY // 4)]
        assert min(seen) < 0.05 and max(seen) > 0.95
        beat = next(beat for beat in range(0, round(DAY * moon.month), DAY // 24) if heavens.full(moon, beat) > 0.995)
        toward, sun = heavens.moon_at(moon, beat, *HOME), heavens.sun(beat, *HOME)
        assert sum(a * b for a, b in zip(toward, sun, strict=True)) < -0.75
    one, two, pole = heavens.stars(12345, *HOME)
    assert all(abs(sum(a * b for a, b in zip(p, q, strict=True))) < 1e-9 for p, q in ((one, two), (two, pole), (one, pole)))


def test_nights_are_colder_and_most_of_all_where_it_is_dry():
    noon, night = heavens.until(0, *HOME, 0.6), heavens.until(0, *HOME, 0.1)
    gaps = [sum(air.warmth(LAND.seed, humid, *HOME, 0, day * DAY + noon) - air.warmth(LAND.seed, humid, *HOME, 0, day * DAY + night) for day in range(12)) / 12 for humid in (30, 160)]
    assert gaps[0] > gaps[1] + 8 * air.DEGREE / 4 > 4 * air.DEGREE


def test_wet_lands_have_more_rain_and_toxic_rain_is_rare_and_seen_coming():
    def days(humid, many=30):
        return [weather.over(LAND.seed, humid, *HOME, beat) for beat in range(weather.CALM, weather.CALM + many * DAY, 960)]
    share = [sum(sky.falls > 0 for sky in days(humid)) / len(days(humid)) for humid in (20, 125, 230)]
    assert share[0] < share[1] < share[2] and share[0] < 0.2 and 0.1 < share[1] < 0.5
    skies = days(125, 60)
    sick = [sky.toxic > 0 for sky in skies]
    assert 0.005 < sum(sick) / len(sick) < 0.12
    first = sick.index(True)
    assert skies[first].falls < 60 or skies[first].toxic < 200  # it turns before it falls
    assert not any(weather.over(LAND.seed, 125, *HOME, beat).toxic for beat in range(0, weather.CALM, 960))
    assert max(abs(a.cover - b.cover) for a, b in zip(*(iter([weather.over(LAND.seed, 125, *HOME, beat) for beat in range(0, 9600, 16)]),) * 2, strict=False)) < 20


def omen(kind):
    return weather.Omen(weather.KINDS.index(kind), *HOME, 1000 * M, 0, 10**9)


def test_toxic_rain_poisons_and_a_roof_keeps_it_off():
    ground = LAND.twin()
    fluids, who = Fluids(ground), someone()
    dry = needs.read(ground, fluids, who, 0, omen("clear"))
    wet = needs.read(ground, fluids, who, 0, omen("storm"))
    _, _, row = needs.read(ground, fluids, who, 0, omen("toxic"))
    assert dry[2] == () and wet[0] < dry[0] - 5 * air.DEGREE and row[0] == needs.TOXIC
    who.life.emitted = row
    from world_base.tests.test_needs import pass_seconds
    pass_seconds(who, 60)
    assert 10 * POINT < who.life.toxin < needs.SICK  # one has minutes to find a roof
    x, y = HOME
    kind = BY_NAME["roof"]
    ground.works.put(1, Work(1, kind, x, y, who.body.z + 3 * M, 0, 0, stands=True))
    assert needs.read(ground, fluids, who, 0, omen("toxic"))[2] == ()
    tree = min((plant for plant in LAND.plants_near(*HOME, 120 * M) if plant.is_tree), key=lambda each: abs(each.x - x) + abs(each.y - y))
    assert KINDS[tree.kind].work and 0 < weather.shelter(LAND, tree.x + M, tree.y, tree.z) < 256


def test_the_clock_and_the_weather_are_told_to_everyone_and_kept(tmp_path):
    table = Table()
    who, _ = table.sit()
    friend, _ = table.sit()
    settle(table, who, friend)
    assert abs(heavens.hour(who.link.age, *HOME) - heavens.MORNING) < 0.01
    assert admin.order(who, admin.HOUR, 0, 0, 0) and admin.order(who, admin.WEATHER, weather.KINDS.index("rain"), 600, 0)
    quiet(table, who)
    quiet(table, friend)
    for each in (who, friend):
        late = heavens.hour(each.link.age, *HOME)
        assert min(late, 1 - late) < 0.01 and each.link.clock.omen.kind == weather.KINDS.index("rain")
        assert abs(each.link.age - table.server.age) <= 2
    assert admin.order(who, admin.WEATHER, 0, 0, 0)
    quiet(table, who)
    assert who.link.clock.omen is None
    store = Store(7, tmp_path)
    server = Server(LAND.twin(), store=store)
    server.since = 123_456
    server.close()
    assert Server(LAND.twin(), store=Store(7, tmp_path)).age == 123_456
