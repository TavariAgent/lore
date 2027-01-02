"""A body in the world. The player sends intent; this decides what happened.

Integers all the way: positions in steps, speeds in steps per second, 64 ticks a
second. The same intents always give the same path, on any machine, so a server
can run this file and agree.
"""

from dataclasses import dataclass
from typing import Final

from .ground import STEP_UP, Ground
from .planet import home
from .ring import STEPS_PER_M
from .terrain import SEA_LEVEL

TICKS: Final = 64  # per second
UNIT: Final = 1024  # length of a full-strength direction

WALK: Final = 5 * STEPS_PER_M
SPRINT: Final = 9 * STEPS_PER_M
JUMP: Final = 5 * STEPS_PER_M
SWIM: Final = 3 * STEPS_PER_M
EYE: Final = 17 * STEPS_PER_M // 10
AFLOAT: Final = -13 * STEPS_PER_M // 10  # feet hang this deep, eyes stay dry
UNDER_ICE: Final = 24 * STEPS_PER_M // 10  # feet have to stay this far under a frozen lake
BUOYS: Final = STEPS_PER_M // 2  # how fast one drifts up in water
GRAVITY: Final = 10045 // TICKS  # 9.81 m/s2, as speed gained per tick

GLIDE: Final = 8 * STEPS_PER_M
GLIDE_FALL: Final = 3 * STEPS_PER_M // 2  # sinking speed under open wings

FLY_SLOWEST: Final = 16 * STEPS_PER_M
FLY_BOOST: Final = 6
CEILING: Final = 400_000 * STEPS_PER_M  # the edge of the air


@dataclass(frozen=True, slots=True)
class Intent:
    """What the player wants this tick. Directions are at most UNIT long."""

    east: int = 0
    north: int = 0
    up: int = 0
    jump: bool = False
    fast: bool = False
    fly: bool = False
    glide: bool = False
    pace: int = 100  # percent of the usual speed on foot and in water
    treads: bool = False  # water carries them


@dataclass(slots=True)
class Body:
    x: int
    y: int
    z: int
    rise: int = 0  # vertical speed
    grounded: bool = False
    turn: int = 0  # quarter turns of the grain under them since they arrived


def _travel(direction: int, speed: int) -> int:
    """Steps moved in one tick, rounded the same way in every direction."""
    whole = abs(direction) * speed // (UNIT * TICKS)
    return whole if direction >= 0 else -whole


def advance(body: Body, intent: Intent, ground: Ground) -> None:
    """One tick. Directions are by the grain of the face the body is on."""
    if intent.fly:
        _fly(body, intent, ground)
    else:
        _walk(body, intent, ground)
    body.x, body.y, turn = home(body.x, body.y)
    body.turn = (body.turn + turn) % 4


def _slides(body: Body, dx: int, dy: int) -> tuple[tuple[int, int], ...]:
    """Places to try, best first: straight on, then along either axis, then nowhere."""
    return tuple((body.x + mx, body.y + my) for mx, my in ((dx, dy), (dx, 0), (0, dy)))


def _fly(body: Body, intent: Intent, ground: Ground) -> None:
    # Speed follows height: a tree away it is a jog, at the edge of space it is
    # continents. One control covers the whole planet.
    over = ground.aloft(body.x, body.y, body.z)
    if over is not None:  # there is nothing to run into, and no need to ask what lies down there
        speed = over * (FLY_BOOST if intent.fast else 1)
        body.x, body.y = body.x + _travel(intent.east, speed), body.y + _travel(intent.north, speed)
        body.z, body.rise, body.grounded = min(body.z + _travel(intent.up, speed), CEILING), 0, False
        return
    # Above everything that could stand here there is no need to ask what does.
    open_air = body.z > ground.lid(body.x, body.y)
    clearance = body.z if open_air else body.z - ground.top(body.x, body.y)
    if clearance < 0 and ground.broken(body.x, body.y):
        clearance = 0
    speed = max(FLY_SLOWEST, abs(clearance)) * (FLY_BOOST if intent.fast else 1)
    free, was = not open_air and not ground.within(body.x, body.y, body.z), (body.x, body.y, body.z)
    for x, y in _slides(body, _travel(intent.east, speed), _travel(intent.north, speed)):
        if free and ground.within(x, y, max(body.z, ground.height(x, y))):
            continue  # the rock of a cliff is flown round, or over
        # Open land may be flown up and over; the wall of a hole may not.
        if body.z > ground.height(x, y) or not ground.broken(x, y) or (
            ground.footing(x, y, body.z) - body.z <= STEP_UP and ground.fits(x, y, body.z)
        ):
            body.x, body.y = x, y
            break
    z = min(body.z + _travel(intent.up, speed), CEILING)
    if z > body.z and not ground.fits(body.x, body.y, z):
        z = body.z
    top = SEA_LEVEL if z > ground.lid(body.x, body.y) else ground.height(body.x, body.y)
    floor = top if z > top and (open_air or not ground.rock(body.x, body.y, z, tall=max(body.z - z, 0))) else ground.footing(body.x, body.y, body.z)  # over a block too, and not through it
    body.z = max(z, floor)
    body.grounded = body.z == floor
    if free and ground.within(body.x, body.y, body.z):
        body.x, body.y, body.z = was  # under a shelf, or into a gap too narrow
    body.rise = 0


def _footing(ground: Ground, x: int, y: int, z: int, treads: bool = False) -> int:
    """What holds a walker up: the ground, or water once it is too deep to stand in. Whoever treads on it has to be on top of it."""
    floor, water = ground.footing(x, y, z), ground.water(x, y)
    return max(floor, water + (0 if ground.frozen(x, y) or treads and z >= water - STEP_UP else AFLOAT)) if ground.height(x, y) < water else floor


