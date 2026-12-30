"""Leaving the game at rest, totems, and what is counted: see sleepers.py, totems.py and tallies.py."""

import json
import random

import pytest

from world_base.world import combat, needs, sleepers, tallies, totems
from world_base.world.blade import LOOK
from world_base.world.body import TICKS, Body
from world_base.world.confirm import Server
from world_base.world.crafts import batter, raise_totem
from world_base.world.creatures import Wild
from world_base.world.energy import FORCE
from world_base.world.flow import FULL, MAGMA, WATER
from world_base.world.life import POINT
from world_base.world.actions import sit
from world_base.world.ring import STEPS_PER_M
from world_base.world.store import Store
from world_base.world.works import BY_NAME, PIECES, Mark, Rest, Work, mark, numbered

from test_confirm import HOME, LAND, Table
from world_base.world.life import asks

M = STEPS_PER_M
FAR = HOME[0] + 700 * M, HOME[1]


def _here(table, who, east=0):
    """Both sides agree that they stand far from the start, with some strength."""
    x, y = FAR[0] + east, FAR[1]
    for each in (who, table.guest(who.link).person):
        each.body.x, each.body.y, each.body.z, each.body.grounded = x, y, LAND.height(x, y), True
        each.life.vigour, each.life.mana, each.life.focus = each.life.most_vigour, 90 * POINT, 100 * POINT
        each.life.meditation = each.life.wisdom = asks("meditation", 30) * POINT
        each.life.stillness = 30 * 64  # which is what wakes Wisdom
    table.pass_time(who, ticks=16)


def _wall(table, owner, x, y, kind="wooden wall", hurt=0):
    kind = BY_NAME[kind] if kind in BY_NAME else next(i for i, piece in enumerate(PIECES) if "wall" in piece.name)
    work = Work(numbered(kind, x, y, LAND.height(x, y), 0), kind, x, y, LAND.height(x, y), 0, mark(owner), stands=True, hurt=hurt)
    made = Mark(work.number, work, None)
    table.server._ground.apply(made)
    table.server._pass_on(0, [made])
    return work


def _two():
    table = Table()
    table.server.pvp = True
    table.server.wild = Wild(table.server._ground, random.Random(4))
    anna, bob = table.sit()[0], table.sit()[0]
    for who, name in ((anna, "Anna"), (bob, "Bob")):
        guest = table.guest(who.link)
        guest.name = name
        for each in (who, guest.person):
            each.mark, each.pvp = mark(name), True
    return table, anna, bob


