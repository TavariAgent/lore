"""What is thrown and goes off: charges and jars out of an alchemist's cauldron.

One bottles what is left of a sprite, brews it, and throws it. It flies in an arc, lies where it falls, and goes off when its fuse is through. Only the
server flies it, so nobody's machine has a say in where it lands.

What comes of it is no spell. A charge lets go of so many joules in one cell of the air, and from there they go the way any blast goes (damp.py): from cell
to cell of whatever is open, shared by all the cells of the front, so in the open it is soon spread thin, and in a shaft or a hall it is not. Whatever
somebody built stands in its way, and takes what hits it. Gas in the way catches.

- A **blasting charge** is force. It digs, and it breaks walls: an iron one with two, one of steel with four or five.
- A **frost bomb** is cold. It chills whatever is alive, turns water near it to ice, and magma to rock.
- A **thermite charge** hardly bursts at all. It burns where it lies, through metal above all.
- A **storm jar** is lightning: it hurts less and stuns.
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, NamedTuple

from .blade import LOOK, is_look
from .body import EYE, TICKS
from .combat import Rite
from .confirm import Person, confirm
from .damp import Blast
from .energy import BLAST, COLD, SHOCK
from .impact import crater
from .planet import home
from .ring import STEPS_PER_M
from .things import BLASTING, FROST_BOMB, STORM_JAR, THERMITE, with_more

if TYPE_CHECKING:
    from .cells import Removal
    from .fluids import Fluids
    from .ground import Ground

M: Final = STEPS_PER_M
BEATS: Final = 16  # in a second
THROW: Final = 15 * M // BEATS  # a beat, and as much upward again as one looks up
PULLS: Final = 10 * M // (BEATS * BEATS)
FUSE: Final = 5 * BEATS // 2
DENTS: Final = 9000  # joules for a tenth of what a bare hand does to a piece
SHOWN: Final = 40  # what the screen knows them by: this and which it is, among the flames


class Charge(NamedTuple):
    joules: int
    kind: int  # of energy
    digs: int = 0  # joules of it that go into the ground under it
    melts: int = 0  # harm to one piece somebody built, if it is of metal. Half of that to any other


CHARGES: Final = {BLASTING: Charge(120_000_000, BLAST, digs=30_000_000), FROST_BOMB: Charge(600_000_000, COLD), THERMITE: Charge(12_000_000, BLAST, melts=48_000),
                  STORM_JAR: Charge(150_000_000, SHOCK)}
ORDER: Final = tuple(CHARGES)


@dataclass(slots=True)
class Thrown:
    thing: int
    by: int
    x: int
    y: int
    z: int
    east: int  # steps a beat
    north: int
    up: int
    left: int = FUSE


@dataclass(slots=True)
class Charges:
    """Every one that lies or flies somewhere."""

    ground: "Ground"
    thrown: list[Thrown] = field(default_factory=list[Thrown])

    def throw(self, thing: int, by: int, at: tuple[int, int, int], way: tuple[int, int, int]) -> None:
        self.thrown.append(Thrown(thing, by, *at, *(part * THROW // LOOK for part in way)))
        self.thrown[-1].up += THROW // 4

    def step(self) -> list[Thrown]:
        """A beat. Gives back those that go off now."""
        done: list[Thrown] = []
        for each in list(self.thrown):
            each.left -= 1
            if each.east or each.north or each.up:
                each.up -= PULLS
                for _ in range(4):
                    x, y, z = each.x + each.east // 4, each.y + each.north // 4, each.z + each.up // 4
                    if self.ground.solid(x, y, z) or z < self.ground.water(x, y) and self.ground.height(x, y) < self.ground.water(x, y):
                        if each.up < 0 and not self.ground.solid(x, y, each.z):
                            each.x, each.y, _ = home(x, y)
                        each.east = each.north = each.up = 0
                        break
                    each.x, each.y, _ = home(x, y)
                    each.z = z
            if each.left <= 0:
                self.thrown.remove(each)
                done.append(each)
        return done

    def seen(self) -> tuple[tuple[int, int, int, int, int, int], ...]:
        """As flames are seen: see `Sight.flames`. They are nobody's, so that whoever threw one sees it as well."""
        return tuple((0, each.x, each.y, each.z, 60 + 60 * (each.left % 8 < 4), SHOWN + ORDER.index(each.thing)) for each in self.thrown)


def burst(each: Thrown) -> Blast:
    """What it is as it goes off."""
    cell = each.x // M, each.y // M, each.z // M
    what = CHARGES[each.thing]
    return Blast(each.by, what.joules, 100, {cell: cell}, {cell}, kind=what.kind, wide=True)


def hole(ground: "Ground", each: Thrown) -> "Removal | None":
    digs = CHARGES[each.thing].digs
    return crater(each.x, each.y, min(each.z, ground.height(each.x, each.y)), 0, digs) if digs and each.z < ground.height(each.x, each.y) + 2 * M else None


def after(fluids: "Fluids", each: Thrown) -> None:
    """What it leaves behind."""
    if each.thing == FROST_BOMB:
        fluids.freeze(each.x, each.y, each.z, 6 * M)


@confirm
def hurl(who: Person, thing: int, east: int, north: int, up: int) -> bool:
    """Light one and throw it where one looks."""
    life, body = who.life, who.body
    if thing not in CHARGES or who.tick < who.ready or life.down or not is_look((east, north, up)):
        return False
    left = with_more(life.bag, thing, -1)
    if left is None:
        return False
    life.bag, life.sitting = left, 0
    who.ready = who.tick + TICKS // 2
    who.rites.append(Rite("hurl", 0, thing, 0, (body.x, body.y, body.z + EYE), (east, north, up)))
    return True
