"""Whatever means nobody any harm: deer, the wolves that keep the night away, and wardens, who do so for a living.

- **Earthborn deer** live wherever there is land. They run from people and from slimes, and are meat, bone and hide.
- **Frost deer** and **spectral deer** walk the ice of the poles, and **infernal deer** the slopes of the volcano, and seldom the ice. Their hides have something in
  them: worked into a piece as it is made, they make it far likelier to come out magical, and what is in it then is of their kind (gems.py). Thrown at one, they draw the same (mods.py).
- **Sheep** graze in small flocks where there is grass, and let people come up to them until somebody strikes one. Whoever has a blade can shear them, and the wool grows again.
- **Wolves** go about in packs. They let people be, and come to have a look at them. Whatever hunts people, they hunt. Whoever strikes one has its whole pack to deal with, for a while.
- **Wardens** are people. They come by night in twos and threes to where too many things are about (nights.py), go from one to the next, and stay near whoever is there in between.
  They have weapons and armour like the skeletons that fence, and are drawn as people are. Nothing a player does hurts them.

All the animals have a level, fair for the place they are met in (elites.fair), and are the tougher for it. None is written down: they come and go.

What is to come: any of them may be tamed, and then belongs to somebody. That will want a number and an owner of its own in the save, as a wagon has.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import TYPE_CHECKING, Final

from . import blows, duelists, elites, fiends
from .combat import WARNING, Threat
from .creatures import BEATS, KINDS, SEEN, TURNS, Creature, Mood, Wild, far_from, way_to, heft
from .energy import FORCE
from .planet import apart, home
from .ring import STEPS_PER_M
from .terrain import FROZEN

if TYPE_CHECKING:
    from .body import Body
    from .confirm import Person

M: Final = STEPS_PER_M
DEER, WOLF, WARDEN, SHEEP = (next(i for i, kind in enumerate(KINDS) if kind.name == name) for name in ("Deer", "Wolf", "Warden", "Sheep"))
EARTHBORN, INFERNAL, FROST, SPECTRAL = 0, 1, 2, 6  # kins of deer: the first three are those of everything else, see creatures.KIN
CALLED: Final = {EARTHBORN: "Earthborn Deer", INFERNAL: "Infernal Deer", FROST: "Frost Deer", SPECTRAL: "Spectral Deer"}
ROOM: Final = 4  # deer near one player, before no more come
OFTEN: Final = 0.04  # that some do in a second, while there is room
PASTURES: Final = "Grassland", "Savanna"  # and their mountains and ravines
FLOCK: Final = (3, 6)
GROWS: Final = 600 * BEATS  # until a shorn sheep has its wool again
REACH: Final = 9 * M // 2  # from how far it can be shorn, which allows for what the way to the server takes
PACKS: Final = {"Forest": 0.016, "Tundra": 0.016, "Mountains": 0.016, "Giant": 0.016, "Snow": 0.016, "Jungle": 0.010}  # the same for wolves, by what the land is called
ELSEWHERE: Final = 0.005
SMELLS: Final = 32 * M  # a wolf, what hunts people
SORE: Final = 20 * BEATS  # and so long it minds being struck
VISITS: Final = 26 * M  # it comes to see who that is
SITS: Final = 7 * M
PACK: Final = (3, 15)  # wolves in one. Smaller ones are more common
SPREAD: Final = {DEER: 4 * M, WOLF: 14 * M, WARDEN: 3 * M, SHEEP: 6 * M}  # how far apart they come, each way


def named(kind: int, kin: int) -> str:
    return CALLED[kin] if kind == DEER else KINDS[kind].name


def hostile(c: Creature) -> bool:
    """Does it hunt people? What stands guard over somebody's things does not count, for it goes for nobody who leaves those alone."""
    kind = KINDS[c.kind]
    return c.mood != Mood.DOWN and (kind.hunts or kind.manner in ("walks", "flies", "swims"))


CALL: Final = 4  # as often again do wolves come where the nights are crowded
WALK: Final = 0.012  # that wardens do, in a second of such a night
HEARS: Final = 80 * M  # a warden, what hunts people
ARMS: Final = (0, 1, 6)  # what they carry, by the classes in duelists.py: a sword and a shield, a greatsword or a hammer


# How they come.


