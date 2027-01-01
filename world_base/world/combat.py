"""Blows given and blows taken.

A creature's attack is not something that suddenly happened to a player. The server
announces it as a `Threat`: this creature strikes at this tick, counted on the player's own
clock. Both sides then live toward the same tick, so a counter or a raised shield is judged
exactly, however far away the server is. The warning is long enough for the news to travel.

A blow a player lands is noted in `who.blows`, sealed with everything else, and only
reaches the creature once the server has confirmed it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from math import isqrt
from typing import TYPE_CHECKING, Final, NamedTuple

from .body import TICKS
from . import bars, blows, guardians, injuries, metals, mods, runes, skills, spirits, totems, wards
from .guardians import Oath
from .life import POINT, Life
from .runes import Sheet
from .energy import COLD, FORCE, HEAT, lands
from .gems import sum_of
from .things import (BONE, FAMILIES, HIDE, JELLY, RAW_MEAT, SHIELD, VOLCANIC, WAR_HAMMER, best, chosen, exchange, like, make_of, receive, unworn, wear_down)
from .planet import apart, home
from .ring import STEPS_PER_M
from .spirits import Deal, Harmony

if TYPE_CHECKING:
    from .confirm import Person

M: Final = STEPS_PER_M

WARNING: Final = 64  # ticks between the news of an attack and the attack
WINDUP: Final = 28  # of those, how many the creature is seen gathering itself
LEAP: Final = 10  # and how many it is in the air, too late to change its aim. A creature may take longer over both
DODGE: Final = 5 * M // 4  # be this far from where it aimed, and it misses: a sprint does it, a walk does not
STRIDE: Final = 8  # ticks from one place that is remembered of where somebody ran to the next
PLACES: Final = 3  # and how many are. So what leads looks back a quarter of a second, or a little more
FASTEST: Final = 16 * M  # a second: whoever went further than this in that time did not run there, and nothing is aimed ahead of them
CRITICAL: Final = 2  # a counter doubles what it turns back
KEEN: Final = 4  # a counter this close to the blow is perfect


@dataclass(frozen=True, slots=True)
class Counter:
    """What C is with something in hand. Everything has one, and all of them come down to the same thing: be up
    when the blow lands. A new weapon needs a row here and nothing else."""

    about: str
    window: int  # ticks it stays up, before Defending adds to that
    effort: int  # stamina
    rest: int  # the price of one that met nothing
    gives: int  # how much of the blow goes back, in 256ths of what a sword would return
    stirs: int = 0  # and how much of it is turned into spirit


@dataclass(frozen=True, slots=True)
class Weapon:
    """What the hands swing."""

    name: str
    damage: int
    reach: int
    effort: int  # stamina for the lightest swing; the hardest costs three times that
    rest: int  # ticks before the next, after the lightest; twice that after the hardest
    heft: int = 0  # ticks it has to be held back for all of its force, for what is too heavy to be quick: see blade.throw


SWORD: Final = Weapon("sword", 8 * POINT, 3 * M, POINT, 14)
IN_HAND: Final = {family: FAMILIES[family] for family in (*range(10), WAR_HAMMER)}  # by number
SWORDS, WAND, BEADS, BOW, DAGGERS, EMBER_STAFF, TIDE_STAFF, MOSS_STAFF, GREATSWORD, FISTS = range(10)
MELEE: Final = {  # what is swung
    SWORDS: SWORD, GREATSWORD: Weapon("greatsword", 17 * POINT, 39 * M // 10, 2 * POINT, 30),
    DAGGERS: Weapon("daggers", 9 * POINT // 2, 23 * M // 10, POINT // 2, 7), FISTS: Weapon("fists", 3 * POINT, 2 * M, POINT // 2, 11),
    WAR_HAMMER: Weapon("war hammer", 24 * POINT, 32 * M // 10, 3 * POINT, 44, 48)}
CASTERS: Final = (WAND, EMBER_STAFF, TIDE_STAFF, MOSS_STAFF)  # what gathers mana, and lets it go
ONE_HANDED: Final = (SWORDS, WAND, BEADS, FISTS)  # what leaves a hand free for a shield
SPOILS: Final = {"felled": ((HIDE, 2), (BONE, 3), (RAW_MEAT, 2)), "burst": ((JELLY, 2),), "laid": ((BONE, 4),), "staked": ((HIDE, 1), (BONE, 2)), "winged": ((HIDE, 1), (RAW_MEAT, 1)), "netted": ((RAW_MEAT, 8), (BONE, 6), (HIDE, 4)), "doused": ((VOLCANIC, 3),), "hunted": ((RAW_MEAT, 4), (BONE, 2)), "culled": ((HIDE, 1), (BONE, 2)),
                  "cleansed": ((JELLY, 20), (BONE, 10))}  # what is left of what falls
COUNTERS: Final = dict(zip(IN_HAND, (  # by the same numbers
    Counter("The blade meets it, and throws all of it back.", 16, 3 * POINT, 36, 256),
    Counter("A bubble. It stays up longer and gives back less.", 28, 3 * POINT, 52, 160),
    Counter("A ring of beads. It gives back half, and the rest becomes spirit.", 16, 3 * POINT, 36, 128, 128),
    Counter("An arrow loosed into the blow itself. It is over in a moment.", 12, 2 * POINT, 28, 288),
    Counter("Both blades crossed. Quick up, and quick to try again.", 13, POINT, 16, 176),
    Counter("A ring of embers. It stays a little longer, and gives all of it back.", 18, 3 * POINT, 40, 256),
    Counter("A wall of water. It costs nothing, stands long, and gives back half.", 26, 0, 48, 144),
    Counter("Bark. It stands longest and gives back least, and some of it becomes spirit.", 30, 3 * POINT, 56, 96, 64),
    Counter("The flat of the blade. Slow, narrow, and nothing hits back harder.", 11, 5 * POINT, 52, 448),
    Counter("A catch, out of the air.", 14, POINT, 24, 160),
    Counter("The haft held across. As slow to lift as the rest of it, and it hits back nearly as hard as a greatsword.", 12, 5 * POINT, 56, 384),
), strict=True))
WARDS: Final = ("ward force", "ward fire", "ward cold", "ward blast", "ward shock")  # modifiers, by kind of energy
KEEPS: Final = {HEAT: "keep fire", COLD: "keep cold"}  # gems that help against one kind of energy
CLINGS: Final = 600  # seconds until a coat can do that again
REST: Final = 20 * 64  # ticks for which whoever was down is left alone
STEELED: Final = 4 * 64  # ticks after a stun in which there is no other
FLOW: Final = 64  # ticks from one swing to the next for the first to carry into it
MOST_FLOW: Final = 3


class Event(Enum):
    """What a player feels happen, for the screen to show."""

    HURT = auto()
    KNOCKED_OUT = auto()
    DODGED = auto()
    BLOCKED = auto()
    COUNTERED = auto()
    CUT = auto()  # these two are about a creature, not about the player
    FELLED = auto()
    CROSSED = auto()  # touched a spirit that the one being followed cannot bear
    SHIED = auto()  # a spirit jumped out of the way
    SWORN = auto()  # a guardian came; for these two, the number is 1 + kind * 4 + rank
    MOURNED = auto()  # and one died, or if it was a legend, is spent
    RETURNED = auto()  # a legend is back
    UNLOCKED = auto()
    GOT = auto()  # something handed over: the number is which
    NOTHING = auto()  # or there was not enough of it
    TURNED = auto()  # a piece of gear came out magical, or a gem found its place: the number is what it is now
    WORN_OUT = auto()  # and one is of no more use until it is mended
    SEARED = auto()  # an emission hurts: the number is which kind, see needs.py
    HELD = auto()  # a spirit keeps hold of them: see fall
    RAISED = auto()  # and they are up again
    CLUNG = auto()  # a coat would not let them fall
    STRUCK = auto()  # a rune on the anvil was: the number is which, or below nothing if it was not the one
    LOST = auto()  # and the metal went cold with nothing in it
    STUNNED = auto()  # lightning went through them: they can do nothing for a moment
    WRONG = auto()  # the row of spirits a lock did not know
    BLED = auto()  # a heavy blow left them bleeding
    SPRAINED = auto()  # and a long fall lame
    BROKE = auto()  # a bone: the number is 1 for an arm, 2 for a leg
    DAZED = auto()  # a blow to the head: the number is how badly, see injuries.py
    DARK = auto()  # their light went out
    SHOVED = auto()  # something pushed them along: the number is how fast, in steps a second


class Felt(NamedTuple):
    what: Event
    creature: int = 0


class Rite(NamedTuple):
    """Something done that reaches past the player, and is the server's to carry out."""

    what: str  # "touch", "lure", "deal", "fire", "still", or an admin's "spawn", "pool" or "clear"
    amount: int
    kind: int = 0  # of spirit, or whatever else there are kinds of
    size: int = 0
    at: tuple[int, int, int] = (0, 0, 0)
    row: tuple[int, ...] = ()


