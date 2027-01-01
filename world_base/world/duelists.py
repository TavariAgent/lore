"""Skeletons that fence: with a weapon, a shield, armour and levels, by the rules players have.

All there is to know about one is its `Build`: how good it is, its levels, and its gear. From that comes a real `Life`, so whatever a piece of gear does for a player
it does for them, and their blows come out of the same formula (arms.py). A build is only numbers. Two of the same are the same fighter, wherever they stand up.

It comes from one of three places:

- `built` makes one up from a class (`STYLES`), a rating (`RANKS`) and a seed. That is what comes at night, as good as the place is hard, and what an admin asks for.
- `named` is for one with a name: its build follows from the name and the level, so there is nothing more to write down.
- `fallen` reads one off a body: whoever lies there gets up again with what they had on them.

How one fights, in order of what a beginner has to learn:

- It steps in, holds its weapon back where all can see it, and strikes as far as the weapon reaches. A step back or aside is enough, and so is a counter.
- It raises its shield when somebody holds a weapon back before it, sooner and more often the better it is. It has to lower it to strike. A shield only covers the front, and
  whatever hits it costs stamina: out of that, it stands there open.
- It strikes several times in a row, about every four fifths of a second, and steps after whoever gives way: standing still is no answer. The good ones aim ahead of who
  runs, and keep out of reach in between.
- The better ones hold their blade out when somebody runs at them, and whoever runs on does it to themselves: see points.py.
- Those with a bow or a staff keep their distance, and what they let fly really flies (magic.py).

To add a class, write a row in `STYLES`. For another rating, one in `RANKS`.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from random import Random
from typing import TYPE_CHECKING, Final, NamedTuple

from . import arms, blows, elites, fiends, injuries, mods, points
from .blade import LOOK, SWEEP, Way
from .body import TICKS
from .combat import BEADS, FASTEST, FISTS, IN_HAND, MELEE, WARNING, Threat
from .creatures import BEAT, BEATS, KINDS, TURNS, Creature, Mood, Wild, way_to
from .energy import FORCE, lands
from .gems import forged_as
from .life import POINT, Life, asks, born
from .magic import ARROW_KIND, QUICK, RANGE, SPEED, Cast, fallen as drops
from .planet import apart
from .ring import STEPS_PER_M
from .things import (ARMOUR, BOOTS, BOW, COAT, DAGGERS, GREATSWORD, HELM, LEGENDARY, LEGGINGS, MAGICAL, RARE, SHIELD, SWORD, TIDE_STAFF, FOUND_MOST, UNIQUE, WEAPONS, best, broken,
                     family_of, gear, make_of, pairs, plain, rank_of, unworn, WAR_HAMMER)

if TYPE_CHECKING:
    from .confirm import Person
    from .works import Work

M: Final = STEPS_PER_M


class Style(NamedTuple):
    """A class: what it fights with, and how."""

    name: str
    held: int  # a family of gear, or FISTS
    shield: bool = False
    pace: int = 100  # percent of the usual
    wide: int = 5 * M // 4  # how far beside its aim a swing still hits
    does: int = 50  # percent of the harm a player would do with the same: these strike without a pause, and a player has to land theirs


STYLES: Final = (Style("swordsman", SWORD, True, does=50), Style("greatsword", GREATSWORD, pace=90, wide=7 * M // 4, does=38), Style("rogue", DAGGERS, pace=125, wide=M, does=65),
                 Style("archer", BOW, does=14), Style("frost adept", TIDE_STAFF, does=12), Style("brawler", FISTS, pace=115, wide=M, does=220),
                 Style("hammer", WAR_HAMMER, pace=85, wide=7 * M // 4, does=32))


class Rank(NamedTuple):
    """A rating, from 1: what one so good has, and how well it uses it."""

    name: str
    level: int  # of its skills, and about that of the player it is a fair match for
    tier: int  # of its weapon
    pieces: int  # of armour
    quality: int
    windup: int  # ticks one sees a blow coming
    every: int  # ticks from one blow to the next, while it is at it: 51 are four fifths of a second
    pause: int  # beats of rest between one attack and the next
    guards: int  # percent of the time that it raises its shield before somebody who holds a weapon back
    reacts: int  # beats that takes it
    leads: int  # percent of how far somebody runs on that it aims ahead
    row: int  # blows in one attack, at most
    force: int  # of 256


RANKS: Final = (
    Rank("Loose Bones", 0, 0, 0, 0, 52, 62, 8, 0, 12, 0, 3, 90),
    Rank("Conscript", 2, 0, 1, 0, 48, 59, 7, 15, 10, 0, 3, 115),
    Rank("Footman", 5, 1, 1, 0, 44, 56, 7, 25, 8, 10, 4, 140),
    Rank("Soldier", 9, 2, 2, 0, 40, 53, 6, 35, 7, 15, 4, 160),
    Rank("Sergeant", 14, 2, 3, 0, 36, 51, 5, 45, 6, 25, 4, 180),
    Rank("Fencer", 20, 3, 3, MAGICAL, 33, 49, 4, 55, 5, 30, 4, 200),
    Rank("Veteran", 27, 3, 4, RARE, 30, 47, 4, 62, 4, 40, 5, 215),
    Rank("Captain", 34, 4, 4, RARE, 27, 45, 3, 70, 4, 45, 5, 230),
    Rank("Champion", 42, 4, 4, UNIQUE, 24, 43, 3, 78, 3, 50, 5, 245),
    Rank("Blademaster", 50, 5, 4, LEGENDARY, 21, 41, 2, 85, 2, 55, 6, 256))
SKILLS: Final = ("attacking", "defending", "health", "endurance", "magics", "ranging")
BRACE: Final = 5  # a raised shield lets one part in so many through, as a player's does
PARRY: Final = 2  # and a weapon held across
FRONT: Final = 1.3  # radians to either side that either covers
TIRES: Final = 2  # one part in so many of a blow on its shield is what that costs it in stamina
ROOM: Final = 6 * M // 5  # that the good ones keep between them and the end of a weapon
NEAR, FAR = 9 * M, 17 * M  # where an archer wants to be
SHOOTS: Final = 34 * M
WARY: Final = 4  # from this rating on they hold their blade out before whoever runs at them
SPREAD: Final = 90  # thousandths that the shot of the worst goes astray, and those of the best a tenth of that
DOWN, UP, DRAWN, SPENT = range(4)  # what one sees it do: see `kit`


class Build(NamedTuple):
    """A whole fighter, as numbers."""

    rating: int  # from 1
    level: int  # of its skills
    things: tuple[int, ...] = ()  # weapon, shield and armour

    @property
    def rank(self) -> Rank:
        return RANKS[min(max(self.rating, 1), len(RANKS)) - 1]


@dataclass(slots=True)
class Fighter:
    """One of them, as it stands there."""

    build: Build
    life: Life
    style: Style
    guard: int = 0  # beats its shield stays up
    fended: bool = False  # the last blow at it met that
    raises: int = 0  # the beat it will be up, if it has seen something
    seen: int = -1  # and what that was: the tick somebody held a weapon back
    wary: bool = False  # somebody runs at it, and it has made up its mind what to do
    point: int = 0  # beats it holds its blade out before them
    rest: int = 0  # beats until it attacks again
    row: int = 0  # blows still to come in this attack
    due: list[int] = field(default_factory=list[int])  # and the ticks at which those told already land
    goal: tuple[int, int, int] | None = None  # where it steps to as it attacks
    side: int = 1  # which way round it goes
    drawing: int = 0  # beats its bow has been bent


# Where one comes from.


def built(style: int, rating: int, seed: int, level: int = -1) -> Build:
    """One of a class, as good as asked. The same for the same numbers."""
    dice, rank, each = Random(f"{style} {rating} {seed}"), RANKS[rating - 1], STYLES[style]
    families = [each.held] * (each.held != FISTS) + [SHIELD] * each.shield + dice.sample((COAT, HELM, LEGGINGS, BOOTS), rank.pieces)
    plainly = [gear(family, max(rank.tier - (dice.randrange(3) == 0 and family != each.held), 0)) for family in families]
    return Build(rating, rank.level if level < 0 else level, tuple(forged_as(thing, rank.quality, dice) if rank.quality else thing for thing in plainly))


def named(which: int, level: int) -> Build:
    """The one that has this name, at a level it has come to by now."""
    return built(which // 7 % len(STYLES), fits(level), which, skilled(level))


def fits(level: int) -> int:
    """The rating that goes with a level."""
    return max(sum(rank.level <= level for rank in RANKS), 1)


def skilled(level: int) -> int:
    """What a level says about their skills. Past the last rating the rest of what makes them strong is their health: see elites.stronger."""
    top = RANKS[-1].level
    return min(level, top) + max(level - top, 0) // 4


def fallen(work: Work) -> Build | None:
    """Whoever this body was, with what is on it. It says nothing about their skills yet, so what they are taken for goes by what they wore."""
    things = [thing for thing, _ in pairs(work.bag) if family_of(thing) in (*WEAPONS, SHIELD, *ARMOUR) and not broken(thing)]
    if not work.look or work.look >= 100 or not things:
        return None
    good = {family: max((thing for thing in things if family_of(thing) == family), key=_how_good) for family in dict.fromkeys(map(family_of, things))}
    weapon = max((thing for family, thing in good.items() if family in WEAPONS and family != BEADS), key=_how_good, default=0)
    kept = (*([weapon] if weapon else ()), *(thing for family, thing in good.items() if family not in WEAPONS))
    score = 2 * (_how_good(weapon)[0] + 1 if weapon else 0) + sum(_how_good(thing)[0] + 1 for thing in kept if family_of(thing) in ARMOUR) // 2
    rating = min(max(score * len(RANKS) // (3 * (FOUND_MOST + 3)), 1), len(RANKS))
    return Build(rating, RANKS[rating - 1].level, kept)


def _how_good(thing: int) -> tuple[int, int]:
    made = make_of(thing)
    return rank_of(thing) + made.quality // 2, made.quality


def alive(build: Build) -> Fighter:
    """It gets up."""
    life = born(0, (0, 0, 0), survival=True)
    life.bag = tuple(part for thing in sorted(build.things) for part in (unworn(thing), 1))
    life.worn = tuple(unworn(thing) for thing in build.things if family_of(thing) in ARMOUR)
    life.held = next((family_of(thing) for thing in build.things if family_of(thing) in WEAPONS), FISTS)
    for skill in SKILLS:
        setattr(life, skill, asks(skill, build.level) * POINT)
    life.heal_fully()
    kinds = {style.held: style for style in STYLES}
    return Fighter(build, life, kinds.get(life.held) or Style(IN_HAND[life.held], life.held, does=14))


def arm(c: Creature, build: Build) -> None:
    """Make a fighter of a creature. How much health it has is for whoever calls this, but for the common ones: see `common`."""
    c.fights = alive(build)


def common(wild: Wild, c: Creature, hard: int) -> None:
    """One that comes at night, as good as the place is hard, or a little more or less."""
    rating = min(max(fits(2 * hard) + wild.dice.choice((-1, 0, 0, 0, 1)), 1), len(RANKS))
    ready(c, built(wild.dice.randrange(len(STYLES)), rating, wild.dice.getrandbits(16)))


def ready(c: Creature, build: Build) -> None:
    arm(c, build)
    c.harm = 100  # its levels and its weapon say it all
    c.most = c.health = KINDS[c.kind].health * (100 + 14 * build.level) // 100 * c.size // KINDS[c.kind].size


def kit(c: Creature) -> tuple[int, ...]:
    """What others see of it: what it holds, how good that is and its shield, its rating, what it does with them, and what it wears."""
    f = c.fights
    if f is None:
        return ()
    doing = DRAWN if f.drawing or f.point else SPENT if f.life.winded else UP if f.guard and c.mood != Mood.LUNGE else DOWN
    return (f.life.held, max(best(f.life, f.life.held), 0), best(f.life, SHIELD) if _shielded(f) else -1, f.build.rating, doing, *(plain(thing) for thing in f.life.worn))


def _shielded(f: Fighter) -> bool:
    return f.style.shield and best(f.life, SHIELD) >= 0


# What comes at it.


def takes(c: Creature, blow: int, energy: int, x: int, y: int) -> int:
    """What is left of a blow from there, behind what it wears, and behind its shield if that is up and on the right side."""
    f = c.fights
    if f is None:
        return blow
    east, north = apart(c.x, c.y, x, y)
    f.fended = f.guard > 0 and c.mood != Mood.LUNGE and bool(east or north) and abs(math.remainder(math.atan2(east, north) - c.heading, math.tau)) <= FRONT
    if not f.fended:
        return lands(f.life, energy, blow)
    f.life.spend(blow // TIRES)
    if f.life.winded:
        f.guard = f.raises = 0  # it breaks
    f.rest = min(f.rest, BEATS // 4)  # and whoever struck at it is open now
    return lands(f.life, energy, blow, True) // BRACE if _shielded(f) else lands(f.life, energy, blow) // PARRY


# What it does.


def harms(c: Creature, force: int = -1) -> int:
    """What a blow of its own does, before anybody's armour, in 64ths of a point."""
    f = c.fights
    assert f is not None
    force = f.build.rank.force if force < 0 else force
    own = arms.swung(f.life, force)[1] if f.life.held in MELEE else arms.shot(f.life, force) if f.life.held in arms.SHARE else MELEE[FISTS].damage
    return own * f.style.does // 100 * c.harm // 100 * (injuries.WEAK if c.lamed else 100) // 100


