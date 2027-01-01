"""Modifiers: what makes one piece of gear unlike any other.

They come in three kinds of sum, and what they are worth follows from how they are added up:

- **flat** adds to what a thing does before anything else: 4 points of fire on every blow.
- **increased** adds up with every other increase of the same thing, and all of them together are one factor: 20% and 30% increased are 50%.
- **more** is a factor of its own, every time: 20% and 30% more are 56%. So these are rare.

And in four places:

- **prefixes** and **suffixes**, which any gear with magic in it may have. How many fit follows from its quality, see `ROOM`.
- **mythical** ones, which belong to what the piece is for. Every mythic piece has one to three.
- **unique** ones, which do something no number can. Rules ask for those by name, with `unique`. Some of them can be struck into a rune (`struck`), and a piece
  that takes such a rune is unique from then on. They come from nowhere else, and the others are only ever found.

**Critical hits** are the plainest case of all three. A weapon brings a value below one percent, bare hands bring none, and everything else works on that: see
`critical`.

**Power** is a word of its own: it makes the base of every kind of harm larger alike, so it is a factor beside all of the above. Amber has it.

A modifier is a row in `MODS`. A new one goes last, since gear knows them by number. What it changes is a word that rules ask about with `total`, so a new
word needs a question somewhere. How well it turned out is of 127: what the world makes ends at `USUAL`, and only runes go past it (runes.py).
The better the piece, the more each is worth in it (`RICH`).
"""

from dataclasses import dataclass
from functools import lru_cache
from random import Random
from typing import TYPE_CHECKING, Final, NamedTuple

from .things import (AMBER, ARMOUR, AXE, BEADS, BLOOD_CRYSTAL, BONE, BONE_CRYSTAL, BOOTS, BOW, COAT, DAGGERS, DEEP_CRYSTAL, DIAMOND, EMBER_CRYSTAL, EMBER_GLASS, EMBER_STAFF, EMERALD, FISTS,
                     FROST_CRYSTAL, GREATSWORD, HAMMER, HELM, HERB, HIDE, HORN_CRYSTAL, ICE, JELLY, LEGENDARY, LEGGINGS, MAGICAL, MOSS_GLASS, MOSS_STAFF, MYTHIC, PICK, QUALITIES, QUARTZ, RARE, RUBY, RUNE,
                     SAPPHIRE, SHIELD, SHOVEL, SLIME_CRYSTAL, SPECTRAL_HIDE, FROST_HIDE, INFERNAL_HIDE, STORM_FLUID, SULFUR, SWORD, TIDE_GLASS, TIDE_STAFF, UNIQUE, VOID_CRYSTAL, VOID_DUST, VOLCANIC, WAND, WING_CRYSTAL, RANK, Make, Mod, broken, chosen, family_of, make_of,
                     tier_of, unworn, WAR_HAMMER)

from . import metals
from .metals import lifted

if TYPE_CHECKING:
    from .life import Life

POINT: Final = 64  # as in life.py

FLAT, INCREASED, MORE = range(3)
PREFIX, SUFFIX, MYTHICAL, SINGULAR = range(4)
PLACES: Final = ("Prefix", "Suffix", "Mythical", "Unique")
ROOM: Final = ((0, 0, 0, 0), (1, 1, 0, 0), (2, 2, 0, 0), (2, 2, 0, 1), (3, 3, 0, 1), (3, 3, 3, 2))  # by quality: how many in each place at most
RICH: Final = (100, 100, 115, 125, 145, 175)  # and percent of what they are worth there
LEAST: Final = (0, 1, 2, 2, 4, 3)  # prefixes and suffixes together that one has at least, when it becomes that
USUAL: Final = 64  # the best roll there is without a rune
BEST: Final = 127

EDGED: Final = (SWORD, GREATSWORD, DAGGERS)
BLADES, BOWS, SPELLS, FAITH = (*EDGED, WAR_HAMMER), (BOW,), (WAND, EMBER_STAFF, TIDE_STAFF, MOSS_STAFF), (BEADS,)
STAVES: Final = (EMBER_STAFF, TIDE_STAFF, MOSS_STAFF)
WEAPONS: Final = (*BLADES, *BOWS, *SPELLS)
WORN, ARM, TOOLS = tuple(ARMOUR), (SHIELD,), (AXE, PICK, SHOVEL, HAMMER)


@dataclass(frozen=True, slots=True)
class Kind:
    """What a modifier is."""

    name: str  # what it calls a piece: before it for a prefix, after it for a suffix
    word: str  # what rules ask about
    how: int
    most: int  # at the best usual roll. Flat harm and health are in tenths of a point, everything else is percent or a plain number
    says: str
    fits: tuple[int, ...]  # families
    tags: tuple[str, ...]  # what draws it out of a crystal
    place: int
    struck: bool = False  # can be on a rune, though it is unique


