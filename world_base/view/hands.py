"""What a player's hands are at: the thing they look at and could work on, and the piece they are about to put down."""

import math
from collections.abc import Callable
from typing import Final, NamedTuple

from ..world import grass
from ..world.confirm import Person
from ..world.crafts import ARMS, FAR_PLAN, allowed, force, held_up
from ..world.planet import apart
from ..world.plants import KINDS, Plant
from ..world.ring import STEPS_PER_M
from ..world.life import POINT, Life
from ..world.needs import at_water
from ..world.things import AXE, CRUCIBLE, FLASK, HOLDS, MOLTEN, PICK, TIERS, an, best, called, count
from ..world.wagons import weight
from ..world.wards import PILE, steps
from ..world.works import Work, numbered, settled, solid_boxes
from .homes import Spot

type Place = tuple[int, int, int]
_PACE: Final = STEPS_PER_M // 10


class Aim(NamedTuple):
    plant: Plant | None = None
    work: Work | None = None
    magma: Place | None = None
    water: str = ""  # which kind of it: see needs.at_water
    grass: tuple[int, int] | None = None  # a patch of it: see world/grass.py


def aimed(who: Person, eye: Place, look: tuple[int, int, int], magma_at: Callable[[int, int, int], bool] = lambda _x, _y, _z: False) -> Aim:
    """The first thing along the way one looks that hands could do something with."""
    ground = who.ground
    near = [*ground.plants_near(who.body.x, who.body.y, ARMS), *ground.veins_near(*eye, ARMS)]
    dry = eye[2] > ground.water(*eye[:2])
    long = max(1, math.isqrt(sum(part * part for part in look)))
    works = bool(ground.works.near(who.body.x, who.body.y, ARMS))
    for far in range(_PACE, ARMS + STEPS_PER_M, _PACE):
        x, y, z = (at + part * far // long for at, part in zip(eye, look, strict=True))
        if works and (work := ground.works.at(x, y, z)) is not None:
            return Aim(work=work)
        if magma_at(x, y, z):
            return Aim(magma=(x, y, z))
        for plant in near:
            dx, dy = apart(plant.x, plant.y, x, y)
            wide = max((half for *_, half, _ in plant.stems), default=0) + STEPS_PER_M * (2 if plant.is_tree else 5) // 10
            if plant.root:  # it sits in a wall, or in the roof
                if max(abs(dx), abs(dy), abs(z - plant.z)) < STEPS_PER_M * 7 // 8:
                    return Aim(plant=plant)
                continue
            if abs(dx) < wide and abs(dy) < wide and -STEPS_PER_M // 2 < z - plant.z < (5 if plant.is_tree else 1) * STEPS_PER_M + STEPS_PER_M // 4:
                return Aim(plant=plant)
        if ground.earth(x, y, z):
            patch = x >> grass.BITS, y >> grass.BITS
            if ground.grass(*patch) >= grass.WAIST:
                return Aim(grass=patch)
            break
        if dry and z <= ground.water(x, y) and ground.height(x, y) < ground.water(x, y):
            return Aim(water=at_water(who))
    return Aim()


def slipped(work: Work | None, life: Life, fly: bool) -> tuple[str, str] | None:
    """What to say to somebody who pulled this a moment ago and does not any more, though they never let go. Nothing, if they can see why."""
    if life.dragging or life.riding or life.down:
        return None
    name = "it" if work is None else f"the {work.piece.name}" if work.piece.rolls else "the body"
    if fly:
        return f"You let go of {name}", "It cannot come along while you fly"
    return f"You lost hold of {name}", "It was caught, or too far behind"


def hint(who: Person, aim: Aim) -> str:
    """What could be done with it, in one line."""
    use, take, lock, down = (f"[{name}]" for name in ("use", "take", "lock", "unbuild"))
    if aim.magma is not None:
        held, room = count(who.life.bag, CRUCIBLE), HOLDS * count(who.life.bag, CRUCIBLE) - count(who.life.bag, MOLTEN)
        return f"Magma  {use} fill a crucible" if room > 0 else "Magma: your crucibles are full" if held else "Magma: a crucible would hold it"
    if aim.water:
        flasks, thirsty = count(who.life.bag, FLASK), who.life.watered < 99 * POINT
        if aim.water == "fresh":
            return f"Water  {use} drink" + (f" and fill {flasks} flask{'s' * (flasks > 1)}" if flasks else "") if thirsty or flasks else ""
        return "Sea water: it only makes one thirstier" if aim.water == "salt" else f"Ice  {use} break some off" if best(who.life, PICK) >= 0 else "Ice: a pick would get some off"
    if aim.grass is not None:
        return f"Grass  {use} mow it"
    if aim.plant is not None:
        kind = KINDS[aim.plant.kind]
        if not force(who.life, aim.plant):
            has = kind.tool in ("axe", "pick") and best(who.life, AXE if kind.tool == "axe" else PICK) >= 0
            better = f"it takes {an(TIERS[kind.needs - 1])} {kind.tool} or better" if kind.needs > 1 else f"it takes {an(kind.tool)}"
            return f"{kind.name.capitalize()}: {'yours will not do, ' if has else ''}{better}"
        done = who.life.worked * 10 // kind.work if (who.life.task_x, who.life.task_y, who.life.task_z) == aim.plant.name else 0
        return f"{kind.name.capitalize()}  {use} take it" + (f"  {min(done, 99)} %" if done else "")
    work = aim.work
    if work is None:
        return ""
    name = work.piece.name.capitalize()
    shut = "" if allowed(who, work) else "  locked"
    if not work.stands:
        needs = ", ".join(f"{many} {called(thing).lower()}" for thing, many in work.lacks())
        return f"{name}: needs {needs}  {use} bring" + (f"  {take} take what is there" if work.bag and not shut else "") + shut
    if shut:
        return f"{name}: locked  {lock} say its row" + (f"  hold {down} break it")
    if work.kind == PILE:
        many, whose = len(work.bag) // 2, "Your" if work.owner == who.mark else "Somebody's" if work.look < 100 else "Its"
        what = f"{whose} body" if work.look else f"{whose} things"
        pull = f"  {take} {'let go' if who.life.dragging == work.number else 'drag it'}" if work.look else ""
        if not many:
            return f"{what}, with nothing on it{pull}"
        first = work.bag[0] if who.life.task_x != work.number or not count(work.bag, who.life.task_z) else who.life.task_z
        done = who.life.worked * 100 // steps(first, work.look) if who.life.task_x == work.number else 0
        return f"{what}, {many} thing{'s' * (many != 1)}  hold {use} undo the {called(first).lower()}" + (f"  {done} %" if done else "") + f"  {lock} look{pull}"
    if work.piece.rolls:
        full = f"{len(work.bag) // 2} of {work.piece.slots} slots, {weight(work.bag) // 10} of {work.piece.bears:,} kg"
        return f"{name}: {full}  {use} look inside  {take} {'let go' if who.life.dragging == work.number else 'pull it'}"
    does = {"iron door": "shut" if work.open else "open", "steel door": "shut" if work.open else "open", "brazier": "cook", "door": "shut" if work.open else "open", "gate": "shut" if work.open else "open", "chest": "look inside", "bed": "wake up here from now on",
            "bench": "work", "furnace": "work", "anvil": "work", "campfire": "cook", "cauldron": "brew"}.get(work.piece.name, "")
    return f"{name}" + (f"  {use} {does}" if does else "") if does else ""


def planned(who: Person, eye: Place, look: tuple[int, int, int], kind: int, turn: int, lift: int) -> tuple[Spot, bool]:
    """Where a piece would go down, and whether it may."""
    ground = who.ground
    long = max(1, math.isqrt(sum(part * part for part in look)))
    most = FAR_PLAN * 2 // 3
    x, y, z = eye
    for far in range(STEPS_PER_M, most, STEPS_PER_M // 5):
        nx, ny, nz = (at + part * far // long for at, part in zip(eye, look, strict=True))
        if ground.earth(nx, ny, nz) or (work := ground.works.at(nx, ny, nz)) is not None and work.stands:
            break
        x, y, z = nx, ny, nz
    floor = ground.footing(x, y, z)
    if z - floor < 3 * STEPS_PER_M // 2:  # near the ground, or on top of something: stand on it
        z = floor
    x, y, z = settled(x, y, z + lift)
    spot = kind, x, y, z, turn
    good = numbered(*spot) not in ground.works.all and held_up(who, x, y, z) and (who.admin or not ground.shared(x, y))
    return spot, good


def middle(work: Work) -> Place:
    """The middle of a piece, for sparks and sounds."""
    boxes = solid_boxes(work.kind, work.turn, False)
    return work.x, work.y, work.z + max(box[5] for box in boxes) // 2