def reach(c: Creature) -> int:
    f = c.fights
    assert f is not None
    return MELEE.get(f.life.held, MELEE[FISTS]).reach * c.size // KINDS[c.kind].size + M // 3


def live(wild: Wild, c: Creature, number: int, person: Person) -> tuple[int, Threat] | None:
    """A beat of one that has found somebody."""
    f, body = c.fights, person.body
    assert f is not None
    flat = math.hypot(*apart(c.x, c.y, body.x, body.y))
    _watch(wild, c, f, person, flat)
    f.rest = max(f.rest - 1, 0)
    pace = _speed(c, f)
    face = way_to(c, body)
    if f.life.held in arms.SHARE:
        _from_afar(wild, c, f, person, flat, pace, face)
        return None
    if f.point:
        f.point, f.guard, c.heading = f.point - 1 if f.wary else 0, 0, face
        return None
    mine = reach(c)
    windup = _windup(c, f)
    turn = person.tick + WARNING >= wild.busy.get(number, -TURNS) + TURNS
    if f.rest or f.life.winded or not turn or f.guard and wild.dice.random() < 0.9:
        _keep_off(wild, c, f, flat, mine + ROOM, pace, face)
        return None
    if flat > mine + _steps(pace, WARNING - SWEEP) * 6 // 10 or abs(body.z - c.z) > 2 * M:
        _pace(wild, c, face, pace, face)
        return None
    f.goal = _step_in(wild, c, body.x, body.y, mine * 2 // 3, pace, WARNING - SWEEP)
    f.row = wild.dice.randint((f.build.rank.row + 1) // 2, f.build.rank.row)
    f.due.clear()
    c.heading = face
    c.feel(Mood.LUNGE)
    c.after, c.falls = number, person.life.falls
    return number, _strike(wild, c, f, person, windup)


def follow(wild: Wild, c: Creature, people: Mapping[int, Person]) -> tuple[int, Threat] | None:
    """A beat of an attack: step in, let it land, and strike again before they have their breath back."""
    f, person = c.fights, people.get(c.after)
    assert f is not None and f.goal is not None
    if person is None or c.beats > 12 * BEATS:
        f.due.clear()
        f.row = 0
    else:
        far = math.hypot(*apart(c.x, c.y, *f.goal[:2]))
        pace, every = _speed(c, f), _every(f)
        if far > M // 8 and len(f.due) == 1 and person.tick < f.due[0] - SWEEP:
            _pace(wild, c, way_to(c, f.goal), min(pace, round(far) * BEATS), way_to(c, person.body))
        elif f.due and person.tick < f.due[-1] - SWEEP:
            c.heading = way_to(c, person.body)
        settle(wild, c, people)
        if f.row and f.due and person.tick + WARNING >= f.due[-1] + every:
            body, mine = person.body, reach(c)
            far = math.hypot(*apart(*f.goal[:2], body.x, body.y))
            if not person.life.down and not f.life.winded and abs(body.z - c.z) < 2 * M and far < mine + _steps(pace, every - SWEEP) * 6 // 10:
                f.goal = _step_in(wild, c, body.x, body.y, mine * 2 // 3, pace, every - SWEEP)  # and after them
                return c.after, _strike(wild, c, f, person, min(_windup(c, f), every - SWEEP // 2))
            f.row = 0
    if not f.due:
        c.feel(Mood.HUNT)
        f.goal, f.row = None, 0
        f.rest = f.build.rank.pause * wild.dice.randint(70, 130) // 100
        f.side = wild.dice.choice((-1, 1))
    return None


def hit(c: Creature, number: int, person: Person, at: int) -> None:
    """Something it let fly will hurt somebody at this tick of theirs."""
    if c.fights and c.mood != Mood.LUNGE:
        if number != c.after or not c.fights.due:
            c.after, c.falls = number, person.life.falls
            c.fights.due.clear()
        c.fights.due.append(at)


def settle(wild: Wild, c: Creature, people: Mapping[int, Person]) -> None:
    """See what came of those of its blows that have landed by now."""
    f, person = c.fights, people.get(c.after)
    while f and f.due and (person is None or person.tick >= f.due[0]):
        c.lands = f.due.pop(0)
        fiends.bite(wild, c, person)


def _speed(c: Creature, f: Fighter) -> int:
    return KINDS[c.kind].speed * f.style.pace * (100 + 4 * f.build.rating) // 10_000


def _steps(pace: int, ticks: int) -> int:
    """How far that takes it."""
    return pace * ticks // TICKS


def _every(f: Fighter) -> int:
    """Ticks from one blow to the next: more for a heavy weapon, fewer for a light one."""
    return max(f.build.rank.every * 100 // f.style.pace, 2 * SWEEP)


def _windup(c: Creature, f: Fighter) -> int:
    """How long one sees it coming: a heavy weapon takes longer, and a broken arm too."""
    held = MELEE.get(f.life.held, MELEE[FISTS]).rest
    return min((f.build.rank.windup + held // 4) * (3 if c.lamed else 2) // 2, WARNING - BEAT)


def _strike(wild: Wild, c: Creature, f: Fighter, person: Person, windup: int) -> Threat:
    """One blow, told ahead as every one is. It comes from where it will be standing by then."""
    assert f.goal is not None
    at, rank = person.tick + WARNING, f.build.rank
    f.due.append(at)
    f.row -= 1
    wild.busy[c.after] = at
    weapon = MELEE.get(f.life.held, MELEE[FISTS])
    f.life.spend(mods.saved(f.life, weapon.effort * (128 + rank.force) // 128))
    worse = elites.savage(wild.dice, elites.danger(wild.ground, c.x, c.y), c.named, c.level if c.elite else 0)
    hurts, energy = harms(c) * worse // 100, fiends.energy_of(c)
    return Threat(c.number, at, *f.goal, hurts, f.life.able("defending"), SWEEP, windup, f.style.wide, fiend=True, energy=energy, keen=worse > 100,
                  share=max(rank.leads + wild.dice.randint(-elites.WAVERS, elites.WAVERS), 0) if rank.leads else 0, arm=reach(c), magic=energy != FORCE,
                  **blows.marks(f.life.held if f.life.held in MELEE else FISTS, hurts, energy, f.life)._asdict())


def _watch(wild: Wild, c: Creature, f: Fighter, person: Person, flat: float) -> None:
    """Keep an eye on their weapon, and get the breath back."""
    life, rank = person.life, f.build.rank
    if c.beats % BEATS == 0:
        f.life.stamina = min(f.life.stamina + f.life.most_stamina // 10, f.life.most_stamina)
        if f.life.stamina > f.life.most_stamina // 3:
            f.life.winded = 0
    f.guard = max(f.guard - 1, 0)
    if f.life.winded or f.drawing:
        f.guard = f.raises = f.point = 0
        return
    comes = points.closing(apart(c.x, c.y, person.body.x, person.body.y), (0, 0), points.ran(person))[1] >= points.STARTS and M < flat - reach(c) < 9 * M
    if comes and not f.wary and f.life.held in points.POINTED and f.build.rating >= WARY and wild.dice.randrange(100) < rank.guards:
        f.point = 3 * BEATS // 2
    f.wary = comes or f.wary and flat < reach(c) + M and f.point > 0
    swings = life.held in MELEE
    if life.cocked >= 0 and life.cocked != f.seen and flat < (MELEE[life.held].reach + 2 * M if swings else SHOOTS) and (swings or _shielded(f)):
        f.seen = life.cocked
        f.raises = wild.beat + rank.reacts if wild.dice.randrange(100) < rank.guards else 0
    if f.raises and wild.beat >= f.raises:
        if life.cocked >= 0 and wild.beat < f.raises + 2 * BEATS:
            f.guard = 4
        else:  # it came, or it never will
            f.guard, f.raises = max(f.guard, 4) if life.cocked < 0 else 0, 0


def _keep_off(wild: Wild, c: Creature, f: Fighter, flat: float, want: int, pace: int, face: float) -> None:
    """Between attacks: the bad ones stand there, and the better ones go round, out of reach."""
    if flat > want + 2 * M:
        _pace(wild, c, face, pace, face)
    elif f.build.rating < 3 or f.life.winded:
        c.heading = face
    elif flat < want - M // 2:
        _pace(wild, c, face + math.pi, pace * 3 // 4, face)
    elif not _pace(wild, c, face + f.side * math.pi / 2, pace // 2, face):
        f.side = -f.side


def _pace(wild: Wild, c: Creature, way: float, speed: int, face: float) -> bool:
    """A beat of walking one way and looking another. Says whether there was one that went."""
    for aside in (0.0, 0.5, -0.5, 1.1, -1.1):
        if wild.can_go(c, way + aside, M):
            c.heading = (way + aside) % math.tau
            before = c.heading
            wild.move(c, speed)
            c.heading = (face + c.heading - before) % math.tau  # over an edge of the world north is another way
            return True
    c.heading = face
    return False


def _step_in(wild: Wild, c: Creature, x: int, y: int, near: int, pace: int, ticks: int) -> tuple[int, int, int]:
    """Where it will be when it strikes, if it walks at somebody until then."""
    there = replace(c)
    for _ in range(ticks // BEAT):
        left = math.hypot(*apart(there.x, there.y, x, y)) - near
        way = way_to(there, (x, y, 0))
        if left < M // 8 or not _pace(wild, there, way, min(pace, round(left) * BEATS), way):
            break
        wild.settle(there)
    return there.x, there.y, there.z


def _from_afar(wild: Wild, c: Creature, f: Fighter, person: Person, flat: float, pace: int, face: float) -> None:
    """Keep away from them, and let something fly now and then."""
    if f.drawing:
        if flat >= NEAR or not _pace(wild, c, face + math.pi, pace * 2 // 3, face):  # it gives way as it draws
            c.heading = face
        f.drawing += 1
        if f.drawing * BEAT >= _every(f) * 2 // 3:
            f.drawing, f.rest = 0, max(_every(f) // 3 // BEAT, 1)
            _loose(wild, c, f, person)
        return
    if not f.rest and flat < SHOOTS and flat > 2 * M and not f.life.winded and fiends.clear(wild, c, person.body):
        f.drawing = 1
        return
    if flat < NEAR:
        _pace(wild, c, face + math.pi, pace * 3 // 4, face)
    elif flat > FAR:
        _pace(wild, c, face, pace, face)
    elif not _pace(wild, c, face + f.side * math.pi / 2, pace // 3, face):
        f.side = -f.side


def _loose(wild: Wild, c: Creature, f: Fighter, person: Person) -> None:
    """An arrow, or whatever a staff has in it, at where they will be, as well as it can tell."""
    rank, body, trod = f.build.rank, person.body, person.life.trod
    arrow = f.life.held == ARROW_KIND
    hand = c.z + c.size * 4 // 5
    east, north = apart(c.x, c.y, body.x, body.y)
    dx, dy, far = float(east), float(north), math.hypot(east, north)
    ticks = far / (SPEED * (QUICK if arrow else 1))
    if len(trod) >= 4:
        ran = apart(trod[0], trod[1], *trod[-2:])
        over = (len(trod) // 2 - 1) * 8
        if math.hypot(*ran) * 64 < FASTEST * over:
            dx, dy = (at + part * ticks * rank.leads / (over * 100) for at, part in zip((dx, dy), ran, strict=True))
    astray = SPREAD * (len(RANKS) + 1 - f.build.rating) / len(RANKS) / 1000
    up = body.z + M - hand + (drops(rank.force, round(ticks * 2)) if arrow else 0)
    way = [part + wild.dice.uniform(-astray, astray) * far for part in (dx, dy, up)]
    long = max(math.hypot(*way), 1.0)
    look: Way = (round(way[0] / long * LOOK), round(way[1] / long * LOOK), round(way[2] / long * LOOK))
    f.life.spend(POINT + rank.force * POINT // 128)
    wild.launch(Cast(c.x, c.y, hand, look, rank.force, harms(c), min(max(round(long), M), RANGE * SPEED), (), f.life.held), -c.number)