class Blow(NamedTuple):
    """A blow on its way to a creature, which takes it once the server agrees."""

    creature: int
    damage: int
    sword: int = 0  # 1 if it was swung, 0 if it was the creature's own, turned back
    east: int = 0  # which way it was going
    north: int = 0
    fire: int = 0  # how much of the damage is fire, which sets alight
    cold: int = 0  # and cold, which chills
    shock: int = 0  # and lightning, which holds it for a moment
    push: int = 0  # joules that shove it, and percent that gouge and that break: see blows.py
    gouges: int = 0
    breaks: int = 0


@dataclass(frozen=True, slots=True)
class Keen:
    """A blow or a flame that did more than it should have, for the eye and the ear. Whether one does only the server knows, and only once it is struck."""

    x: int
    y: int
    z: int
    by: int
    hurt: int  # 64ths of a point


@dataclass(frozen=True, slots=True)
class Threat:
    """An attack on its way to one player."""

    creature: int
    at: int  # the player's tick when it lands
    x: int  # where the creature leaps from
    y: int
    z: int
    damage: int
    defence: int  # the attacker's, against what a counter turns back
    leap: int = LEAP
    windup: int = WINDUP
    wide: int = DODGE  # how far from its aim it still hits
    soft: bool = False  # a slime: it comes from hunger, not fear, and cutting it ends the leap
    fiend: bool = False  # it hunts, and stands its ground: see fiends.py
    energy: int = FORCE  # what kind of it hurts, see energy.py. How many joules follows from the damage
    keen: bool = False  # it is a critical one. That is in the damage already, and can be seen coming
    stuns: int = 0  # a bolt that is thrown from afar, and for how many ticks whoever it goes through can do nothing
    share: int = 0  # percent of the way they will run on while it is in the air that it is aimed ahead: see elites.leads
    arm: int = 0  # how far from where it stands a weapon reaches, if it swings one and does not leap: see duelists.py
    push: int = 0  # joules that shove whoever it hits, and percent that gouge and that break: see blows.py
    gouges: int = 0
    breaks: int = 0
    weighs: int = 0  # kilograms of whatever throws itself at them, or 0 if it only strikes: see points.py
    magic: bool = False  # a spell, or what a spirit lent: what a Magic Diffusion Rating is for, see metals.py