_HARM: Final = ("force", "fire", "cold", "shock")
_ENERGIES: Final = (0, 1, 2, 4)  # what those are to energy.py, which reads what is in here
_ALL: Final = (*WEAPONS, *FAITH, *WORN, SHIELD)
STRONGEST: Final = ("deflection", "suppression", "emission")  # of these only the best counts, however many there are
CEILING: Final = 4000  # points, divided by how strong one of those is: what no blow gets past
NO_BREATH, NO_CLIMATE = 200, 100  # how strong suppression has to be for nobody to need any, and emission for no climate to harm
MODS: Final[tuple[Kind, ...]] = (
    Kind("Heavy", "force", FLAT, 40, "+{} force to every blow", WEAPONS, ("force",), PREFIX),
    Kind("Smouldering", "fire", FLAT, 45, "+{} fire to every blow", WEAPONS, ("fire",), PREFIX),
    Kind("Rimed", "cold", FLAT, 45, "+{} cold to every blow", WEAPONS, ("cold",), PREFIX),
    Kind("Brutal", "force", INCREASED, 45, "{}% increased force", (*BLADES, *BOWS), ("force",), PREFIX),
    Kind("Burning", "fire", INCREASED, 55, "{}% increased fire", WEAPONS, ("fire",), PREFIX),
    Kind("Freezing", "cold", INCREASED, 55, "{}% increased cold", WEAPONS, ("cold",), PREFIX),
    Kind("Fierce", "harm", INCREASED, 35, "{}% increased harm of every kind", WEAPONS, ("force", "fire", "cold", "shock"), PREFIX),
    Kind("Merciless", "harm", MORE, 12, "{}% more harm", WEAPONS, ("force", "blood"), PREFIX),
    Kind("Hale", "health", FLAT, 250, "+{} health", (*WORN, SHIELD), ("blood",), PREFIX),
    Kind("Tireless", "stamina", FLAT, 250, "+{} stamina", (*WORN, *BLADES), ("speed", "blood"), PREFIX),
    Kind("Deep", "mana", FLAT, 300, "+{} mana", (*WORN, *SPELLS, *FAITH), ("mind",), PREFIX),
    Kind("Plated", "guard", INCREASED, 60, "{}% increased guard", (*WORN, SHIELD), ("guard",), PREFIX),
    Kind("Busy", "toil", INCREASED, 50, "Works {}% faster", TOOLS, ("craft", "speed"), PREFIX),
    Kind("Lucky", "find", INCREASED, 35, "{}% chance to find as much again", (AXE, PICK, SHOVEL), ("craft",), PREFIX),
    Kind("Ringing", "smith", INCREASED, 60, "Runes made with it turn out {}% better", (HAMMER,), ("craft", "force", "fire", "cold", "guard", "speed", "mind", "blood"), PREFIX),
    Kind("of haste", "pace", INCREASED, 22, "{}% increased speed of blows", WEAPONS, ("speed",), SUFFIX),
    Kind("of thirst", "leech", FLAT, 35, "Gives back {}% of its harm as health", (*BLADES, *BOWS), ("blood",), SUFFIX),
    Kind("of ease", "ease", INCREASED, 40, "Stamina and mana go {}% further", (*WEAPONS, *FAITH), ("speed", "mind"), SUFFIX),
    Kind("of breadth", "wide", INCREASED, 35, "{}% increased reach of what bursts", SPELLS, ("fire", "cold", "mind"), SUFFIX),
    Kind("of the wall", "ward force", FLAT, 14, "Takes {}% off force", (*WORN, SHIELD), ("guard", "force"), SUFFIX),
    Kind("of the hearth", "ward fire", FLAT, 24, "Takes {}% off heat", (*WORN, SHIELD), ("fire",), SUFFIX),
    Kind("of the thaw", "ward cold", FLAT, 24, "Takes {}% off cold", (*WORN, SHIELD), ("cold",), SUFFIX),
    Kind("of the mine", "ward blast", FLAT, 24, "Takes {}% off blasts", (*WORN, SHIELD), ("guard",), SUFFIX),
    Kind("of the road", "speed", INCREASED, 9, "{}% increased speed on foot", WORN, ("speed",), SUFFIX),
    Kind("of rest", "rest", INCREASED, 35, "Meditation gives back {}% more", (*WORN, *FAITH, *STAVES), ("mind", "blood"), SUFFIX),
    Kind("of learning", "learn", INCREASED, 16, "You learn {}% faster", (*WORN, *FAITH, *TOOLS), ("mind", "craft"), SUFFIX),
    Kind("of ages", "lasts", INCREASED, 120, "Lasts {}% longer", (*WEAPONS, *FAITH, *WORN, SHIELD, *TOOLS), ("craft", "guard", "force"), SUFFIX),
    Kind("", "harm", MORE, 24, "{}% more harm", WEAPONS, (), MYTHICAL),
    Kind("", "fire from force", FLAT, 26, "Gains {}% of its harm again, as fire", (*BLADES, *BOWS), (), MYTHICAL),
    Kind("", "cold from force", FLAT, 26, "Gains {}% of its harm again, as cold", (*BLADES, *BOWS), (), MYTHICAL),
    Kind("", "pace", MORE, 14, "{}% more speed of blows", WEAPONS, (), MYTHICAL),
    Kind("", "ease", MORE, 26, "Mana goes {}% further, after everything else", SPELLS, (), MYTHICAL),
    Kind("", "wide", MORE, 30, "{}% more reach of what bursts", SPELLS, (), MYTHICAL),
    Kind("", "less", FLAT, 9, "{}% less harm of every kind comes through", (*WORN, SHIELD), (), MYTHICAL),
    Kind("", "health", MORE, 9, "{}% more health", WORN, (), MYTHICAL),
    Kind("", "stamina", MORE, 14, "{}% more stamina", WORN, (), MYTHICAL),
    Kind("", "guard", MORE, 45, "{}% more guard", (SHIELD,), (), MYTHICAL),
    Kind("", "mana", MORE, 20, "{}% more mana", (SHIELD, *FAITH), (), MYTHICAL),
    Kind("", "rest", MORE, 25, "Meditation gives back {}% more, after everything else", FAITH, (), MYTHICAL),
    Kind("", "learn", MORE, 12, "You learn {}% faster, after everything else", (*FAITH, *TOOLS), (), MYTHICAL),
    Kind("", "toil", MORE, 40, "Works {}% faster, after everything else", TOOLS, (), MYTHICAL),
    Kind("", "find", INCREASED, 45, "{}% chance to find as much again", (AXE, PICK, SHOVEL), (), MYTHICAL),
    Kind("", "smith", MORE, 40, "Runes made with it turn out {}% better, after everything else", (HAMMER,), (), MYTHICAL),
    Kind("", "throws fire", FLAT, 65, "A hard swing throws a ball of fire, {}% as strong as the blow. It costs 4 mana", BLADES, (), SINGULAR),
    Kind("", "ghost stairs", FLAT, 14, "Its art, [art]: {} ghost steps climb the way you look, and stand for a minute", STAVES, (), SINGULAR),
    Kind("", "wary light", FLAT, 60, "Shines white. Orange when something hungry or a pool is within {} m, and red when it is close", (WAND, BEADS), (), SINGULAR),
    Kind("", "splits", FLAT, 75, "Two more arrows fly beside the first, {}% as strong", BOWS, (), SINGULAR),
    Kind("", "last breath", FLAT, 40, "What would fell you leaves you with {} health instead, once in ten minutes", (COAT,), (), SINGULAR),
    Kind("", "mirror", FLAT, 60, "Gives back {}% of what you block", (SHIELD,), (), SINGULAR),
    Kind("", "treads water", FLAT, 1, "You walk on water", (BOOTS,), (), SINGULAR),
    Kind("Keen", "critical", FLAT, 20, "+{}% to the critical chance of the weapon itself", (*WEAPONS, *FAITH), ("keen", "speed"), PREFIX),
    Kind("Deadly", "critical", INCREASED, 70, "{}% increased chance of a critical hit", (*WEAPONS, *FAITH), ("keen", "force"), PREFIX),
    Kind("of ruin", "ruin", FLAT, 40, "Critical hits add {}% more of the blow", (*WEAPONS, *FAITH), ("keen", "blood"), SUFFIX),
    Kind("", "critical", MORE, 18, "{}% more chance of a critical hit", (*WEAPONS, *FAITH), (), MYTHICAL),
    Kind("of the ghost slab", "ghost slab", FLAT, 30, "[jump] again in the air: a slab of spirit under your feet. It holds anyone, for up to {} s", (BOOTS,), ("speed", "mind"), SINGULAR, True),
    Kind("of wings", "glide", FLAT, 100, "Hold [jump] in the air to glide, and press it to climb. {}% of the usual strength", (COAT,), ("speed",), SINGULAR, True),
    Kind("of power", "power", FLAT, 8, "{}% Power: more harm of every kind, whatever it is made of", WEAPONS, ("force", "fire", "cold", "power"), SINGULAR, True),
    Kind("of infinite deflection", "deflection", FLAT, 100, "However hard a blow, less than {} points of it land", _ALL, ("guard", "force"), SINGULAR, True),
    Kind("of infinite suppression", "suppression", FLAT, 100, "However large a blast, less than {} points of it land. Your breath lasts {}", _ALL, ("guard", "blood"), SINGULAR, True),
    Kind("of infinite emission", "emission", FLAT, 100, "However hot or cold, less than {} points of a blow of it land, and {}", _ALL, ("fire", "cold"), SINGULAR, True),
    Kind("of the hawk", "critical", INCREASED, 45, "{}% increased chance of a critical hit", (*WORN, SHIELD), ("keen", "speed"), SUFFIX),
    Kind("Cruel", "ruin", INCREASED, 16, "{}% increased harm of critical hits", (*WEAPONS, *FAITH, *WORN), ("keen", "blood"), PREFIX),
    Kind("", "poise", MORE, 6, "{}% more chance of a critical hit, whatever is in your hand", WORN, (), MYTHICAL),
    Kind("", "ruin", MORE, 20, "{}% more harm of critical hits", (*WEAPONS, *FAITH), (), MYTHICAL),
    Kind("of the keen eye", "critical", MORE, 15, "{}% more chance of a critical hit", (*WEAPONS, *FAITH), ("keen",), SINGULAR, True),
    Kind("Crackling", "shock", FLAT, 45, "+{} lightning to every blow. It holds what it hits for a moment", WEAPONS, ("shock",), PREFIX),
    Kind("Thundering", "shock", INCREASED, 55, "{}% increased lightning", WEAPONS, ("shock",), PREFIX),
    Kind("of the calm", "ward shock", FLAT, 24, "Takes {}% off lightning", (*WORN, SHIELD), ("shock",), SUFFIX),
    Kind("", "shock from force", FLAT, 26, "Gains {}% of its harm again, as lightning", (*BLADES, *BOWS), (), MYTHICAL),
    # Levels. Each sits on two or three pieces at most, or a whole suit of one would be worth more than what somebody has learned.
    Kind("Warlike", "attacking level", FLAT, 5, "+{} to Attacking", (*BLADES, HELM), ("force", "keen"), PREFIX),
    Kind("Steadfast", "defending level", FLAT, 5, "+{} to Defending", (SHIELD, COAT), ("guard",), PREFIX),
    Kind("Hunting", "ranging level", FLAT, 5, "+{} to Ranging", (*BOWS, HELM), ("keen", "speed"), PREFIX),
    Kind("Arcane", "magics level", FLAT, 5, "+{} to Magics", (*SPELLS, COAT), ("mind", "fire", "cold", "shock"), PREFIX),
    Kind("of silence", "meditation level", FLAT, 5, "+{} to Meditation", (*FAITH, HELM), ("mind",), SUFFIX),
    Kind("of the snare", "trapping level", FLAT, 5, "+{} to Trapping", (BOOTS, LEGGINGS), ("craft", "speed"), SUFFIX),
    Kind("of the ox", "health level", FLAT, 5, "+{} to Health", (LEGGINGS, SHIELD), ("blood",), SUFFIX),
    Kind("of the long road", "endurance level", FLAT, 5, "+{} to Endurance", (BOOTS, LEGGINGS), ("speed", "blood"), SUFFIX),
    Kind("of the harvest", "gathering level", FLAT, 6, "+{} to Gathering", (SHOVEL, BOOTS), ("craft",), SUFFIX),
    Kind("of the woods", "woodcutting level", FLAT, 8, "+{} to Woodcutting", (AXE,), ("craft",), SUFFIX),
    Kind("of the vein", "mining level", FLAT, 8, "+{} to Mining", (PICK,), ("craft",), SUFFIX),
    Kind("of the forge", "smithing level", FLAT, 8, "+{} to Smithing", (HAMMER,), ("craft", "fire"), SUFFIX),
    Kind("of the bench", "crafting level", FLAT, 8, "+{} to Crafting", (HAMMER,), ("craft",), SUFFIX),
    Kind("", "every level", FLAT, 2, "+{} to every skill", (*WORN, SHIELD, *FAITH), (), MYTHICAL),
    # What a blow does beside the harm: see blows.py.
    Kind("Jagged", "gouges", INCREASED, 60, "What it hits bleeds {}% longer", (*EDGED, *BOWS), ("force", "blood"), PREFIX),
    Kind("Crushing", "breaks", INCREASED, 60, "{}% more of a blow goes into the bones", BLADES, ("force",), PREFIX),
    Kind("of the ram", "pushes", INCREASED, 80, "Shoves {}% harder", (*BLADES, *BOWS), ("force", "speed"), SUFFIX),
    # Of the void: what hides, and what swallows magic. On mistral each is twice as strong: see metals.py.
    Kind("Faded", "unseen", FLAT, 9, "What lives out there notices you from {}% less far", WORN, ("void",), PREFIX),
    Kind("Hollow", "drinks", FLAT, 40, "Gives back {}% of its harm as mana", BLADES, ("void",), PREFIX),
    Kind("of the void", "diffusion", FLAT, 40, "Magic Diffusion Rating: +{}%", (*WORN, SHIELD), ("void",), SUFFIX),
)
NUMBER: Final = {(kind.word, kind.how, kind.place): i + 1 for i, kind in enumerate(MODS)}

