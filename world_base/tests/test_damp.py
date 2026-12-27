"""Gas in old mines, and what fire makes of it."""

from random import Random
from types import SimpleNamespace

import pytest

from world_base.tests.test_confirm import HOME, LAND, Table
from world_base.tests.test_needs import same_life
from world_base.tests.test_things import put, quiet
from world_base.world import needs, things
from world_base.world.creatures import Wild
from world_base.world.damp import REACH, TURNS, Blast, Damp
from world_base.world.energy import BLAST, harm
from world_base.world.fluids import Fluids
from world_base.world.life import POINT
from world_base.world.magic import Burst
from world_base.world.plants import BY_NAME, KINDS, PLACES
from world_base.world.ring import STEPS_PER_M as M


@pytest.fixture(scope="module")
def pocket():
    """A vein of sulfur that miners laid bare, and the open place before it."""
    adit = LAND.field.caves.nearest_mine(*HOME)
    LAND.field.explore(*adit[:2])
    for i in range(-4, 5):
        for j in range(-4, 5):
            for vein in LAND.veins((adit[0] >> 17) + i, (adit[1] >> 17) + j).values():
                lode = LAND.field.caves.lode((vein.name[0], vein.name[1], vein.name[2] - PLACES))
                if vein.kind == BY_NAME["sulfur"] and lode:
                    return vein, lode[:3]
    raise AssertionError("no sulfur in the nearest mine")


def test_gas_gathers_by_sulfur_and_leaves_with_it(pocket):
    vein, spot = pocket
    ground = LAND.twin()
    damp = Damp(ground, fluids := Fluids(ground), Random(1))
    for _ in range(12):
        damp.look([spot])
    assert vein.name in damp.pockets
    cloud = damp.pockets[vein.name].cloud
    assert cloud.at(*spot) > 500 and cloud.step() and cloud.at(*spot) > 500
    ground.taken.add(vein.name)
    damp.look([spot])
    assert vein.name not in damp.pockets and not cloud.still
    other = next(iter(damp.pockets.values()), None)
    damp.look([(spot[0], spot[1] + 5000 * M, spot[2])])
    assert not damp.pockets and (other is None or other.cloud.number not in fluids.clouds)


class Hollow:
    """A straight shaft two metres wide, or a hall."""

    def __init__(self, wide):
        self.wide, self.works = wide, SimpleNamespace(all={})

    def height(self, x, y):
        return 1 << 40

    def solid(self, x, y, z):
        return not (abs(y // M) < self.wide and abs(z // M) < self.wide)


def forces(wide):
    damp = Damp(Hollow(wide), SimpleNamespace(clouds={}), Random(1))
    damp.blasts.append(Blast(0, 60_000_000, 100, {(0, 0, 0): (0, 0, 0)}, {(0, 0, 0)}))
    felt = []
    while damp.blasts:
        damp.step(lambda _, _kind, points: felt.append(max(points.values())))
    return felt


def test_walls_keep_the_force_in_a_shaft_and_a_hall_lets_it_go():
    shaft, hall = forces(2), forces(12)
    assert len(shaft) > 2 * len(hall) and harm(BLAST, shaft[20]) > 20 * POINT and (len(hall) <= 20 or hall[20] < shaft[20] // 3)
    assert shaft[-1] < shaft[4]


def test_a_spark_goes_down_the_mine_and_is_felt_by_whoever_stands_there(pocket):
    vein, spot = pocket
    table = Table()
    table.server.wild = Wild(LAND.twin(), Random(3))
    who, _ = table.sit()
    quiet(table, who)
    who.ground.field.explore(*spot[:2])
    floor = table.server._ground.footing(*spot)
    put(table, who, spot[0], spot[1], floor)
    for _ in range(100):
        table.pass_time(who)
        table.server.live()
    assert vein.name in table.server.damp.pockets and who.link.refused == 0
    assert who.life.toxin > 0 and who.life.air_good < needs.CHOKES and needs.TOXIC in who.life.emitted[::3]
    mist = [each for each in who.link.mist.values() if each.cells]
    assert mist
    had = who.life.vigour
    table.server.wild._bursts.append(Burst(spot[0], spot[1], spot[2], M, 100, who.link.number, joules=72_000))
    for _ in range(40):
        table.pass_time(who)
        table.server.live()
    assert who.life.vigour < had - 10 * POINT and vein.name in who.ground.taken and vein.name not in table.server.damp.pockets
    assert len(who.link.bursts) > 5 and who.link.refused == 0 and same_life(table, who)


def test_sulfur_is_there_to_be_had():
    assert KINDS[BY_NAME["sulfur"]].tool == "pick" and things.GIVES["sulfur"][0][0] == things.SULFUR and REACH and len(TURNS) == 6