@dataclass(frozen=True, slots=True)
class Lesson:
    """What the world has to teach a player, at a tick of theirs. Only the server knows when a
    creature falls, so it is announced ahead like an attack, and both sides learn it together."""

    at: int
    deed: str  # the count in a `Life` that goes up
    skill: str
    amount: int


@dataclass(frozen=True, slots=True)
class Calm:
    """An attacker is no more: from this tick on, its attacks never come. Announced ahead as well,
    so a leap that is about to land when its slime dies still lands."""

    at: int
    creature: int


@dataclass(frozen=True, slots=True)
class Key:
    """What a lock said to the row of spirits it was told."""

    at: int
    number: int
    right: bool


@dataclass(frozen=True, slots=True)
class Gift:
    """Something the world hands over, once the server has seen that it was there to take."""

    at: int
    thing: int
    many: int  # none, if it was not
    into: int = 0  # what it goes into, which they must have one of, or it is lost


@dataclass(frozen=True, slots=True)
class Turned:
    """A piece of gear has become another: it came out of the fire magical, or a gem in it showed what it does."""

    at: int
    was: int
    now: int


@dataclass(frozen=True, slots=True)
class Reading:
    """What the air is like where a player is, from a tick of theirs on, until the next one."""

    at: int
    warm: int  # quarters of a degree
    good: int  # percent of what one needs to breathe
    emitted: tuple[int, ...]  # by threes: the kind of emission, its strength, its density


