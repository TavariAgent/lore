"""Gems: what lies in rock deep under the ground, and what becomes of it in a slot.

A gem says what it is good for. What exactly it does turns out as it is set, by chance, from what fits the piece it goes
into: a ruby is fire, but in a sword that is harm and in a coat it is shelter. Only the server rolls, see `Turned` in combat.py.

An `Effect` is a word that rules ask about, with `sum_of`. A new gem is a row in `GEMS`, and a new thing it can do is a
row in `EFFECTS` and a question somewhere.
"""

from dataclasses import dataclass
from random import Random
from typing import Final

from . import mods
from .life import Life
from .things import (AMBER, ARMOUR, AXE, DIAMOND, EMERALD, FISTS, GEAR, HAMMER, LEGENDARY, MAGICAL, MOSS_STAFF, MOST_SLOTS, MYTHIC, ORB, PICK, QUARTZ, RARE, RUBY, SAPPHIRE, SHIELD, SHOVEL, UNIQUE, WEAPONS, Make,
                     Set, broken, chosen, family_of, make_of, plain, rank_of)

MYTHIC_ODDS: Final = 3000  # one piece in so many is, and more often the more one knows
HANDS, ARMS, BODY, TOOLS = "weapon", "shield", "armour", "tool"


@dataclass(frozen=True, slots=True)
class Effect:
    says: str  # with the number for {}
    fits: tuple[str, ...]
    least: int  # percent, at a power of 0
    most: int  # and at 15


EFFECTS: Final[dict[str, Effect]] = {
    "keen": Effect("{}% increased harm", (HANDS,), 3, 10), "hardy": Effect("{} % less harm from blows", (BODY, ARMS), 2, 6),
    "toil": Effect("Works {} % faster", (TOOLS,), 8, 25),
    "fire": Effect("Gains {}% of its harm again, as fire", (HANDS,), 6, 20), "keep fire": Effect("Keeps off {} % of heat", (BODY, ARMS), 5, 15),
    "warm": Effect("Keeps you warm, by {} degrees", (BODY, HANDS, TOOLS), 2, 6),
    "cold": Effect("Gains {}% of its harm again, as cold", (HANDS,), 6, 20), "keep cold": Effect("Keeps off {} % of cold", (BODY, ARMS), 8, 25),
    "cool": Effect("Keeps you cool, by {} degrees", (BODY, HANDS, TOOLS), 2, 6),
    "power": Effect("{}% Power: more harm of every kind, whatever it is made of", (HANDS,), 4, 10), "aura": Effect("{}% Power, whatever is in your hand", (BODY,), 1, 3),
    "critical": Effect("{}% increased chance of a critical hit", (HANDS,), 20, 60), "ruin": Effect("{}% increased harm of critical hits", (BODY,), 4, 12),
    "eye": Effect("{}% increased chance of a critical hit, whatever is in your hand", (BODY,), 8, 25),
    "keep emissions": Effect("Keeps off {} % of all emissions", (BODY, ARMS), 4, 12), "keep toxic": Effect("Keeps off {} % of what is toxic", (BODY, ARMS, HANDS, TOOLS), 6, 20),
    "drink in": Effect("{} % of what is kept off becomes mana", (BODY, ARMS), 10, 40), "heal": Effect("Heals {} % more", ("healer",), 10, 40)}


@dataclass(frozen=True, slots=True)
class Gem:
    thing: int
    promise: str  # what is written on it
    rolls: tuple[str, ...]  # one of these, of those that fit


GEMS: Final = (  # by place, and new ones last: gear knows them by it
    Gem(DIAMOND, "Doubles how long a piece lasts, whatever that is. And sharpens or hardens it.", ("keen", "hardy", "toil")),
    Gem(RUBY, "Fire. In a weapon it burns, in armour it keeps heat off, or cold.", ("fire", "keep fire", "warm")),
    Gem(SAPPHIRE, "Cold. In a weapon it chills, in armour it keeps cold off, or heat.", ("cold", "keep cold", "cool")),
    Gem(EMERALD, "Life. It keeps off emissions and what is toxic, and in a moss staff it heals.", ("keep emissions", "keep toxic", "drink in", "heal")),
    Gem(AMBER, "Power. It makes every kind of harm larger alike, before anything else does.", ("power", "aura")),
    Gem(QUARTZ, "A sharp eye. In a weapon it makes critical hits likelier, in armour likelier too, or worse.", ("critical", "ruin", "eye")))
BY_THING: Final = {gem.thing: i for i, gem in enumerate(GEMS)}


