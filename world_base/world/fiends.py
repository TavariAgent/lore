"""What comes out at night, what swims in deep water, and what stands guard over the dead.

These hunt people and nothing else. Each `Kind` with a `manner` lives here: it walks, flies, swims, or guards. They all strike the same way, with a
`Threat` told a second ahead (combat.py), so every counter and shield works on them.

- **Skeletons** fence, with weapons and armour of their own, and are as good at it as the place is hard: see duelists.py. A blade slips between bones. Whatever bursts does not.
- **Ghouls** are fast and drink what they draw: part of the harm they do heals them. Fire is what they fear.
- **Bats** come in flocks and in all sizes. They circle, swoop, and are off again.
- The **shark** is met where the water is deep, by whoever swims there.
- A **guardian** has stepped out of a mythic piece (wards.py) and stands by what its owner dropped. It looks round slowly, sees only what is before it
  and not behind a wall, and goes to look when something burns nearby.

The **poles** are another matter (terrain.py). Nothing common lives there. Every patch of ice has one with a name on it, by day as well, of level 250 where
the ice begins and 1,000 at the pole itself. Who that is follows from the hash of the place, so it is the same for everyone, and nothing is written down but
who was beaten. After three days another has moved in.

By day the first three are nowhere. They come up out of sight of whoever they are for, never near a light, and stronger ones where the land is hard (elites.danger).
How many there are is counted in nights.py: a couple at first, and more every night that nobody fells them.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import TYPE_CHECKING, Final

import numpy as np

from . import blows, duelists, elites, heavens, nights, wards
from .blows import BOLT
from .combat import WARNING, Threat
from .creatures import BEATS, KINDS, SEEN, TURNS, Creature, Kind, Mauled, Mood, Prize, Wild, far_from, way_to, heft
from .elites import BOSS, ELITE, Elite
from .energy import COLD, FORCE, HEAT
from .noise import lattice
from .planet import apart, home
from .ring import QUAD_BITS, STEPS_PER_M
from .terrain import FROZEN, ICE, from_the_pole

if TYPE_CHECKING:
    from .body import Body
    from .confirm import Person
    from .ground import Ground
    from .works import Work

M: Final = STEPS_PER_M
SHARK, GUARD, BAT, GHOUL, SKELETON, SPRITE = (next(i for i, kind in enumerate(KINDS) if kind.name == name) for name in ("Shark", "Guardian", "Bat", "Ghoul", "Skeleton", "Sprite"))
DARK: Final = -0.04  # how high the sun is at most, for them to be about
LED, LEADS = 0.05, 0.03  # how likely one with a name comes in place of a pack, and by how much more for each night that pack was left alone
ONE_BOSS: Final = 0.3  # of those
ONE_SHARK: Final = 1 / 200  # that one comes in a second, to a swimmer
APART: Final = 1500 * M  # there is no second elite of a kind this near
MOST_ELITES: Final = 400
PATCH: Final = 96 * M  # of ice, for one of them
MOVES_IN: Final = 6 * heavens.DAY  # beats until the next does
POLAR: Final = (250, 1000)  # their levels, from the edge of the ice to the pole
_DWELLS: Final = 1 << 44  # their numbers are above this, and those of all others below
LIGHT: Final = 24 * M  # this near something that burns, none comes up
HEARS: Final = 45 * M  # a guardian, something that bursts
CHASES: Final = 22 * M  # how far one goes from what it guards
WAKENS: Final = 60 * M  # and how near somebody has to come for it to be there at all
STAYS: Final = 20 * 60 * BEATS  # beats that one an admin asked for stays by day
SIZES: Final = {BAT: (4 * M, 5 * M), GHOUL: (34 * M // 10, 4 * M), SPRITE: (3 * M, 4 * M)}  # of the large ones
ENERGIES: Final = (HEAT, COLD, FORCE, FORCE, HEAT, COLD)  # what a guardian strikes with, by its kind of spirit


def dark(wild: Wild, x: int, y: int) -> bool:
    return heavens.sun(wild.age, x, y)[2] < DARK


# How they come and go.


def make(wild: Wild, kind: int, x: int, y: int, z: int, size: int = 0, pack: int = 0) -> Creature:
    """One of the many: as strong as the place it is met in."""
    c, own = wild.add(kind, x, y, z, size, pack), KINDS[kind]
    hard = elites.danger(wild.ground, x, y)
    c.most = c.health = own.health * c.size // own.size * (100 + 12 * hard) // 100
    c.kin = _kin(wild, x, y, kind)
    c.harm = 100 * (own.size + c.size) // (2 * own.size) * (100 + 5 * hard) // 100
    if kind == SKELETON:
        duelists.common(wild, c, hard)
    return c


def _kin(wild: Wild, x: int, y: int, kind: int = 0) -> int:
    """Whose it is: of the embers mostly where it is hot, of the frost where it is cold, and seldom of either anywhere else."""
    words, luck = wild.ground.biome(x, y).split(), wild.dice.randrange(100)
    if kind == SPRITE:
        return (0, 3, 4, 5)[luck % 4]
    embers, frost = (55, 2) if "Desert" in words else (2, 55) if {"Tundra", "Mountains", "Giant", "Polar", "Winter"} & set(words) else (7, 7)
    return 1 if luck < embers else 2 if luck < embers + frost else 0


def name(wild: Wild, kind: int, x: int, y: int, z: int, rank: int, level: int = 0) -> Elite:
    """Write down a new one with a name."""
    low, high = _sizes(kind, rank)
    level = level or wild.dice.randint(*elites.fair(wild.ground, x, y)) + 6 * (rank == BOSS)
    one = Elite(wild.dice.getrandbits(40) + 1, kind, wild.dice.getrandbits(16), rank, level, wild.dice.randint(low, high), x, y, z, kin=_kin(wild, x, y, kind))
    wild.elites[one.number] = one
    wild.marked.add(one.number)
    return one


def wake(wild: Wild, one: Elite) -> Creature:
    """It is there again, and has forgotten its wounds."""
    c = wild.add(one.kind, one.x, one.y, one.z, one.size)
    c.elite, c.named, c.kin = one.number, one.named, one.kin
    _grow(c, one)
    c.health = c.most
    return c


def _grow(c: Creature, one: Elite) -> None:
    health, harm = elites.stronger(one.level, one.rank)
    if one.kind == SKELETON:  # what it does goes by its skills and its weapon
        duelists.arm(c, duelists.named(one.named, one.level))
        harm = 100
    for each in elites.traits(one.named, one.level):
        health, harm = health * each.health // 100, harm * each.harm // 100
    c.level, c.most, c.harm = one.level, KINDS[one.kind].health * health // 100, harm


def asleep(wild: Wild, c: Creature) -> None:
    """Nobody is near, or it is day. One with a name is written down where it was."""
    wild.dwellers.pop(c.elite, None)
    one = wild.elites.get(c.elite)
    if one is not None:
        one.x, one.y, one.z = c.x, c.y, c.z
        wild.marked.add(one.number)


def order_elite(wild: Wild, body: Body, kind: int, level: int, boss: bool) -> None:
    """What an admin asks for: one with a name, a few metres ahead. At once, and to stay."""
    x, y, _ = home(body.x + 9 * M, body.y + 9 * M)
    floor = wild.under(x, y, body.z + M)
    z = {"flies": floor + 4 * M, "swims": max(wild.ground.water(x, y) - 3 * M, floor + M)}.get(KINDS[kind].manner, floor)
    if len(wild.elites) < MOST_ELITES and KINDS[kind].manner and kind != GUARD:
        wake(wild, name(wild, kind, x, y, z, BOSS if boss else ELITE, level)).until = wild.beat + STAYS


def order_duel(wild: Wild, body: Body, style: int, rating: int) -> str:
    """And one to practise on: of a class and as good as asked, or for `style` below nothing, whoever lies nearest, with what is on them. Says what is wrong, if something is."""
    if style < 0:
        near = [work for work in wild.ground.works.near(body.x, body.y, 12 * M) if work.look]
        found = [build for work in sorted(near, key=lambda work: _flat(body, work.x, work.y)) for build in (duelists.fallen(work),) if build]
        if not found:
            return "Nobody lies near with a weapon or armour on them."
        build = found[0]
    else:
        build = duelists.built(style, rating, wild.dice.getrandbits(16))
    x, y, _ = home(body.x, body.y + 8 * M)
    c = wild.add(SKELETON, x, y, wild.under(x, y, body.z + M))
    duelists.ready(c, build)
    c.until = wild.beat + STAYS
    return ""


def beaten(wild: Wild, c: Creature) -> None:
    if c.body:
        wild.freed.append(c.body)
    if c.comes and not any(each.comes == c.comes and each.mood != Mood.DOWN for each in wild.creatures.values()):
        nights_over(wild, c.comes)
    if c.kin > 2:
        wild.fumes.append((c.x, c.y, c.z + c.size // 2, c.kin))
    one = wild.elites.pop(c.elite, None)
    if one is not None:
        wild.marked.add(one.number)
    one = one or wild.dwellers.pop(c.elite, None)
    if one is not None:
        if one.number >= _DWELLS:
            wild.quiet.add(one.number)
            wild.hushed = True
        wild.left.append(Prize(one, c.x, c.y, wild.under(c.x, c.y, c.z), c.by))


def guard(wild: Wild, work: Work, spirit: int, level: int) -> None:
    """A spirit steps out and stands by a body."""
    c = wild.add(GUARD, work.x, work.y + 3 * M // 2, work.z)
    c.post, c.owner, c.body, c.named, c.level = (work.x, work.y, work.z), work.owner, work.number, 1 + spirit * 4 + min(level // 12, 3), level
    c.most = c.health = KINDS[GUARD].health * (100 + 4 * level) // 100
    c.harm = 100 + 2 * level


def _step_out(wild: Wild, body: Body, people: Mapping[int, Person]) -> None:
    """Those who guard a body are there when somebody comes near it, and only then."""
    warded = [work for work in wild.ground.works.near(body.x, body.y, WAKENS) if work.ward]
    out = {c.body for c in wild.creatures.values() if c.body} if warded else set[int]()
    for work in warded:
        if work.number not in out and (found := wards.guardian(work, wild.age)) and not _back(work, people):
            guard(wild, work, *found)


def _back(work: Work, people: Mapping[int, Person]) -> bool:
    """Is its owner there?"""
    return any(person.mark == work.owner and not person.life.down and _flat(person.body, work.x, work.y) < 6 * M for person in people.values())


def gather(wild: Wild, person: Person, people: Mapping[int, Person]) -> None:
    """Once a second for everyone: does something come for them?"""
    body, ground, dice = person.body, wild.ground, wild.dice
    level = ground.height(body.x, body.y)
    _step_out(wild, body, people)
    polar = ground.cold(body.x, body.y) >= FROZEN
    awake = {c.elite for c in wild.creatures.values()} if polar or wild.elites else set[int]()
    for one in wild.elites.values():
        if one.number not in awake and _flat(body, one.x, one.y) < SEEN - 20 * M and (not KINDS[one.kind].nightly or polar or dark(wild, one.x, one.y)):
            wake(wild, one)
    if polar:
        _meet_dwellers(wild, body, awake)
        return
    if wild.spares(body.x, body.y):
        return  # nothing new, this near a start
    if ground.water(body.x, body.y) > level + 5 * M and not body.z > ground.water(body.x, body.y) + 2 * M:
        if dice.random() < ONE_SHARK and _alone(wild, SHARK, body.x, body.y):
            spot = _around(wild, body, 40, 70)
            if ground.water(*spot) > ground.height(*spot) + 5 * M:
                wake(wild, name(wild, SHARK, *spot, ground.water(*spot) - 4 * M, BOSS))
        return
    if abs(body.z - level) > 40 * M or body.z < level - 3 * M or not dark(wild, body.x, body.y):
        return
    _come_out(wild, person)


def _come_out(wild: Wild, person: Person) -> None:
    """Of the packs that are out there tonight, does one find them now?"""
    body, ground, dice = person.body, wild.ground, wild.dice
    hard, host = elites.danger(ground, body.x, body.y), host_at(wild, body.x, body.y)
    night, part = heavens.nights(wild.age, body.x, body.y)
    if host.night != night:
        heard = host.dusk(ground, night, hard)
        wild.counted.add(host.square)
        wild.words += [(person.number, heard)] * bool(heard)
    near = {c.comes for c in wild.others(body.x, body.y) if c.comes and far_from(body, c) < SEEN}
    if len(near) >= nights.AT_ONCE + hard // 6:
        return
    out = {c.comes for c in wild.creatures.values() if c.comes}
    for number, since in host.packs.items():
        which, pack = (*host.square, number), host.pack(ground, number, hard)
        if which in out or part < pack.at or wild.rested.get(which, 0) > wild.beat:
            continue
        x, y = _around(wild, body, 34, 75)
        floor, flies = ground.height(x, y), KINDS[pack.kind].manner == "flies"
        if floor <= ground.water(x, y) + M // 4 or abs(floor - body.z) > 40 * M or ground.broken(x, y) or lit_up(wild, x, y) or wild.spares(x, y):
            return
        wild.rested[which] = wild.beat + nights.AGAIN
        if dice.random() < LED + LEADS * (night - since) and _alone(wild, pack.kind, x, y):
            rank = BOSS if dice.random() < ONE_BOSS and pack.kind in SIZES else ELITE
            wake(wild, name(wild, pack.kind, x, y, floor + 3 * M * flies, rank))
            nights_over(wild, which)
            return
        together = wild.born + 1
        for _ in range(pack.many):
            size = round(M * dice.choice((0.45, 0.6, 0.6, 0.8, 1.1, 1.5))) if pack.kind == BAT else KINDS[pack.kind].size * dice.randint(92, 108) // 100
            make(wild, pack.kind, x + dice.randint(-2 * M, 2 * M), y + dice.randint(-2 * M, 2 * M), floor + 4 * M * flies, size, together).comes = which
        return


def host_at(wild: Wild, x: int, y: int) -> nights.Host:
    square = nights.square_of(x, y)
    return wild.hosts.setdefault(square, nights.Host(square))


def nights_over(wild: Wild, which: tuple[int, int, int]) -> None:
    """That pack is no more."""
    host = wild.hosts.get(which[:2])
    if host is not None and host.packs.pop(which[2], None) is not None:
        wild.counted.add(host.square)


def level_at(x: int, y: int) -> int:
    """How strong those at a pole are here."""
    far = from_the_pole(x >> QUAD_BITS, y >> QUAD_BITS)
    return POLAR[1] - (POLAR[1] - POLAR[0]) * min(ICE if far is None else far, ICE) // ICE


def dweller(ground: Ground, i: int, j: int, turn: int) -> Elite | None:
    """Who lives on a patch of ice, by its place in the grid. The same for everyone who asks, until `turn` goes up by one."""
    luck = int(lattice(ground.seed ^ turn * 0x9E3779B1, 140, np.array([i]), np.array([j]))[0])
    x, y, _ = home(i * PATCH + 8 * M + (luck & 0xFFFF) * (PATCH - 16 * M) // 65536, j * PATCH + 8 * M + (luck >> 16 & 0xFFFF) * (PATCH - 16 * M) // 65536)
    if ground.cold(x, y) < FROZEN or ground.ashen(x, y):  # the volcano belongs to what comes out of it
        return None
    kind, boss = (SKELETON, SKELETON, GHOUL, GHOUL, BAT, SPRITE, SPRITE)[(luck >> 32 & 0xFF) % 7], luck >> 40 & 15 == 0
    rank = BOSS if boss and kind in SIZES else ELITE
    low, high = _sizes(kind, rank)
    return Elite(_DWELLS | luck >> 20, kind, luck >> 44 & 0xFFFF, rank, level_at(x, y) + (luck >> 60) * 3, low + (luck >> 34 & 0xFF) * (high - low) // 255, x, y,
                 ground.top(x, y) + 3 * M * (KINDS[kind].manner == "flies"), kin=(0, 3, 4, 5)[luck >> 56 & 3] if kind == SPRITE else 2 if luck >> 56 & 3 else 0)


def _sizes(kind: int, rank: int) -> tuple[int, int]:
    return SIZES.get(kind, (KINDS[kind].size, KINDS[kind].size * 5 // 4)) if rank == BOSS else (KINDS[kind].size * 5 // 4, KINDS[kind].size * 3 // 2)


def _meet_dwellers(wild: Wild, body: Body, awake: set[int]) -> None:
    """At a pole nothing comes. It is there already."""
    reach, turn = SEEN - 20 * M, wild.age // MOVES_IN
    for i in range((body.x - reach) // PATCH, (body.x + reach) // PATCH + 1):
        for j in range((body.y - reach) // PATCH, (body.y + reach) // PATCH + 1):
            one = dweller(wild.ground, i, j, turn)
            if one is None or one.number in awake or one.number in wild.quiet or one.number in wild.elites or _flat(body, one.x, one.y) > reach:
                continue
            if abs(one.z - body.z) < SEEN and not lit_up(wild, one.x, one.y) and not wild.spares(one.x, one.y):
                wild.dwellers[one.number] = one
                wake(wild, one)


def _around(wild: Wild, body: Body, least: int, most: int) -> tuple[int, int]:
    turn, far = wild.dice.random() * math.tau, wild.dice.randint(least * M, most * M)
    x, y, _ = home(body.x + round(math.sin(turn) * far), body.y + round(math.cos(turn) * far))
    return x, y


def _alone(wild: Wild, kind: int, x: int, y: int) -> bool:
    return len(wild.elites) < MOST_ELITES and not any(one.kind == kind and math.hypot(*apart(x, y, one.x, one.y)) < APART for one in wild.elites.values())


def lit_up(wild: Wild, x: int, y: int) -> bool:
    """Does something burn near? Then nothing comes up here."""
    return any(work.glow for work in wild.ground.works.near(x, y, LIGHT))


# What they do.


def live(wild: Wild, c: Creature, people: Mapping[int, Person]) -> tuple[int, Threat] | None:
    """A beat of one of them."""
    kind = KINDS[c.kind]
    if kind.nightly and wild.beat > c.until and (wild.beat + c.number) % BEATS == 0 and not dark(wild, c.x, c.y) and wild.ground.cold(c.x, c.y) < FROZEN:
        wild.call_off(c)
        asleep(wild, c)
        del wild.creatures[c.number]  # the first light, and it is not there any more
        return None
    if kind.manner in ("walks", "guards"):
        wild.settle(c)
    if c.mood == Mood.LUNGE and c.fights and c.after:
        return duelists.follow(wild, c, people)
    if c.fights and c.fights.due:
        duelists.settle(wild, c, people)
    if c.mood == Mood.LUNGE and not c.after:
        if c.beats > kind.windup // 4:
            _tear(wild, c, kind)
        return None
    if c.mood == Mood.LUNGE:
        if wild.land(c, people):
            bite(wild, c, people.get(c.after))
        return None
    if kind.manner == "guards" and not _still_needed(wild, c, people):
        wild.call_off(c)
        del wild.creatures[c.number]
        return None
    if c.mood == Mood.SPENT and c.beats < kind.rests:
        if kind.manner == "flies":
            _fly(wild, c, c.x + round(math.sin(c.heading) * 8 * M), c.y + round(math.cos(c.heading) * 8 * M), c.z + 3 * M, kind.speed)
        return None
    seen = [(far_from(person.body, c), number, person) for number, person in wild.folk(c.x, c.y, people) if _may(wild, c, kind, person)]
    far, number, person = min(seen, key=lambda each: each[0], default=(math.inf, 0, None))
    if c.foe or wild.abed:
        other = _other(wild, c, kind, far)
        if other is not None:
            _go_for(wild, c, kind, *other)
            return None
    sees = kind.wary * (3 if c.elite else 2) // (4 if number in wild.hidden and c.mood != Mood.HUNT else 2)
    if person is None or far > (sees if c.mood == Mood.HUNT else wild.notices(sees, number)):
        c.feel(Mood.GRAZE)
        _idle(wild, c, kind)
        return None
    c.feel(Mood.HUNT)
    if c.fights:
        return duelists.live(wild, c, number, person)
    body = person.body
    flat = _flat(body, c.x, c.y)
    flies = kind.manner == "flies"
    high = 7 * M if kind.stuns else 3 * M if flies else 7 * M // 2  # well within what combat.py lets it aim at, or it would only ever miss
    turn = (not flies or c.beats > BEATS) and people[number].tick + WARNING >= wild.busy.get(number, -TURNS) + TURNS
    if turn and flat < kind.close + (c.size - kind.size) // 2 and abs(body.z - c.z) < high:
        c.heading = way_to(c, body)
        c.feel(Mood.LUNGE)
        c.after, c.lands, c.falls = number, person.tick + WARNING, person.life.falls
        wild.busy[number] = c.lands
        one = wild.elites.get(c.elite) or wild.dwellers.get(c.elite)
        worse = elites.savage(wild.dice, elites.danger(wild.ground, c.x, c.y), c.named, c.level if c.elite else 0)
        hurts = kind.damage * c.harm // 100 * worse // 100
        energy = energy_of(c)
        return number, Threat(c.number, c.lands, c.x, c.y, c.z, hurts, kind.defence + c.level, kind.leap, kind.windup,
                              kind.wide + max(c.size - kind.size, 0) // 3, fiend=True, energy=energy, **blows.marks(kind.hit, hurts, energy)._asdict(),
                              keen=worse > 100, stuns=kind.stuns, share=elites.leads(wild.dice, one.rank if one else 0),
                              weighs=0 if kind.stuns else heft(c), magic=_is_magic(c, energy))
    if flies and turn and not kind.stuns:  # down to them first, into a ravine too
        _fly(wild, c, body.x, body.y, body.z + 3 * M // 2, kind.speed)
    elif flies:  # round and round over them, until it is its turn
        round_, far = way_to(c, body) + math.pi + (0.2 if kind.stuns else 0.5), (11 if kind.stuns else 5) * M
        _fly(wild, c, body.x + round(math.sin(round_) * far), body.y + round(math.cos(round_) * far), body.z + 5 * M // 2 + c.number % 3 * M // 2, kind.speed)
    elif kind.manner == "swims":
        _swim(wild, c, body.x, body.y, body.z - M // 2, kind.speed)
    elif flat > kind.close * 3 // 4:
        _walk(wild, c, way_to(c, body), kind.speed)
    else:
        c.heading = way_to(c, body)
    return None


def energy_of(c: Creature) -> int:
    """What its blows hurt with."""
    return ENERGIES[(c.named - 1) // 4] if c.kind == GUARD else HEAT if c.kin in (1, 5) else COLD if c.kin == 2 else KINDS[c.kind].energy


def _is_magic(c: Creature, energy: int) -> bool:
    """A bolt is, and so is whatever a spirit lent to claws or a blade. What is hot by nature is only hot."""
    return KINDS[c.kind].hit == BOLT or energy not in (FORCE, KINDS[c.kind].energy)


def _other(wild: Wild, c: Creature, kind: Kind, far: float) -> tuple[int, Body | Creature] | None:
    """Is there something it would sooner go for than whoever is awake: what just bit it, or somebody asleep? By number, a sleeper's below nothing."""
    if kind.manner not in ("walks", "flies"):
        return None
    foe = wild.creatures.get(c.foe)
    if foe is None or foe.mood == Mood.DOWN or far_from(foe, c) > 12 * M:
        c.foe = 0
    elif far > kind.close + 3 * M:
        return foe.number, foe
    near, number, person = min(((far_from(person.body, c), number, person) for number, person in wild.abed.items()), key=lambda each: each[0], default=(math.inf, 0, None))
    if person is None or near > min(kind.wary // (3 if number in wild.hidden else 1), far * 0.7) or abs(person.body.z - c.z) > 12 * M:
        return None
    return -number, person.body


def _go_for(wild: Wild, c: Creature, kind: Kind, number: int, prey: Body | Creature) -> None:
    flat = math.hypot(*apart(c.x, c.y, prey.x, prey.y))
    c.heading = way_to(c, prey)
    if flat < 2 * M + c.size // 2 + (3 * M if kind.manner == "flies" else 0) and abs(prey.z - c.z) < 7 * M // 2 and clear(wild, c, prey):
        c.feel(Mood.LUNGE)
        c.after, c.prey = 0, number
        return
    c.feel(Mood.HUNT)
    if kind.manner == "flies":
        _fly(wild, c, prey.x, prey.y, prey.z + 3 * M // 2, kind.speed)
    else:
        _walk(wild, c, c.heading, kind.speed)


def _tear(wild: Wild, c: Creature, kind: Kind) -> None:
    """It has struck at something that no player's clock is in, so what comes of it is settled here."""
    c.feel(Mood.SPENT)
    prey = wild.creatures.get(c.prey) if c.prey > 0 else None
    body = wild.abed[-c.prey].body if -c.prey in wild.abed else prey
    if body is None or far_from(body, c) > 7 * M:
        return
    damage, energy = duelists.harms(c) if c.fights else kind.damage * c.harm // 100, energy_of(c)
    c.health = min(c.health + damage * kind.drinks // 100, c.most)
    if kind.stuns:
        wild.sparks.append((body.x, body.y, body.z + M))
    if prey is not None:
        wild.hurt(prey.number, damage, biter=c.number, energy=energy)
    else:
        wild.mauled.append(Mauled(-c.prey, c.number, damage, energy))


def clear(wild: Wild, c: Creature, prey: Body | Creature) -> bool:
    """With nothing in between?"""
    dx, dy = apart(c.x, c.y, prey.x, prey.y)
    return not any(wild.ground.solid(c.x + dx * part // 16, c.y + dy * part // 16, c.z + M + (prey.z - c.z) * part // 16) for part in range(1, 16))


def _may(wild: Wild, c: Creature, kind: Kind, person: Person) -> bool:
    """Would it go for them?"""
    body, life = person.body, person.life
    if life.down or person.tick < life.unseen or life.safe and person.admin:
        return False
    if kind.manner == "swims":
        water = wild.ground.water(body.x, body.y)
        return not life.riding and body.z < water - M // 2 and wild.ground.height(body.x, body.y) < water - 2 * M
    if kind.manner == "guards":
        assert c.post is not None
        return person.mark != c.owner and _flat(body, *c.post[:2]) < CHASES and _sees(wild, c, body)
    if wild.leaves(c, person.number):
        return False
    return abs(body.z - c.z) < 12 * M


def bite(wild: Wild, c: Creature, person: Person | None) -> None:
    """Its blow has landed, one way or another."""
    if person is None or person.life.hurt != c.lands:
        return
    kind = KINDS[c.kind]
    c.health = min(c.health + kind.damage * c.harm // 100 * kind.drinks // 100, c.most)
    if person.life.falls > c.falls:
        one = wild.elites.get(c.elite) or wild.dwellers.pop(c.elite, None)
        if one is not None:  # and it remembers
            wild.elites[one.number] = one
            one.falls, one.level = one.falls + 1, one.level + 1
            _grow(c, one)
            wild.marked.add(one.number)
            wild.slain.append((c.after, one))


def _idle(wild: Wild, c: Creature, kind: Kind) -> None:
    dice = wild.dice
    if kind.manner == "guards":
        _watch(wild, c)
        return
    if c.beats % 40 == 0:
        c.heading = (c.heading + dice.uniform(-1.6, 1.6)) % math.tau
    x, y = c.x + round(math.sin(c.heading) * 6 * M), c.y + round(math.cos(c.heading) * 6 * M)
    if kind.manner == "flies":
        c.heading = (c.heading + 0.05) % math.tau
        _fly(wild, c, x, y, wild.ground.top(c.x, c.y) + (4 + c.number % 3) * M, kind.speed // 2)
    elif kind.manner == "swims":
        _swim(wild, c, x, y, wild.ground.water(c.x, c.y) - 3 * M, kind.speed // 4)
    elif c.beats % 40 < 24:
        _walk(wild, c, c.heading, kind.speed // 3)


def _walk(wild: Wild, c: Creature, toward: float, speed: int) -> None:
    for way in (0.0, 0.5, -0.5, 1.1, -1.1, 1.8, -1.8):
        if wild.can_go(c, toward + way, M):
            c.heading = (toward + way) % math.tau
            wild.move(c, speed)
            return


def _step(c: Creature, x: int, y: int, speed: int) -> tuple[int, int, float]:
    """Where a beat of going there takes it, and which way that is."""
    way = way_to(c, (x, y, 0))
    far = min(speed // (BEATS * (2 if c.slow else 1)), round(math.hypot(*apart(c.x, c.y, x, y))))
    return c.x + round(math.sin(way) * far), c.y + round(math.cos(way) * far), way


def _go(c: Creature, x: int, y: int, way: float) -> None:
    c.x, c.y, turn = home(x, y)
    c.heading = (way - turn * math.pi / 2) % math.tau


def _fly(wild: Wild, c: Creature, x: int, y: int, z: int, speed: int) -> None:
    nx, ny, way = _step(c, x, y, speed)
    ground = wild.ground
    low = ground.top(nx, ny) + 3 * M // 2
    if ground.works.all and ground.solid(nx, ny, max(c.z, low)):  # over what people have built, not through it
        z, nx, ny = c.z + 4 * M, c.x, c.y
    rise = M // 3
    c.z = max(c.z + max(-rise, min(z - c.z, rise)), low)
    _go(c, nx, ny, way)


def _swim(wild: Wild, c: Creature, x: int, y: int, z: int, speed: int) -> None:
    ground = wild.ground
    nx, ny, way = _step(c, x, y, speed)
    water, floor = ground.water(nx, ny), ground.height(nx, ny)
    if water - floor < c.size * 2 // 3 + M:  # too shallow for it
        c.heading = (c.heading + 2.0) % math.tau
        return
    rise = M // 4
    c.z = min(max(c.z + max(-rise, min(z - c.z, rise)), floor + M // 3), water - c.size // 4)
    _go(c, nx, ny, way)


def _flat(body: Body, x: int, y: int) -> float:
    return math.hypot(*apart(body.x, body.y, x, y))


# Guardians.


def _still_needed(wild: Wild, c: Creature, people: Mapping[int, Person]) -> bool:
    """Until its owner is back, or there is nothing left to guard, or it is bones."""
    if (wild.beat + c.number) % 8:
        return True
    work = wild.ground.works.all.get(c.body)
    if work is None or wards.guardian(work, wild.age) is None or _back(work, people):
        return False
    c.post = work.x, work.y, work.z  # somebody may have moved the body: where it goes, its guardian goes
    return True


def _sees(wild: Wild, c: Creature, body: Body) -> bool:
    """Before its eyes, with nothing between. Whoever comes from behind can get within two metres."""
    dx, dy = apart(c.x, c.y, body.x, body.y)
    far = math.hypot(dx, dy)
    if far < 2 * M:
        return True
    if (dx * math.sin(c.heading) + dy * math.cos(c.heading)) < far * (0.35 if c.mood == Mood.GRAZE else -0.2):
        return False
    return not any(wild.ground.solid(c.x + dx * part // 8, c.y + dy * part // 8, c.z + M + (body.z - c.z) * part // 8) for part in range(1, 8))


def _watch(wild: Wild, c: Creature) -> None:
    """Look round slowly, by its post. Or go some way toward whatever it heard."""
    assert c.post is not None
    for x, y in wild.noises:
        if math.hypot(*apart(c.post[0], c.post[1], x, y)) < HEARS:
            c.heard, c.beats = (x, y), 0
    if c.heard is not None and c.beats < 7 * BEATS:
        way = way_to(c, (*c.heard, 0))
        away = math.hypot(*apart(c.x, c.y, *c.post[:2]))
        if away < 9 * M and math.hypot(*apart(c.x, c.y, *c.heard)) > 3 * M:
            _walk(wild, c, way, 3 * M)
        else:
            c.heading = way
        return
    c.heard = None
    if math.hypot(*apart(c.x, c.y, *c.post[:2])) > 5 * M // 2:
        _walk(wild, c, way_to(c, c.post), 4 * M)
        return
    c.heading = (c.heading + math.tau / (14 * BEATS)) % math.tau