type Coming = Threat | Lesson | Calm | Harmony | Oath | Deal | Key | Gift | Turned | Reading | Sheet


def cut(life: Life, creature: int) -> None:
    """Remember a slime that was cut. What is left of it goes by other numbers."""
    life.struck = (life.struck << 10 | creature % 1023 + 1) & (1 << 200) - 1


def gone(who: Person, threat: Threat) -> bool:
    """Is there nobody left to finish this attack? Cut by our own hand, or felled some other way."""
    struck = who.life.struck
    return (threat.soft and any(struck >> at & 1023 == threat.creature % 1023 + 1 for at in range(0, 200, 10))
            or any(calm.creature == threat.creature and calm.at <= who.tick for calm in who.calms.values()))


def window(who: Person) -> int:
    """Ticks a counter stays up: longer with Defending."""
    return COUNTERS[who.life.held].window + min(who.life.able("defending"), 16)


def turned_back(who: Person, threat: Threat, early: int) -> int:
    """What a counter gives back: 50 to 100% of the blow, doubled, and then what the weapon makes of that.

    Half of what is above 50% is timing. The other half is defence against defence.
    """
    keen = 64 if early <= KEEN else 64 * (window(who) - early) // (window(who) - KEEN)
    mine = who.life.able("defending") + 4
    steady = 64 * mine // (mine + threat.defence)
    return mods.mighty(who.life, (threat.damage * CRITICAL * (128 + keen + steady) >> 8) * COUNTERS[who.life.held].gives >> 8)


def suffer(who: Person) -> None:
    """Let everything that lands on this tick land."""
    if who.tick % STRIDE == 0:
        who.life.trod = (*who.life.trod, who.body.x, who.body.y)[-2 * PLACES:]
    for lesson in who.lessons.values():
        if lesson.at == who.tick:
            setattr(who.life, lesson.deed, getattr(who.life, lesson.deed) + 1)
            for thing, many in SPOILS.get(lesson.deed, ()):
                receive(who.life, thing, many)
            who.life.learn(lesson.skill, lesson.amount)
    for harmony in who.harmonies.values():
        if harmony.at == who.tick:
            spirits.join(who, harmony)
    for oath in who.oaths.values():
        if oath.at == who.tick:
            guardians.swear(who.life, oath)
            who.felt.append(Felt(Event.SWORN, 1 + oath.kind * 4 + oath.rank))
    for key in who.keys.values():
        if key.at == who.tick:
            if key.right and key.number not in who.life.keys:
                who.life.keys = (*who.life.keys, key.number)[-400:]
            who.felt.append(Felt(Event.UNLOCKED if key.right else Event.WRONG, 0))
    for gift in who.gifts.values():
        if gift.at == who.tick:
            if gift.into and exchange(who.life, gift.into, gift.thing):
                got = 1
            else:
                got = receive(who.life, gift.thing, gift.many) if gift.many and not gift.into else 0
            if got or not gift.into:  # nobody has to hear that they had no flask along
                who.felt.append(Felt(Event.GOT if got else Event.NOTHING, gift.thing))
    for turned in who.turnings.values():
        if turned.at == who.tick:
            mine = like(who.life, turned.was)
            now = make_of(turned.now)._replace(wear=make_of(mine).wear).number if mine else 0
            if mine and exchange(who.life, mine, now):
                who.life.picked = tuple(unworn(now) if each == unworn(mine) else each for each in who.life.picked)
                who.felt.append(Felt(Event.TURNED, now))
    for reading in who.readings.values():
        if reading.at == who.tick:
            who.life.air_warm, who.life.air_good, who.life.emitted = reading.warm, reading.good, reading.emitted
    for sheet in who.sheets.values():
        if sheet.at == who.tick:
            runes.begin(who, sheet)
    for deal in who.deals.values():
        if deal.at == who.tick:
            spirits.begin(who, deal)
    for threat in who.threats.values():
        if gone(who, threat):
            continue
        if threat.at - threat.leap == who.tick:
            _take_aim(who, threat)
        elif threat.at == who.tick:
            _land(who, threat)