def push(body: Body, dx: int, dy: int, ground: Ground) -> bool:
    """Move somebody who does not mean to go. Not through walls, and not up anything they could not step up. False if there was no way."""
    under = body.z < ground.water(body.x, body.y) + AFLOAT  # there only the bed is in the way, not the surface over them

    def floor_at(x: int, y: int) -> int:
        return ground.footing(x, y, body.z) if under else _footing(ground, x, y, body.z)
    for x, y in _slides(body, dx, dy):
        if ground.barred(x, y, body.z) is None and floor_at(x, y) - body.z <= STEP_UP and ground.fits(x, y, body.z):
            body.x, body.y, turn = home(x, y)
            body.turn = (body.turn + turn) % 4
            floor = floor_at(body.x, body.y)
            if floor > body.z or body.grounded and body.z - floor <= STEP_UP:
                body.z = floor
            return True
    return False


def _swims(body: Body, intent: Intent, ground: Ground) -> bool:
    """Off the surface, or on the way down from it?"""
    if intent.glide or ground.height(body.x, body.y) >= (water := ground.water(body.x, body.y)):
        return False
    if ground.frozen(body.x, body.y):
        return body.z < water - UNDER_ICE
    return body.z < water + AFLOAT or body.z == water + AFLOAT and intent.up < 0 and body.grounded


def _swim(body: Body, intent: Intent, ground: Ground) -> None:
    """Under water one goes any way there is, and drifts up by doing nothing."""
    speed = SWIM * (2 if intent.fast else 1) * intent.pace // 100
    east, north = ground.current(body.x, body.y)
    for x, y in _slides(body, _travel(intent.east, speed) + east // TICKS, _travel(intent.north, speed) + north // TICKS):
        if ground.barred(x, y, body.z) is None and ground.footing(x, y, body.z) - body.z <= STEP_UP and ground.fits(x, y, body.z):
            body.x, body.y = x, y
            break
    water = ground.water(body.x, body.y)
    top = water - UNDER_ICE - 1 if ground.frozen(body.x, body.y) else water + AFLOAT
    up = UNIT if intent.jump else intent.up
    wanted = body.z + (_travel(up, speed) if up else BUOYS // TICKS)
    if wanted > body.z and not ground.fits(body.x, body.y, wanted):
        wanted = body.z
    floor = ground.footing(body.x, body.y, body.z)
    if ground.height(body.x, body.y) < water:
        wanted = min(wanted, top)
    body.z = max(wanted, floor)
    body.rise, body.grounded = 0, body.z == floor or body.z >= water + AFLOAT


def _walk(body: Body, intent: Intent, ground: Ground) -> None:
    if _swims(body, intent, ground):
        _swim(body, intent, ground)
        return
    speed = SPRINT if intent.fast else WALK
    swims = body.grounded and body.z == ground.water(body.x, body.y) + AFLOAT
    if swims:
        speed = SWIM * (2 if intent.fast else 1)
    if intent.glide and not body.grounded:
        speed = GLIDE
    speed, treads = speed * intent.pace // 100, intent.treads and intent.up >= 0
    dx, dy = _travel(intent.east, speed), _travel(intent.north, speed)
    if swims and not ground.frozen(body.x, body.y):
        east, north = ground.current(body.x, body.y)
        dx, dy = dx + east // TICKS, dy + north // TICKS
    reach = max(abs(dx), abs(dy))  # climb no steeper than about 45 degrees
    # Blocked by a wall? Try sliding along it, one axis at a time.
    stuck = ground.barred(body.x, body.y, body.z) is not None  # grown or put into something: then anywhere is better
    deep = stuck and ground.within(body.x, body.y, body.z)  # of a cliff only to who is in the middle of it. Nobody gets through one by a shoulder
    floor, ledge = None, ground.ledge(body.x, body.y, body.z)
    for x, y in _slides(body, dx, dy):
        if (not stuck or not deep and ground.within(x, y, body.z)) and ground.barred(x, y, body.z) is not None:
            continue
        holds = _footing(ground, x, y, body.z, treads)
        if not stuck and holds > body.z and ground.ledge(x, y, holds) and ground.barred(x, y, holds) is not None:
            continue  # the step would be there, but no room over it
        climb = max(reach, STEP_UP) if ground.rough(x, y) or holds - body.z > reach and ground.ledge(x, y, holds) else reach
        if holds - body.z <= climb and ground.fits(x, y, body.z):
            body.x, body.y, floor = x, y, holds
            break

    was_grounded = body.grounded
    if was_grounded and intent.jump:
        body.rise, was_grounded = JUMP, False
    body.rise -= GRAVITY
    if intent.glide:
        body.rise = max(body.rise, -GLIDE_FALL)
    z = body.z + body.rise // TICKS
    if body.rise > 0 and not ground.fits(body.x, body.y, z):
        z, body.rise = body.z, 0  # bumped a ceiling
    if floor is None:
        floor = _footing(ground, body.x, body.y, body.z, treads)
    if floor > max(z, body.z) and ground.within(body.x, body.y, floor):
        floor = z  # a block to stand on, and another right over it
    body.z = z
    # Walking downhill stays on the hill instead of hopping off it.
    steps = ground.rough(body.x, body.y) or was_grounded and z - floor > reach and (ledge or ground.ledge(body.x, body.y, floor))
    drop = max(reach, STEP_UP) if steps else reach
    body.grounded = body.z <= floor or (was_grounded and body.z - floor <= drop)
    if body.grounded:
        body.z, body.rise = floor, 0
