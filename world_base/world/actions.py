"""Everything a player can do. Each one is a rule both sides run: see confirm.py.

To add one, write it here. It is checked, hashed, sent and rolled back by itself.
"""

from typing import Final

import numpy as np

from .arms import DRAW, shot, swung
from .blade import LOOK, Arc, Way, dot, is_look, length, meets, throw
from .body import EYE, TICKS, UNIT, Intent, advance, push
from . import bars, blows, grass, guardians, injuries, leaps, lights, mods, needs, points, rides, runes, skills, spirits, wagons
from .cells import Removal
from .combat import (BEADS, BOW, CASTERS, COUNTERS, DAGGERS, EMBER_STAFF, FISTS, FLOW, GREATSWORD, IN_HAND, MELEE, MOSS_STAFF, MOST_FLOW,
                     ONE_HANDED, SWORDS, TIDE_STAFF, WAND, Blow, Event, Felt, Rite, breathe, cut, rise, set_on, suffer, use_up)
from .confirm import Person, confirm
from .crafts import cut_grass
from .creatures import Glimpse, Mood, glimpsed
from .creatures import worth as stops
from .impact import crater
from .life import POINT, Life
from .magic import BENDS, RANGE, SHARPEST, SPEED, Cast, cost, power_for
from .planet import apart, home
from .ring import STEPS_PER_M
from .energy import FORCE
from .gems import does, sum_of
from .noise import lattice
from .things import (AMBER, ARROW, COAL, COPPER_ORE, DIAMOND, EARTH, EMERALD, IRON_ORE, LAMP, PICK, QUARTZ, RUBY, SAPPHIRE, SHIELD, SHOVEL, SPIRIT_LAMP, STONE, TIN_ORE, best, chosen, count,
                     rank_of, receive, with_more, worth, WAR_HAMMER, WEAPONS)

DIG: Final = 1_500_000  # joules: about a cubic metre of soil and then some
FIRE_MANA, FIRE_FOCUS, STILL_FOCUS = 20 * POINT, 5 * POINT, 15 * POINT
LAMPFUL: Final = 5  # spirits of one kind, one after another, before one goes into a lamp
EDGE: Final = 3 * STEPS_PER_M // 10  # an arm bends, so a swing also meets what is this close to its arc
ARM: Final = 6 * STEPS_PER_M
DIG_REST: Final = TICKS // 8
ROCKY: Final = 2 * STEPS_PER_M  # below this there is rock
BALM_MANA: Final = 5 * POINT
BALM_FAR: Final = 12 * STEPS_PER_M
BLAST_MOST: Final = 64_000_000_000
BLAST_REACH: Final = 400 * STEPS_PER_M
BLAST_REST: Final = TICKS // 4
FASTEST: Final = 160  # percent of the usual pace that all modifiers together can make
HARD: Final = 110  # of 256: a swing this hard throws fire, if the blade does that
THROWN_MANA: Final = 4 * POINT
_LUMP: Final = 11  # 2 m: a hole in the middle of a cell this large always shows
_MARCH: Final = STEPS_PER_M // 5  # how finely a line of sight is followed


