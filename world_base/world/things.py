"""What people carry, what it is made of, and what it is made into.

A thing is a number. Below 1,000 it is a material. From 1,000 on it is gear: a family, and how good the stuff is that
it was made of. What sets one sword apart from the next, its magic, the gems in it and how worn it is, stands in the
higher bits of the same number, see `Make`. A bag is a row of numbers, a thing and how many of it by turns, and part of a player's sealed state,
so nobody can have what they did not come by.

To add a material, a kind of gear or a recipe, add a row. The menus read these tables.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Final, NamedTuple

from .life import Life

MOST: Final = 9999  # of one thing
HOLDS: Final = 4  # magma in one crucible
KINDS_MOST: Final = 100  # different things in one bag

MATERIALS: Final = (
    "nothing", "wood", "stick", "fibre", "stone", "flint", "herb", "mushroom", "berries", "hide", "bone", "jelly", "earth", "coal",
    "copper ore", "tin ore", "iron ore", "mithril ore", "plank", "cord", "leather", "brick", "charcoal", "copper bar", "bronze bar",
    "iron bar", "steel bar", "mithril bar", "arrow", "red draught", "green draught", "blue draught", "ember glass", "tide glass", "moss glass",
    "volcanic rock", "glass", "crucible", "magma", "boat", "engine", "lamp", "spirit lamp", "ice", "raw meat", "roast meat", "stew", "flask", "water flask",
    "canvas", "blimp", "diamond", "ruby", "sapphire", "emerald", "sulfur",
    "ember crystal", "frost crystal", "bone crystal", "blood crystal", "wing crystal", "deep crystal", "slime crystal", "horn crystal",
    "amber", "quartz",
    "bottled sprite", "bottled sulfuric sprite", "bottled calcite sprite", "bottled thermite sprite", "blasting charge", "frost bomb", "thermite charge", "storm jar",
    "spectral hide", "frost hide", "infernal hide", "greens", "bandage", "splint",
    "war draught", "hunt draught", "mind draught", "work draught", "forge draught",
    "cotton", "wool", "cloth",
    "orthralite ore", "instral ore", "astral", "resonium ore", "void crystal", "void dust",
    "orthralite bar", "instral bar", "mistral bar", "orichalcum bar", "resonium bar", "astral-steel bar", "darksteel bar",
    "hand torch", "slime lantern", "crystal lantern", "seaweed")  # new ones go last: a bag in a save knows them by number
(NOTHING, WOOD, STICK, FIBRE, STONE, FLINT, HERB, MUSHROOM, BERRIES, HIDE, BONE, JELLY, EARTH, COAL, COPPER_ORE, TIN_ORE, IRON_ORE,
 MITHRIL_ORE, PLANK, CORD, LEATHER, BRICK, CHARCOAL, COPPER, BRONZE, IRON, STEEL, MITHRIL, ARROW, RED, GREEN, BLUE, EMBER_GLASS,
 TIDE_GLASS, MOSS_GLASS, VOLCANIC, GLASS, CRUCIBLE, MOLTEN, BOAT, ENGINE, LAMP,
 SPIRIT_LAMP, ICE, RAW_MEAT, ROAST_MEAT, STEW, FLASK, FULL_FLASK, CANVAS, BLIMP, DIAMOND, RUBY, SAPPHIRE, EMERALD, SULFUR,
 EMBER_CRYSTAL, FROST_CRYSTAL, BONE_CRYSTAL, BLOOD_CRYSTAL, WING_CRYSTAL, DEEP_CRYSTAL, SLIME_CRYSTAL, HORN_CRYSTAL,
 AMBER, QUARTZ,
 STORM_FLUID, SULFUR_FLUID, CALCITE_FLUID, THERMITE_FLUID, BLASTING, FROST_BOMB, THERMITE, STORM_JAR,
 SPECTRAL_HIDE, FROST_HIDE, INFERNAL_HIDE, GREENS, BANDAGE, SPLINT,
 WAR_DRAUGHT, HUNT_DRAUGHT, MIND_DRAUGHT, WORK_DRAUGHT, FORGE_DRAUGHT,
 COTTON, WOOL, CLOTH,
 ORTHRALITE_ORE, INSTRAL_ORE, ASTRAL, RESONIUM_ORE, VOID_CRYSTAL, VOID_DUST,
 ORTHRALITE, INSTRAL, MISTRAL, ORICHALCUM, RESONIUM, ASTRAL_STEEL, DARKSTEEL,
 HAND_TORCH, SLIME_LANTERN, CRYSTAL_LANTERN, SEAWEED) = range(len(MATERIALS))

LININGS: Final = (SPECTRAL_HIDE, FROST_HIDE, INFERNAL_HIDE)  # what may be worked into a piece as it is made: see gems.forged

GEAR: Final = 1000  # until save 2 it was 100: see store.py
STUFFS_MOST: Final = 40  # so many kinds of stuff each family has numbers for: metals, hides and cloth. Until save 3 it was 10
# What gear is made of. A piece knows it by its place in here, so new ones go last, and the place says nothing about which is better: that is `RANK`.
TIERS: Final = ("wooden", "stone", "bronze", "iron", "steel", "mithril",  # and for armour the first is cloth, the second leather
                "orthralite", "instral", "mistral", "orichalcum", "resonium", "astral-steel", "darksteel")
RANK: Final = (0, 1, 2, 3, 4, 5, 6, 7, 8, 8, 9, 9, 4)  # two of the same are equally high, and a choice
SMITHING: Final = (0, 0, 2, 8, 16, 28, 38, 48, 62, 62, 85, 85, 24)  # the level it takes to work it
FOUND_MOST: Final = 5  # the best stuff that anybody but a player carries, by rank. What is better has to be made
STUFF: Final = (PLANK, STONE, BRONZE, IRON, STEEL, MITHRIL, ORTHRALITE, INSTRAL, MISTRAL, ORICHALCUM, RESONIUM, ASTRAL_STEEL, DARKSTEEL)
WORTH: Final = (60, 80, 100, 130, 165, 215, 250, 285, 330, 370, 400, 400, 165)  # percent of what bronze does
FAMILIES: Final = ("sword", "wand", "beads", "bow", "daggers", "ember staff", "tide staff", "moss staff", "greatsword", "fists",
                   "axe", "pick", "shield", "helm", "coat", "leggings", "boots", "shovel", "blacksmith's hammer", "rune", "navigation orb", "war hammer")  # new ones go last: what is in a bag knows them by number
(SWORD, WAND, BEADS, BOW, DAGGERS, EMBER_STAFF, TIDE_STAFF, MOSS_STAFF, GREATSWORD, FISTS, AXE, PICK, SHIELD, HELM, COAT, LEGGINGS,
 BOOTS, SHOVEL, HAMMER, RUNE, ORB, WAR_HAMMER) = range(len(FAMILIES))
WEAPONS: Final = (*range(SWORD, FISTS), WAR_HAMMER)
ARMOUR: Final = range(HELM, BOOTS + 1)
ROBES: Final = {HELM: "hood", COAT: "robe", LEGGINGS: "skirt", BOOTS: "shoes"}  # what those are called in cloth
GUARD: Final = {HELM: 3, COAT: 6, LEGGINGS: 4, BOOTS: 2}  # what a piece of bronze takes off, see `softened`


TOOLS: Final = (AXE, PICK, SHOVEL)
LASTS: Final = (80, 160, 320, 520, 850, 1300, 1450, 1600, 1750, 1900, 2000, 2000, 850)  # uses before something of this stuff is worn out. Three diamonds make it eight times as much, and 14 bits have to hold that

QUALITIES: Final = ("", "magical", "rare", "unique", "legendary", "mythic")
MAGICAL, RARE, UNIQUE, LEGENDARY, MYTHIC = 1, 2, 3, 4, 5
MOST_SLOTS: Final = 3
_PLAIN: Final = 12  # bits of a thing's own number. Above them, by turns: quality 3, slots 2, three gems of 12, wear 14, modifiers of 14
_GEMS_AT, _GEM_BITS, _WEAR_AT, _WEAR_BITS = _PLAIN + 5, 12, _PLAIN + 5 + 36, 14
_MODS_AT, _MOD_BITS = _WEAR_AT + _WEAR_BITS, 14
MOST_MODS: Final = 11
_ALL: Final = _MODS_AT + _MOD_BITS * MOST_MODS
assert len(MATERIALS) <= GEAR and GEAR + STUFFS_MOST * len(FAMILIES) <= 1 << _PLAIN
assert len(STUFF) == len(WORTH) == len(LASTS) == len(RANK) == len(SMITHING) == len(TIERS) <= STUFFS_MOST and max(LASTS) << MOST_SLOTS < 1 << _WEAR_BITS


class Set(NamedTuple):
    """A gem in its slot: which, what it turned out to do there (see gems.py), and how strongly, of 15."""

    gem: int  # its place among gems.GEMS, plus one
    roll: int
    power: int


class Mod(NamedTuple):
    """Something about a piece that makes it better: which, by its place among mods.MODS plus one, and how well it turned out, of 127."""

    which: int
    roll: int


class Make(NamedTuple):
    """All that sets one piece of gear apart."""

    plain: int
    quality: int = 0
    slots: int = 0
    gems: tuple[Set, ...] = ()
    wear: int = 0
    mods: tuple[Mod, ...] = ()  # by number, each only once

    @property
    def number(self) -> int:
        out = self.plain | self.quality << _PLAIN | self.slots << _PLAIN + 3 | self.wear << _WEAR_AT
        for i, (gem, roll, power) in enumerate(self.gems):
            out |= (gem | roll << 4 | power << 8) << _GEMS_AT + i * _GEM_BITS
        for i, (which, how) in enumerate(sorted(self.mods)):
            out |= (which | how << 7) << _MODS_AT + i * _MOD_BITS
        return out


@lru_cache(maxsize=4096)
def make_of(thing: int) -> Make:
    gems = (thing >> _GEMS_AT + i * _GEM_BITS & 0xFFF for i in range(MOST_SLOTS))
    return Make(plain(thing), thing >> _PLAIN & 7, thing >> _PLAIN + 3 & 3, tuple(Set(gem & 15, gem >> 4 & 15, gem >> 8) for gem in gems if gem),
                thing >> _WEAR_AT & (1 << _WEAR_BITS) - 1,
                tuple(Mod(mod & 127, mod >> 7) for i in range(MOST_MODS) if (mod := thing >> _MODS_AT + i * _MOD_BITS & (1 << _MOD_BITS) - 1)) if thing >> _MODS_AT else ())


def plain(thing: int) -> int:
    return thing & (1 << _PLAIN) - 1


def unworn(thing: int) -> int:
    """The same as when it was new: what tells whether two numbers mean one piece."""
    return thing & ~((1 << _WEAR_BITS) - 1 << _WEAR_AT)


def gear(family: int, tier: int) -> int:
    return GEAR + family * STUFFS_MOST + tier


def family_of(thing: int) -> int:
    return (plain(thing) - GEAR) // STUFFS_MOST if thing >= GEAR else -1


def tier_of(thing: int) -> int:
    return (plain(thing) - GEAR) % STUFFS_MOST


def rank_of(thing: int) -> int:
    """How good the stuff of a piece is. Whatever asks for better or worse asks for this, and not for `tier_of`."""
    return RANK[tier_of(thing)]


def is_cloth(thing: int) -> bool:
    return family_of(thing) in ARMOUR and tier_of(thing) == 0


def real(thing: int) -> bool:
    if 0 < thing < len(MATERIALS):
        return True
    if not GEAR <= thing < 1 << _ALL or not GEAR <= plain(thing) or not (family_of(thing) < len(FAMILIES) and tier_of(thing) < len(TIERS)):
        return False
    from . import mods  # it reads what is in here
    made = make_of(thing)
    return family_of(thing) != FISTS and made.quality < len(QUALITIES) and len(made.gems) <= made.slots and made.number == thing and (
        not made.mods and family_of(thing) != RUNE or mods.allowed(thing))


@lru_cache(maxsize=4096)
def lasts(thing: int) -> int:
    """Uses in it when new. Every diamond doubles that."""
    made = make_of(thing)
    most = LASTS[tier_of(thing)] << sum(each.gem == 1 for each in made.gems)
    if not made.mods:
        return most
    from . import mods
    return min(most * mods.lengthened(made) // 100, (1 << _WEAR_BITS) - 1)


def broken(thing: int) -> bool:
    return thing >= GEAR and make_of(thing).wear >= lasts(thing)


def called(thing: int) -> str:
    if thing < GEAR:
        return MATERIALS[thing].capitalize()
    worn, tier = family_of(thing) in ARMOUR, tier_of(thing)
    stuff = "" if family_of(thing) == ORB else ("cloth", "leather")[tier] if worn and tier < 2 else TIERS[tier]
    name = ROBES[family_of(thing)] if is_cloth(thing) else FAMILIES[family_of(thing)]
    from . import mods
    made = make_of(thing)
    word, last = mods.titled(made) if made.mods else (QUALITIES[made.quality], "")
    return " ".join(f"{word} {stuff} {name}{last}".split()).capitalize()


def an(word: str) -> str:
    return f"{'an' if word[0] in 'aeiouAEIOU' else 'a'} {word}"


type Bag = tuple[int, ...]


def pairs(bag: Bag) -> list[tuple[int, int]]:
    return list(zip(bag[::2], bag[1::2], strict=True))


def count(bag: Bag, thing: int) -> int:
    return next((many for each, many in pairs(bag) if each == thing), 0)


def with_more(bag: Bag, thing: int, many: int) -> Bag | None:
    """The bag with so many more of something, or fewer. Nothing if there are not that many, or no room."""
    held = dict(pairs(bag))
    held[thing] = held.get(thing, 0) + many
    if held[thing] < 0 or held[thing] > MOST:
        return None
    if held[thing] == 0:
        del held[thing]
    if len(held) > KINDS_MOST:
        return None
    return tuple(part for each in sorted(held.items()) for part in each)


def without(bag: Bag, cost: tuple[tuple[int, int], ...]) -> Bag | None:
    """The bag after paying all of this, or nothing if it cannot."""
    for thing, many in cost:
        paid = with_more(bag, thing, -many)
        if paid is None:
            return None
        bag = paid
    return bag


def receive(life: Life, thing: int, many: int) -> int:
    """Put this in someone's bag, as much as there is room for."""
    many = min(many, MOST - count(life.bag, thing))
    fuller = with_more(life.bag, thing, many) if many > 0 else None
    if fuller is None:
        return 0
    life.bag = fuller
    if thing < GEAR:
        life.found |= 1 << thing
    return many


