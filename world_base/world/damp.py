"""Bad air in old mines: the gas that seeps out of sulfur, and what it does when fire finds it.

Where miners laid a vein of sulfur bare, gas has gathered in the cut before it. It is a cloud like any other (clouds.py) that lies still: it
poisons, and it leaves nothing to breathe. Take the sulfur and what is left of it thins out.

Fire sets it off, and not only there: anything that burns asks the cells round it for a gas that would (`Gas.burns` in clouds.py), wherever that
came from. The blast is worked out as a front that goes from cell to cell of a metre through whatever is open, some metres a beat. All it
has is the energy of the gas it burns on its way, in joules, shared by every cell the front has at that moment. In a cavern the front grows with every
step, and there is soon nothing left for each. In a shaft the walls let it grow no wider, so nearly all of it goes on down the length, round corners
and into the next pocket, which feeds it. Cells against a wall push harder still, since what hits the wall comes back.

How well a gas burns depends on what lit it. A spark only just does it. The more joules there were to begin with, the faster all of it goes, and
the more of it becomes force: see `drive`.

Only the server knows any of this. It tells players of the blow ahead of time, like every other (combat.py), and shows them the flame as it
passes.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from random import Random
from typing import TYPE_CHECKING, Final, NamedTuple

import numpy as np

from .energy import BLAST
from .clouds import ACROSS, DAMP, GASES, TALL, Cloud
from .impact import crater
from .plants import BY_NAME, PLACES, Plant
from .ring import STEPS_PER_M

if TYPE_CHECKING:
    from .cells import Removal
    from .fluids import Fluids
    from .ground import Ground
    from .works import Work

M: Final = STEPS_PER_M
type Cell = tuple[int, int, int]  # of a metre
type Spot = tuple[int, int, int]

WAKES: Final = 56 * M  # how near somebody has to be for a pocket to be there at all
SLEEPS: Final = 110 * M
HOLDS: Final = 260  # cells a pocket has at most
REACH: Final = 11  # metres from the vein to its rim, along the mine
THICK: Final = 1000  # of the gas, at the vein
STRENGTH: Final = 11
LOSES: Final = 40  # one part in so many of the energy goes into the rock with each metre
SPENT: Final = 90_000  # with fewer joules than this for a cell, the front is out
MEETS: Final = 200  # one part in so many of what goes through a cell goes into a body that stands in it
SPARK: Final = 1000  # joules that only just light a gas
HARDEST: Final = 300  # percent: the most that what lit it can add to
NO_HOLE: Final = 3_000_000  # joules in a cell that leave the rock beside it whole
STEPS: Final = 2  # metres the front goes in a beat
MOST: Final = 6000  # cells one blast may ever reach
TURNS: Final = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
_ROUND: Final = sorted(((dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)), key=lambda at: at[0] ** 2 + at[1] ** 2 + at[2] ** 2)
CATCHES: Final = 60  # thinner than this, a gas does not
_SULFUR: Final = BY_NAME["sulfur"]


def middle(cell: Cell) -> Spot:
    return cell[0] * M + M // 2, cell[1] * M + M // 2, cell[2] * M + M // 2


def drive(joules: int) -> int:
    """What lit a gas makes it burn harder: a fifth more with every doubling over a spark. In percent."""
    return min(100 + 20 * max(joules // SPARK, 1).bit_length() - 20, HARDEST)


class Flash(NamedTuple):
    """Where the front stands for a moment."""

    x: int
    y: int
    z: int
    joules: int
    kind: int = BLAST


@dataclass(slots=True)
class Pocket:
    vein: Plant
    cloud: Cloud
    cells: frozenset[Cell]


@dataclass(slots=True)
class Blast:
    by: int  # whoever lit it
    joules: int
    drive: int  # percent of what the gas would give to a spark
    front: dict[Cell, Cell]  # each with the way it came
    been: set[Cell]
    gone: int = 0  # metres
    kind: int = BLAST  # of energy
    wide: bool = False  # it began above the ground: what is open to it is all that is not solid
    met: dict[int, int] = field(default_factory=dict[int, int])  # what people have built that stood in its way, and the joules that hit it


@dataclass(slots=True)
class Damp:
    ground: "Ground"
    fluids: "Fluids"
    dice: Random = field(default_factory=Random)
    pockets: dict[tuple[int, int, int], Pocket] = field(default_factory=dict[tuple[int, int, int], Pocket])
    blasts: list[Blast] = field(default_factory=list[Blast])
    flashes: list[Flash] = field(default_factory=list[Flash])  # what the last beat lit up
    blown: list[tuple[int, Plant]] = field(default_factory=list[tuple[int, Plant]])  # by whom, and veins that went with it
    holes: "list[Removal]" = field(default_factory=lambda: list["Removal"]())
    _seen: dict[Cell, bool] = field(default_factory=dict[Cell, bool])
    struck: list[tuple[int, dict[int, int]]] = field(default_factory=list[tuple[int, dict[int, int]]])  # by whom, and what they broke or dented with a blast that is over

    def _open(self, cell: Cell) -> bool:
        known = self._seen.get(cell)
        if known is None:
            x, y, z = middle(cell)
            known = self._seen[cell] = z < self.ground.height(x, y) and not self.ground.solid(x, y, z)
        return known

    def _free(self, cell: Cell, to: Cell, blast: Blast) -> bool:
        """Can this blast go from here to there?"""
        return not self.ground.earth(*middle(to)) and self._between(cell, to) is None if blast.wide else self._open(to)

    def _between(self, cell: Cell, to: Cell) -> "Work | None":
        """What people have built between two cells. A wall is thinner than a cell, so it takes more than a look at the middles."""
        works = self.ground.works
        if not works.all:
            return None
        x, y, z = middle(cell)
        step = tuple((b - a) * M // 8 for a, b in zip(cell, to, strict=True))
        for n in range(1, 9):
            found = works.at(x + step[0] * n, y + step[1] * n, z + step[2] * n, solid=True)
            if found is not None:
                return found
        return None

    def _flood(self, start: Cell) -> dict[Cell, int]:
        """What is open round a place, and how far one has to go to get there."""
        found, edge = {start: 0}, [start]
        for far in range(1, REACH + 1):
            edge = [cell for cell in dict.fromkeys((x + dx, y + dy, z + dz) for x, y, z in edge for dx, dy, dz in TURNS)
                    if cell not in found and self._open(cell)]
            found.update((cell, far) for cell in edge[:max(HOLDS - len(found), 0)])
            if len(found) >= HOLDS:
                break
        return found

    def look(self, people: Iterable[Spot]) -> None:
        """Let gas gather where somebody comes near, one pocket at a time, and forget what everybody has left."""
        people = list(people)

        def near(x: int, y: int, z: int, reach: int) -> bool:
            return any(max(abs(px - x), abs(py - y), abs(pz - z)) < reach for px, py, pz in people)
        for name, pocket in list(self.pockets.items()):
            old, vein = pocket.cloud, pocket.vein
            if not near(vein.x, vein.y, vein.z, SLEEPS):
                self.fluids.drop(old.number)
                del self.pockets[name]
            elif not self.ground.stands(vein):  # nothing feeds it any more
                old.still = False
                del self.pockets[name]
        for x, y, z in people:
            if not self.ground.mapped(x, y, WAKES):
                continue  # in a world of one's own this is the thread that draws, and it comes back to this
            for vein in self.ground.veins_near(x, y, z, WAKES):
                if vein.kind != _SULFUR or vein.name in self.pockets:
                    continue
                across, along, place = vein.name
                lode = self.ground.field.caves.lode((across, along, place - PLACES))
                if lode is None:
                    continue
                start = lode[0] // M, lode[1] // M, lode[2] // M
                if not self._open(start):
                    continue
                cells = self._flood(start)
                corner = start[0] - ACROSS // 2, start[1] - ACROSS // 2, start[2] - TALL // 3
                cloud = self.fluids.hang(corner[0] * M, corner[1] * M, corner[2] * M, DAMP)
                if cloud is None:
                    return
                cloud.solid[:] = True
                at = np.array(list(cells)) - np.array(corner)
                much = np.array([THICK * (REACH + 1 - far) // (REACH + 1) for far in cells.values()])
                cloud.solid[tuple(at.T)] = False
                cloud.give(at, much, STRENGTH)
                self.pockets[vein.name] = Pocket(vein, cloud, frozenset(cells))
                return

    def light(self, x: int, y: int, z: int, by: int, joules: int = SPARK) -> bool:
        """Something burns at a place, this hard. Is there anything that would catch, there or in the cells round it?"""
        burning = [cloud for cloud in self.fluids.clouds.values() if GASES[cloud.gas].burns]
        if not burning:
            return False
        cell = x // M, y // M, z // M
        for near in ((cell[0] + dx, cell[1] + dy, cell[2] + dz) for dx, dy, dz in _ROUND):
            if any(cloud.at(*middle(near)) >= CATCHES for cloud in burning) and self._open(near):
                self.blasts.append(Blast(by, joules, drive(joules), {near: near}, {near}))
                return True
        return False

    def _burn(self, blast: Blast) -> None:
        """What gas there is where the front stands goes up. A vein that fed any of it goes with it."""
        for cloud in list(self.fluids.clouds.values()):
            burns = GASES[cloud.gas].burns
            if not burns:
                continue
            took = sum(cloud.take(*middle(cell)) for cell in blast.front)
            blast.joules += took * burns * blast.drive // 100
        for name, pocket in list(self.pockets.items()):
            if not pocket.cells.isdisjoint(blast.front):
                del self.pockets[name]
                pocket.cloud.still = False  # whatever the front does not reach is free to go
                self.blown.append((blast.by, pocket.vein))

    def step(self, harm: Callable[[int, int, dict[Cell, int]], None]) -> None:
        """A beat. `harm` is told by whom, of what kind of energy, and how many joules go into a body in each cell the front passes."""
        self.flashes.clear()
        for blast in list(self.blasts):
            for _ in range(STEPS):
                self._burn(blast)
                each = blast.joules // max(len(blast.front), 1)
                felt: dict[Cell, int] = {}
                onward: dict[Cell, Cell] = {}
                for cell in blast.front:
                    x, y, z = cell
                    walls = 0
                    for dx, dy, dz in TURNS:
                        to = x + dx, y + dy, z + dz
                        if to in blast.been:
                            continue
                        if to in onward or self._free(cell, to, blast):
                            onward[to] = cell
                        else:
                            walls += 1
                            if blast.kind == BLAST and (work := self._between(cell, to)) is not None:
                                blast.met[work.number] = blast.met.get(work.number, 0) + each
                    felt[cell] = each * (6 + walls) // 6
                    if walls and blast.kind == BLAST and each > NO_HOLE and self.dice.randrange(40) == 0 and len(self.holes) < 3:
                        hole = crater(*middle(cell), 0, min(each, 12_000_000))
                        self.holes += [hole] if hole else []
                harm(blast.by, blast.kind, {cell: much // MEETS for cell, much in felt.items()})
                if blast.gone % 2 == 0:  # some of it to look at, more where it is strong
                    for cell in self.dice.sample(sorted(felt), min(1 + min(each // 2_000_000, 2), len(felt))):
                        self.flashes.append(Flash(*middle(cell), felt[cell], blast.kind))
                blast.been.update(onward)
                blast.front = onward
                blast.gone += 1
                blast.joules -= blast.joules // LOSES
                if not onward or len(blast.been) > MOST or blast.joules // len(onward) < SPENT and not self._fed(onward):
                    self.blasts.remove(blast)
                    if blast.met:
                        self.struck.append((blast.by, blast.met))
                    break
        if not self.blasts and len(self._seen) > 20_000:
            self._seen.clear()

    def _fed(self, front: Iterable[Cell]) -> bool:
        """Is there more to burn right ahead?"""
        burning = [cloud for cloud in self.fluids.clouds.values() if GASES[cloud.gas].burns]
        return any(cloud.at(*middle(cell)) >= CATCHES for cloud in burning for cell in front)

    def changed(self) -> None:
        """Somebody dug or built: what is open has to be asked again."""
        self._seen.clear()
