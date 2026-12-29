"""Where the world condenses, hungrily.

Slimes are not sent after anyone. They gather where it is dark and wet, and wait there: in
caves most of all, then in jungles, swamps, forests and the beds of ravines. On open dry
grass there are none, ever. So meeting one is always the player's own doing.

This runs on the server alone, with its own luck, so no client can work out where to look.
"""

import math
import random
from dataclasses import dataclass, field
from typing import Final

from .caves import LATTICE, PATCH
from .cells import CHUNK_BITS, FACE_CHUNKS
from .ground import Ground
from .noise import ONE
from .planet import home
from .ring import QUAD_BITS, STEPS_PER_M
from .runner import job
from .terrain import DRY, FROZEN, MILD, WET

M: Final = STEPS_PER_M
CELL: Final = LATTICE << QUAD_BITS  # one nest at most in each 96 m, as caves are laid out
LOOKS: Final = 5  # places tried in a cell: it gathers in the darkest

type Cell = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Spot:
    x: int
    y: int
    z: int
    gloom: float  # shade and water together, 0 to 1
    room: int  # the largest thing that fits


@dataclass(slots=True)
class Nest:
    asked: bool = False  # its caves are being worked out
    scouted: bool = False  # and now they are known
    ripe: int = 0  # the beat it may condense again
    held: list[Spot] = field(default_factory=list[Spot])  # slimes waiting there, their size as `room`


@job()
def survey(ground: Ground, cell: Cell) -> Cell:
    """Work out a cell's land and caves, which are then remembered. Slow, so it is done to one side.
    Neither ever changes, so it matters to nobody when or where that happens."""
    caves = ground.field.caves
    if caves.patch(cell[0] // PATCH, cell[1] // PATCH) is not None:
        for i in range(-1, (CELL >> CHUNK_BITS) + 1):
            for j in range(-1, (CELL >> CHUNK_BITS) + 1):
                x, y, _ = home((cell[0] * CELL >> CHUNK_BITS) + i, (cell[1] * CELL >> CHUNK_BITS) + j, FACE_CHUNKS)
                caves.column((x, y))
    for x in range(cell[0] * CELL, (cell[0] + 1) * CELL + 1, CELL // 3):
        for y in range(cell[1] * CELL, (cell[1] + 1) * CELL + 1, CELL // 3):
            ground.height(x, y)
    return cell


def gloom(ground: Ground, x: int, y: int, under: bool = False) -> float:
    """How dark and how wet a place is. Without both there is nothing."""
    if ground.cold(x, y) >= FROZEN:
        return 0.0  # they would freeze through
    humidity, _, ravine = ground.climate(x, y)
    wet = min(max((humidity / 255 - DRY / ONE) / ((WET - DRY) / ONE), 0.0), 1.0)
    if under:  # rock sweats, whatever the weather above
        return 0.75 + 0.25 * wet
    height = ground.height(x, y)
    if height < ground.water(x, y) + M // 8 or height < M or ground.broken(x, y):
        return 0.0
    if height < 20 * M and humidity / 255 >= MILD / ONE:  # a swamp
        wet = 1.0
    canopy = min(max((humidity / 255 - MILD / ONE) / ((WET - MILD) / ONE), -1.0) * 0.15 + 0.45, 0.6)
    shade = max(ravine / 255 * 0.7, canopy if humidity / 255 >= MILD / ONE else 0.0)
    return shade * (0.3 + 0.7 * wet)


def darkest(ground: Ground, cell: Cell, dice: random.Random) -> Spot | None:
    """The best place in a cell to gather: under the ground if there is a cave, or else on it."""
    best: Spot | None = None
    left, low = cell[0] * CELL, cell[1] * CELL
    patch = ground.field.caves.patch(cell[0] // PATCH, cell[1] // PATCH)
    if patch is not None:
        inside = ((patch.x - left) // CELL == 0) & ((patch.y - low) // CELL == 0)
        balls = inside.nonzero()[0].tolist()
        for n in dice.sample(balls, min(LOOKS, len(balls))):
            x, y, z, radius = (int(axis[n]) for axis in (patch.x, patch.y, patch.z, patch.radius))
            if z + radius > ground.height(x, y) - M:
                continue  # a mouth: too much light
            floor = ground.footing(x, y, z)
            if abs(floor - z) <= radius and (best is None or radius > best.room):
                best = Spot(x, y, floor, gloom(ground, x, y, under=True), radius)
        if best is not None:
            return best
    for _ in range(LOOKS):
        x, y, _ = home(left + dice.randrange(CELL), low + dice.randrange(CELL))
        dark = gloom(ground, x, y)
        if dark > 0.1 and (best is None or dark > best.gloom):
            best = Spot(x, y, ground.height(x, y), dark, 3 * M)
    return best


def gather(ground: Ground, cell: Cell, dice: random.Random, least: int, largest: int) -> list[Spot]:
    """A pack, if there is one: the darker it is, the likelier, the more of them and the larger."""
    spot = darkest(ground, cell, dice)
    if spot is None or dice.random() > spot.gloom:
        return []
    pack: list[Spot] = []
    for _ in range(dice.randint(2, 3 + round(2 * spot.gloom))):
        size = least + round((largest - least) * dice.random() ** (5 - 2 * spot.gloom))
        turn, far = dice.random() * math.tau, dice.random() * min(3 * M, spot.room * 2 // 3)
        x, y, _ = home(spot.x + round(math.sin(turn) * far), spot.y + round(math.cos(turn) * far))
        pack.append(Spot(x, y, ground.footing(x, y, spot.z + M // 2), spot.gloom, min(size, spot.room)))
    return pack