def exchange(life: Life, was: int, now: int) -> bool:
    """One of these becomes that, on their body too if they wear it."""
    less = with_more(life.bag, was, -1)
    more = with_more(less, now, 1) if less is not None else None
    if more is None:
        return False
    life.bag = more
    if was in life.worn:
        life.worn = tuple(sorted(now if each == was else each for each in life.worn))
    return True


def like(life: Life, thing: int) -> int:
    """The piece in their bag that this was, however worn it has become since, or 0."""
    return next((each for each, _ in pairs(life.bag) if unworn(each) == unworn(thing)), 0)


def chosen(life: Life, family: int) -> int:
    """Which piece of a kind they use: the one they picked, else the best that is not worn out. 0 if there is none."""
    fit = [thing for thing, _ in pairs(life.bag) if family_of(thing) == family and not broken(thing)]
    picked = [thing for thing in fit if unworn(thing) in life.picked]
    return max(picked or fit, key=lambda thing: (rank_of(thing), make_of(thing)[1:4], -make_of(thing).wear, tier_of(thing)), default=0)


def wear_down(life: Life, thing: int, by: int = 1) -> bool:
    """Use a piece. Says whether that was the end of it."""
    if not thing or broken(thing):
        return False
    made = make_of(thing)
    now = made._replace(wear=min(made.wear + by, lasts(thing))).number
    return exchange(life, thing, now) and broken(now)