# What may be thrown at a piece, any number of it: the kinds of modifier it draws, and how much it adds.
REAGENTS: Final[dict[int, tuple[tuple[str, ...], int]]] = {
    EMBER_CRYSTAL: (("fire",), 10), FROST_CRYSTAL: (("cold",), 10), BONE_CRYSTAL: (("force", "guard"), 10), BLOOD_CRYSTAL: (("blood",), 10), WING_CRYSTAL: (("speed", "mind"), 10),
    DEEP_CRYSTAL: (("cold", "guard", "blood"), 30), SLIME_CRYSTAL: (("mind", "craft"), 10), HORN_CRYSTAL: (("force", "speed"), 10),
    EMBER_GLASS: (("fire",), 3), TIDE_GLASS: (("cold",), 3), MOSS_GLASS: (("blood", "mind"), 3), DIAMOND: (("force", "guard"), 8), RUBY: (("fire",), 6), SAPPHIRE: (("cold",), 6),
    EMERALD: (("blood", "mind"), 6), SULFUR: (("fire",), 1), VOLCANIC: (("fire", "guard"), 1), ICE: (("cold",), 1), BONE: (("force",), 1), HIDE: (("guard",), 1), HERB: (("blood",), 1),
    JELLY: (("mind", "craft"), 1), AMBER: (("power", "force", "fire", "cold", "shock"), 6),
    SPECTRAL_HIDE: (("shock",), 12), FROST_HIDE: (("cold",), 12), INFERNAL_HIDE: (("fire",), 12), STORM_FLUID: (("shock",), 8), QUARTZ: (("keen",), 8), VOID_CRYSTAL: (("void",), 10), VOID_DUST: (("void",), 5)}
