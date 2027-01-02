"""What carries people: a boat on any water, an engine that glides a metre over whatever there is and burns spirits, and a blimp.

Nobody lays rails. An engine goes where its driver looks, and the rails are only the light it runs on. Two things drive it. A
spirit that is touched in a trance goes into a lamp, if one has an empty one along, and one lamp is good for two kilometres. Or
someone sits down at the helm and meditates: that feeds it for as long as they sit, and a chain of spirits near by feeds it more.
Without either, one can still push.

A blimp hangs in the air and goes with the wind (winds.py). It rises and sinks as its pilot likes, so they can look for a current that goes their
way, and what drives an engine drives its propeller too.

Friends get into the carriages, or the basket. From then on they are wherever the driver is, as everyone last saw them: a passenger names
the beat they mean, and both sides look up the same one.

**How fast.** The planet is 268,000 km round, and it is meant to feel like it. Nothing here goes faster than an engine at 750 km/h or a blimp at 1,000, so from the first
start to the ice of the north pole it is 66 hours in the best of them, and no host of raiders is anywhere before word of it. An engine gets there on open
land, slowly. A blimp has to climb for it, since only high up is the air thin enough. The faster they go, the farther a spirit takes them.

**Wagons** (wagons.py) come along: whoever gets on with one behind them has it aboard, and beside them again when they get off.

The boat, the engine and the blimp stay in the bag of whoever rides them, so nothing is ever left behind on a far shore. Like every action
these run on both sides (see confirm.py), in whole numbers.
"""

from math import isqrt
from typing import Final

from .body import TICKS, UNIT
from .confirm import DRIVES, HANGS, SAILS, Passer, Person, confirm
from .ground import Ground
from . import orbs
from .planet import apart, home, turned
from .ring import STEPS_PER_M
from .winds import wind
from .things import BLIMP, BOAT, ENGINE, LAMP, SPIRIT_LAMP, count, with_more

M: Final = STEPS_PER_M
ON_FOOT, IN_BOAT, ON_ENGINE, IN_BLIMP, ABOARD = range(5)  # what `riding` can be
WAY: Final = 1 << 16  # how long the way an engine points is
PART: Final = 256  # to a step, for speeds in steps a tick

BOAT_PACE: Final = 9 * M * PART // TICKS
BOAT_FAST: Final = 14 * M * PART // TICKS
_FLOOR: Final = M // 12  # how far over the water the boat's floor lies
_DRAUGHT: Final = M // 2  # water it needs under it

ENGINE_PACE: Final = 24 * M * PART // TICKS
ENGINE_FAST: Final = 750 * M * PART * 10 // (36 * TICKS)  # 750 km/h, and nothing on the ground goes faster
_STRAIN: Final = 42 * M * PART // TICKS  # up to here a spirit takes an engine as far as it says, and beyond ever farther
PUSHED: Final = 3 * M * PART // TICKS
SPIRIT_FAR: Final = 2000 * M  # what one spirit drives
HELM: Final = 16  # metres a second that sitting at the helm is good for, and two more with each level of Meditation
CHAIN: Final = 2  # and for each spirit in a chain near by
OVER: Final = M  # how high it floats
BLIMP_PACE: Final = 9 * M * PART // TICKS  # through the air, which has a pace of its own
BLIMP_FAST: Final = 15 * M * PART // TICKS  # low down
BLIMP_CRUISE: Final = 1000 * M * PART * 10 // (36 * TICKS)  # and as high as `_THIN` over the land, with the wind and all: 1,000 km/h
_THIN: Final = 1500 * M
_LIFT: Final = 5 * M // TICKS  # how fast it rises and sinks
SEATS: Final = {ON_ENGINE: 12, IN_BLIMP: 5}
NEAR_RIDE: Final = 16 * M  # from where one can get into somebody's ride
CARRIAGE: Final = 56 * M // 10  # from one to the next
_CLIMB: Final = 14 * M // TICKS
_SINK: Final = 8 * M // TICKS
_AHEAD: Final = (1, 12, 24, 40)  # ticks it looks ahead for what it has to rise over
_BLUNT: Final = M  # half its width
BLIMP_CEILING: Final = 9000 * M  # above this there is too little air to hang in