def best(life: Life, family: int) -> int:
    """What their best of this kind is made of, by its place in `TIERS`, or -1 if they have none."""
    thing = chosen(life, family)
    return tier_of(thing) if thing else -1


def worth(life: Life, family: int) -> int:
    """Percent of what a bronze one does. In the tutorial nobody's is worse than bronze."""
    tier = best(life, family)
    return WORTH[tier if life.survival else max(tier, 2)] if tier >= 0 or not life.survival else 50


def in_arms(life: Life) -> tuple[int, int]:
    """What it looks as if what they hold was made of, and their shield, or -1 where there is none."""
    least = -1 if life.survival else 2  # what the tutorial lends is bronze
    tier = max(best(life, life.held), least)
    spare = life.held in (SWORD, WAND, BEADS, FISTS)
    return max(tier, 0), max(best(life, SHIELD), least) if spare and life.held != FISTS or spare and life.survival else -1


def robed(life: Life) -> int:
    """How many pieces of cloth they wear that still hold together: what hoods and robes are for, see bars.py."""
    return sum(is_cloth(thing) and not broken(thing) for thing in life.worn)


def softened(life: Life, damage: int) -> int:
    """What is left of a blow once the armour has had its share. Twice the armour never halves it twice."""
    guard = sum(GUARD[family_of(thing)] * WORTH[tier_of(thing)] // 100 for thing in life.worn if not broken(thing))
    return damage * 40 // (40 + guard)


@dataclass(frozen=True, slots=True)
class Recipe:
    makes: int
    many: int
    of: tuple[tuple[int, int], ...]
    at: str  # "", or the station one has to stand beside
    skill: str
    level: int = 0
    heat: int = 0  # seconds of fire it takes out of a furnace: see `FUEL`


def _gear(stuffs: range) -> list[Recipe]:
    """The same patterns in every stuff there is. A recipe is known by its place in the row, so what came later stands further down."""
    rows: list[Recipe] = []
    grip = ((STICK, 1), (CORD, 1))
    for tier in stuffs:
        stuff, at = STUFF[tier], ("", "bench", "anvil")[min(tier, 2)]
        skill, level = "smithing" if tier > 1 else "crafting", SMITHING[tier]
        for family, much, more in (
                (SWORD, 3, grip), (GREATSWORD, 6, grip), (DAGGERS, 3, grip), (AXE, 2, grip), (PICK, 3, grip), (SHOVEL, 2, ((STICK, 2), (CORD, 1))), (SHIELD, 5, ((LEATHER, 1),))):
            rows.append(Recipe(gear(family, tier), 1, ((stuff, much), *more), at, skill, level))
        if tier >= 2:
            rows.append(Recipe(gear(HAMMER, tier), 1, ((stuff, 4), (STICK, 2), (LEATHER, 1)), "anvil", skill, level))
        rows.append(Recipe(gear(BOW, tier), 1, (((PLANK, 2), (CORD, 2)) if tier == 0 else ((PLANK, 2), (CORD, 3), (stuff, 1))), at if tier < 2 else "bench",
                           "fletching", level))
        if tier >= 1:
            hide = LEATHER if tier == 1 else stuff
            for family, much in ((HELM, 3), (COAT, 6), (LEGGINGS, 5), (BOOTS, 2)):
                rows.append(Recipe(gear(family, tier), 1, ((hide, much), (CORD, 1)) if tier == 1 else ((hide, much), (LEATHER, 1)), at, skill, level))
        for family, glass in ((EMBER_STAFF, EMBER_GLASS), (TIDE_STAFF, TIDE_GLASS), (MOSS_STAFF, MOSS_GLASS)):
            rows.append(Recipe(gear(family, tier), 1, ((STICK, 3), (glass, 1), (stuff, 1)), "bench", "crafting", level + 2))
        rows.append(Recipe(gear(WAND, tier), 1, ((STICK, 1), (JELLY, 2), (stuff, 1)), "bench", "crafting", level))
        rows.append(Recipe(gear(BEADS, tier), 1, ((CORD, 1), (BONE, 5), (stuff, 1)), "bench", "crafting", level))
    return rows


def _mauls(stuffs: range) -> list[Recipe]:
    """War hammers came later than the rest."""
    return [Recipe(gear(WAR_HAMMER, tier), 1, ((stuff, 7), (STICK, 2), (LEATHER, 1) if tier else (CORD, 1)), "anvil" if tier > 1 else "bench" if tier else "",
                   "smithing" if tier > 1 else "crafting", SMITHING[tier]) for tier in stuffs for stuff in (STUFF[tier],)]


_FIRST: Final = range(6)  # up to mithril
_DEEP: Final = range(6, len(STUFF))

# What burns in a furnace, and for how many seconds. What is smelted there takes some of them, and the rest go by themselves.
FUEL: Final = {WOOD: 30, CHARCOAL: 60, COAL: 120}
MOST_FIRE: Final = 1200  # seconds: more does not go in
BURNS: Final = 10  # and so many at a time are gone

RECIPES: Final = (
    Recipe(CORD, 1, ((FIBRE, 3),), "", "crafting"), Recipe(PLANK, 2, ((WOOD, 1),), "", "crafting"),
    Recipe(STICK, 4, ((WOOD, 1),), "", "crafting"), Recipe(FLINT, 1, ((STONE, 2),), "", "crafting"),
    Recipe(ARROW, 8, ((STICK, 2), (FLINT, 1), (FIBRE, 1)), "", "fletching"), Recipe(ARROW, 24, ((STICK, 3), (IRON, 1), (FIBRE, 2)), "bench", "fletching", 6),
    Recipe(LEATHER, 1, ((HIDE, 1), (FIBRE, 2)), "tanning rack", "crafting"), Recipe(BRICK, 2, ((STONE, 3),), "bench", "crafting"),
    Recipe(CHARCOAL, 2, ((WOOD, 3),), "furnace", "smithing", heat=15), Recipe(COPPER, 1, ((COPPER_ORE, 2),), "furnace", "smithing", heat=60),
    Recipe(BRONZE, 3, ((COPPER_ORE, 4), (TIN_ORE, 2)), "furnace", "smithing", 1, 120),
    Recipe(IRON, 1, ((IRON_ORE, 2),), "furnace", "smithing", 5, 120), Recipe(STEEL, 1, ((IRON, 2), (COAL, 2)), "furnace", "smithing", 14, 60),  # that coal goes into the metal
    Recipe(MITHRIL, 1, ((MITHRIL_ORE, 3),), "furnace", "smithing", 25, 240),
    Recipe(EMBER_GLASS, 1, ((STONE, 4), (COAL, 4), (JELLY, 2)), "furnace", "crafting", 2, 15),
    Recipe(TIDE_GLASS, 1, ((STONE, 4), (JELLY, 6)), "furnace", "crafting", 2, 15), Recipe(MOSS_GLASS, 1, ((STONE, 4), (HERB, 6), (JELLY, 2)), "furnace", "crafting", 2, 15),
    Recipe(CRUCIBLE, 1, ((BRICK, 4),), "furnace", "crafting", heat=60),
    Recipe(GLASS, 2, ((MOLTEN, 1),), "furnace", "smithing"),  # no fire: it brings its own heat
    Recipe(RED, 1, ((MUSHROOM, 5), (BERRIES, 5), (HERB, 3)), "bench", "crafting", 1), Recipe(GREEN, 1, ((BERRIES, 6), (HERB, 5)), "bench", "crafting", 1),
    Recipe(BLUE, 1, ((HERB, 8), (JELLY, 4)), "bench", "crafting", 3), *_gear(_FIRST),
    Recipe(BOAT, 1, ((PLANK, 12), (CORD, 4)), "", "crafting"), Recipe(LAMP, 2, ((GLASS, 2), (COPPER, 1)), "bench", "crafting"),
    Recipe(ENGINE, 1, ((BRONZE, 6), (PLANK, 8), (GLASS, 1), (LEATHER, 2)), "anvil", "smithing", 2),
    Recipe(ROAST_MEAT, 1, ((RAW_MEAT, 1),), "campfire", "crafting"), Recipe(STEW, 1, ((RAW_MEAT, 1), (MUSHROOM, 2), (HERB, 1), (FULL_FLASK, 1)), "campfire", "crafting"),
    Recipe(STEW, 1, ((GREENS, 4), (MUSHROOM, 2), (HERB, 1), (FULL_FLASK, 1)), "campfire", "crafting"),
    Recipe(FLASK, 1, ((LEATHER, 1), (CORD, 1)), "", "crafting"), Recipe(FULL_FLASK, 1, ((ICE, 1), (FLASK, 1)), "campfire", "crafting"),
    Recipe(CANVAS, 1, ((FIBRE, 8), (CORD, 1)), "loom", "crafting", 1),
    Recipe(BLASTING, 2, ((SULFUR_FLUID, 1), (CHARCOAL, 4), (CANVAS, 1)), "cauldron", "alchemy"), Recipe(FROST_BOMB, 2, ((CALCITE_FLUID, 1), (FROST_CRYSTAL, 1), (GLASS, 1)), "cauldron", "alchemy"),
    Recipe(THERMITE, 1, ((THERMITE_FLUID, 1), (IRON_ORE, 2), (CANVAS, 1)), "cauldron", "alchemy"), Recipe(STORM_JAR, 2, ((STORM_FLUID, 1), (GLASS, 1), (COPPER, 1)), "cauldron", "alchemy"),
    Recipe(gear(ORB, 0), 1, ((GLASS, 6), (SPIRIT_LAMP, 1), (COPPER, 4), (SAPPHIRE, 1)), "bench", "crafting", 4),
    Recipe(BLIMP, 1, ((CANVAS, 16), (CORD, 12), (PLANK, 10), (BRONZE, 4), (GLASS, 2)), "bench", "crafting", 4),
    Recipe(BANDAGE, 1, ((FIBRE, 4),), "", "crafting"), Recipe(SPLINT, 1, ((STICK, 2), (CORD, 1)), "", "crafting"),
    Recipe(WAR_DRAUGHT, 2, ((MUSHROOM, 4), (BONE, 3), (HERB, 3), (FULL_FLASK, 1)), "cauldron", "alchemy"),
    Recipe(HUNT_DRAUGHT, 2, ((BERRIES, 6), (GREENS, 3), (HERB, 3), (FULL_FLASK, 1)), "cauldron", "alchemy"),
    Recipe(MIND_DRAUGHT, 2, ((HERB, 6), (JELLY, 4), (FULL_FLASK, 1)), "cauldron", "alchemy", 1),
    Recipe(WORK_DRAUGHT, 2, ((BERRIES, 5), (MUSHROOM, 4), (FULL_FLASK, 1)), "cauldron", "alchemy"),
    Recipe(FORGE_DRAUGHT, 2, ((CHARCOAL, 3), (SULFUR, 1), (HERB, 3), (FULL_FLASK, 1)), "cauldron", "alchemy", 1), *_mauls(_FIRST),
    Recipe(CLOTH, 2, ((COTTON, 3),), "loom", "crafting"), Recipe(CLOTH, 3, ((WOOL, 2),), "loom", "crafting"), Recipe(CLOTH, 1, ((FIBRE, 6),), "loom", "crafting"),
    *(Recipe(gear(family, 0), 1, ((CLOTH, much), (CORD, 1)), "loom", "crafting") for family, much in ((HELM, 2), (COAT, 6), (LEGGINGS, 4), (BOOTS, 2))),
    Recipe(ORTHRALITE, 1, ((ORTHRALITE_ORE, 3),), "furnace", "smithing", 35, 300), Recipe(INSTRAL, 1, ((INSTRAL_ORE, 3),), "furnace", "smithing", 45, 360),
    Recipe(MISTRAL, 2, ((INSTRAL, 1), (MITHRIL, 1)), "furnace", "smithing", 58, 300), Recipe(ORICHALCUM, 2, ((ORTHRALITE, 1), (INSTRAL, 1)), "furnace", "smithing", 58, 300),
    Recipe(RESONIUM, 1, ((RESONIUM_ORE, 4),), "furnace", "smithing", 80, 600), Recipe(ASTRAL_STEEL, 1, ((ASTRAL, 2), (STEEL, 1)), "furnace", "smithing", 80, 480),
    Recipe(VOID_DUST, 2, ((VOID_CRYSTAL, 1),), "bench", "crafting", 5), Recipe(DARKSTEEL, 1, ((VOID_DUST, 1), (STEEL, 1)), "furnace", "smithing", 22, 120),
    *_gear(_DEEP), *_mauls(_DEEP),
    Recipe(HAND_TORCH, 2, ((COTTON, 2), (JELLY, 1), (STICK, 2)), "", "crafting"), Recipe(SLIME_LANTERN, 1, ((STEEL, 2), (GLASS, 2)), "bench", "crafting", 15),  # see lights.py
    Recipe(CRYSTAL_LANTERN, 1, ((EMBER_CRYSTAL, 1), (STEEL, 4), (GLASS, 4)), "bench", "crafting", 30))


def known(life: Life, recipe: Recipe) -> bool:
    """A recipe is a guess about something you have held. It shows itself once you have come across the first of its parts."""
    return any(life.found >> thing & 1 for thing, _ in recipe.of[:1])


# What comes of taking something that grew: a thing, and from how many to how many.
GIVES: Final[dict[str, tuple[tuple[int, int, int], ...]]] = {
    "oak": ((WOOD, 8, 12), (STICK, 2, 5)), "pine": ((WOOD, 7, 11), (STICK, 2, 4)), "kapok": ((WOOD, 18, 26), (STICK, 4, 8)),
    "mangrove": ((WOOD, 7, 10), (FIBRE, 2, 4)), "acacia": ((WOOD, 5, 8), (STICK, 3, 6)), "cactus": ((FIBRE, 4, 7),),
    "bush": ((BERRIES, 1, 4), (STICK, 1, 2), (FIBRE, 0, 2)), "flax": ((FIBRE, 3, 6),), "herb": ((HERB, 1, 3),), "mushroom": ((MUSHROOM, 1, 3),),
    "branch": ((STICK, 2, 4), (WOOD, 1, 2)), "stone": ((STONE, 3, 6), (FLINT, 0, 2)), "coal": ((COAL, 5, 9), (STONE, 2, 4)),
    "copper": ((COPPER_ORE, 4, 8), (STONE, 2, 4)), "tin": ((TIN_ORE, 4, 8), (STONE, 2, 4)), "iron": ((IRON_ORE, 4, 7), (STONE, 3, 5)),
    "mithril": ((MITHRIL_ORE, 2, 5), (STONE, 3, 6)), "boulder": ((STONE, 9, 14), (FLINT, 1, 3)),
    "diamond": ((DIAMOND, 1, 2), (STONE, 2, 4)), "ruby": ((RUBY, 1, 3), (STONE, 2, 4)), "sapphire": ((SAPPHIRE, 1, 3), (STONE, 2, 4)),
    "emerald": ((EMERALD, 1, 3), (STONE, 2, 4)), "sulfur": ((SULFUR, 3, 6), (STONE, 1, 3)),
    "amber": ((AMBER, 1, 3), (COAL, 1, 3)), "quartz": ((QUARTZ, 1, 3), (STONE, 2, 4)), "void": ((VOID_CRYSTAL, 1, 3), (STONE, 2, 4)),
    "crust": ((STONE, 5, 9), (FLINT, 0, 2)), "ledge": ((STONE, 6, 10), (FLINT, 0, 2)), "crag": ((STONE, 20, 30), (FLINT, 2, 5)), "tor": ((STONE, 44, 60), (FLINT, 4, 9)),
    "greens": ((GREENS, 2, 4),), "bramble": ((BERRIES, 3, 7), (STICK, 0, 2)),
    "cotton": ((COTTON, 2, 5),),
    **dict.fromkeys(("coral", "brain coral", "table coral", "fan coral"), ((BONE, 1, 3), (STONE, 0, 2))), "tube sponge": ((FIBRE, 2, 4),),
    **dict.fromkeys(("blossom tree", "autumn oak", "snowy oak", "spring oak", "maple"), ((WOOD, 8, 12), (STICK, 2, 5))), "snowy pine": ((WOOD, 7, 11), (STICK, 2, 4)), "birch": ((WOOD, 6, 9), (STICK, 3, 6)),
    "mushroom tree": ((MUSHROOM, 4, 7), (FIBRE, 1, 3)), "great mushroom": ((MUSHROOM, 16, 24), (FIBRE, 8, 14)),
    "driftwood": ((WOOD, 3, 6), (STICK, 1, 3)), "wrack": ((SEAWEED, 1, 3),), "seagrass": ((FIBRE, 1, 3),), "kelp": ((SEAWEED, 2, 5),)}
