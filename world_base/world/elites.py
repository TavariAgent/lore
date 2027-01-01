"""Those with a name: elites, and the few beasts that are larger than any of their kind should be.

Most of what hunts has no level to be seen. How strong it is follows from where it is met (`danger`), so a place is as hard as people come to
expect of it. Now and then one is an **elite**: it glows purple, it has a name and a level, and there is only one of it. It is written down where it
was last seen, and is there again on another night, for whoever wants to settle a score. Each player it fells makes it a level stronger. It
always leaves something behind.

A **boss** is the same, and a great deal larger.

Every one of them has a few **traits** (`TRAITS`), and the higher its level the more. They follow from its name, so whoever knows one by name knows what it
does. The first is always one that makes its critical blows likelier or worse. Everything that hunts may strike one (`savage`), those with a name far more often.
"""

from dataclasses import dataclass
from random import Random
from typing import TYPE_CHECKING, Final, NamedTuple

from .gems import GEMS, could, forged_as
from .mods import CRYSTALS
from .starts import LEVELS
from .things import ARMOUR, LEGENDARY, MAGICAL, MOSS_STAFF, MYTHIC, RARE, SHIELD, SWORD, FOUND_MOST, UNIQUE, gear, make_of

if TYPE_CHECKING:
    from .ground import Ground

ELITE, BOSS = 1, 2  # ranks
LEADS: Final = {ELITE: 50, BOSS: 80}  # percent of how far somebody will have run on by then that a blow is aimed ahead. All others aim at where they are
WAVERS: Final = 10  # and so much more or less from one blow to the next. All of it together is never the whole
_FIRST: Final = ("Sk", "Mor", "Var", "Ul", "Thra", "Gri", "Hel", "Osk", "Yr", "Dra", "Bel", "Nac", "Ruk", "Az", "Fen", "Kol")
_THEN: Final = ("a", "o", "u", "ei", "y", "i", "au", "e")
_LAST: Final = ("rn", "gath", "th", "ld", "vik", "mir", "ks", "dun", "rok", "sha", "nn", "zul")
_TITLES: Final = {
    "Skeleton": ("the Hollow", "Dry-Tongue", "of the Ninth Row", "the Unburied", "Nail-Biter", "Old Sergeant"),
    "Ghoul": ("the Thirsty", "Red-Chin", "Who Knocks", "the Pale Guest", "Vein-Reader", "the Unfed"),
    "Bat": ("the Leather Bell", "Moon-Eater", "Night's Rag", "the Shrill", "Soot-Wing", "of the Long Drop"),
    "Shark": ("the Grey Verdict", "Boat-Counter", "the Slow Tooth", "Under-All", "the Patient", "Salt-Mother"),
    "Sprite": ("Who Answers Thunder", "the Forked", "Old Static", "the Unearthed", "Hair-Raiser", "Nine Volts")}


@dataclass(slots=True)
class Elite:
    """One of them, awake or not."""

    number: int
    kind: int
    named: int
    rank: int
    level: int
    size: int
    x: int
    y: int
    z: int
    falls: int = 0  # players it has felled
    kin: int = 0


def name_of(kind: str, named: int) -> str:
    first, then, last, title = named % 16, named // 16 % 8, named // 128 % 12, named // 1536 % 6
    return f"{_FIRST[first]}{_THEN[then]}{_LAST[last]} {_TITLES.get(kind, ('the Nameless',) * 6)[title]}"


def fair(ground: "Ground", x: int, y: int) -> tuple[int, int]:
    """The levels that are a fair match for whoever comes to a place: just what the map of the planet tells people (starts.py)."""
    if ground.ashen(x, y):
        return 250, 1000
    words = ground.biome(x, y).split()
    fits = [(low, high) for name, low, high in LEVELS if name in words]
    return max(fits, default=(1, 6))


