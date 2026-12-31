"""Finding who is near by a map of squares, and by asking everybody, is the same thing."""

import random

import pytest

from world_base.world.nearby import Nearby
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
