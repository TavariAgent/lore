"""What an admin types, and what it means: one line in, orders out (world/admin.py).

    level attacking 10      any attribute or world skill
    unlock                  every quest done, so every skill awake
    guardian dragon         any beast by name; a legend is bound
    go jungle               a place, a kind of land, or "go 500 0 80": metres east, north and up
    spawn slime 5 3         how many, and how wide in metres

To add one, write a function that gives back orders or says what is wrong, and put it in `COMMANDS`.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from random import Random
from typing import Final

from ..world import admin, gems, mods, things, weather
from ..world.bars import BARS
from ..world.creatures import KINDS as CREATURES
from ..world.duelists import RANKS, STYLES
from ..world.guardians import TOP
from ..world.herds import CALLED, DEER
from ..world.kinds import KINDS
from ..world.life import SPECIES
from ..world.ring import STEPS_PER_M

type Order = tuple[int, int, int, int]
type Spot = tuple[int, int, int]  # x, y, and how far over the ground there
type Finder = Callable[[str], Spot | None]


class Wrong(Exception):
    """What was typed cannot be done, and why."""


@dataclass(frozen=True, slots=True)
class Command:
    usage: str
    about: str
    means: Callable[[list[str], Finder], list[Order]]


def _number(words: list[str], at: int, usual: int, least: int, most: int) -> int:
    if at >= len(words):
        return usual
    try:
        number = int(words[at].replace(",", ""))
    except ValueError:
        raise Wrong(f"{words[at]} is not a whole number") from None
    if not least <= number <= most:
        raise Wrong(f"between {least:,} and {most:,}, please")
    return number


def _pick(word: str, names: tuple[str, ...]) -> int:
    """Which of these is meant. The first letters are enough, if they fit only one."""
    word = word.lower()
    fits = [i for i, name in enumerate(names) if name.lower() == word] or [
        i for i, name in enumerate(names) if name.lower().startswith(word)]
    if len(fits) == 1 and word:
        return fits[0]
    raise Wrong(("Which: " if word else "One of: ") + ", ".join(names[i] for i in fits) if fits else
                f"{word}? There are {', '.join(names)}")


def _first(words: list[str]) -> str:
    return words[0] if words else ""


def _level(words: list[str], _: Finder) -> list[Order]:
    level = _number(words, 1, 10, 0, admin.MOST_LEVEL)
    if _first(words) == "all":
        return [(admin.LEVEL, which, level, 0) for which in range(len(admin.LEARNED))]
    return [(admin.LEVEL, _pick(_first(words), admin.LEARNED), level, 0)]


def _give(words: list[str], _: Finder) -> list[Order]:
    return [(admin.GIVE, _pick(_first(words), tuple(bar.name for bar in BARS)), _number(words, 1, 100, 0, 10**9), 0)]


GOODS: Final = tuple(thing for thing in range(1, things.GEAR + things.STUFFS_MOST * len(things.FAMILIES)) if things.real(thing))
BEASTS: Final = tuple(beast for kind in KINDS for beast in kind.beasts)


def _guardian(words: list[str], _: Finder) -> list[Order]:
    which = _pick(" ".join(words), BEASTS)
    return [(admin.GUARDIAN, which // 4, which % 4, 0)]


def _drawn(clicks: int) -> Callable[[list[str], Finder], list[Order]]:
    def means(words: list[str], _: Finder) -> list[Order]:
        kind = _pick(_first(words), tuple(kind.name for kind in KINDS))
        return [(admin.DRAWN, kind, _number(words, 1, 1000, 0, TOP), clicks)]
    return means


def _go(words: list[str], find: Finder) -> list[Order]:
    if words and words[0].lstrip("-").isdigit():
        far = 100_000_000  # metres, over twice around
        east, north, up = (_number(words, i, 0, -far, far) for i in range(3))
        here = find("here")
        assert here is not None
        return [(admin.GO, here[0] + east * STEPS_PER_M, here[1] + north * STEPS_PER_M, up * STEPS_PER_M)]
    spot = find(" ".join(words))
    if spot is None:
        raise Wrong(f"no {' '.join(words)} anywhere near")
    return [(admin.GO, *spot)]


def _spawn(words: list[str], _: Finder) -> list[Order]:
    names = (*(each.name for each in CREATURES), *CALLED.values())  # each sort of deer has a name of its own
    kind = _pick(_first(words).removesuffix("s"), names)
    if kind >= len(CREATURES):
        return [(admin.SPAWN, DEER, _number(words, 1, 1, 1, admin.MOST_SPAWNED), tuple(CALLED)[kind - len(CREATURES)])]
    return [(admin.SPAWN, kind, _number(words, 1, 1, 1, admin.MOST_SPAWNED), _number(words, 2, 0, 0, 3) * 2)]


def _elite(words: list[str], _: Finder) -> list[Order]:
    boss = bool(words) and words[-1].lower() == "boss"
    words = words[:-1] if boss else words
    kind = _pick(_first(words).removesuffix("s"), tuple(each.name for each in CREATURES))
    if CREATURES[kind].manner in ("", "guards", "roams"):
        raise Wrong("Only a skeleton, ghoul, bat or shark has a name")
    return [(admin.ELITE, kind, _number(words, 1, 10, 1, 100), int(boss))]


def _duel(words: list[str], _: Finder) -> list[Order]:
    if _first(words) == "fallen":
        return [(admin.DUEL, -1, 1, 0)]
    if not _first(words) or _first(words).isdigit():
        words = [Random().choice(STYLES).name.split()[0], *words]
    many = [word for word in words if not word.isdigit()]
    return [(admin.DUEL, _pick(" ".join(many), tuple(each.name for each in STYLES)), _number([word for word in words if word.isdigit()], 0, 3, 1, len(RANKS)), 0)]


def _pool(words: list[str], _: Finder) -> list[Order]:
    return [(admin.POOL, _number(words, 0, 5, 3, 7), _number(words, 1, 1800, 1, 7 * 86400), 0)]


def _safe(words: list[str], _: Finder) -> list[Order]:
    return [(admin.SAFE, 1 - _pick(_first(words) or "on", ("on", "off")), 0, 0)]


def _anew(words: list[str], _: Finder) -> list[Order]:
    return [(admin.ANEW, _pick(_first(words) or SPECIES[0].name, tuple(each.name for each in SPECIES)), 0, 0)]


def _thing(words: list[str], _: Finder) -> list[Order]:
    magical = bool(words) and words[0].lower() == "magical"
    quality = things.QUALITIES.index(words[0].lower()) if words and words[0].lower() in things.QUALITIES[things.RARE:] else 0
    words = words[magical or quality > 0:]
    many = _number(words, len(words) - 1, 1, 1, things.MOST) if words and words[-1].isdigit() else 1
    name = " ".join(words[:-1] if words and words[-1].isdigit() else words)
    if quality:
        gear = tuple(each for each in GOODS if each >= things.GEAR)
        plain = gear[_pick(name, tuple(things.called(each) for each in gear))]
        return [(admin.THING, gems.forged_as(plain, quality, Random()), 1, 0)]
    if magical:
        gear = tuple(each for each in GOODS if each >= things.GEAR)
        plain = gear[_pick(name, tuple(things.called(each) for each in gear))]
        return [(admin.THING, things.Make(plain, things.MAGICAL, things.MOST_SLOTS).number, many, 0)]
    return [(admin.THING, GOODS[_pick(name, tuple(things.called(each) for each in GOODS))], many, 0)]


def _rune(words: list[str], _: Finder) -> list[Order]:
    """One to throw at a piece, without a hammer."""
    roll = _number(words, len(words) - 1, mods.USUAL, 0, mods.BEST) if words and words[-1].isdigit() else mods.USUAL
    fit = tuple(which for which in range(1, len(mods.MODS) + 1) if mods.strikes(which))
    named = tuple(mods.MODS[which - 1].name.removeprefix("of ").removeprefix("the ") for which in fit)
    which = fit[_pick(" ".join(words[:-1] if words and words[-1].isdigit() else words), named)]
    return [(admin.THING, things.Make(things.gear(things.RUNE, 3), mods=(things.Mod(which, roll),)).number, 1, 0)]


def _stock(words: list[str], _: Finder) -> list[Order]:
    """All gear of one stuff, or all materials. Not both: those weigh twenty tons, and leave no room for the gear."""
    tier = _pick(_first(words) or "iron", (*things.TIERS, "materials"))
    if tier == len(things.TIERS):
        return [(admin.THING, thing, 200, 0) for thing in range(1, things.GEAR) if things.real(thing)]
    return [(admin.THING, thing, 1, 0) for thing in GOODS if thing >= things.GEAR and things.tier_of(thing) == tier]


HOURS: Final = {"midnight": 0, "dawn": 62, "morning": 85, "noon": 128, "evening": 180, "dusk": 192, "night": 215}


def _time(words: list[str], _: Finder) -> list[Order]:
    return [(admin.HOUR, tuple(HOURS.values())[_pick(_first(words) or "noon", tuple(HOURS))], 0, 0)]


def _weather(words: list[str], _: Finder) -> list[Order]:
    if _first(words) == "own":
        return [(admin.WEATHER, 0, 0, 0)]
    return [(admin.WEATHER, _pick(_first(words) or "clear", weather.KINDS), _number(words, 1, 600, 1, 86400), 0)]


def _plain(what: int) -> Callable[[list[str], Finder], list[Order]]:
    return lambda _words, _find: [(what, 0, 0, 0)]


COMMANDS: Final[dict[str, Command]] = {
    "level": Command("level <attribute, skill or all> <10>", "Skip to a level.", _level),
    "unlock": Command("unlock", "Every quest done and every skill awake.", _plain(admin.UNLOCK)),
    "fill": Command("fill", "Every bar full.", _plain(admin.FILL)),
    "give": Command("give <bar> <100>", "So much of one bar. Spirit has no end.", _give),
    "thing": Command("thing <iron sword> <1>", "Anything there is, in your bag. With magical before it, gear with three empty slots. With rare, unique, legendary or mythic, one of that kind as the world would make it.", _thing),
    "rune": Command("rune <wings> <64>", "A rune by its name: ghost slab, wings, power, infinite deflection, suppression or emission, or any modifier. Then how strong, up to 127.", _rune),
    "stock": Command("stock <iron>", "All gear of one stuff. With materials instead, 200 of every material: twenty tons.", _stock),
    "safe": Command("safe <on or off>", "Nothing hurts and nothing runs out.", _safe),
    "guardian": Command("guardian <beast>", "Any of them by name: wolf, phoenix, dragon.", _guardian),
    "drawn": Command("drawn <ember> <1000>", "How much of a kind is drawn to you.", _drawn(0)),
    "clicks": Command("clicks <ember> <1000>", "How many of a kind you ever touched.", _drawn(1)),
    "spawn": Command("spawn <rabbit, slime, volcanic, sprite, skeleton, ghoul, bat, shark, wolf, deer, frost, infernal or spectral> <1> <metres wide>", "Creatures around you. By day too, for some minutes.", _spawn),
    "elite": Command("elite <skeleton, ghoul, bat, sprite or shark> <12> <boss>", "One with a name and a level, and with boss at the end a very large one.", _elite),
    "duel": Command("duel <swordsman, greatsword, rogue, archer, frost adept, brawler or hammer> <1 to 10>, duel fallen",
                    "A skeleton to fence with, from 1, who can hardly stand, to 10, who hardly misses. Fallen: whoever lies nearest gets up with what is on them.", _duel),
    "pool": Command("pool <5 m> <seconds>", "A pool in front of you, and how long it takes to overflow.", _pool),
    "clear": Command("clear", "No creatures and no pools near.", _plain(admin.CLEAR)),
    "go": Command("go <place or land>, go <east north up>", "Home, start 3, valley, cave, cavern, mine, giant, lake, great lake, jungle, desert, or so many metres.", _go),
    "time": Command("time <midnight, dawn, morning, noon, evening, dusk or night>", "Go on to the next time it is that late here.", _time),
    "weather": Command("weather <clear, cloudy, rain, storm, toxic or own> <600 seconds>", "What the sky does for some kilometres round you. Own lets it go its own way.", _weather),
    "anew": Command("anew <species>", "Start this life over.", _anew),
}
OURS: Final = {"reset": "Throw this world away, you in it too, and begin a new one.", "help": "This list. Help and a word says more."}


@dataclass(slots=True)
class Console:
    """The line being typed, and what was typed before it."""

    open: bool = False
    line: str = ""
    past: list[str] = field(default_factory=list[str])
    answer: tuple[str, ...] = ()
    _back: int = 0  # how far back in `past` we are

    def type(self, letter: str) -> None:
        if len(self.line) < 80 and letter.isprintable():
            self.line += letter

    def rub(self) -> None:
        self.line = self.line[:-1]

    def older(self, by: int) -> None:
        self._back = min(max(self._back + by, 0), len(self.past))
        self.line = self.past[-self._back] if self._back else ""

    def finish(self) -> None:
        """Fill in the rest of the first word."""
        fits = [name for name in (*COMMANDS, *OURS) if self.line and name.startswith(self.line)]
        if len(fits) == 1:
            self.line = fits[0] + " "
        elif fits:
            self.answer = (", ".join(fits),)

    def enter(self, find: Finder) -> tuple[str, list[Order]]:
        """Take the line: the word it began with, and the orders it stands for."""
        said, self.line, self._back = self.line.strip(), "", 0
        self.answer = ()
        if not said:
            self.open = False
            return "", []
        if said not in self.past[-1:]:
            self.past.append(said)
        name, *words = said.split()
        name = name.lower()
        if name == "help":
            told = COMMANDS.get(_first(words))
            self.answer = (told.usage, told.about) if told else (
                ", ".join((*COMMANDS, *OURS)), "Help and a word says more. Tab finishes a word, up brings back the last line.")
            return name, []
        if name in OURS:
            return name, []
        try:
            if name not in COMMANDS:
                raise Wrong(f"{name}? Try help")
            return name, COMMANDS[name].means(words, find)
        except Wrong as why:
            self.answer = (str(why), *((COMMANDS[name].usage,) if name in COMMANDS else ()))
            return "", []