def kind_of(thing: int) -> tuple[str, ...]:
    """What a piece counts as, for what fits it."""
    family = family_of(thing)
    if family == MOSS_STAFF:
        return "healer", HANDS
    if family in ARMOUR:
        return (BODY,)
    if family == SHIELD:
        return (ARMS,)
    return (TOOLS,) if family in (AXE, PICK, SHOVEL, HAMMER) else (HANDS,) if family in WEAPONS else ()


def could(gem: int, thing: int) -> tuple[str, ...]:
    """What a gem may turn out to do in a piece."""
    fit = kind_of(thing)
    rolls = tuple(name for name in GEMS[gem].rolls if any(each in fit for each in EFFECTS[name].fits))
    return ("heal",) if "heal" in rolls and fit[0] == "healer" else rolls


def free(thing: int) -> int:
    """Slots with nothing in them."""
    made = make_of(thing)
    return made.slots - len(made.gems)


def much(name: str, power: int) -> int:
    effect = EFFECTS[name]
    return effect.least + (effect.most - effect.least) * power // 15


def does(thing: int) -> tuple[tuple[str, int], ...]:
    """Everything the gems in a piece do, by name, and how much."""
    return tuple((GEMS[each.gem - 1].rolls[each.roll], much(GEMS[each.gem - 1].rolls[each.roll], each.power)) for each in make_of(thing).gems)


def sum_of(life: Life, name: str) -> int:
    """How much of an effect somebody has on them: from what they wear, what they hold, and their shield."""
    held = chosen(life, life.held) if life.held != FISTS else 0
    shield = chosen(life, SHIELD) if life.guarding else 0
    return sum(amount for thing in (*life.worn, held, shield) if thing and not broken(thing) for each, amount in does(thing) if each == name)


def inlaid(thing: int, gem: int, dice: Random) -> int:
    """The piece with a gem in its next slot, and what it turned out to do there."""
    made, rolls = make_of(thing), could(gem, thing)
    name = rolls[dice.randrange(len(rolls))]
    power = min(dice.randrange(16), 15)
    return made._replace(gems=(*made.gems, Set(gem + 1, GEMS[gem].rolls.index(name), power))).number


LINED: Final = 40  # more of a hundred that come out magical with a hide in them that has something in it


def forged(thing: int, level: int, dice: Random, lining: int = 0) -> int:
    """What comes of making a piece: mostly just that, and now and then something magical, with slots for one to three gems.
    Once in a very long while it is mythic, whoever made it. A hide of the poles worked into it makes both far likelier, and leaves something of its kind in it."""
    if thing < GEAR:
        return thing
    if family_of(thing) == ORB:
        from . import orbs  # which stands on the ground, and that on nearly everything
        return orbs.made(thing, level, dice)
    if not make_of(thing).quality and dice.randrange(MYTHIC_ODDS) < (1 + level // 10) * (3 if lining else 1):
        return mods.lined(forged_as(thing, MYTHIC, dice), lining, dice)
    chance = 14 + 2 * rank_of(thing) + min(level, 40) + (LINED if lining else 0)
    if make_of(thing).quality or dice.randrange(100) >= chance:
        return thing
    luck = dice.randrange(100)
    slots = min(1 + (luck < 35 + level) + (luck < 8 + level // 2), MOST_SLOTS)
    return mods.lined(mods.blessed(Make(plain(thing), MAGICAL, slots, (), make_of(thing).wear).number, dice), lining, dice)


def forged_as(thing: int, quality: int, dice: Random) -> int:
    """A piece of a quality that nobody had to be lucky for. The better ones come with gems in them, mythic ones with all three, and those of the best. What modifiers it has
    follows from its quality: see mods.py."""
    if family_of(thing) == ORB:  # it has nothing but its quality
        return Make(plain(thing), quality).number
    slots = {MAGICAL: 1 + (dice.randrange(3) == 0), RARE: 1 + dice.randrange(3), UNIQUE: 1 + dice.randrange(2)}.get(quality, MOST_SLOTS)
    piece = Make(plain(thing), quality, slots, (), 0).number
    for _ in range({MAGICAL: 0, RARE: 1, UNIQUE: 1, LEGENDARY: 2}.get(quality, MOST_SLOTS)):
        gems = [gem for gem in range(len(GEMS)) if could(gem, piece)]
        piece = inlaid(piece, gems[dice.randrange(len(gems))], dice)
    if quality == MYTHIC:
        made = make_of(piece)
        piece = made._replace(gems=tuple(each._replace(power=12 + each.power // 4) for each in made.gems)).number
    return mods.blessed(piece, dice, 1 + quality // 2)