@confirm
def walk(who: Person, east: int, north: int, up: int, jump: bool, fast: bool, fly: bool, guard: bool) -> bool:
    """Live for one tick: move, breathe, and take what comes. This is how a player's time passes."""
    length = east * east + north * north + (up * up if fly else 0)
    if length > (UNIT + 2) ** 2 or abs(up) > UNIT + 2:
        return False  # longer strides than legs
    if fly and not who.admin:
        return False
    life = who.life
    if life.riding and life.dragging and not fly:
        wagons.stow(who)
    elif life.hitched and not life.riding:
        wagons.unload(who)
    if life.down:
        advance(who.body, Intent(0, 0, 0, False, False, False, False), who.ground)
        who.tick += 1
        suffer(who)
        if who.tick >= life.down:
            rise(who)
        return True
    if who.tick < life.stunned and not fly:
        east = north = up = 0
        jump = fast = guard = False
    guarding = bool(guard) and not fly and shielded(life) and (not life.winded or life.kind.free_block)
    if life.dragging and (fly or life.riding):
        life.dragging = 0
    if fly:
        life.wings = life.leapt = 0
    else:
        leaps.leap(who, bool(jump), up < 0)
    running = bool(fast) and not fly and not life.wings and not guarding and not life.winded and not (life.sprain or life.leg) and wagons.light(who) and (east != 0 or north != 0) and (
        life.riding in (rides.ON_FOOT, rides.IN_BOAT))  # an engine does not tire anybody
    if guarding:  # half speed behind a shield
        east, north = east - east // 2, north - north // 2
    if not (fly or life.riding):  # and slower with a body, a wagon, or a mountain of stone in one's bag, on a bad foot, and in the cold
        left = injuries.pace(life, wagons.hauling(who), wagons.burden(life))
        if left < 10_000:
            east, north = (part * left // 10_000 if part >= 0 else -(-part * left // 10_000) for part in (east, north))
    aboard = life.riding in (rides.ON_ENGINE, rides.IN_BLIMP, rides.ABOARD) and not (fly or guarding)  # there one may sit and steer
    if life.sitting and (east or north or jump or fly or guarding) and not aboard:
        life.sitting = 0
    turn = who.body.turn
    if life.riding and fly:
        life.riding = 0
    if life.riding:
        rides.carry_on(who, east, north, running if life.riding == rides.IN_BOAT else bool(fast), up)
    else:
        fell = who.body.rise
        advance(who.body, Intent(east, north, up, bool(jump), running or bool(fast and fly), bool(fly), bool(life.wings) or who.tick < life.gliding,
                                 min(mods.total(life, "speed").of(100), FASTEST) * (leaps.pace(mods.unique(life, "glide")) if life.wings else 100) // 100, bool(mods.unique(life, "treads water"))), who.ground)
        if not (fly or life.safe) and injuries.lands_hard(who.body, who.ground, fell):
            if fell <= -injuries.SHATTERS:
                life.leg = injuries.BROKEN
                who.felt.append(Felt(Event.BROKE, 2))
            else:
                life.sprain = injuries.SPRAINED
                who.felt.append(Felt(Event.SPRAINED))
    if life.shoved_x or life.shoved_y:
        if fly or life.riding or life.down or not push(who.body, *blows.on(life, who.body.grounded), who.ground):
            life.shoved_x = life.shoved_y = 0
    if who.body.grounded:
        life.gliding = life.wings = 0
    if who.body.turn != turn:  # over an edge of the planet the old ways mean something else
        life.cocked, life.flow = -1, 0
        life.shoved_x = life.shoved_y = 0
    who.tick += 1
    if points.out(life, who.tick):
        life.spend(points.HOLDS * (who.tick + 1) // TICKS - points.HOLDS * who.tick // TICKS)
    life.guarding = int(guarding)
    breathe(who, running, guarding)
    suffer(who)
    if life.dragging:
        wagons.follow(who)
    if life.sheet:
        runes_on(who, runes.drift(who))
    if who.tick % 16 == 0:
        if fly:
            life.breath = needs.FULL_OF  # an admin in the air is out of this world
        else:
            needs.live(who, who.ground.under(who.body.x, who.body.y, who.body.z + EYE))
    return True


def shielded(life: Life) -> bool:
    """Is there a shield on the other arm? Two-handed things leave no room for one."""
    return life.held in ONE_HANDED and (not life.survival or best(life, SHIELD) >= 0)


@confirm
def counter(who: Person) -> bool:
    """Meet a blow as it comes, with whatever is in hand. Early is weak, late is hurt, and guessing costs time."""
    life, mine = who.life, COUNTERS[who.life.held]
    if who.tick < who.ready or life.winded:
        return False
    life.raised, life.cocked, life.sitting = who.tick, -1, 0
    life.spend(mine.effort)
    who.ready = who.tick + mine.rest
    return True


@confirm
def hold_back(who: Person, east: int, north: int, up: int) -> bool:
    """Hold a weapon where the player looks, ready to throw it from there."""
    if not is_look((east, north, up)):
        return False
    life = who.life
    life.cocked, life.cock_x, life.cock_y, life.cock_z = who.tick, east, north, up
    life.sitting = life.unseen = life.dragging = 0
    return True


@confirm
def lower(who: Person) -> bool:
    """Take a held weapon down again without throwing it."""
    if who.life.cocked < 0:
        return False
    who.life.cocked = -1
    return True


@confirm
def swing(who: Person, beat: int, east: int, north: int, up: int) -> bool:
    """Throw a held weapon through where the player looks now, at whatever they saw there at `beat`."""
    life, look = who.life, (east, north, up)
    if who.tick < who.ready or life.winded or life.cocked < 0 or life.held not in MELEE or not is_look(look):
        return False
    weapon = MELEE[life.held]
    arc = throw((life.cock_x, life.cock_y, life.cock_z), look, injuries.gathered(life, who.tick - life.cocked) if weapon.heft else who.tick - life.cocked, weapon.heft)
    if arc is None:
        return False
    # A blade already on that side carries on into a swing the other way. One that has to be
    # brought back first has lost what it had.
    last = Arc((life.from_x, life.from_y, life.from_z), (life.to_x, life.to_y, life.to_z), life.force).travel
    carried = who.tick - life.swung <= FLOW and dot(last, arc.travel) * 2 < length(last) * length(arc.travel)
    flow = life.flow if carried else 0
    mine = chosen(life, life.held)
    parts, blow = swung(life, arc.force, arc.stab, flow)
    whole = max(sum(parts), 1)
    met = meeting(who, beat, arc, weapon.reach)
    left = blow = spirits.lend(life, blow) if met else blow
    for each in met:
        if left < POINT:
            break
        steel = left * parts[0] // whole
        brings = blows.marks(life.held, steel, FORCE, life)
        who.blows.append(Blow(each.creature, left, 1, arc.travel[0], arc.travel[1], left * parts[1] // whole, left * parts[2] // whole, left * parts[3] // whole,
                              brings.push, brings.gouges * parts[0] // whole, brings.breaks * parts[0] // whole))
        who.felt.append(Felt(Event.CUT, each.creature))
        if glimpsed(each).hunts:
            life.cuts += 1
            cut(life, each.creature)
        left -= min(left, stops(each)) // 3  # cutting takes some of the force out of the blade
    if met:
        use_up(who, mine)
        life.learn("attacking", blow)
        life.vigour = min(life.vigour + blow * mods.unique(life, "leech") // 1000, max(life.vigour, life.most_vigour))
        life.mana = min(life.mana + blow * mods.unique(life, "drinks") // 1000, max(life.mana, bars.MANA.most(life)))
        set_on(who, met[0].creature)
    elif look[2] < 0:  # nothing in the way but what grows
        x, y = who.body.x + east * 3 * STEPS_PER_M // (2 * LOOK), who.body.y + north * 3 * STEPS_PER_M // (2 * LOOK)
        if abs(who.ground.height(x, y) - who.body.z) < STEPS_PER_M and who.ground.grass(x >> grass.BITS, y >> grass.BITS) >= grass.WAIST:
            cut_grass(who, x >> grass.BITS, y >> grass.BITS)
    life.flow = min(flow + 1, MOST_FLOW) if met else 0
    _throw_fire(who, look, whole, arc.force)
    life.spend(mods.saved(life, weapon.effort * (128 + arc.force) // 128))
    who.ready = who.tick + mods.quicker(life, weapon.rest * (256 + arc.force) // 256) * injuries.hands(life) // 100
    life.cocked, life.swung, life.force = -1, who.tick, arc.force
    life.from_x, life.from_y, life.from_z = arc.start
    life.to_x, life.to_y, life.to_z = arc.end
    return True


def _let_fly(who: Person, *casts: Cast) -> None:
    who.casts += casts
    who.lit += casts


def _throw_fire(who: Person, look: Way, blow: int, force: int) -> None:
    """What some blades do beside cutting, if the swing was hard and there is mana for it."""
    life = who.life
    part = mods.unique(life, "throws fire")
    if part and force >= HARD and life.mana >= THROWN_MANA:
        life.spend_magic(THROWN_MANA)
        _let_fly(who, Cast(who.body.x, who.body.y, who.body.z + EYE - STEPS_PER_M // 5, look, 64, blow * part // 100, RANGE * SPEED, ()))


def _aside(way: Way, side: int) -> Way:
    """A little to one side of a way."""
    east, north, up = way
    way = east + north * side * 5 // 64, north - east * side * 5 // 64, up
    long = max(length(way), 1)
    return way[0] * LOOK // long, way[1] * LOOK // long, way[2] * LOOK // long


@confirm
def sit(who: Person, down: bool, east: int, north: int) -> bool:
    """Sit down to meditate, facing a way, or get up. Moving, fighting or being hurt gets you up as well."""
    life = who.life
    if bool(down) == bool(life.sitting) or (down and not who.body.grounded) or not is_look((east, north, 0)):
        return False
    life.sitting, life.cocked = who.tick + 1 if down else 0, -1
    life.sit_x, life.sit_y = east, north
    return True


@confirm
def touch(who: Person, east: int, north: int, up: int) -> bool:
    """Reach for a spirit."""
    caught = spirits.touched(who, (east, north, up)) if is_look((east, north, up)) else None
    if caught is None:
        return False
    who.rites.append(Rite("touch", who.life.chain))
    if caught.gained:
        who.rites.append(Rite("lure", caught.gained, caught.kind))
        if who.life.streak % LAMPFUL == 0:
            fill_lamp(who.life)
    else:
        who.felt.append(Felt(Event.CROSSED, caught.kind))
    if who.life.wants:
        who.rites.append(Rite("deal", 0))
    return True


def fill_lamp(life: Life) -> None:
    """A spirit that has been followed for a while goes into a lamp, if there is an empty one along."""
    less = with_more(life.bag, LAMP, -1)
    more = with_more(less, SPIRIT_LAMP, 1) if less is not None else None
    if more is not None:
        life.bag = more
        life.found |= 1 << SPIRIT_LAMP


@confirm
def strike(who: Person, east: int, north: int, up: int) -> bool:
    """Bring the hammer down on a rune."""
    found = runes.struck(who, (east, north, up)) if who.life.forge and is_look((east, north, up)) else None
    if found is None:
        return False
    which, over = found
    who.felt.append(Felt(Event.STRUCK, which if which == who.life.rune else -which))
    use_up(who, runes.hammer_of(who.life))
    who.life.learn("smithing", 3 * POINT)
    runes_on(who, over)
    return True


def runes_on(who: Person, over: int) -> None:
    """Is the sheet done? What it holds is the server's to roll."""
    life = who.life
    if over < 0:
        return
    if life.rune:
        smith = mods.of_tool(runes.hammer_of(life), "smith").of(100) - 100
        who.rites.append(Rite("rune", over, life.rune, life.sheet - 1, (smith, 0, 0)))
    else:
        who.felt.append(Felt(Event.LOST))
    runes.let_go(life)


@confirm
def loom(who: Person, east: int, north: int, up: int) -> bool:
    """Where the hand points now, told all the while a ring is there: nothing can be touched by a hand that was not
    seen on its way. One that creeps up on them is noticed."""
    if not is_look((east, north, up)):
        return False
    noticed = spirits.crept(who, (east, north, up))
    if noticed:
        who.felt.append(Felt(Event.SHIED))
    return noticed is not None


@confirm
def spirit_fire(who: Person) -> bool:
    """Give mana to a fire over a pool. Which pool, and what it comes to, only the server can say."""
    return _rite(who, "fire", FIRE_MANA, FIRE_FOCUS, FIRE_MANA)


@confirm
def still_water(who: Person) -> bool:
    """Take time off a pool. No mana, only focus."""
    return _rite(who, "still", 0, STILL_FOCUS, POINT)


@confirm
def summon(who: Person, kind: int) -> bool:
    """Choose which of the legends that are bound to you walks, or none with -1."""
    return guardians.call_up(who.life, kind)


def _rite(who: Person, what: str, mana: int, focus: int, amount: int) -> bool:
    life = who.life
    if life.held != BEADS or who.tick < who.ready or life.mana < mana or life.focus < focus:
        return False
    life.spend_magic(mana, focus)
    life.learn("magics", mana // 2)
    life.cocked = -1
    who.ready = who.tick + TICKS // 2
    who.rites.append(Rite(what, spirits.lend(life, amount)))
    return True


@confirm
def wield(who: Person, which: int) -> bool:
    """Take up a weapon, or whatever else there is to hold."""
    life = who.life
    if which not in IN_HAND or which == life.held or which not in to_hand(life):
        return False
    life.held, life.cocked, life.flow = which, -1, 0
    life.raised = -1000  # a counter goes down with the weapon that raised it
    who.ready = max(who.ready, who.tick + TICKS // 4)
    return True


@confirm
def shine(who: Person, which: int) -> bool:
    """Light one of what they carry, by its number in lights.py, or with 0 put it out."""
    if which == who.life.light or not (which == 0 or 0 < which <= len(lights.LIGHTS) and lights.could(who.life, which)):
        return False
    who.life.light = which
    return True


def to_hand(life: Life) -> tuple[int, ...]:
    """What there is to take up: whatever they have, and in the tutorial what it lends as well. It lends no wand without
    Wisdom, and no beads to someone who has never followed five spirits in a row."""
    mine = tuple(family for family in WEAPONS if best(life, family) >= 0)
    if life.survival:  # only what they made with their own hands, and the hands
        return (*mine, FISTS)
    wise = skills.awake(life, skills.WISDOM)
    return tuple(sorted({SWORDS, *mine, *((WAND,) if wise else ()), *((BEADS,) if wise and life.best >= 5 else ()),
                         *((BOW, DAGGERS, GREATSWORD, WAR_HAMMER) if life.countered else ()),
                         *((EMBER_STAFF, TIDE_STAFF, MOSS_STAFF) if wise and life.casts >= 3 else ())}))


@confirm
def flame_blast(who: Person, east: int, north: int, up: int, far: int, *trail: int) -> bool:
    """Let go of the flame that was gathering at the tip of a wand, at something `far` away. The trail
    is how the mouse slid on the way here, right and up by turns. It is the player's to choose, so
    there is nothing in it to check but its size."""
    cast = kindle(who, (east, north, up), far, trail)
    if cast is None:
        return False
    life = who.life
    if cast.kind == BOW:
        life.spend(POINT + cast.power * POINT // 128)
        life.learn("ranging", cost(cast.power) // 2)
        life.bag = (with_more(life.bag, ARROW, -1) or ()) if life.survival else life.bag
    else:
        life.spend_magic(mods.saved(life, cost(cast.power)))
        life.learn("magics", cost(cast.power) // 2)
        life.casts += 1
    use_up(who, chosen(life, cast.kind))
    life.cocked = -1
    who.ready = who.tick + mods.quicker(life, 12 + cast.power // 16)
    cast = cast._replace(hurt=spirits.lend(life, cast.hurt * (12 + guardians.gift(life, guardians.EMBER)) // 12))
    _let_fly(who, cast)
    beside = mods.unique(life, "splits")
    if beside and cast.kind == BOW:
        _let_fly(who, *(cast._replace(way=_aside(cast.way, side), hurt=cast.hurt * beside // 100) for side in (-1, 1)))
    return True


def kindle(who: Person, look: Way, far: int, trail: tuple[int, ...] = ()) -> Cast | None:
    """The flame that letting go now would make."""
    life, body = who.life, who.body
    if life.held not in (*CASTERS, BOW) or life.cocked < 0 or who.tick < who.ready or not is_look(look):
        return None
    if not STEPS_PER_M <= far <= RANGE * SPEED or len(trail) % 2 or len(trail) > 2 * BENDS or any(
            abs(part) > SHARPEST for part in trail):
        return None
    kind = life.held
    if kind == BOW:
        if life.winded or life.survival and not count(life.bag, ARROW):
            return None
        power = min(injuries.gathered(life, who.tick - life.cocked) * 256 // DRAW, 256)
    else:
        lit = power_for(injuries.gathered(life, who.tick - life.cocked), life.mana)
        if lit is None:
            return None
        power = lit
    hurt = shot(life, power)
    broad = 100 if kind == BOW else mods.total(life, "wide").of(100)
    return Cast(body.x, body.y, body.z + EYE - STEPS_PER_M // 5, look, power, hurt, far,
                tuple(zip(trail[::2], trail[1::2], strict=True)) if kind != BOW else (), kind, broad)


@confirm
def balm(who: Person, east: int, north: int, up: int) -> bool:
    """Let life out of a moss staff, as a cloud where one looks. It heals whoever stands in it, whoever that is."""
    life, body = who.life, who.body
    if life.held != MOSS_STAFF or who.tick < who.ready or life.mana < BALM_MANA or not is_look((east, north, up)):
        return False
    x, y, z = body.x, body.y, body.z + EYE
    for far in range(0, BALM_FAR, STEPS_PER_M // 2):
        spot = body.x + east * far // LOOK, body.y + north * far // LOOK, body.z + EYE + up * far // LOOK
        if who.ground.solid(*spot):
            break
        x, y, z = spot
    life.spend_magic(BALM_MANA)
    life.learn("magics", BALM_MANA // 2)
    use_up(who, chosen(life, MOSS_STAFF))
    strength = 30 * (20 + life.able("magics")) // 20 * worth(life, MOSS_STAFF) // 100 * (100 + sum_of(life, "heal")) // 100
    who.rites.append(Rite("balm", spirits.lend(life, 9000), strength, 0, (x, y, z)))
    life.sitting, life.cocked = 0, -1
    who.ready = who.tick + TICKS // 2
    return True


def meeting(who: Person, beat: int, arc: Arc, reach: int = MELEE[SWORDS].reach) -> list[Glimpse]:
    """Every creature the blade passes through, in the order it gets to them."""
    found: list[tuple[int, int, Glimpse]] = []
    people = [Glimpse(-each.number, 0, each.x, each.y, each.z, each.heading, int(Mood.GRAZE), each.health, 18 * STEPS_PER_M // 10)
              for each in who.crowds.get(beat, ())] if who.pvp else []
    for each in (*who.sights.get(beat, ()), *people):
        to = _from_eye(who, each)
        near = length(to) - each.size // 2  # to its skin, not its middle
        if each.mood == Mood.DOWN or near > reach:
            continue
        wide = max(each.size * 5 // 8, STEPS_PER_M // 2) + (0 if arc.stab else EDGE)
        along = meets(arc, to, wide)
        if along is not None:
            found.append((along, near, each))
    found.sort(key=lambda each: each[:2])
    return [each for _, _, each in found[:1 if arc.stab else None]]


def _from_eye(who: Person, each: Glimpse) -> Way:
    dx, dy = apart(who.body.x, who.body.y, each.x, each.y)
    return dx, dy, each.z + each.size // 2 - who.body.z - EYE


@confirm
def dig(who: Person, east: int, north: int, up: int) -> bool:
    """Strike the ground in reach, the way the player looks: with a shovel through soil, with a pick through rock."""
    return _strike(who, (east, north, up), 0, ARM, 0)


def _dug_with(who: Person, rock: bool) -> tuple[int, int, int]:
    """What they would dig with here, how much of a dent it makes, in joules, and how long until the next."""
    life = who.life
    tool = chosen(life, PICK if rock else SHOVEL)
    if tool:
        better = (100 + 12 * rank_of(tool)) * (100 + crafts_toil(tool))
        return tool, DIG * better // 10_000, DIG_REST
    if not life.survival:  # the tutorial lends one
        return 0, DIG, DIG_REST
    return (0, 0, 0) if rock else (0, DIG * 3 // 4, TICKS * 2)  # with bare hands it takes its time


def crafts_toil(tool: int) -> int:
    sums = mods.of_tool(tool, "toil")
    return (100 + sums.increased + sum(amount for name, amount in does(tool) if name == "toil")) * sums.more // 100 - 100


@confirm
def blast(who: Person, joules: int, east: int, north: int, up: int) -> bool:
    """Throw energy at whatever an admin looks at."""
    return who.admin and DIG <= joules <= BLAST_MOST and _strike(who, (east, north, up), joules, BLAST_REACH, BLAST_REST)


def lucky(seed: int, x: int, y: int, z: int, deep: int) -> int:
    """What lies in a cubic metre of rock, this deep. Mostly nothing, and nearly always the same nothing for everyone."""
    luck = int(lattice(seed, 125, np.array([x >> 10]), np.array([(y >> 10 << 20) + (z >> 10)]))[0]) & 0x3FF
    if deep > 25 * STEPS_PER_M and luck < 6:
        return (DIAMOND, RUBY, RUBY, SAPPHIRE, EMERALD, EMERALD)[luck]
    if luck < 6:
        return 0
    if deep > 25 * STEPS_PER_M and luck < 9:
        return QUARTZ if luck < 8 else AMBER
    return next((thing for thing, upto in ((COAL, 40), (COPPER_ORE, 70), (TIN_ORE, 92), (IRON_ORE, 118)) if luck < upto), 0)


def _strike(who: Person, look: tuple[int, int, int], joules: int, reach: int, rest: int) -> bool:
    """Follow the look to the first ground it meets, and spend the energy there."""
    if who.tick < who.ready or not is_look(look):
        return False
    body, ground = who.body, who.ground
    for far in range(0, reach, _MARCH):
        x = body.x + look[0] * far // LOOK
        y = body.y + look[1] * far // LOOK
        z = body.z + EYE + look[2] * far // LOOK
        if not ground.earth(x, y, z):
            if ground.works.at(x, y, z, solid=True) is not None:  # a wall is broken by hand: see crafts.batter
                return False
        else:
            x, y, _ = home(x, y)
            if not who.admin and (ground.shared(x, y) or ground.lots.bars(who.mark, x, y, z)):
                return False
            deep = max(ground.height(x, y) - z, 0)
            by_hand, rock, tool = not joules, deep > ROCKY, 0
            if joules:
                who.rites.append(Rite("ignite", joules, 0, 0, (x, y, z)))
            if by_hand:
                tool, joules, rest = _dug_with(who, rock)
            hole = crater(x, y, z, deep, joules) if joules else None
            if hole is None:
                return False
            who.carve(hole)
            if not ground.field.gone(x, y, z):  # on the corner between large cells each rounds its share of a small hole away
                ground.field.restore(who.made.pop())
                x, y, z = ((at >> _LUMP << _LUMP) + (1 << _LUMP - 1) for at in (x, y, z))
                hole = Removal(x, y, z, hole.radius)
                who.carve(hole)
            if by_hand:
                use_up(who, tool)
                receive(who.life, STONE if rock else EARTH, 1)
                who.life.learn("mining" if rock else "gathering", POINT // 2)
                found = lucky(ground.seed, hole.x, hole.y, hole.z, deep) if rock else 0
                if found and receive(who.life, found, 1):
                    who.felt.append(Felt(Event.GOT, found))
            who.ready = who.tick + rest
            return True
    return False
