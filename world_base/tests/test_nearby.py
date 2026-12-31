"""Finding who is near by a map of squares, and by asking everybody, is the same thing."""

import random

import pytest

from world_base.tests.test_confirm import LAND
from world_base.world.biomes import find_home
from world_base.world.body import Body
from world_base.world.confirm import Person
from world_base.world.creatures import BEAT, Wild
from world_base.world.life import POINT, born
from world_base.world.nearby import Moving, Nearby
from world_base.world.planet import FACES, apart, home
from world_base.world.ring import FACE_STEPS, STEPS_PER_M as M


def plainly(things, reach, x, y):
    found = [(*apart(x, y, at_x, at_y), thing) for at_x, at_y, thing in things]
    return [each for each in found if max(map(abs, each[:2])) <= reach]


@pytest.mark.parametrize("reach", [120 * M, 400 * M])
@pytest.mark.parametrize("where", ["inland", "over an edge", "by a corner"])
def test_the_map_finds_whom_asking_everybody_would(reach, where):
    dice, met = random.Random(f"{reach} {where}"), 0
    for face in range(FACES):
        for turn in range(12):
            middle = {"inland": (FACE_STEPS // 3, FACE_STEPS // 2), "over an edge": ((0, FACE_STEPS)[turn % 2], FACE_STEPS // 2) if turn % 4 < 2 else (FACE_STEPS // 2, (0, FACE_STEPS)[turn % 2]),
                      "by a corner": ((0, FACE_STEPS)[turn % 2], (0, FACE_STEPS)[turn // 2 % 2])}[where]
            things = []
            for n in range(40):
                x, y = (at + dice.randrange(-3 * reach, 3 * reach) for at in middle)
                if where == "by a corner":  # past it there is no place
                    x = min(max(x, 0), FACE_STEPS - 1)
                things.append((*home(2 * FACE_STEPS * face + x, y)[:2], n))
            things.append((things[0][0], things[0][1], "in the same spot"))
            among = Nearby(reach, things)
            for x, y, _ in things:
                found = among.to(x, y)
                assert found == plainly(things, reach, x, y)
                met += len(found)
    assert met > 6 * 12 * 41 * 2  # and not only themselves


def test_just_in_reach_and_just_out_of_it():
    x, y, reach = FACE_STEPS // 2, FACE_STEPS // 2, 400 * M
    among = Nearby(reach, [(x + reach, y - reach, "in"), (x + reach + 1, y, "out"), (x, y + reach + 1, "out")])
    assert among.to(x, y) == [(reach, -reach, "in")] and Nearby(reach, []).to(x, y) == []


@pytest.mark.parametrize("middle", [(FACE_STEPS // 3, FACE_STEPS // 2), (FACE_STEPS, FACE_STEPS // 2), (FACE_STEPS // 2, 0), (FACE_STEPS - 1, FACE_STEPS - 1)])
def test_a_map_of_what_moves_misses_nobody(middle):
    dice, reach = random.Random(f"{middle}"), 120 * M
    moving, places = Moving(reach), {}
    for turn in range(3000):
        number = dice.randrange(60)
        x, y = (min(at + dice.randrange(-4 * reach, 4 * reach), FACE_STEPS - 1 if at == FACE_STEPS - 1 else 1 << 60) for at in middle)
        places[number] = home(x, y)[:2]
        moving.put(number, *places[number], number)
        asks = places[dice.choice(list(places))]
        found = moving.round(*asks)
        assert found == sorted(set(found)), "in the order of their numbers, and each once"
        assert {n for n, at in places.items() if max(map(abs, apart(*asks, *at))) <= reach} <= set(found)


class Unmapped(Wild):
    def _map(self, people):
        """Everybody asks everybody."""


def _lived(beats, edge, mapped):
    """All that a number of creatures around a few homes do, blow by blow."""
    dice, ground = random.Random(4), LAND.twin()
    wild = (Wild if mapped else Unmapped)(ground, random.Random(9))
    wild.clock = lambda: 1e9 + wild.beat / 16
    x, y = (FACE_STEPS - 40 * M, 4581294080) if edge else find_home(2026)
    people = {}
    for number, (east, north) in enumerate([(0, 0), (30, 12), (90, -60), (700, 0), (0, 900), (60, 960)], 1):
        at = home(x + east * M, y + north * M)[:2]
        spot = (*at, ground.height(*at))
        people[number] = Person(Body(*spot, grounded=True), ground, life=born(0, spot, True), number=number)
        for kind in {*range(13)} - {6}:  # a guardian is only there where it has something to guard
            wild.add(kind, spot[0] + dice.randint(-50, 50) * M, spot[1] + dice.randint(-50, 50) * M, None, M if kind in (1, 7) else 0)
    told = []
    for beat in range(1, beats + 1):
        wild.age = 20000 + beat
        for person in people.values():
            person.tick += BEAT
            person.body.x, person.body.y, _ = home(person.body.x + dice.randint(-400, 420), person.body.y + dice.randint(-400, 420))
            person.body.z = ground.height(person.body.x, person.body.y)
        if beat % 5 == 0:
            wild.hurt(dice.choice(list(wild.creatures)), dice.randint(1, 30) * POINT, dice.choice(list(people)), True, (3, 5))
        told.append((repr(wild.step(beat, people)), [(c.number, c.kind, c.x, c.y, c.z, c.heading, c.mood, c.breath, c.health, c.after, c.prey) for c in wild.creatures.values()]))
    return told


@pytest.mark.parametrize("edge", [False, True])
def test_creatures_live_as_if_they_asked_everybody(edge):
    with_map, without = _lived(200, edge, True), _lived(200, edge, False)
    assert with_map == without
    assert any(threats != "[]" for threats, _ in with_map) and len(with_map[-1][1]) > 20