def _take_aim(who: Person, threat: Threat) -> None:
    """It leaps at where the player is now, if it can still reach them, or ahead of them if it leads."""
    body, life = who.body, who.life
    if not threat.share:
        life.aimed = int(_clear(who, threat, body.x, body.y, body.z))
        life.aim_x, life.aim_y, life.aim_z = body.x, body.y, body.z
        return
    east, north = _led(who, threat)
    life.led, life.led_on = threat.at, 0
    for part in (2, 1, 0):  # all of the way ahead, or half of it if a wall is in between, or right at them
        dx, dy = _part(east, part, 2), _part(north, part, 2)
        x, y, _ = home(body.x + dx, body.y + dy)
        z = who.ground.footing(x, y, body.z + M // 2) if part and body.grounded else body.z
        if abs(z - body.z) > max(abs(dx), abs(dy)):  # over an edge, or out on a lake: they will still be about as high
            z = body.z
        life.led_x, life.led_y, life.led_z, life.led_far = x, y, z, isqrt(dx * dx + dy * dy)
        if _clear(who, threat, x, y, z):
            life.led_on = 1
            return


def _clear(who: Person, threat: Threat, x: int, y: int, z: int) -> bool:
    """Can it get there from where it is?"""
    dx, dy = apart(threat.x, threat.y, x, y)
    far, high = (32 * M, 14 * M) if threat.stuns else (threat.arm + M, 5 * M // 2) if threat.arm else (9 * M, 4 * M)
    return max(abs(dx), abs(dy)) < far and abs(z - threat.z) < high and not any(
        who.ground.solid(threat.x + dx * part // 8, threat.y + dy * part // 8, threat.z + M // 2 + (z + M // 2 - threat.z) * part // 8) for part in range(1, 8))


def _part(way: int, part: int, whole: int) -> int:
    """So much of a way, rounded alike in every direction."""
    return way * part // whole if way >= 0 else -(-way * part // whole)


def _led(who: Person, threat: Threat) -> tuple[int, int]:
    """How far ahead of somebody it aims: what they ran in the last quarter of a second says where they will be."""
    body, trod = who.body, who.life.trod
    if len(trod) < 2 * PLACES:
        return 0, 0
    back = (PLACES - 1) * STRIDE + who.tick % STRIDE
    dx, dy = apart(body.x, body.y, trod[0], trod[1])  # by the grain they are on now
    if max(abs(dx), abs(dy)) * TICKS > FASTEST * back:
        return 0, 0
    return _part(-dx, threat.leap * threat.share, back * 100), _part(-dy, threat.leap * threat.share, back * 100)


def aim_of(life: Life, at: int) -> tuple[int, int, int, int]:
    """Where the blow that lands at this tick is going: 1 if it is on its way there, and the place."""
    if life.led == at:
        return life.led_on, life.led_x, life.led_y, life.led_z
    return life.aimed, life.aim_x, life.aim_y, life.aim_z


def _reach(life: Life, threat: Threat) -> int:
    """How far from its aim it still hits. One that leads is no wider than a common blow, and never as wide as it leads, or stopping would not help."""
    if life.led != threat.at:
        return threat.wide
    return max(threat.wide - life.led_far, min(DODGE, life.led_far * 9 // 10))


def _land(who: Person, threat: Threat) -> None:
    body, life = who.body, who.life
    if life.down:
        return
    if not (threat.soft or threat.fiend) and threat.creature > 0:  # everything else attacks only with nowhere left to go
        life.cornered += 1
        life.learn("trapping", 10 * POINT)
    on, x, y, z = aim_of(life, threat.at)
    dx, dy = apart(x, y, body.x, body.y)
    met = on and dx * dx + dy * dy < _reach(life, threat) ** 2 and abs(body.z - z) < threat.wide
    if threat.arm:
        dx, dy = apart(threat.x, threat.y, body.x, body.y)
        met = met and dx * dx + dy * dy <= threat.arm ** 2  # a step back is as good as a step aside
    if life.led == threat.at:
        life.led_on = 0
    else:
        life.aimed = 0
    early = who.tick - life.raised
    if met and early > window(who):
        _spit(who, threat)
    if not met:
        who.felt.append(Felt(Event.DODGED))
    elif early <= window(who):
        blow = spirits.lend(life, turned_back(who, threat, early))
        mine = blows.marks(life.held, blow, FORCE, life)
        dx, dy = apart(body.x, body.y, threat.x, threat.y)
        who.blows.append(Blow(threat.creature, blow, 0, dx, dy, push=mine.push, gouges=mine.gouges, breaks=mine.breaks))
        who.felt.append(Felt(Event.CUT if threat.soft or threat.fiend or threat.creature < 0 else Event.FELLED, threat.creature))
        if threat.soft:
            cut(life, threat.creature)
        life.countered += 1
        life.learn("defending", blow // 2)
        move = COUNTERS[life.held]
        if move.stirs:
            spirits.stir(life, threat.damage * move.stirs >> 8)
        life.stamina = min(life.stamina + move.effort * 2, life.most_stamina)
        who.ready = who.tick  # a counter that lands leaves the hands free
        if life.kind.glides and not body.grounded:
            life.gliding = who.tick + 3 * 64
            body.rise = max(body.rise, 4 * M)
        who.felt.append(Felt(Event.COUNTERED))
    elif life.guarding:
        life.blocked += 1
        use_up(who, chosen(life, SHIELD))
        life.learn("defending", threat.damage // 4)
        if not life.kind.free_block:
            life.spend(threat.damage // 6)
        shove(who, threat)  # a shield stops the harm, not the weight behind it
        _wound(who, threat.damage, threat.energy, braced=True, magic=threat.magic)
        mirrored = threat.damage * mods.unique(life, "mirror") // 100
        if mirrored:
            who.blows.append(Blow(threat.creature, mods.mighty(life, mirrored)))
        set_on(who, threat.creature)
        who.felt.append(Felt(Event.BLOCKED))
    else:
        shove(who, threat)
        _wound(who, threat.damage * 50 // (50 + life.able("defending")), threat.energy, gouges=threat.gouges, breaks=threat.breaks, by=threat.creature, magic=threat.magic)
        if threat.stuns and who.tick >= life.steeled and not (life.safe or life.down):
            stun(who, threat.stuns)
        set_on(who, threat.creature)
        who.felt.append(Felt(Event.HURT))


def _spit(who: Person, threat: Threat) -> None:
    """It threw itself at them, and there was a blade in the way. It lands all the same."""
    from . import points
    life, body = who.life, who.body
    dx, dy = apart(body.x, body.y, threat.x, threat.y)
    if not threat.weighs or threat.leap <= 0 or life.met_point == life.cocked or not points.out(life, who.tick) or not points.faces(
            (life.cock_x, life.cock_y, 0), (dx, dy, 0)):  # it comes down from above, whichever way it came
        return
    hurt = points.sharpened(life, points.runs_through((threat.weighs, isqrt(dx * dx + dy * dy) * TICKS // threat.leap)))
    if not hurt:
        return
    life.met_point = life.cocked
    brings = points.brings(life, hurt)
    who.blows.append(Blow(threat.creature, hurt, 1, dx, dy, push=brings.push, gouges=brings.gouges, breaks=brings.breaks))
    who.felt.append(Felt(Event.CUT, threat.creature))
    use_up(who, chosen(life, life.held))
    life.learn("attacking", hurt)


def shove(who: Person, threat: Threat) -> None:
    """Push somebody away from where it came. What they carry holds them down."""
    from . import wagons  # whose rules need `confirm`, and that needs this
    life, body = who.life, who.body
    east, north = apart(body.x, body.y, threat.x, threat.y)
    long = isqrt(east * east + north * north)
    fast = blows.speed(metals.less(life.worn, "shoved", threat.push), blows.WEIGHT + wagons.weight(life.bag) // 10) if long and threat.push else 0
    if not fast or life.safe or life.down or life.riding or who.asleep:
        return
    x, y = life.shoved_x - blows.scaled(east, long, fast), life.shoved_y - blows.scaled(north, long, fast)
    whole = max(isqrt(x * x + y * y), 1)
    most = min(whole, blows.FASTEST)
    life.shoved_x, life.shoved_y = blows.scaled(x, whole, most), blows.scaled(y, whole, most)
    who.felt.append(Felt(Event.SHOVED, fast))


def stun(who: Person, ticks: int) -> None:
    """Nothing goes for so long: no step, no blow, no counter. Then nobody can do it to them again for a while, or two of a kind would be the end of anyone."""
    life = who.life
    life.stunned, life.steeled = who.tick + ticks, who.tick + ticks + STEELED
    life.sitting, life.cocked, life.raised, life.flow = 0, -1, -1000, 0
    who.ready = max(who.ready, life.stunned)
    who.felt.append(Felt(Event.STUNNED))


def set_on(who: Person, creature: int) -> None:
    """The guardians go for whatever their player is fighting."""
    hurt = guardians.bite(who)
    if hurt:
        who.blows.append(Blow(creature, mods.mighty(who.life, hurt)))


INFINITE: Final = ("deflection", "emission", "emission", "suppression", "emission")  # by kind of energy


def _wound(who: Person, damage: int, kind: int = FORCE, braced: bool = False, gouges: int = 0, breaks: int = 0, by: int = 0, magic: bool = False) -> None:
    """Something got through to a body, or to the shield before it: what armour turns aside and takes goes by its joules."""
    life = who.life
    if life.safe:
        return
    if magic:
        damage = metals.less(life.worn, "diffusion", damage)
    keeps = sum_of(life, "hardy") + mods.unique(life, WARDS[kind]) + (sum_of(life, KEEPS[kind]) if kind in KEEPS else 0)
    damage = lands(life, kind, damage, braced, breaks) * (100 - min(keeps, mods.MOST_KEPT)) // (500 if braced else 100)
    damage = damage * (100 - min(mods.unique(life, "less"), mods.MOST_KEPT)) // 100
    damage = mods.capped(life, INFINITE[kind], damage)
    if totems.near(who.ground, who.body, totems.WARD):
        damage = damage * (100 - totems.WARDS) // 100
    for thing in life.worn:
        use_up(who, thing)
    damage, lost = guardians.stand_between(life, spirits.shelter(life, damage), whole=who.asleep)
    who.felt += [Felt(Event.MOURNED, 1 + each.kind * 4 + each.rank) for each in lost]
    life.hurt, life.sitting = who.tick, 0
    if not braced:
        began = injuries.gouge(life, damage, gouges)
        if injuries.heavy(life, damage, kind) and breaks < 50:  # what crushes does not cut open
            began, life.bleeding = True, injuries.BLEEDS
        if began:
            who.felt.append(Felt(Event.BLED))
        if hit := injuries.broken(life, damage, metals.less(life.worn, "bones", breaks), who.tick, by):
            who.felt.append(Felt(Event.DAZED, life.concussed) if hit == "head" else Felt(Event.BROKE, 1 if hit == "arm" else 2))
    harm(who, damage)


def struck(who: Person, damage: int, kind: int, magic: bool = False) -> None:
    """Something hits a body that can do nothing about it."""
    _wound(who, damage, kind, magic=magic)


def use_up(who: Person, thing: int, by: int = 1) -> None:
    """Something was used. If that was the end of it, they ought to know."""
    if wear_down(who.life, thing, by):
        who.felt.append(Felt(Event.WORN_OUT, thing))


def harm(who: Person, damage: int) -> None:
    """Take so much health, whatever it is that takes it."""
    life = who.life
    damage = metals.less(life.worn, "keeps", damage)
    life.vigour -= damage
    life.learn("health", damage)
    if life.vigour <= 0 and life.lived >= life.clung and (last := mods.unique(life, "last breath")):
        life.vigour, life.clung = last * POINT, life.lived + CLINGS
        who.felt.append(Felt(Event.CLUNG))
    if life.vigour <= 0 and not life.down:
        fall(who)


def fall(who: Person) -> None:
    """Knocked out. Their body lies where they fell with all they carried, for anyone to take, but for what is mythic: that stays with them. A spirit in such a
    piece may stand guard over the rest, or not let them go at all: see wards.py."""
    life, body = who.life, who.body
    life.falls += 1
    life.riding = life.host = life.sitting = life.dragging = life.light = 0
    life.shoved_x = life.shoved_y = 0
    if life.sheet:
        runes.let_go(life)
    ward = wards.watching(life)
    held = ward is not None and ward.nature == wards.RAISES
    keeps = who.ground.haven(body.x, body.y)
    wards.scatter(who, ward)
    if life.survival and life.held != FISTS and best(life, life.held) < 0:
        life.held = FISTS  # or they would go on with a sword that lies beside their body
    if not life.survival:
        from .actions import to_hand  # which reads this
        if life.held not in to_hand(life):
            life.held = SWORDS  # that one is always lent
    if ward is not None and held:
        life.down, life.spared = who.tick + wards.LIES, life.lived + wards.TIRED
        life.vigour = POINT
        who.felt.append(Felt(Event.HELD, ward.kind))
        return
    _wake(who, 4)
    body.x, body.y, body.z, body.rise = life.bed_x, life.bed_y, life.bed_z, 0
    body.turn = 0
    who.felt.append(Felt(Event.KNOCKED_OUT, int(keeps)))


def rise(who: Person) -> None:
    """The spirit has done it: they are where they fell, with half of everything."""
    _wake(who, 2)
    who.life.down = 0
    who.felt.append(Felt(Event.RAISED))


def _wake(who: Person, part: int) -> None:
    """With one part in so many of everything but mana."""
    life = who.life
    life.vigour, life.winded, life.unseen = life.most_vigour // part, 0, who.tick + REST
    life.stamina = max(life.stamina, life.most_stamina // part)
    life.fed, life.watered, life.breath = max(life.fed, 50 * POINT), max(life.watered, 50 * POINT), 100 * POINT
    life.toxin = life.chill = 0
    injuries.healed(life)
    life.emitted, life.air_good, life.air_warm = (), 100, 72


def breathe(who: Person, running: bool, guarding: bool) -> None:
    """What this tick costs, or gives to someone sitting."""
    life = who.life
    if running:
        # Two and a half points a second, less with Fleeting. Spread over ticks, so no fraction is lost.
        ease = 64 + 8 * skills.level(life, skills.FLEETING) + 6 * guardians.gift(life, guardians.GALE)
        life.spend(160 * (who.tick + 1) // ease - 160 * who.tick // ease)
        if who.tick % 16 == 0:
            life.learn("endurance", 16)
    elif guarding and not life.kind.free_block:
        life.spend(1)
    elif life.sitting and who.tick - life.sitting >= bars.SETTLE and who.tick % bars.EVERY == 0:
        full = bars.meditate(life, life.harmony if who.tick < life.joined else 0)
        if spirits.drift(who, full):
            who.rites.append(Rite("deal", 0))
    if not life.sitting and (life.called or life.calls or life.joined or life.wants or life.chain):
        spirits.leave(life)
    if life.safe:
        life.winded = 0
        for bar in reversed(bars.BARS):  # focus before mana, which it makes room for
            if not bar.open:
                setattr(life, bar.field, bar.most(life))
    spirits.fade(who)
    if who.tick % 64 == 0:
        bars.reckon(life)
        if guardians.recover(life):
            who.felt.append(Felt(Event.RETURNED, life.walks))