def make(wild: Wild, kind: int, x: int, y: int, z: int, pack: int = 0, kin: int = 0) -> Creature:
    if kind == WARDEN:
        c = wild.add(kind, x, y, z, KINDS[kind].size * wild.dice.randint(96, 104) // 100, pack)
        rating = min(max(duelists.fits(2 * elites.danger(wild.ground, x, y)) + 3, 5), len(duelists.RANKS) - 1)
        duelists.ready(c, duelists.built(wild.dice.choice(ARMS), rating, wild.dice.getrandbits(16)))
        return c
    c, own = wild.add(kind, x, y, z, KINDS[kind].size * wild.dice.randint(88, 112) // 100, pack), KINDS[kind]
    c.level, c.kin = wild.dice.randint(*elites.fair(wild.ground, x, y)), kin
    c.most = c.health = own.health * (100 + 3 * c.level) // 100
    c.harm = 100 + 2 * c.level
    return c


def kin_at(wild: Wild, x: int, y: int) -> int:
    """What sort of deer lives here."""
    if wild.ground.ashen(x, y):
        return INFERNAL
    if wild.ground.cold(x, y) < FROZEN:
        return EARTHBORN
    luck = wild.dice.randrange(100)
    return FROST if luck < 50 else SPECTRAL if luck < 90 else INFERNAL


def gather(wild: Wild, body: Body) -> None:
    """Once a second for everyone: does a herd come by, or a pack?"""
    ground, dice = wild.ground, wild.dice
    if abs(body.z - ground.height(body.x, body.y)) > 40 * M:
        return
    near = [c.kind for c in wild.others(body.x, body.y) if c.kind in (DEER, WOLF, WARDEN, SHEEP) and far_from(body, c) < SEEN]
    busy = fiends.dark(wild, body.x, body.y) and fiends.host_at(wild, body.x, body.y).crowded
    if busy and WARDEN not in near and dice.random() < WALK:
        _come(wild, body, WARDEN, dice.randint(2, 3))
    if near.count(DEER) < ROOM - 1 and dice.random() < OFTEN:
        _come(wild, body, DEER, dice.randint(1, 3))
    if SHEEP not in near and dice.random() < OFTEN / 2 and any(word in ground.biome(body.x, body.y) for word in PASTURES):
        _come(wild, body, SHEEP, dice.randint(*FLOCK))
    if WOLF not in near and not wild.spares(body.x, body.y) and dice.random() < (CALL if busy else 1) * max(
            (often for word, often in PACKS.items() if word in ground.biome(body.x, body.y)), default=ELSEWHERE):
        _come(wild, body, WOLF, min(dice.randint(*PACK), dice.randint(*PACK)))


def _come(wild: Wild, body: Body, kind: int, many: int) -> None:
    ground, dice = wild.ground, wild.dice
    turn, far = dice.random() * math.tau, dice.randint(45 * M, 85 * M)
    x, y, _ = home(body.x + round(math.sin(turn) * far), body.y + round(math.cos(turn) * far))
    kin, pack = kin_at(wild, x, y) if kind == DEER else 0, wild.born + 1
    wide = SPREAD[kind]
    for _ in range(many):
        at = x + dice.randint(-wide, wide), y + dice.randint(-wide, wide)
        floor = ground.stand(*at, ground.height(*at))
        if floor is not None and abs(floor - body.z) < 40 * M and not ground.broken(*at) and not ground.molten(*at) and ground.works.floor(*at, floor + M, M, M) is None:
            make(wild, kind, *at, floor, pack, kin)


# What they do.


def live(wild: Wild, c: Creature, people: Mapping[int, Person]) -> tuple[int, Threat] | None:
    wild.settle(c)
    c.sore = max(c.sore - 1, 0)
    if c.kind in (WOLF, WARDEN):
        return _wolf(wild, c, people)
    _deer(wild, c, people)
    return None


def shear(wild: Wild, number: int, body: Body) -> int:
    """Take the wool off this one, if it is a sheep, near enough and has any. Says how much there was."""
    c = wild.creatures.get(number)
    if c is None or c.kind != SHEEP or c.mood == Mood.DOWN or c.shorn > wild.beat or math.hypot(*apart(body.x, body.y, c.x, c.y)) > REACH or abs(body.z - c.z) > REACH:
        return 0
    c.shorn = wild.beat + GROWS
    return wild.dice.randint(2, 4) + c.level // 25


def _deer(wild: Wild, c: Creature, people: Mapping[int, Person]) -> None:
    """It eats, looks up, and is off. Sheep mind people only once somebody has struck one of them."""
    kind, wary = KINDS[c.kind], KINDS[c.kind].wary * (2 if c.sore or c.mood == Mood.FLEE else 1)
    scares: list[Body | Creature] = [person.body for number, person in wild.folk(c.x, c.y, people)
                                     if (c.kind != SHEEP or c.sore) and not person.life.down and far_from(person.body, c) < (wary if c.mood == Mood.FLEE else wild.notices(wary, number))]
    scares += [each for each in wild.others(c.x, c.y) if hostile(each) and far_from(each, c) < kind.close * 2]
    if not scares:
        c.feel(Mood.GRAZE)
        c.breath = min(c.breath + 1, kind.breath)
        if c.beats % 80 == 0:
            c.heading = (c.heading + wild.dice.uniform(-1.8, 1.8)) % math.tau
        if c.beats % 80 < 22:
            stroll(wild, c, c.heading, M)
        return
    way = wild.way_out(c, scares)
    if way is None:
        c.feel(Mood.BAY)  # nowhere to go. It stands there, and hopes
        c.breath = min(c.breath + 1, kind.breath)
        return
    c.feel(Mood.FLEE)
    c.heading, c.breath = way, max(c.breath - 1, 0)
    wild.move(c, kind.speed if c.breath else kind.tired_speed)


def _wolf(wild: Wild, c: Creature, people: Mapping[int, Person]) -> tuple[int, Threat] | None:
    """A wolf, or a warden: they go about it in the same way."""
    kind, smells = KINDS[c.kind], HEARS if c.fights else SMELLS
    if c.mood == Mood.LUNGE:
        if c.after:
            wild.land(c, people)
        elif c.beats >= 5:
            prey = wild.creatures.get(c.prey)
            if prey is not None and far_from(prey, c) < kind.close + (c.size + prey.size) // 2 + M:
                wild.hurt(prey.number, 2 * duelists.harms(c) if c.fights else kind.damage * c.harm // 100, biter=c.number)
            c.feel(Mood.SPENT)
        return None
    if c.mood == Mood.SPENT and c.beats < kind.rests:
        return None
    who = people.get(c.grudge) if c.sore else None
    if who is not None and not who.life.down and who.tick >= who.life.unseen and not who.life.safe and far_from(who.body, c) < 2 * SMELLS:
        return _bite(wild, c, c.grudge, who)
    prey = min((each for each in wild.others(c.x, c.y) if hostile(each) and abs(each.z - c.z) < (12 if c.fights else 5) * M and KINDS[each.kind].manner != "swims" and far_from(each, c) < smells),
               key=lambda each: far_from(each, c), default=None)
    if prey is not None:
        c.feel(Mood.HUNT)
        c.heading = way_to(c, prey)
        if far_from(prey, c) < kind.close + (c.size + prey.size) // 2:
            c.feel(Mood.LUNGE)
            c.after, c.prey = 0, prey.number
        else:
            stroll(wild, c, c.heading, kind.speed)
        return None
    c.feel(Mood.GRAZE)
    near = min((person.body for _, person in wild.folk(c.x, c.y, people)), key=lambda body: far_from(body, c), default=None)
    if near is not None and c.number % 3 != 0 and SITS < far_from(near, c) < VISITS:
        stroll(wild, c, way_to(c, near), 5 * M // 2)
    elif near is not None and far_from(near, c) <= SITS:
        c.heading = way_to(c, near)
    else:
        if c.beats % 64 == 0:
            c.heading = (c.heading + wild.dice.uniform(-1.4, 1.4)) % math.tau
        if c.beats % 64 < 36:
            stroll(wild, c, c.heading, 2 * M)
    return None


def _bite(wild: Wild, c: Creature, number: int, person: Person) -> tuple[int, Threat] | None:
    """At whoever struck one of them. They get a second's notice, like from everything else."""
    kind, body = KINDS[c.kind], person.body
    c.feel(Mood.HUNT)
    c.heading = way_to(c, body)
    if far_from(body, c) < 5 * M:
        if person.tick + WARNING >= wild.busy.get(number, -TURNS) + TURNS:
            c.feel(Mood.LUNGE)
            c.after, c.lands, c.falls = number, person.tick + WARNING, person.life.falls
            wild.busy[number] = c.lands
            hurts = kind.damage * c.harm // 100
            return number, Threat(c.number, c.lands, c.x, c.y, c.z, hurts, kind.defence + c.level, kind.leap, kind.windup, kind.wide, fiend=True, energy=FORCE, weighs=heft(c),
                                      **blows.marks(kind.hit, hurts)._asdict())
        return None
    stroll(wild, c, c.heading, kind.speed)
    return None


def struck(wild: Wild, c: Creature, by: int) -> None:
    """A player did that. The herd is off, and a pack is not."""
    for each in wild.creatures.values():
        if each.pack == c.pack and each.kind == c.kind and math.hypot(*apart(each.x, each.y, c.x, c.y)) < 2 * SMELLS:
            each.sore, each.grudge = SORE, by


def stroll(wild: Wild, c: Creature, toward: float, speed: int) -> None:
    for way in (0.0, 0.5, -0.5, 1.1, -1.1, 1.8, -1.8):
        if wild.can_go(c, toward + way, M):
            c.heading = (toward + way) % math.tau
            wild.move(c, speed)
            return