def danger(ground: "Ground", x: int, y: int) -> int:
    """How hard a place is on whoever is there: 0 in a meadow, 4 in a jungle, 11 on a giant, 15 at a pole."""
    return min(fair(ground, x, y)[0] // 4, 15)


def stronger(level: int, rank: int) -> tuple[int, int]:
    """Percent of the usual health and harm."""
    return (160 + 14 * level) * (1 + 2 * (rank == BOSS)), 115 + 3 * level


class Trait(NamedTuple):
    """What one of them has on the rest. In percent: the first adds up, the others are factors, just as with gear (mods.py)."""

    name: str
    likely: int = 0  # increased chance of a critical blow
    more: int = 100  # and more of it
    worse: int = 0  # more of the blow on top, when it is one
    harm: int = 100
    health: int = 100


SHARP: Final = (Trait("keen-eyed", likely=150), Trait("cruel", likely=40, worse=100), Trait("frenzied", more=150), Trait("savage", likely=80, worse=50))
TRAITS: Final = (*SHARP, Trait("thick-skinned", health=140), Trait("heavy-handed", harm=125), Trait("undying", health=175), Trait("merciless", harm=115, worse=40))
_ONCE: Final = (0, 50, 250, 600)  # the levels from which it has one more
USUALLY: Final = 50  # hundredths of a percent that a blow is critical, for what has no name, and half as much again for every step of danger
NAMED: Final = 200  # and for what has one, before it is increased by twice its level


def traits(named: int, level: int) -> tuple[Trait, ...]:
    """What one with this name has, by its level."""
    if not level:
        return ()
    found = [SHARP[named * 7 % 13 % len(SHARP)]]
    for i in range(1, sum(level >= each for each in _ONCE)):
        rest = [each for each in TRAITS if each not in found]
        found.append(rest[(named >> 3 * i) * 5 % 31 % len(rest)])
    return tuple(found)


def savage(dice: Random, danger: int, named: int, level: int) -> int:
    """Percent of its usual harm that the next blow does: 100, or more if it is a critical one."""
    mine = traits(named, level)
    chance = USUALLY * (2 + danger) // 2
    if mine:
        chance = NAMED * (100 + 2 * level + sum(each.likely for each in mine)) // 100
        for each in mine:
            chance = chance * each.more // 100
    return 200 + sum(each.worse for each in mine) if dice.randrange(10_000) < min(chance, 6000) else 100


def leads(dice: Random, rank: int) -> int:
    """How well the next blow is aimed ahead. Only the server knows that before it comes."""
    return LEADS[rank] + dice.randint(-WAVERS, WAVERS) if rank in LEADS else 0


def prize(level: int, rank: int, dice: Random, kin: int = 0) -> tuple[int, ...]:
    """What one leaves behind, always: a piece with magic in it and a gem or two, as a bag."""
    tier = min(1 + (level + dice.randrange(6)) // 9, FOUND_MOST)
    family = dice.choice((*range(SWORD, MOSS_STAFF + 2), SHIELD, *ARMOUR))
    luck = dice.randrange(100)
    luck -= min(level // 10, 25)  # there is no end to levels, and what they carry gets better with them
    quality = (MYTHIC if luck < 10 else LEGENDARY if luck < 35 else UNIQUE if luck < 50 else RARE) if rank == BOSS else (
        MYTHIC if luck < 1 else LEGENDARY if luck < 6 else UNIQUE if luck < 14 else RARE if luck < 45 else MAGICAL)
    piece = forged_as(gear(family, tier), quality, dice)
    found = {piece: 1}
    for _ in range(1 + rank + (level > 25)):
        gem = GEMS[dice.randrange(len(GEMS))].thing
        found[gem] = found.get(gem, 0) + 1
    for _ in range(2 + rank + min(level // 8, 12)):
        crystal = CRYSTALS[dice.randrange(len(CRYSTALS))] if not kin or dice.randrange(2) else CRYSTALS[kin - 1 if kin < 3 else 0]
        found[crystal] = found.get(crystal, 0) + 1
    assert make_of(piece).quality and could(0, piece) is not None
    return tuple(part for each in sorted(found.items()) for part in each)
