"""What a player's hands are at: the thing they look at and could work on, and the piece they are about to put down."""

import math
from collections.abc import Callable
from typing import Final, NamedTuple

from ..world import grass
from ..world.confirm import Person
from ..world.crafts import ARMS, FAR_PLAN, allowed, barring, burns_for, force, has_edge, held_up, may_build
from ..world.creatures import Glimpse, Mood
from ..world.herds import SHEEP
from ..world.planet import apart
from ..world.plants import CLIFFS, KINDS, Plant, girth
from ..world.ring import STEPS_PER_M
from ..world.life import POINT, Life
from ..world.needs import at_water
from ..world.things import AXE, CRUCIBLE, FLASK, HOLDS, MOLTEN, PICK, TIERS, an, best, called, count
from ..world.wagons import weight
from ..world.wards import PILE, steps
from ..world.works import Work, numbered, settled, solid_boxes
from .homes import Spot
from .joints import around, fills

type Place = tuple[int, int, int]
_PACE: Final = STEPS_PER_M // 10
MOST_FAR: Final = FAR_PLAN * 2 // 3  # how far off a piece hangs at most
BURIED: Final = 3 * STEPS_PER_M // 2  # nothing joins on so far under the ground


class Aim(NamedTuple):
    plant: Plant | None = None
    work: Work | None = None
    magma: Place | None = None
    water: str = ""  # which kind of it: see needs.at_water
    grass: tuple[int, int] | None = None  # a patch of it: see world/grass.py
    sheep: Glimpse | None = None