CRYSTALS: Final = (EMBER_CRYSTAL, FROST_CRYSTAL, BONE_CRYSTAL, BLOOD_CRYSTAL, WING_CRYSTAL, DEEP_CRYSTAL, SLIME_CRYSTAL, HORN_CRYSTAL)
LIKELY_RARE, LIKELY_LEGEND = 70, 420  # of what is thrown in, for even odds
MOST_KEPT: Final = 75  # percent that all wards together can take off
MOST_UNSEEN: Final = 60  # and by how many percent nearer anything has to be to notice somebody
MOST_DIFFUSED: Final = 400  # and the highest Magic Diffusion Rating, in thousandths


class Sums(NamedTuple):
    """Everything about one word, added up as it has to be."""

    flat: int = 0
    increased: int = 0
    more: int = 100  # percent, all of them multiplied

    def of(self, amount: int, flat: int = 1) -> int:
        """What an amount becomes. `flat` is what one of the flat ones is worth in its units."""
        return (amount + self.flat * flat) * (100 + self.increased) * self.more // 10_000


NONE: Final = Sums()


def worth(kind: Kind, roll: int, quality: int) -> int:
    """How much of it there is."""
    return max(kind.most * (8 + roll) * RICH[quality] // ((8 + USUAL) * 100), 1)


def amount(thing: int, mod: Mod) -> int:
    kind = MODS[mod.which - 1]
    return lifted(thing, worth(kind, mod.roll, make_of(thing).quality), "void" in kind.tags)


def shown(kind: Kind, much: int) -> str:
    """In words. Harm, health and the like are kept in tenths."""
    tenths = kind.how == FLAT and kind.word in (*_HARM, "health", "stamina", "mana", "leech", "drinks", "diffusion")
    if kind.word == "critical" and kind.how == FLAT:  # that one is in hundredths
        return kind.says.format(f"{much / 100:g}")
    also = ("for ever" if much >= NO_BREATH else f"{NO_BREATH / (NO_BREATH - much):.1f} times as long") if kind.word == "suppression" else (
        "no climate harms you" if much >= NO_CLIMATE else "climates wear on you less")
    return kind.says.format(f"{much / 10:g}" if tenths else CEILING // much if kind.word in STRONGEST else much, also)


def strikes(which: int) -> bool:
    """Can this be on a rune?"""
    return MODS[which - 1].place in (PREFIX, SUFFIX) or MODS[which - 1].struck


def does(thing: int) -> list[tuple[int, str]]:
    """Every modifier of a piece, by its place, in words."""
    found = [(MODS[mod.which - 1], amount(thing, mod)) for mod in make_of(thing).mods]
    return [(kind.place, shown(kind, much)) for kind, much in sorted(found, key=lambda each: -each[0].place)]


def allowed(thing: int) -> bool:
    """Could this be?"""
    made = make_of(thing)
    if len({mod.which for mod in made.mods}) != len(made.mods) or any(mod.which > len(MODS) for mod in made.mods):
        return False
    if family_of(thing) == RUNE:
        return len(made.mods) == 1 and not made.quality and strikes(made.mods[0].which)
    if any(family_of(thing) not in MODS[mod.which - 1].fits or mod.roll > BEST for mod in made.mods):
        return False
    return all(_in(made, place) <= most for place, most in enumerate(ROOM[made.quality]))


def _in(made: Make, place: int) -> int:
    return sum(MODS[mod.which - 1].place == place for mod in made.mods)


def titled(made: Make) -> tuple[str, str]:
    """What stands before and after its name."""
    first = next((MODS[mod.which - 1].name for mod in made.mods if MODS[mod.which - 1].place == PREFIX), "")
    last = next((" " + MODS[mod.which - 1].name for mod in made.mods if MODS[mod.which - 1].place == SUFFIX), "")
    if family_of(made.plain) == RUNE:
        return first or "", last or (" " + MODS[made.mods[0].which - 1].name if not first else "")
    if family_of(made.plain) == HAMMER:
        return ("infused" if made.quality == MAGICAL else f"{QUALITIES[made.quality]} infused"), ""
    return (first or "magical", last) if made.quality == MAGICAL else (QUALITIES[made.quality], "")


# What somebody has on them.


@lru_cache(maxsize=4096)
def _on(bag: tuple[int, ...], picked: tuple[int, ...], held: int) -> tuple[int, ...]:
    from .life import Life
    life = Life(bag=bag, picked=picked)
    return chosen(life, held) if held != FISTS else 0, chosen(life, SHIELD) if held in (SWORD, WAND, BEADS, FISTS) else 0


@lru_cache(maxsize=4096)
def _added(pieces: tuple[int, ...]) -> dict[str, Sums]:
    out: dict[str, Sums] = {}
    for thing in pieces:
        for mod in make_of(thing).mods:
            kind, much, was = MODS[mod.which - 1], amount(thing, mod), out.get(MODS[mod.which - 1].word, NONE)
            if kind.how == FLAT:
                # What takes a part off is a factor each time, so two never add up to everything.
                was = was._replace(flat=100 - (100 - was.flat) * (100 - much) // 100 if kind.word == "less" else
                                   max(was.flat, much) if kind.word in STRONGEST else was.flat + much)
            elif kind.how == INCREASED:
                was = was._replace(increased=was.increased + much)
            else:
                was = was._replace(more=was.more * (100 + much) // 100)
            out[kind.word] = was
    return out


def total(life: "Life", word: str) -> Sums:
    """Everything they wear and hold that says something about a word."""
    if life.bag and max(life.bag) >> 67 == 0:  # nobody here has any
        return NONE
    pieces = (*life.worn, *_on(life.bag, life.picked, life.held))
    return _added(tuple(unworn(thing) for thing in pieces if thing and not broken(thing))).get(word, NONE)


def levels(life: "Life", skill: str) -> int:
    """How many levels all that adds to one of their skills."""
    return total(life, f"{skill} level").flat + total(life, "every level").flat


def unique(life: "Life", word: str) -> int:
    """How much of something no number can say, or 0."""
    return total(life, word).flat


def unseen(life: "Life") -> int:
    """By how many percent nearer something has to be to notice them."""
    return min(unique(life, "unseen"), MOST_UNSEEN)


def diffusion(life: "Life") -> int:
    """Their Magic Diffusion Rating, in thousandths: what is taken off a spell as it hits."""
    return min(metals.gives(life.worn, "diffusion") + unique(life, "diffusion"), MOST_DIFFUSED)


def of_tool(tool: int, word: str) -> Sums:
    return _added((unworn(tool),)).get(word, NONE) if tool and not broken(tool) else NONE


def lengthened(made: Make) -> int:
    """Percent of its usual uses that a piece has in it."""
    return 100 + sum(lifted(made.plain, worth(MODS[mod.which - 1], mod.roll, made.quality)) for mod in made.mods if MODS[mod.which - 1].word == "lasts")


def power(life: "Life") -> int:
    """Percent that everything they do harm with is stronger by, whatever it is made of."""
    from .gems import sum_of
    return sum_of(life, "power") + sum_of(life, "aura") + unique(life, "power")


# What a weapon brings to a critical hit, in thousandths of a percent: a wooden one, and one of mithril. Bare hands bring nothing. It is a value and no more than
# that. Whatever is increased goes by it, however much there is, so nothing comes of nothing, and a little comes of a little. See `critical`.
CRITICAL: Final = {**dict.fromkeys(BLADES, (300, 500)), BOW: (200, 400), WAND: (0, 200), **dict.fromkeys((*STAVES, BEADS), (0, 100))}
SUREST: Final = 75_000  # thousandths of a percent. No blow is ever certain to be one
RUIN: Final = 100  # percent of the whole blow that comes on top of it then. With this it is twice as hard
PRACTISED: Final = {**dict.fromkeys(BLADES, "attacking"), BOW: "ranging", WAND: "magics", **dict.fromkeys(STAVES, "magics"), BEADS: "meditation"}


def by_itself(family: int, tier: int) -> int:
    """What a plain weapon brings, in thousandths of a percent."""
    low, high = CRITICAL.get(family, (0, 0))
    return low + (high - low) * RANK[tier] // 5


class Keenness(NamedTuple):
    """How a chance came about, for whoever wants to look at the sum."""

    base: int  # thousandths of a percent: the weapon, and what is flat
    increased: int  # percent, all of it together
    more: int  # percent, all of it multiplied
    chance: int  # thousandths of a percent
    harm: int  # percent of the usual that such a blow does


def critical(life: "Life") -> Keenness:
    """How likely their next blow is to be one, and how hard it is then. Every kind of harm in it is, so all that Power made larger is made larger again.

    The weapon brings a value, below one percent. Every increase there is adds up and is taken of that value: a hundred percent increased is the value once more.
    What is more takes the outcome of all that, each time again. So the first increase does the most, and the last bit of more is worth more than all of them.
    """
    from .gems import sum_of
    if life.held not in CRITICAL:
        return Keenness(0, 0, 100, 0, 100 + RUIN)
    mine, sums, ruin = chosen(life, life.held), total(life, "critical"), total(life, "ruin")
    tier = tier_of(mine) if mine else 0 if life.survival else 2  # the tutorial lends one of bronze
    base = by_itself(life.held, tier) + sums.flat * 10
    more = sums.more * total(life, "poise").more // 100
    increased = life.able(PRACTISED[life.held]) + sums.increased + sum_of(life, "critical") + sum_of(life, "eye")
    return Keenness(base, increased, more, min(base * (100 + increased) * more // 10_000, SUREST),
                    100 + (RUIN + ruin.flat) * (100 + ruin.increased + sum_of(life, "ruin")) * ruin.more // 10_000)


def mighty(life: "Life", amount: int) -> int:
    """What Power makes of harm that comes from somewhere else than the weapon: a blow given back, or a guardian's."""
    return amount * (100 + power(life)) // 100


def capped(life: "Life", word: str, harm: int) -> int:
    """What is left of a harm behind one of the infinite modifiers, in 64ths of a point. A small one is hardly any smaller, and of a larger one ever less comes
    through, so that no harm, however large, gets past the ceiling."""
    strong = unique(life, word)
    most = CEILING * POINT // strong if strong else 0
    return harm * most // (harm + most) if strong else harm


_ARMS: Final = (*BLADES, FISTS)  # what goes by how strong somebody is


def honed(life: "Life", base: int, kind: int) -> tuple[int, int, int, int]:
    """What becomes of a blow, in 64ths of a point: its force, its fire, its cold and its lightning. `kind` is which of them it is made of to begin with."""
    from .gems import sum_of  # which reads what is in here
    more = 100 + power(life)
    base = base * more // 100
    parts: list[int] = []
    whole, gains = total(life, "harm"), (0, unique(life, "fire from force") + sum_of(life, "fire"), unique(life, "cold from force") + sum_of(life, "cold"), unique(life, "shock from force"))
    keen = whole.increased + sum_of(life, "keen") + (life.brawn if life.held in _ARMS else 0)
    for each, word in enumerate(_HARM):
        own = total(life, word)
        flat = (base if _ENERGIES[each] == kind else 0) + own.flat * POINT * more // 1000
        parts.append((flat * (100 + own.increased + keen) // 100 + base * gains[each] // 100) * own.more * whole.more // 10_000)
    return parts[0], parts[1], parts[2], parts[3]


def saved(life: "Life", amount: int) -> int:
    """What an effort costs somebody whose strength goes further."""
    sums = total(life, "ease")
    return amount * 10_000 // ((100 + sums.increased) * sums.more)


def quicker(life: "Life", ticks: int) -> int:
    """How long hands need until the next blow."""
    sums = total(life, "pace")
    return max(ticks * 10_000 // ((100 + sums.increased) * sums.more), ticks // 3)


# How they come about. Only the server rolls.


def pool(thing: int, place: int, tags: dict[str, int] | None = None) -> list[tuple[int, int]]:
    """What could still come to a piece in a place, and how likely each is: by its tags, or all alike without any. What only runes hold is not among it."""
    made, family = make_of(thing), family_of(thing)
    has = {mod.which for mod in made.mods}
    out: list[tuple[int, int]] = []
    for which, kind in enumerate(MODS, 1):
        if kind.place == place and family in kind.fits and which not in has and not kind.struck:
            likely = max((tags.get(tag, 0) for tag in kind.tags), default=0) if tags is not None else 10
            out += [(which, likely)] if likely else []
    return out


def with_mod(thing: int, mod: Mod) -> int:
    made = make_of(thing)
    return made._replace(mods=(*made.mods, mod)).number


def _roll(dice: Random, tries: int) -> int:
    return max(dice.randint(8, USUAL) for _ in range(max(tries, 1)))


def _one_more(thing: int, place: int, dice: Random, tries: int, tags: dict[str, int] | None = None) -> int:
    found = pool(thing, place, tags)
    if not found:
        return thing
    return with_mod(thing, Mod(dice.choices([which for which, _ in found], [likely for _, likely in found])[0], _roll(dice, tries)))


def blessed(thing: int, dice: Random, tries: int = 1) -> int:
    """Give a piece that came into the world with its quality the modifiers that belong to it."""
    quality = make_of(thing).quality
    singular, some = dice.choices((0, 1, 2), (60, 30, 10))[0], dice.randint
    prefixes, suffixes, mythical, unique_ = {MAGICAL: (some(0, 1), some(0, 1), 0, 0), RARE: (some(1, 2), some(1, 2), 0, 0), UNIQUE: (some(0, 1), some(1, 2), 0, 1),
                                             LEGENDARY: (some(1, 3), some(2, 3), 0, min(singular, 1)), MYTHIC: (some(0, 3), some(1, 3), some(1, 3), singular)}.get(quality, (0, 0, 0, 0))
    for place, many in ((MYTHICAL, mythical), (SINGULAR, unique_), (PREFIX, prefixes), (SUFFIX, suffixes)):
        for _ in range(many):
            thing = _one_more(thing, place, dice, tries)
    return thing


def lined(thing: int, lining: int, dice: Random) -> int:
    """The hide in it has its say: one modifier at least is of its kind, if such a piece can have one."""
    tags, _ = drawn((lining, 1) if lining else ())
    if not tags or any(tag in tags for mod in make_of(thing).mods for tag in MODS[mod.which - 1].tags):
        return thing
    found = [each for place in (PREFIX, SUFFIX) for each in pool(thing, place, tags)]
    if not found:
        return thing
    mod, made = Mod(dice.choice(found)[0], _roll(dice, 2)), make_of(thing)
    there = [each for each in made.mods if MODS[each.which - 1].place == MODS[mod.which - 1].place]
    if len(there) >= ROOM[made.quality][MODS[mod.which - 1].place]:  # something makes way for it, however good that was
        made = made._replace(mods=tuple(each for each in made.mods if each != min(there, key=lambda each: each.roll)))
    return made._replace(mods=(*made.mods, mod)).number


def drawn(row: tuple[int, ...]) -> tuple[dict[str, int], int]:
    """What a heap of reagents, a thing and how many by turns, draws, and how much it is altogether."""
    tags: dict[str, int] = {}
    much = 0
    for thing, many in zip(row[::2], row[1::2], strict=True):
        if thing in REAGENTS:
            names, each = REAGENTS[thing]
            much += each * many
            for name in names:
                tags[name] = tags.get(name, 0) + each * many
    return tags, much


def odds(much: int, level: int) -> tuple[int, int, int, int]:
    """In a thousand, how likely so much makes a plain piece at least rare, legendary, unique instead, or mythic."""
    much = much * (20 + level) // 20
    return (much * 1000 // (much + LIKELY_RARE), much * 1000 // (much + LIKELY_LEGEND) if much >= 60 else 0, much * 1000 // (much + 2500), min(much // 60, 60))


def rune_fits(rune: int, thing: int) -> bool:
    return bool(make_of(rune).mods) and family_of(thing) in MODS[make_of(rune).mods[0].which - 1].fits


def crowded(rune: int, thing: int) -> bool:
    """Is this a unique rune, and the piece already has something unique in it that would not make way?"""
    mod, made = make_of(rune).mods[0], make_of(thing)
    there = [each for each in made.mods if MODS[each.which - 1].place == SINGULAR]
    same = next((each for each in there if each.which == mod.which), None)
    return MODS[mod.which - 1].place == SINGULAR and (same.roll >= mod.roll if same else len(there) >= ROOM[max(made.quality, UNIQUE)][SINGULAR])


def infused(thing: int, row: tuple[int, ...], level: int, dice: Random) -> int:
    """What comes of throwing all that at a piece. It never gets worse in quality. A full place loses its weakest to a newcomer, if that is any better."""
    tags, much = drawn(row)
    runes = [each for each in row[::2] if family_of(each) == RUNE and rune_fits(each, thing)]
    made = make_of(thing)
    rare, legend, singular, mythic = odds(much, level)
    quality = max(made.quality, UNIQUE if any(MODS[make_of(each).mods[0].which - 1].place == SINGULAR for each in runes) else MAGICAL)
    if much and dice.randrange(1000) < rare:
        quality = max(quality, RARE)
    if much and dice.randrange(1000) < singular:
        quality = max(quality, UNIQUE)
    if much and dice.randrange(1000) < legend:
        quality = max(quality, LEGENDARY)
    if much and dice.randrange(1000) < mythic:
        quality = MYTHIC
    risen = quality > made.quality
    slots = max(made.slots, min(1 + (quality >= RARE) + (quality >= LEGENDARY), 3)) if risen and family_of(thing) != HAMMER else made.slots
    thing = made._replace(quality=quality, slots=slots).number
    for rune in runes:
        thing = _put(thing, make_of(rune).mods[0])
    if risen and quality >= UNIQUE and quality != LEGENDARY or risen and quality == LEGENDARY and dice.randrange(2):
        thing = _one_more(thing, SINGULAR, dice, 1) if not _in(make_of(thing), SINGULAR) else thing
    if risen and quality == MYTHIC:
        for _ in range(dice.randint(1, 3)):
            thing = _one_more(thing, MYTHICAL, dice, 1)
    tries = 1 + (much * (20 + level) // 20 // 25).bit_length()
    for _ in range(min(1 + (much >= 40) + (much >= 120) + (much >= 360) + (much >= 1000), 5) if tags else 0):
        places = [place for place in (PREFIX, SUFFIX) if pool(thing, place, tags)]
        if not places:
            break
        open_ = [place for place in places if _in(make_of(thing), place) < ROOM[quality][place]]
        place = dice.choice(open_ or places)
        found = pool(thing, place, tags)
        which = dice.choices([which for which, _ in found], [likely for _, likely in found])[0]
        thing = _put(thing, Mod(which, _roll(dice, tries)))
    while risen and _in(make_of(thing), PREFIX) + _in(make_of(thing), SUFFIX) < LEAST[quality]:  # a better piece has more in it, drawn or not
        places = [place for place in (PREFIX, SUFFIX) if _in(make_of(thing), place) < ROOM[quality][place]]
        drawn_ = [place for place in places if pool(thing, place, tags)]
        now = _one_more(thing, dice.choice(drawn_ or places), dice, tries, tags if drawn_ else None)
        if now == thing:
            break
        thing = now
    return thing


def _put(thing: int, mod: Mod) -> int:
    """Into its place. The same one again only counts if it is better, and where there is no room the weakest makes way."""
    made, place = make_of(thing), MODS[mod.which - 1].place
    same = next((each for each in made.mods if each.which == mod.which), None)
    if same is not None:
        return made._replace(mods=(*(each for each in made.mods if each != same), mod)).number if mod.roll > same.roll else thing
    there = [each for each in made.mods if MODS[each.which - 1].place == place]
    if len(there) >= ROOM[made.quality][place]:
        weakest = min(there, key=lambda each: (each.roll, each.which))
        if weakest.roll >= mod.roll:
            return thing
        return made._replace(mods=(*(each for each in made.mods if each != weakest), mod)).number
    return with_mod(thing, mod)
