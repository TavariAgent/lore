"""What a body needs, and what the air does to it.

Five things: food, water, breath, how poisoned one is, and how far from as warm as a body should be. They are part of the sealed
`Life`, and `live` moves them on both sides alike.

What comes at a body from outside is an *emission*: the heat of steam or magma, something toxic, something that heals. Each has two
numbers. Its *strength* is how hard any of it pushes, and its *density* how much of it there is where one stands. What it does is their
product. So a wisp of boiling steam and a bank of lukewarm fog are both harmless, for different reasons, and anything that is to
have an effect in the air later only needs these two.

Where the emissions are only the server knows, because the clouds are its own. It tells a player a second ahead what the air is
like (`Reading` in combat.py). From then on their own machine works out what that does to them, what their gear keeps off, and what
it drinks in.

Food and water go at the pace a body works: slowly by themselves, and faster by all the stamina that is spent, whatever on. What goes in and
what comes out is counted for each day of a life, and so is how steadily somebody had enough and how good it was. Nothing depends on those
counts yet. They are there for whatever is to build on them.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from . import bars, injuries, lights, mods, totems
from .air import DEGREE
from .clouds import GASES
from .combat import Event, Felt, Reading, harm
from .confirm import Person, confirm
from .gems import sum_of
from .life import POINT, Life
from .planet import apart
from .ring import STEPS_PER_M
from .terrain import SEA_LEVEL
from .things import (BERRIES, FLASK, FULL_FLASK, GREENS, HERB, ICE, MUSHROOM, PICK, RAW_MEAT, ROAST_MEAT, SEAWEED, STEW, best, broken, count, exchange, receive, tier_of, wear_down, chosen,
                     with_more)
from .weather import CEILING, SNOWS, STRENGTH, Omen, over, shelter

if TYPE_CHECKING:
    from .fluids import Fluids
    from .ground import Ground

M: Final = STEPS_PER_M
FULL_OF: Final = 100 * POINT  # each of the five
HEAT, TOXIC, LIFE = range(3)


@dataclass(frozen=True, slots=True)
class Emission:
    name: str
    about: str
    kept_by: tuple[str, ...]  # what of gear keeps it off: see gems.py


EMISSIONS: Final = (
    Emission("Heat", "Burns, when there is enough of it", ("keep emissions", "keep fire")),
    Emission("Toxic", "Gathers in you, and hurts once there is much", ("keep emissions", "keep toxic")),
    Emission("Life", "Heals, and washes poison out", ()))
MOST_KEPT: Final = 80  # percent that gear can keep off at all

DAY: Final = 1800  # seconds of a life that are counted as one day, as long as one of the world's
REST: Final = 10  # what a body uses in a second of doing nothing
WORK: Final = 4  # and for each so many 64ths of a point of stamina it spends, one more
FOOD_LASTS: Final = 28  # of that for a 64th of a point of food: a full belly lasts 10 days, and two of doing all one can
WATER_LASTS: Final = 14  # and of water, half as long
STARVES, PARCHES = 6, 9  # 64ths of a point of health a second, with nothing left of either
ENOUGH: Final = 25 * POINT  # with this much of both, a day is a good one
WASTES, WASTED = 4, 72_000  # seconds of Physique that a second of hunger takes, and one part in so many of all there is
KCAL, ML = 100, 50  # in a point of food, and of water
SAME_AGAIN: Final = 15  # percent worse a meal is that is the same as the last
CLEARS: Final = 11  # poison that leaves in a second
CHOKES: Final = 50  # percent of good air, below which breath runs out
DRIES: Final = 25 * POINT  # heat that makes one drink twice as much, at rest at most, and for all the work one does once more for each time as much again
SICK: Final = 50 * POINT  # poison, or heat or cold, before it hurts
WETS: Final = 12 * DEGREE  # how much colder the hardest rain feels, and half of that in snow
COOL_BELOW, WARM_ABOVE = 8, 32  # degrees in which nobody needs anything


@dataclass(frozen=True, slots=True)
class Food:
    fed: int  # points
    watered: int
    toxin: int = 0
    chill: int = 0
    worth: int = 60  # percent: how much good it does besides filling


FOODS: Final = {
    BERRIES: Food(2, 2, worth=70), MUSHROOM: Food(3, 1, 3, worth=60), HERB: Food(1, 1, -15, worth=90), GREENS: Food(4, 3, -6, worth=90), SEAWEED: Food(4, 0, -4, worth=80), RAW_MEAT: Food(6, 0, 14, worth=40),
    ROAST_MEAT: Food(18, 0, worth=65), STEW: Food(35, 18, -15, 15, worth=100), FULL_FLASK: Food(0, 20), ICE: Food(0, 6, 0, -15)}


STRIDE: Final = STEPS_PER_M // 2  # further than this in a second, and somebody is on their way
GULP: Final = Food(0, 10)  # from a lake


def kept_off(life: Life, kind: int) -> int:
    """Percent of an emission that what they wear keeps from them."""
    metal = sum(1 for thing in life.worn if not broken(thing))
    return min(sum(sum_of(life, name) for name in EMISSIONS[kind].kept_by) + (3 * metal if kind == HEAT else 0), MOST_KEPT)


def dose(strength: int, density: int) -> int:
    """What an emission does in a second, in 64ths of a point, to somebody with nothing to keep it off."""
    return strength * density * POINT >> 12


def emitted(life: Life) -> list[tuple[int, int, int]]:
    row = life.emitted
    return [(row[i], row[i + 1], row[i + 2]) for i in range(0, len(row) - 2, 3)]


def comfort(life: Life) -> tuple[int, int]:
    """Between how many degrees they are neither cold nor hot. Armour is warm, leather most and cloth next."""
    clothes = sum((3, 4, 2)[min(tier_of(thing), 2)] for thing in life.worn if not broken(thing))
    return COOL_BELOW - clothes - sum_of(life, "warm") - sum_of(life, "keep cold") // 3, WARM_ABOVE - clothes // 4 + sum_of(life, "cool") + sum_of(life, "keep fire") // 4


def _toward(life: Life) -> int:
    """Where `chill` is on its way to in this air."""
    low, high = comfort(life)
    warm, least = life.air_warm / DEGREE, 100 + mods.unique(life, "emission")
    if warm < low:
        return -min(round((low - warm) * 5), 100) * POINT * 100 // least
    return min(round(max(warm - high, 0) * 5), 100) * POINT * 100 // least


def dries(life: Life, working: bool = False) -> int:
    """Percent of the usual that the heat has them sweat. Lying still that is twice as much at most, and at work there is no end to it."""
    more = max(life.chill, 0) * 100 // DRIES
    return 100 + (more if working else min(more, 100))


def _use(life: Life) -> None:
    """A second's worth of food and water, and the count of it."""
    work, life.toil = life.toil // WORK, life.toil % WORK
    burn, life.burn = divmod(life.burn + REST * (2 if life.chill < -SICK // 2 else 1) + work, FOOD_LASTS)
    sweat, life.sweat = divmod(life.sweat + REST * dries(life) + work * dries(life, True), WATER_LASTS * 100)
    burn, sweat = min(burn, life.fed), min(sweat, life.watered)
    life.fed, life.watered = life.fed - burn, life.watered - sweat
    life.burnt, life.lost = life.burnt + burn, life.lost + sweat
    if life.lived % 60 == 0:  # over some four days
        life.steady += ((1 << 16 if min(life.fed, life.watered) >= ENOUGH else 0) - life.steady) // 256
    if life.lived // DAY > life.day:
        life.day = life.lived // DAY
        life.eaten_was, life.burnt_was, life.drunk_was, life.lost_was = life.eaten, life.burnt, life.drunk, life.lost
        life.eaten = life.burnt = life.drunk = life.lost = 0


def _train(who: Person) -> None:
    """A second for a body to get stronger, or weaker. It gets stronger by walking about with more than half of what it can carry, and enough food and water in it.
    That lasts, and there is no end to it. Standing still does nothing. Hunger and thirst eat it up again, and more of it the more there is."""
    life, body = who.life, who.body
    walked = max(map(abs, apart(life.pace_x, life.pace_y, body.x, body.y))) >= STRIDE
    life.pace_x, life.pace_y = body.x, body.y
    from . import wagons  # which needs `confirm`
    if min(life.fed, life.watered) < ENOUGH:
        life.physique = max(life.physique - WASTES - life.physique // WASTED, 0)
    elif walked and not life.riding and 2 * wagons.weight(life.bag) > wagons.carries(life):
        life.physique += 1


def _take_in(life: Life, food: Food, thing: int) -> None:
    fed, watered = min(food.fed * POINT, FULL_OF - life.fed), min(food.watered * POINT, FULL_OF - life.watered)
    life.fed, life.watered, life.eaten, life.drunk = life.fed + fed, life.watered + watered, life.eaten + fed, life.drunk + watered
    if food.fed:  # half of what is known of them comes from the last hundred points
        worth = food.worth - (SAME_AGAIN if thing == life.meal else 0)
        life.diet += (worth * 256 - life.diet) * min(food.fed, 100) // 150
        life.meal = thing


def lasts(life: Life) -> tuple[float, float]:
    """In how many days food and water would run out if they did nothing."""
    return (life.fed * FOOD_LASTS / REST / DAY, life.watered * WATER_LASTS / REST / DAY * 100 / dries(life))


def live(who: Person, under: bool = False) -> None:
    """A quarter of a second of being in the world, or `under` water."""
    life = who.life
    life.vigour, life.stamina = min(life.vigour, life.most_vigour), min(life.stamina, life.most_stamina)  # they may have put down what made them larger
    life.mana = min(life.mana, bars.MANA.most(life) or life.mana)
    if who.tick % 64 == 0 and lights.burn(life, under):
        who.felt.append(Felt(Event.DARK))
    if life.safe:
        life.fed = life.watered = life.breath = FULL_OF
        life.toxin = life.chill = 0
        injuries.healed(life)
        return
    if who.tick % 64 == 0 and not life.down and totems.near(who.ground, who.body, totems.HEARTH):
        bars.fill(life, bars.HEALTH, totems.WARMS)
        bars.fill(life, bars.STAMINA, 2 * totems.WARMS)
    hurt = 0
    if who.tick % 64 == 0:
        _use(life)
        _train(who)
        life.toxin = max(life.toxin - CLEARS, 0)
        gap = (pulls := _toward(life)) - life.chill
        life.chill += max(min((abs(gap) + 127) // 128, 96), 1) * (1 if gap > 0 else -1) if gap else 0
        if life.survival:  # nobody starves in the tutorial, they only get weak: see `Life.nourished`
            hurt += (STARVES if not life.fed else 0) + (PARCHES if not life.watered else 0)
        hurt += injuries.second(life, pulls <= -injuries.FREEZES)
        hurt += max(life.toxin - SICK, 0) // 40 + max(abs(life.chill) - SICK, 0) // 45
    good = 0 if under else life.air_good
    held = min(mods.unique(life, "suppression"), mods.NO_BREATH) if good < CHOKES else 0
    if good < CHOKES and held < mods.NO_BREATH:
        life.breath = max(life.breath - (CHOKES - good) * 40 * (mods.NO_BREATH - held) // (CHOKES * mods.NO_BREATH), 0)
        hurt += 48 if not life.breath else 0
    else:
        life.breath = min(life.breath + 80, FULL_OF)
    burnt = 0
    for kind, strength, density in emitted(life):
        comes = dose(strength, density) // 4
        kept = comes * kept_off(life, kind) // 100
        arrives = comes - kept if kind == LIFE else mods.capped(life, "emission", (comes - kept) * 4) // 4
        if kept and (drinks := sum_of(life, "drink in")):
            life.mana = min(life.mana + kept * drinks // 100, max(bars.MANA.most(life), life.mana))
        if kind == LIFE:
            bars.fill(life, bars.HEALTH, arrives)
            life.toxin = max(life.toxin - arrives // 2, 0)
            if arrives and who.tick % 64 == 0:
                injuries.mend(life, injuries.MENDS)
        elif kind == TOXIC:
            life.toxin = min(life.toxin + arrives, FULL_OF)
        else:
            burnt += arrives
    if burnt and who.tick % 64 == 0:
        who.felt.append(Felt(Event.SEARED, HEAT))
    if hurt + burnt:
        harm(who, hurt + burnt)


def read(ground: "Ground", fluids: "Fluids", who: Person, beat: int, omen: Omen | None = None) -> tuple[int, int, tuple[int, ...]]:
    """What the air is like where somebody stands: how warm, in quarters of a degree, how good to breathe, in percent, and what
    comes at them, by threes. `beat` is how old the world is."""
    body = who.body
    x, y, z = body.x, body.y, body.z
    clime = ground.clime(x, y)
    warm = fluids.air(x, y, z, beat)
    good = min(max(100 - (z // M - 4000) // 120, 0), 100)
    found: list[tuple[int, int, int]] = []
    if ground.height(x, y) < ground.water(x, y) and z < ground.water(x, y) - M // 2:
        warm -= 10 * DEGREE  # water takes the warmth out of one
    sky = over(ground.seed, clime, x, y, beat, omen)
    if sky.falls and z < CEILING and not (ground.height(x, y) < ground.water(x, y) and z < ground.water(x, y) - 2 * M):
        falls = sky.falls * shelter(ground, x, y, z) >> 8
        if falls:
            warm -= (falls * WETS >> 8) // (2 if warm < SNOWS else 1)
            if sky.toxic:
                found.append((TOXIC, STRENGTH * sky.toxic >> 8, falls))
    for cloud in fluids.clouds.values():
        thick, strength = max((cloud.strong(x, y, z + up) for up in (M // 2, 3 * M // 2)), key=lambda each: each[0] * (each[1] + 1))
        if thick:
            gas, density = GASES[cloud.gas], min(thick // 4, 256)
            found.append((gas.kind, strength, density))
            good -= density // (3 if gas.kind == HEAT else 2) if gas.kind != LIFE else 0
            warm += strength * density >> 8 if gas.kind == HEAT else 0
    shines = max(fluids.shines(x, y, z), lava_near(ground, x, y, z))
    if shines:
        found.append((HEAT, 900, shines))
        warm += min(shines, 64) * 2
    if fluids.at(x, y, z + 3 * M // 2)[0]:
        good = 0
    for work in ground.works.near(x, y, 5 * M):
        if work.glow and abs(work.z - z) < 4 * M:
            far = max(map(abs, apart(x, y, work.x, work.y)))
            warm += max(work.glow * 3 * DEGREE * (5 * M - far) // (5 * M), 0)
    whole = {kind: (0, 0) for kind, _, _ in found}
    for kind, strength, density in found:  # of one sort, the worst says how strong it is, and all of it together how dense
        was = whole[kind]
        whole[kind] = max(was[0], strength), min(was[1] + density, 256)
    return warm, min(max(good, 0), 100), tuple(part for kind in sorted(whole) if dose(*whole[kind]) for part in (kind, *whole[kind]))


def lava_near(ground: "Ground", x: int, y: int, z: int) -> int:
    """How dense the glow of the crater is on a body here, of 256. It is felt 20 m off."""
    if not ground.ashen(x, y):
        return 0
    for far in (0, 3, 7, 12, 20):
        for dx, dy in ((far, 0), (-far, 0), (0, far), (0, -far)):
            if ground.molten(x + dx * M, y + dy * M) and abs(z - ground.water(x + dx * M, y + dy * M)) < 20 * M:
                return 256 // (1 + far * far // 12)
    return 0


def differs(a: Reading, b: Reading) -> bool:
    """Enough for a body to notice?"""
    if abs(a.warm - b.warm) >= DEGREE or abs(a.good - b.good) >= 4 or a.emitted[::3] != b.emitted[::3]:
        return True
    was, now = (sum(dose(each.emitted[i + 1], each.emitted[i + 2]) for i in range(0, len(each.emitted), 3)) for each in (a, b))
    return abs(was - now) * 8 > max(was, now)


@confirm
def eat(who: Person, thing: int) -> bool:
    """Eat or drink something, unless it would be wasted."""
    life, food = who.life, FOODS.get(thing)
    if food is None or who.tick < who.ready:
        return False
    if not (food.fed and life.fed < FULL_OF - 2 * POINT or food.watered and life.watered < FULL_OF - 2 * POINT or food.toxin < 0 < life.toxin):
        return False
    left = with_more(life.bag, thing, -1)
    if left is None:
        return False
    life.bag = left
    _take_in(life, food, thing)
    life.toxin = min(max(life.toxin + food.toxin * POINT, 0), FULL_OF)
    life.chill = min(max(life.chill + food.chill * POINT, -FULL_OF), FULL_OF)
    if thing in (STEW, FULL_FLASK):
        receive(life, FLASK, 1)
    who.ready = who.tick + 48
    return True


@confirm
def tend(who: Person, thing: int) -> bool:
    """See to a wound, with what is made for it."""
    life = who.life
    what = next((each for each in injuries.CURES.get(thing, ()) if getattr(life, each)), "")
    if not what or who.tick < who.ready:
        return False
    left = with_more(life.bag, thing, -1)
    if left is None:
        return False
    life.bag = left
    setattr(life, what, 0)
    who.ready = who.tick + 64
    return True


def at_water(who: Person) -> str:
    """What there is to drink here: "fresh", "salt", "ice", or nothing."""
    body, ground = who.body, who.ground
    for dx, dy in ((0, 0), (3 * M // 2, 0), (-3 * M // 2, 0), (0, 3 * M // 2), (0, -3 * M // 2)):
        x, y = body.x + dx, body.y + dy
        level = ground.water(x, y)
        if ground.height(x, y) < level and abs(level - body.z) < 2 * M and not ground.molten(x, y):
            return "ice" if ground.frozen(x, y) else "salt" if level <= SEA_LEVEL else "fresh"
    return ""


@confirm
def sip(who: Person) -> bool:
    """Drink from a lake, and fill every flask. Off a frozen one a pick takes ice instead."""
    life, water = who.life, at_water(who)
    if who.tick < who.ready or water not in ("fresh", "ice"):
        return False
    if water == "ice":
        if best(life, PICK) < 0 or not receive(life, ICE, 1):
            return False
        wear_down(life, chosen(life, PICK))
        who.ready = who.tick + 32
        return True
    empty = count(life.bag, FLASK)
    if life.watered >= FULL_OF - POINT and not empty:
        return False
    _take_in(life, GULP, 0)
    for _ in range(min(empty, 20)):
        exchange(life, FLASK, FULL_FLASK)
    who.ready = who.tick + 32
    return True


__all__ = ["eat", "live", "read", "sip", "tend"]