def _toward(now: int, wanted: int, slowly: int) -> int:
    """A step from one speed to another. Rounds toward no change on either side, so nothing creeps."""
    gap = wanted - now
    return now + (gap // slowly if gap >= 0 else -(-gap // slowly))


def _whole(speed: int) -> int:
    return speed // PART if speed >= 0 else -(-speed // PART)


def afloat(ground: Ground, x: int, y: int) -> bool:
    return ground.water(x, y) - ground.height(x, y) >= _DRAUGHT and not ground.frozen(x, y) and not ground.molten(x, y)


def can_board(who: Person) -> int:
    """What one could get into here, or ON_FOOT. In water that is the boat."""
    body, bag = who.body, who.life.bag
    wet = afloat(who.ground, body.x, body.y) and body.z <= who.ground.water(body.x, body.y) + M
    if wet and count(bag, BOAT):
        return IN_BOAT
    return ON_ENGINE if count(bag, ENGINE) else ON_FOOT


def may_launch(who: Person) -> bool:
    """Is there a blimp to get into, and sky to do it under?"""
    body = who.body
    return bool(count(who.life.bag, BLIMP)) and body.z >= who.ground.height(body.x, body.y) - M


@confirm
def board(who: Person) -> bool:
    """Get into a boat, in water, or onto an engine, anywhere."""
    life, body, kind = who.life, who.body, can_board(who)
    if life.riding or not kind or who.tick < who.ready:
        return False
    life.riding, life.drift_x, life.drift_y, life.pace, life.way_x, life.way_y, life.sitting = kind, 0, 0, 0, 0, 0, 0
    body.rise, body.grounded = 0, True
    who.ready = who.tick + TICKS // 4
    return True


@confirm
def launch(who: Person) -> bool:
    """Get into a blimp, anywhere under the sky."""
    life, body = who.life, who.body
    if life.riding or who.tick < who.ready or not may_launch(who):
        return False
    life.riding, life.drift_x, life.drift_y, life.pace, life.way_x, life.way_y, life.sitting = IN_BLIMP, 0, 0, 0, 0, 0, 0
    body.rise, body.grounded = 0, True
    who.ready = who.tick + TICKS // 4
    return True


def ride_near(who: Person) -> tuple[Passer, int] | None:
    """Somebody's ride one could get into here, and its first free seat."""
    if not who.crowds:
        return None
    crowd = who.crowds[max(who.crowds)]
    for each in crowd:
        kind = ridden(each)
        if kind not in SEATS or max(map(abs, (*apart(who.body.x, who.body.y, each.x, each.y), each.z - who.body.z))) > NEAR_RIDE:
            continue
        full = {other.seat for other in crowd if other.host == each.number}
        seat = next((n for n in range(SEATS[kind]) if n not in full), -1)
        if seat >= 0:
            return each, seat
    return None


def ridden(each: Passer) -> int:
    return IN_BOAT if each.doing & SAILS else ON_ENGINE if each.doing & DRIVES else IN_BLIMP if each.doing & HANGS else ON_FOOT


@confirm
def join_ride(who: Person, host: int, seat: int, beat: int) -> bool:
    """Take a seat in somebody else's ride, as it was at a beat both sides saw."""
    life = who.life
    each = next((each for each in who.crowds.get(beat, ()) if each.number == host), None)
    if each is None or life.riding or who.tick < who.ready or not 0 <= seat < SEATS.get(ridden(each), 0):
        return False
    if any(other.host == host and other.seat == seat for other in who.crowds[beat]):
        return False
    if max(map(abs, (*apart(who.body.x, who.body.y, each.x, each.y), each.z - who.body.z))) > NEAR_RIDE + 4 * M:
        return False
    life.riding, life.host, life.seat, life.sitting, life.cocked = ABOARD, host, seat, 0, -1
    _seated(who, each)
    who.ready = who.tick + TICKS // 4
    return True


@confirm
def carried(who: Person, beat: int) -> bool:
    """Be where the ride is at a beat. If there is none any more, this is where one gets off."""
    life = who.life
    if life.riding != ABOARD or beat not in who.crowds:
        return False
    each = next((each for each in who.crowds[beat] if each.number == life.host), None)
    if each is None or life.seat >= SEATS.get(ridden(each), 0):
        get_off(who)
        return True
    beside = {other.seat: other.number for other in who.crowds[beat] if other.host == life.host}
    if beside.get(life.seat, who.number) < who.number:  # two sat down at once: whoever came later into the world makes room
        life.seat = next((n for n in range(SEATS[ridden(each)]) if n not in beside), -1)
        if life.seat < 0:
            get_off(who)
            return True
    _seated(who, each)
    return True


def _seated(who: Person, each: Passer) -> None:
    seated(who, ridden(each), each.x, each.y, each.z, *way_of(each.way))


def seated(who: Person, kind: int, x: int, y: int, z: int, way_x: int, way_y: int) -> None:
    """Put them where their seat is, in a ride that is here and points this way."""
    body = who.body
    east, north, up = seat_at(kind, who.life.seat, way_x, way_y)
    body.x, body.y, turn = home(x + east, y + north)
    body.turn = (body.turn + turn) % 4
    body.z, body.rise, body.grounded = z + up, 0, True


def way_of(turn: int) -> tuple[int, int]:
    """Which way a ride points, of 1024, from the 65536ths of a turn it is told in."""
    quarter, part = divmod(turn % 65536, 16384)
    # Between two compass points a straight line is near enough, once it is brought back to length.
    x, y = ((part, 16384 - part), (16384 - part, -part), (-part, part - 16384), (part - 16384, part))[quarter]
    long = max(isqrt(x * x + y * y), 1)
    return x * 1024 // long, y * 1024 // long


def seat_at(kind: int, seat: int, way_x: int, way_y: int) -> tuple[int, int, int]:
    """Where a seat is from the driver: east, north and up, for a ride that points this way."""
    if kind == ON_ENGINE:  # two to a bench, three benches to a carriage
        back, side, up = CARRIAGE * (1 + seat // 6) + (seat % 6 // 2 - 1) * 3 * M // 2, M // 2 if seat % 2 else -M // 2, 0
    else:
        back, side, up = ((0, -3), (0, 3), (5, -3), (5, 3), (5, 0))[seat][0] * M // 4, ((0, -3), (0, 3), (5, -3), (5, 3), (5, 0))[seat][1] * M // 4, 0
    return (way_y * side - way_x * back) // 1024, (-way_x * side - way_y * back) // 1024, up


@confirm
def alight(who: Person) -> bool:
    """Get off."""
    if not who.life.riding:
        return False
    get_off(who)
    who.ready = who.tick + TICKS // 4
    return True


def get_off(who: Person) -> None:
    who.life.riding, who.life.host, who.life.seat = ON_FOOT, 0, 0
    who.body.rise, who.body.grounded = 0, False


def carry_on(who: Person, east: int, north: int, fast: bool, up: int = 0) -> None:
    """Live a tick aboard. It ends if the thing is no longer theirs, or there is nothing left to ride on."""
    life = who.life
    if life.riding == IN_BOAT and count(life.bag, BOAT) and afloat(who.ground, who.body.x, who.body.y):
        _float(who, east, north, fast)
    elif life.riding == ON_ENGINE and count(life.bag, ENGINE):
        _drive(who, east, north, fast)
    elif life.riding == IN_BLIMP and count(life.bag, BLIMP):
        _hang(who, east, north, up, fast)
    elif life.riding == ABOARD:
        return  # see `carried`
    else:
        get_off(who)


def _float(who: Person, east: int, north: int, fast: bool) -> None:
    body, life, ground = who.body, who.life, who.ground
    most = BOAT_FAST if fast else BOAT_PACE
    life.drift_x = _toward(life.drift_x, east * most // UNIT, 56)
    life.drift_y = _toward(life.drift_y, north * most // UNIT, 56)
    east, north = ground.current(body.x, body.y)
    dx, dy = _whole(life.drift_x) + east // TICKS, _whole(life.drift_y) + north // TICKS
    level = ground.water(body.x, body.y) + _FLOOR
    for x, y in ((body.x + dx, body.y + dy), (body.x + dx, body.y), (body.x, body.y + dy)):
        if afloat(ground, x, y) and abs(ground.water(x, y) + _FLOOR - level) <= (M if ground.runs(x, y) else 0) and ground.barred(x, y, level) is None:
            if x == body.x:
                life.drift_x = 0
            if y == body.y:
                life.drift_y = 0
            body.x, body.y = x, y
            break
    else:
        life.drift_x = life.drift_y = 0
    _settle_on(who, ground.water(body.x, body.y) + _FLOOR)


def _settle_on(who: Person, z: int) -> None:
    body, life = who.body, who.life
    body.x, body.y, turn = home(body.x, body.y)
    body.turn = (body.turn + turn) % 4
    life.drift_x, life.drift_y = turned(life.drift_x, life.drift_y, turn)
    body.z, body.rise, body.grounded = z, 0, True


def _burnt(pace: int, strain: int) -> int:
    """What a tick at this pace takes of a spirit, in steps. Up to `strain` that is as far as it goes. Beyond it is less and less."""
    return _whole(pace if pace <= strain else strain * strain // pace)


def _stoke(who: Person, burning: bool) -> None:
    """Whoever sits at the helm feeds it. And if there is nothing left to burn, light the next lamp."""
    life = who.life
    if life.sitting:
        given = HELM + 2 * life.able("meditation") + (CHAIN * min(life.harmony, 20) if who.tick < life.joined else 0)
        life.steam = max(min(life.steam + given * M // TICKS, SPIRIT_FAR), life.steam)
        if life.riding == IN_BLIMP and (orb := orbs.set_in(life)):
            life.charge = min(life.charge + given * M * orbs.SITS // TICKS, orbs.reach(orb))
    if burning and life.steam <= 0:
        lit = with_more(life.bag, SPIRIT_LAMP, -1)
        emptied = with_more(lit, LAMP, 1) if lit is not None else None
        if emptied is not None:
            life.bag, life.steam = emptied, SPIRIT_FAR


def _steer(who: Person, east: int, north: int) -> int:
    """Turn toward where the driver wants to go, the slower the faster it runs. Gives back how much of the push is forward, of WAY."""
    life = who.life
    long = isqrt(east * east + north * north)
    if long < UNIT // 4:
        return 0
    east, north = east * WAY // long, north * WAY // long
    if not (life.way_x or life.way_y):
        life.way_x, life.way_y = east, north
    forward = (life.way_x * east + life.way_y * north) // WAY
    if forward < -WAY // 2 and life.pace > PUSHED:
        return forward  # against the way it runs: that is a brake
    slowly = 16 + life.pace // 2048
    x, y = _toward(life.way_x, east, slowly), _toward(life.way_y, north, slowly)
    if forward < -WAY * 7 // 8:  # right about: to one side first, or it would never decide
        x, y = x - north // 8, y + east // 8
    long = max(isqrt(x * x + y * y), 1)
    life.way_x, life.way_y = x * WAY // long, y * WAY // long
    return max(forward, 0)


def _drive(who: Person, east: int, north: int, fast: bool) -> None:
    body, life, ground = who.body, who.life, who.ground
    forward = _steer(who, east, north)
    _stoke(who, forward > 0)
    if forward > 0:
        life.pace = _toward(life.pace, (ENGINE_FAST if fast else ENGINE_PACE) if life.steam > 0 else PUSHED, 150 if life.pace < _STRAIN // 2 else 1800)
    elif forward < 0:
        life.pace = max(_toward(life.pace, -ENGINE_PACE, 72 if life.pace < _STRAIN else 240), 0)
    else:
        life.pace = _toward(life.pace, 0, 200) if life.pace > PUSHED // 4 else 0

    def floor(x: int, y: int) -> int:
        """What it floats over here: ground, whatever is built, or water."""
        under = ground.footing(x, y, body.z + M // 2)
        return max(under, ground.water(x, y)) if ground.height(x, y) < ground.water(x, y) else under

    def shut(x: int, y: int) -> bool:
        return ground.barred(x, y, body.z, _BLUNT) is not None

    # Rise in good time for what is coming, and straight up along what is already there.
    step = _whole(life.pace)
    coming = [(body.x + life.way_x * far // WAY, body.y + life.way_y * far // WAY) for far in ((0, *(step * ticks for ticks in _AHEAD)) if step else (0,))]
    if step > M:  # so fast that a wall could lie between two ticks
        coming.append((body.x + life.way_x * (step // 2) // WAY, body.y + life.way_y * (step // 2) // WAY))
    wanted = max(floor(*at) for at in coming) + OVER
    if any(shut(*at) for at in coming):
        wanted = max(wanted, body.z + 2 * M)
    z = body.z + max(min(wanted - body.z, max(_CLIMB, step * 2 // 3)), -max(_SINK, step // 6))
    if z > body.z and not ground.fits(body.x, body.y, z):
        z = body.z
    body.z = z
    x, y = coming[min(1, len(coming) - 1)]
    if step and floor(x, y) + M // 4 <= z and not shut(x, y) and ground.fits(x, y, z):
        body.x, body.y = x, y
        if forward > 0 and life.steam > 0:
            life.steam = max(life.steam - _burnt(life.pace, _STRAIN), 0)
    elif step:
        life.pace = life.pace * 7 // 8
    body.x, body.y, turn = home(body.x, body.y)
    body.turn = (body.turn + turn) % 4
    life.way_x, life.way_y = turned(life.way_x, life.way_y, turn)
    body.rise, body.grounded = 0, True


def _hang(who: Person, east: int, north: int, up: int, fast: bool) -> None:
    """Fly: the propeller pushes through the air, and the air goes where it goes."""
    body, life, ground = who.body, who.life, who.ground
    over = body.z - ground.top(body.x, body.y)
    most = BLIMP_FAST + (BLIMP_CRUISE - BLIMP_FAST) * max(min(over, _THIN), 0) // _THIN
    alone = None if east or north or up else orbs.helm(who, over)
    if alone is not None:
        east, north, up, wants = alone
        fast, most = True, min(most, wants * PART)
    forward = _steer(who, east, north)
    _stoke(who, forward > 0 and alone is None)
    drives = life.steam > 0 or alone is not None
    life.pace = _toward(life.pace, ((most if fast else BLIMP_PACE) if drives else PUSHED // 2) if forward > 0 else 0, 96 if life.pace < 2 * BLIMP_FAST else 900)
    if life.pace < PUSHED // 8 and forward <= 0:
        life.pace = 0
    if alone is not None and life.charge <= 0:
        life.pace = 0
    blows = wind(ground.seed, body.x, body.y, body.z, over - 2 * M) if alone is None else (0, 0)  # an orb holds against it
    life.drift_x = _toward(life.drift_x, blows[0] * PART // TICKS, 160)
    life.drift_y = _toward(life.drift_y, blows[1] * PART // TICKS, 160)
    if alone is not None and forward <= 0 or forward <= 0 and (over <= OVER + M // 2 and up <= 0 or over < 10 * M and up < 0):
        life.drift_x = life.drift_y = 0  # it is tied to the ground, or an anchor is out to come down on
    along, across = life.pace * life.way_x // WAY + life.drift_x, life.pace * life.way_y // WAY + life.drift_y
    whole = isqrt(along * along + across * across)
    if whole > BLIMP_CRUISE:  # the wind does not get anybody past it either
        along, across = along * BLIMP_CRUISE // whole, across * BLIMP_CRUISE // whole
    dx, dy = _whole(along), _whole(across)
    if alone is not None:
        if life.course == orbs.GOING:
            orbs.spend(life, max(abs(dx), abs(dy), isqrt(dx * dx + dy * dy)))
    elif forward > 0 and drives:
        life.steam = max(life.steam - _burnt(life.pace, BLIMP_FAST), 0)
    x, y = body.x + dx, body.y + dy
    # Rise over what is coming, whether the pilot saw it or not.
    fast_now = max(abs(dx), abs(dy))
    looks = (0, 48, 120, 240) if fast_now > M else (0, 48)
    ahead = max(ground.top(body.x + dx * (1 + far), body.y + dy * (1 + far)) for far in looks)
    lift, up_or_down = max(_LIFT, fast_now // 3), _LIFT * 3 if over > 40 * M else _LIFT
    z = body.z + (lift if ahead + 3 * M > body.z and (dx or dy) else up_or_down * (up > 0) - up_or_down * (up < 0))
    z = max(min(z, BLIMP_CEILING), ground.top(body.x, body.y) + OVER)
    if ground.barred(body.x, body.y, z) is not None:
        z = body.z
    if ground.top(x, y) + OVER // 2 <= z and ground.barred(x, y, z, _BLUNT) is None and (fast_now < M or ground.barred(body.x + dx // 2, body.y + dy // 2, z, _BLUNT) is None):
        body.x, body.y = x, y
    else:
        life.pace, life.drift_x, life.drift_y = life.pace * 7 // 8, 0, 0
        z = max(z, body.z + lift)
    body.x, body.y, turn = home(body.x, body.y)
    body.turn = (body.turn + turn) % 4
    life.way_x, life.way_y = turned(life.way_x, life.way_y, turn)
    life.drift_x, life.drift_y = turned(life.drift_x, life.drift_y, turn)
    body.z, body.rise, body.grounded = z, 0, True


@confirm
def set_orb(who: Person, thing: int) -> bool:
    """Put an orb in the blimp, or take it out with 0. What was in the old one is gone."""
    life = who.life
    if thing == life.orb or thing and not (orbs.fine(thing) and count(life.bag, thing)):
        return False
    life.orb, life.charge, life.course = thing, 0, 0
    return True


@confirm
def charge(who: Person) -> bool:
    """Let a spirit out of a lamp and into the orb."""
    life, orb = who.life, orbs.set_in(who.life)
    if not orb or life.charge >= orbs.reach(orb):
        return False
    lit = with_more(life.bag, SPIRIT_LAMP, -1)
    emptied = with_more(lit, LAMP, 1) if lit is not None else None
    if emptied is None:
        return False
    life.bag, life.charge = emptied, min(life.charge + orbs.SPIRIT, orbs.reach(orb))
    return True


@confirm
def bind(who: Person, x: int, y: int) -> bool:
    """Tell the orb where to go: a place within its reach."""
    life, orb = who.life, orbs.set_in(who.life)
    if not orb or max(abs(x), abs(y)) > 1 << 48 or home(x, y)[:2] != (x, y) or orbs.far_to(who.body.x, who.body.y, x, y) > orbs.reach(orb):
        return False
    life.goal_x, life.goal_y, life.course = x, y, orbs.GOING
    return True


@confirm
def unbind(who: Person) -> bool:
    """And that it has nowhere to go any more."""
    was, who.life.course = who.life.course, 0
    return bool(was)


__all__ = ["alight", "bind", "board", "charge", "carried", "join_ride", "launch", "set_orb", "unbind"]