def sheep_at(near: tuple[Glimpse, ...], eye: Place, look: tuple[int, int, int]) -> Glimpse | None:
    """The sheep one looks at, within reach of a pair of shears."""
    long = max(1, math.isqrt(sum(part * part for part in look)))
    for far in range(_PACE, ARMS + STEPS_PER_M, 2 * _PACE):
        x, y, z = (at + part * far // long for at, part in zip(eye, look, strict=True))
        for each in near:
            if each.kind == SHEEP and each.mood != Mood.DOWN and math.hypot(*apart(each.x, each.y, x, y)) < STEPS_PER_M * 3 // 4 and 0 < z - each.z < each.size * 5 // 4:
                return each
    return None


def aimed(who: Person, eye: Place, look: tuple[int, int, int], magma_at: Callable[[int, int, int], bool] = lambda _x, _y, _z: False) -> Aim:
    """The first thing along the way one looks that hands could do something with."""
    ground = who.ground
    near: list[Plant] = []
    rock: list[Plant] = []
    for plant in ground.plants_near(who.body.x, who.body.y, ARMS + 6 * STEPS_PER_M):
        if KINDS[plant.kind].name in CLIFFS:
            rock.append(plant)
        elif max(map(abs, apart(plant.x, plant.y, who.body.x, who.body.y))) <= ARMS:
            near.append(plant)
    if ground.mapped(*eye[:2], ARMS):
        near += ground.veins_near(*eye, ARMS)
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
        for plant in rock:  # after the ore that sits in it
            half, low = girth(plant), ground.height(x, y) if not plant.stems else plant.z - 2 * girth(plant)
            if max(map(abs, apart(plant.x, plant.y, x, y))) <= half and low < z < (low + STEPS_PER_M if not plant.stems else plant.z + plant.stems[0][3] + STEPS_PER_M // 4):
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


def _not_ours(who: Person, aim: Aim) -> str:
    """What to say of something on another's land, or nothing."""
    if aim.work is not None:
        lot = None if who.admin else barring(who, aim.work)
        return f"{aim.work.piece.name.capitalize()}: it is {lot.name}'s, and so is this land" if lot else ""
    if who.admin or not who.ground.lots.all:
        return ""
    at = (aim.plant.x, aim.plant.y) if aim.plant else (aim.grass[0] << grass.BITS, aim.grass[1] << grass.BITS) if aim.grass else None
    lot = who.ground.lots.bars(who.mark, *at) if at else None
    return f"{KINDS[aim.plant.kind].name.capitalize() if aim.plant else 'Grass'}: this is {lot.name}'s land" if lot else ""


def hint(who: Person, aim: Aim) -> str:
    """What could be done with it, in one line."""
    use, take, lock, down = (f"[{name}]" for name in ("use", "take", "lock", "unbuild"))
    if aim.sheep is not None:
        return "Sheep: shorn, and its wool is growing" if aim.sheep.bare else f"Sheep  {use} shear it" if has_edge(who.life) else "Sheep: a blade would take its wool"
    if aim.magma is not None:
        held, room = count(who.life.bag, CRUCIBLE), HOLDS * count(who.life.bag, CRUCIBLE) - count(who.life.bag, MOLTEN)
        return f"Magma  {use} fill a crucible" if room > 0 else "Magma: your crucibles are full" if held else "Magma: a crucible would hold it"
    if aim.water:
        flasks, thirsty = count(who.life.bag, FLASK), who.life.watered < 99 * POINT
        if aim.water == "fresh":
            return f"Water  {use} drink" + (f" and fill {flasks} flask{'s' * (flasks > 1)}" if flasks else "") if thirsty or flasks else ""
        return "Sea water: it only makes one thirstier" if aim.water == "salt" else f"Ice  {use} break some off" if best(who.life, PICK) >= 0 else "Ice: a pick would get some off"
    if (whose := _not_ours(who, aim)):
        return whose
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
    if work.piece.stoked:
        return f"{name}: {burns_for(work.fire)}  {use} {'work' if work.fire else 'light it'}"
    does = {"iron door": "shut" if work.open else "open", "steel door": "shut" if work.open else "open", "brazier": "cook", "door": "shut" if work.open else "open", "gate": "shut" if work.open else "open", "chest": "look inside", "bed": "wake up here from now on",
            "bench": "work", "anvil": "work", "campfire": "cook", "cauldron": "brew", "loom": "weave", "tanning rack": "tan"}.get(work.piece.name, "")
    return f"{name}" + (f"  {use} {does}" if does else "") if does else ""


def planned(who: Person, eye: Place, look: Place, kind: int, turn: int, lift: int, snap: bool = True, firm: bool = False) -> tuple[Spot, bool]:
    """Where a piece would go down, and whether it may. It joins what is there already, outlines too, if it finds a place for that near
    where one looks: see joints.py. For that it is turned as it has to be, unless one is `firm` about it."""
    ground, near = who.ground, around(who.ground.works, eye)
    long = max(1, math.isqrt(sum(part * part for part in look)))
    ends, top = near.stops(eye, look, snap)
    x, y, z = eye
    far = STEPS_PER_M
    while far < min(ends, MOST_FAR):
        nx, ny, nz = (at + part * far // long for at, part in zip(eye, look, strict=True))
        if ground.earth(nx, ny, nz):
            top = None
            break
        x, y, z = nx, ny, nz
        far += STEPS_PER_M // 5
    if snap:
        for spot in near.fits(kind, eye, look, min(ends, far, MOST_FAR), turn, firm):
            spot = (*spot[:3], spot[3] + lift, spot[4])
            if spot[1:4] == settled(*spot[1:4]) and not ground.earth(*spot[1:3], spot[3] - min(lift, 0) + BURIED) and _may(who, spot, False):
                return spot, True
    if top is not None and ends < MOST_FAR:
        z = top  # an outline: what goes on it will stand there as soon as it does
    elif z - (floor := ground.footing(x, y, z)) < 3 * STEPS_PER_M // 2:  # near the ground, or on top of something: stand on it
        z = floor
    spot = kind, *settled(x, y, z + lift), turn
    return spot, _may(who, spot, not snap)


def _may(who: Person, spot: Spot, strictly: bool) -> bool:
    """May it go there? The rules have the last word, and they would let the same wall stand twice in one place, turned half round."""
    _, x, y, z, _ = spot
    return (numbered(*spot) not in who.ground.works.all and not taken(who, spot, strictly) and held_up(who, x, y, z) and may_build(who, x, y))


def taken(who: Person, spot: Spot, strictly: bool = True) -> bool:
    """Is there such a piece in this place already? Unless strictly, any other wall counts for a wall, and so on."""
    kind, x, y, z, turn = spot
    return any((work.x, work.y, work.z) == (x, y, z) and fills(work, kind, turn, strictly) for work in who.ground.works.near(x, y))


def middle(work: Work) -> Place:
    """The middle of a piece, for sparks and sounds."""
    boxes = solid_boxes(work.kind, work.turn, False)
    return work.x, work.y, work.z + max(box[5] for box in boxes) // 2