def test_only_who_sits_still_and_unhurt_leaves_at_rest():
    table, anna, _ = _two()
    _here(table, anna)
    person = table.guest(anna.link).person
    assert not sleepers.rests(person)
    assert sit(anna, True, 0, LOOK)
    table.pass_time(anna, ticks=sleepers.STILL // 2)
    assert not sleepers.rests(person)
    table.pass_time(anna, ticks=sleepers.STILL)
    assert sleepers.rests(person) == sleepers.rests(anna) == sleepers.IN_MEDITATION
    person.life.hurt = person.tick - TICKS
    assert not sleepers.rests(person)


def test_a_bed_is_as_good():
    table, anna, _ = _two()
    _here(table, anna)
    _wall(table, "Bob", FAR[0] + M, FAR[1], "bed")
    assert sleepers.rests(table.guest(anna.link).person) == sleepers.BY_A_BED


def _asleep(table, who):
    assert sit(who, True, 0, LOOK)
    table.pass_time(who, ticks=sleepers.STILL + 32)
    number = who.link.number
    table.server.leave(number)
    return number, table.server.asleep.all[number]


def test_a_shield_takes_the_blows_until_it_is_used_up():
    table, anna, bob = _two()
    _here(table, anna)
    number, each = _asleep(table, anna)
    life = each.person.life
    health, had = life.vigour, life.shield
    assert life.camped == sleepers.IN_MEDITATION and had == life.most_vigour * (20 + life.able("meditation")) // 100
    table.server._hit_asleep(number, had - 1, 0, 0, "Ghoul")
    assert life.vigour == health and life.shield == 1
    table.server._hit_asleep(number, 5 * POINT, 0, 0, "Ghoul")
    assert life.vigour < health and not life.shield and "The shield round you broke" in each.tale
    assert table.server.join("Anna", Body(0, 0, 0)).life.camped == 0


def test_what_they_built_is_tougher_until_they_are_back_and_both_sides_know():
    table, anna, bob = _two()
    _here(table, anna)
    _here(table, bob, 3 * M)
    near, away = _wall(table, "Anna", FAR[0] + 4 * M, FAR[1] + M), _wall(table, "Anna", FAR[0] + 60 * M, FAR[1])
    number, each = _asleep(table, anna)
    table.pass_time(bob, ticks=16)
    percent = sleepers.toughness(each.person.life)
    assert percent == 80 and bob.ground.resting == table.server._ground.resting != {}
    for ground in (bob.ground, table.server._ground):
        assert ground.withstood(near, 90) == 50 and ground.withstood(away, 90) == 90
    assert batter(bob, near.number)
    table.pass_time(bob, ticks=32)
    assert not bob.link.refused and table.server._ground.works.all[near.number].hurt == 10 * 100 // 180
    table.server.join("Anna", Body(0, 0, 0))
    table.pass_time(bob, ticks=16)
    assert not bob.ground.resting and not table.server._ground.resting


def test_a_blast_does_less_to_them_too_and_is_a_deed():
    table, anna, bob = _two()
    _here(table, anna)
    wall = _wall(table, "Anna", FAR[0] + 4 * M, FAR[1] + M)
    number, each = _asleep(table, anna)
    table.server._dent(wall, 90, bob.link.number)
    assert table.server._ground.works.all[wall.number].hurt == 50 and table.server.tallies.of("Bob")["battered"] == 1


def test_whoever_is_knocked_out_has_no_walls_left_to_harden():
    table, anna, _ = _two()
    _here(table, anna)
    number, each = _asleep(table, anna)
    assert table.server._ground.resting
    table.server._hit_asleep(number, 900 * POINT, 0, 0)
    assert each.person.life.falls and not table.server._ground.resting and not each.person.life.camped


def test_rest_lasts_through_a_restart(tmp_path):
    now = [0.0]

    def world():
        return Server(LAND.twin(), lambda: now[0], Store(77, tmp_path))

    server = world()
    number = server.join("Anna", Body(*FAR, LAND.height(*FAR), grounded=True)).number
    person = server.guests[number].person
    person.life.sitting, person.tick = 1, 1 + sleepers.STILL
    server.close()  # nobody left: it was the server that stopped
    server = world()
    each = server.asleep.all[server.asleep.of("Anna")]
    assert each.person.life.camped == sleepers.IN_MEDITATION and each.person.life.shield > 0
    assert server._ground.resting[mark("Anna")].percent >= 50
    assert server.join("Bob", Body(0, 0, 0)).resting == tuple(server._ground.resting.values())
    server.close()


def test_what_hunts_finds_them_less_often():
    table, anna, _ = _two()
    _here(table, anna)
    number, each = _asleep(table, anna)
    wild, life = table.server.wild, each.person.life
    from world_base.world import fiends
    wild.age = next(age for age in range(0, 60_000, 200) if (setattr(wild, "age", age), fiends.dark(wild, *FAR))[1])
    found = []
    for camped in (0, 1):
        life.camped, dice = camped, random.Random(1)
        found.append(sum(bool(sleepers.visitor(wild, each, i * sleepers.ASKS - number * 7, number, dice)) for i in range(12_000)))
    assert found[1] * 3 < found[0]


def test_guardians_go_for_a_player_who_strikes_their_own():
    table, anna, bob = _two()
    _here(table, anna)
    _here(table, bob, 2 * M)
    number, each = _asleep(table, anna)
    each.person.life.ally_2, each.person.life.hale_2 = 1 + 5 * 4 + 1, 400 * POINT
    for _ in range(2):  # and not twice in one breath
        table.server._hit_asleep(number, POINT, bob.link.number, 0)
    table.pass_time(bob, ticks=2)
    assert sum(type(getattr(news, "what", news)).__name__ == "Threat" for news in table.guest(bob.link).told) == 1
    assert "Your guardians went for Bob" in each.tale


@pytest.mark.parametrize("which", totems.TOTEMS)
def test_a_totem_asks_for_wisdom_and_mana_and_there_is_one(which):
    table, anna, _ = _two()
    _here(table, anna)
    for each in (anna, table.guest(anna.link).person):
        each.life.stillness = 0
    assert not raise_totem(anna, which, 0, LOOK)
    _here(table, anna)
    mana = anna.life.mana
    assert not raise_totem(anna, BY_NAME["bed"], 0, LOOK)
    assert raise_totem(anna, which, 0, LOOK) and anna.life.mana < mana
    table.pass_time(anna, ticks=TICKS)
    first = anna.life.totem
    assert totems.near(table.server._ground, anna.body, which)
    assert raise_totem(anna, which, LOOK, 0)
    table.pass_time(anna, ticks=TICKS)
    works = table.server._ground.works.all
    assert not anna.link.refused and first not in works and [work.number for work in works.values() if work.kind in totems.TOTEMS] == [anna.life.totem]
    table.now += totems.STANDS + 2
    table.server._date()
    assert anna.life.totem not in works


def test_a_ward_takes_from_a_blow_and_stays_beside_whoever_rests_there():
    table, anna, _ = _two()
    _here(table, anna)
    person = table.guest(anna.link).person
    before = person.life.vigour
    combat.struck(person, 20 * POINT, FORCE)
    lost, person.life.vigour, person.life.hurt = before - person.life.vigour, before, 0
    assert raise_totem(anna, totems.WARD, 0, LOOK)
    table.pass_time(anna, ticks=2)
    person = table.guest(anna.link).person
    ward = Work(5, totems.WARD, person.body.x + M, person.body.y, person.body.z, 0, person.mark, stands=True, poured=True)
    plain = sleepers.shield(person)
    table.server._ground.apply(Mark(5, ward, None))
    assert sleepers.shield(person) == plain * 3 // 2
    combat.struck(person, 20 * POINT, FORCE)
    assert before - person.life.vigour < lost


def test_a_ward_goes_a_day_after_its_owner_left(monkeypatch):
    clock = [1_000_000.0]
    monkeypatch.setattr("time.time", lambda: clock[0])
    table, anna, _ = _two()
    _here(table, anna)
    assert raise_totem(anna, totems.WARD, 0, LOOK)
    table.pass_time(anna, ticks=TICKS)
    number, each = _asleep(table, anna)
    works, ward = table.server._ground.works.all, each.person.life.totem
    for _ in range(3):
        table.now += totems.STANDS + 2
        table.server._date()
        assert ward in works
    clock[0] += totems.KEPT
    table.now += totems.STANDS + 2
    table.server._date()
    assert ward not in works


def test_a_hearth_gives_health_back():
    table, anna, _ = _two()
    _here(table, anna)
    life, gained = anna.life, []
    for kind in (None, totems.HEARTH):
        if kind:
            anna.ground.apply(Mark(6, Work(6, kind, anna.body.x + M, anna.body.y, anna.body.z, 0, 0, stands=True, poured=True), None))
        life.vigour, anna.tick = life.most_vigour // 2, 64 * 1000
        needs.live(anna)
        gained.append(life.vigour)
    assert gained[1] - gained[0] == totems.WARMS


def test_what_was_poured_is_there_after_a_restart(tmp_path):
    now = [0.0]

    def world():
        return Server(LAND.twin(), lambda: now[0], Store(78, tmp_path))

    server = world()
    z = LAND.height(*FAR)
    server.fluids.pour(*FAR, z + M, WATER, 5 * FULL, mark("Anna"))
    server.fluids.pour(FAR[0] + 200 * M, FAR[1], LAND.height(FAR[0] + 200 * M, FAR[1]) + M, MAGMA, 4 * FULL, mark("Bob"))
    for beat in range(1, 30):
        server.fluids.run(beat)
    had = {number: (basin.mass.copy(), basin.heat.copy(), basin.kind.copy(), basin.corner, basin.owner) for number, basin in server.fluids.basins.items()}
    assert len(had) == 2
    server.close()
    server = world()
    for number, (mass, heat, kind, corner, owner) in had.items():
        basin = server.fluids.basins[number]
        assert (basin.mass == mass).all() and (basin.heat == heat).all() and (basin.kind == kind).all() and (basin.corner, basin.owner) == (corner, owner)
    server.fluids.run(31)  # it goes on, and a new one gets a number of its own
    server.fluids.pour(FAR[0] + 400 * M, FAR[1], LAND.height(FAR[0] + 400 * M, FAR[1]) + M, WATER, FULL)
    assert max(server.fluids.basins) == 3
    server.fluids.basins.clear()
    server.close()
    server = world()
    assert not server.fluids.basins
    server.close()


def test_deeds_count_once_a_day_and_a_blow_back_is_not_the_first(monkeypatch):
    clock = [1_000_000.0]
    monkeypatch.setattr("time.time", lambda: clock[0])
    counted = tallies.Tallies()
    assert counted.blow(1, 2, 0.0) and not counted.blow(2, 1, 5.0) and counted.hurt_by_somebody(1, 9.0) and not counted.hurt_by_somebody(1, 9999.0)
    for _ in range(3):
        counted.deed("Anna", "healed", 2)
        counted.deed("Anna", "robbed", 2)
        counted.deed("Anna", "robbed", 3)
    assert counted.of("anna") == {"healed": 1, "robbed": 2} == counted.of() and counted.karma("Anna") == -1
    clock[0] += tallies.DAY
    counted.deed("Anna", "healed", 2)
    assert counted.karma("Anna") == 0


def test_the_server_counts_what_people_do():
    table, anna, bob = _two()
    _here(table, anna)
    _here(table, bob, 3 * M)
    wall = _wall(table, "Anna", FAR[0] + 4 * M, FAR[1] + M)
    table.pass_time(bob, ticks=16)
    assert batter(bob, wall.number)
    table.pass_time(bob, ticks=32)
    table.pass_time(anna, ticks=TICKS, wish=(0, 700, 0, False, False, False, False))
    table.server._fight(bob.link.number, anna.link.number, POINT, (bob.body.x, bob.body.y, bob.body.z))
    table.server._fight(anna.link.number, bob.link.number, POINT, (anna.body.x, anna.body.y, anna.body.z))
    counted = table.server.tallies
    assert counted.of("Bob")["battered"] == 1 and counted.of("Bob")["struck first"] == 1 and not counted.of("Anna")["struck first"]
    assert M < counted.of("Anna")["on foot"] < 10 * M and counted.of("Anna")["on foot"] <= counted.of()["on foot"]
    assert counted.karma("Bob") == -2 and counted.karma("Anna") == 0
    sums = json.loads(json.dumps(table.server.sums()))
    assert sums["asleep"] == 0 and set(sums) == {"asleep", "knocked_out", "felled", "built", "made", "km_on_foot"}


def test_healing_others_and_defending_sleepers_count():
    table, anna, bob = _two()
    _here(table, anna)
    _here(table, bob, 2 * M)
    server, counted = table.server, table.server.tallies
    hurt = table.guest(anna.link).person
    balm = combat.Rite("balm", 9000, 30, 0, (hurt.body.x, hurt.body.y, hurt.body.z + M))
    server._carry_out(bob.link.number, balm)
    assert not counted.of("Bob")["healed"]  # there was nothing to heal
    hurt.life.vigour //= 2
    server._carry_out(bob.link.number, balm)
    assert counted.karma("Bob") == 1
    counted.blow(bob.mark, anna.mark, table.now)
    counted._today.clear()
    server._carry_out(bob.link.number, balm)
    assert counted.karma("Bob") == 1  # they did that themselves


def test_what_was_counted_is_written_down(tmp_path):
    store = Store(79, tmp_path)
    counted = tallies.Tallies()
    counted.add("Anna", "built", 4)
    store.tally([(name, counted.of(name)) for name in counted.fresh])
    store.close()
    store = Store(79, tmp_path)
    assert store.tallies() == {"anna": {"built": 4}, "": {"built": 4}}
    store.close()


def test_rest_travels():
    from world_base.world import net  # it says what may
    from world_base.world.wire import pack, unpack
    assert net and unpack(pack(Rest(1, 2, 3, 50))) == Rest(1, 2, 3, 50)
