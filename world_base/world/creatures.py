"""Creatures. They live on the server alone, and players are shown them.

Nothing here is a rule both sides run, so it may use chance, and no client can work out
what a creature will do next. Sixteen times a second, on a beat, each one looks round and
moves. A player gets glimpses of what is near; an attack is announced ahead (combat.py).

The horned rabbit only ever runs, until it cannot. It is cornered when every way out is
blocked or leads back past someone, or when it has run itself breathless with someone
close. Then, and only then, it lunges.

A slime is one cell of any size: the world itself, condensed and hungry. It waits where it
gathered (nests.py) until something living comes near. Then a pack goes for whatever is nearest, a
player or a rabbit, and takes turns to jump. A blow takes away as much of a slime as its
force is worth, and what is left comes apart into smaller ones, until a blow leaves nothing.

What a creature lives by, it teaches whoever has a hand in felling it: see skills.py.
"""

from __future__ import annotations

import math
import random
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import IntEnum
from functools import partial
from typing import TYPE_CHECKING, Final

from . import blows, elites, injuries
from .blows import BOLT, CLAWS, CRUSH, FANGS, HORN, SHOT, SLAM
from .body import Body
from .combat import LEAP, WARNING, WINDUP, Gift, Calm, Coming, Keen, Lesson, Threat, aim_of
from .elites import Elite
from .energy import BLAST, COLD, FORCE, HEAT, SHOCK
from .ground import HAVEN, Ground
from .life import POINT
from .magic import ARROW_KIND, COLD_KINDS, ENERGY, Burst, Cast, Flame, fly, lit, scorched
from .cells import Removal
from .nearby import Moving, Nearby
from .nests import CELL, Cell, Nest, Spot, darkest, gather, survey
from .planet import apart, home
from .pools import CHANCE, CLEAN, CROWD, WAITING, Clock, Pool, PoolSeen, dig, way_out as out_of
from .ring import STEPS_PER_M
from .things import (AMBER, CALCITE_FLUID, COAL, COPPER_ORE, DIAMOND, EMERALD, FLASK, IRON_ORE, MITHRIL_ORE, QUARTZ, RUBY, SAPPHIRE, STORM_FLUID, SULFUR, SULFUR_FLUID, THERMITE_FLUID, TIN_ORE,
                     BLOOD_CRYSTAL, BONE_CRYSTAL, DEEP_CRYSTAL, EMBER_CRYSTAL, FROST_CRYSTAL, FROST_HIDE, HIDE, HORN_CRYSTAL, INFERNAL_HIDE, SLIME_CRYSTAL, SPECTRAL_HIDE, WING_CRYSTAL, WOOL)
from .runner import InlineRunner, Runner

if TYPE_CHECKING:
    from .confirm import Person
    from .duelists import Fighter
    from .nights import Host, Square

M: Final = STEPS_PER_M
BEAT: Final = 4  # ticks
BEATS: Final = 64 // BEAT  # in a second
LAMED: Final = 10 * BEATS  # that something goes on a broken bone
SEEPS: Final = 3  # one part in so many of what gouges it bleeds out again
KEEP: Final = 48  # beats of glimpses to remember
SEEN: Final = 120 * M
FORGOTTEN: Final = 170 * M
FLEETING: Final = 90 * M  # a second: faster than anything that runs or rides
FULL_TURN: Final = 1 << 16


class Mood(IntEnum):
    GRAZE = 0
    FLEE = 1
    BAY = 2  # cornered, and facing whoever did it
    LUNGE = 3
    SPENT = 4  # getting its breath back after a lunge
    DOWN = 5
    HUNT = 6
    EMERGE = 7  # climbing out of a pool


@dataclass(frozen=True, slots=True)
class Kind:
    name: str
    damage: int  # for one that hunts, by the metre
    speed: int  # a second, running
    wary: int  # someone this close sets it running, or hunting
    close: int  # and this close is too close to stand, or close enough to jump
    crowd: int  # how many wander in around one player. None of those that wait to be found
    homes: tuple[str, ...]
    teaches: str  # the world skill it lives by
    lesson: int
    deed: str  # the count in a `Life` that felling it adds to
    size: int = M // 2
    health: int = POINT
    defence: int = 0
    tired_speed: int = 0
    breath: int = 0  # beats it can run
    hunts: bool = False  # a slime
    by_sword: bool = False  # it teaches only whoever cut it with one
    manner: str = ""  # how something that hunts gets about, if it is not a slime: see fiends.py
    bears: tuple[int, int, int, int] = (100, 100, 100, 100)  # percent of what each kind of energy does to it: see energy.py
    energy: int = FORCE  # and what it hurts with
    leap: int = LEAP  # ticks its blow is on the way, too late to change its aim
    windup: int = WINDUP  # and ticks one sees it coming
    wide: int = 5 * M // 4  # how far from its aim it still hits
    rests: int = 3 * BEATS // 2  # beats after a blow
    nightly: int = 0  # how often one of these is what finds a sleeper, beside the others that come at night. By day there are none: see nights.py
    drinks: int = 0  # percent of the harm it does that heals it
    hit: int = CLAWS  # and how: see blows.py
    weighs: int = 70  # kilograms, for one that hunts by the cube of its metres
    bleeds: bool = False
    brittle: int = 0  # percent of its harm that a blow does which goes for the bones, if that is another than `bears` says
    stuns: int = 0  # ticks, for what throws bolts from where it is and does not leap
    friend: bool = False  # it fights for people, and nothing they do hurts it


RABBIT: Final = Kind("Horned Rabbit", damage=30 * POINT, speed=8 * M, wary=11 * M, close=9 * M // 2, crowd=5,
                     homes=("Grassland", "Savanna"), teaches="fleeting", lesson=5 * POINT, deed="felled",
                     health=24 * POINT, tired_speed=5 * M // 2, breath=5 * BEATS, hit=HORN, weighs=8, bleeds=True)
SLIME: Final = Kind("Slime", damage=10 * POINT, speed=11 * M // 2, wary=22 * M, close=8 * M, crowd=0,
                    homes=(), teaches="predation", lesson=3 * POINT, deed="burst", size=M, hunts=True, by_sword=True, hit=SLAM)
SKELETON: Final = Kind("Skeleton", damage=13 * POINT, speed=4 * M, wary=26 * M, close=26 * M // 10, crowd=0, homes=(), teaches="defending", lesson=6 * POINT, deed="laid",
                       size=18 * M // 10, health=84 * POINT, defence=4, manner="walks", bears=(85, 60, 20, 180), nightly=3, weighs=30, brittle=140)
GHOUL: Final = Kind("Ghoul", damage=16 * POINT, speed=13 * M // 2, wary=32 * M, close=11 * M // 2, crowd=0, homes=(), teaches="health", lesson=8 * POINT, deed="staked",
                    size=17 * M // 10, health=60 * POINT, defence=2, manner="walks", bears=(100, 165, 60, 100), leap=16, windup=36, rests=2 * BEATS, nightly=2, drinks=60, bleeds=True)
BAT: Final = Kind("Bat", damage=9 * POINT, speed=8 * M, wary=30 * M, close=7 * M, crowd=0, homes=(), teaches="ranging", lesson=3 * POINT, deed="winged",
                  size=M, health=14 * POINT, manner="flies", bears=(110, 130, 130, 150), leap=16, windup=32, rests=2 * BEATS, nightly=5, drinks=30, hit=FANGS, weighs=6, bleeds=True)
SHARK: Final = Kind("Shark", damage=30 * POINT, speed=8 * M, wary=45 * M, close=8 * M, crowd=0, homes=(), teaches="endurance", lesson=30 * POINT, deed="netted",
                    size=9 * M // 2, health=120 * POINT, defence=8, manner="swims", bears=(90, 60, 60, 140), leap=18, windup=40, wide=7 * M // 4, rests=5 * BEATS // 2, hit=FANGS, weighs=900, bleeds=True)
GUARD: Final = Kind("Guardian", damage=26 * POINT, speed=9 * M, wary=18 * M, close=7 * M, crowd=0, homes=(), teaches="wisdom", lesson=20 * POINT, deed="warded",
                    size=2 * M, health=260 * POINT, defence=12, manner="guards", bears=(80, 80, 80, 80), leap=14, windup=30, wide=3 * M // 2, rests=BEATS, hit=CRUSH, weighs=400)
VOLCANIC: Final = Kind("Volcanic Slime", damage=12 * POINT, speed=13 * M // 2, wary=32 * M, close=9 * M, crowd=0, homes=(), teaches="magics", lesson=8 * POINT, deed="doused",
                       size=3 * M // 2, hunts=True, bears=(85, 4, 260, 70), energy=HEAT, hit=SLAM)
SPRITE: Final = Kind("Sprite", damage=11 * POINT, speed=9 * M, wary=40 * M, close=17 * M, crowd=0, homes=(), teaches="wisdom", lesson=9 * POINT, deed="unlit",
                     size=5 * M // 4, health=34 * POINT, manner="flies", bears=(60, 90, 90, 160), energy=SHOCK, leap=12, windup=44, wide=3 * M // 2, rests=5 * BEATS // 2, stuns=70, hit=BOLT, weighs=12)
DEER: Final = Kind("Deer", damage=0, speed=11 * M, wary=19 * M, close=7 * M, crowd=0, homes=(), teaches="ranging", lesson=5 * POINT, deed="hunted",
                  size=3 * M // 2, health=34 * POINT, tired_speed=4 * M, breath=9 * BEATS, manner="roams", weighs=80, bleeds=True)
WOLF: Final = Kind("Wolf", damage=7 * POINT, speed=17 * M // 2, wary=32 * M, close=3 * M // 2, crowd=0, homes=(), teaches="endurance", lesson=3 * POINT, deed="culled",
                  size=6 * M // 5, health=60 * POINT, defence=2, manner="roams", leap=16, windup=34, rests=BEATS, hit=FANGS, weighs=45, bleeds=True)
WARDEN: Final = Kind("Warden", damage=0, speed=5 * M, wary=32 * M, close=2 * M, crowd=0, homes=(), teaches="wisdom", lesson=0, deed="culled",
                    size=18 * M // 10, health=160 * POINT, manner="roams", rests=3 * BEATS // 4, weighs=85, bleeds=True, friend=True)
SHEEP: Final = Kind("Sheep", damage=0, speed=13 * M // 2, wary=16 * M, close=6 * M, crowd=0, homes=(), teaches="ranging", lesson=2 * POINT, deed="hunted",
                   size=9 * M // 8, health=30 * POINT, tired_speed=3 * M, breath=6 * BEATS, manner="roams", weighs=70, bleeds=True)
KIN: Final = ((100, 100, 100, 100), (100, 20, 180, 80), (100, 180, 20, 100), (100, 150, 100, 220), (130, 100, 40, 100), (100, 10, 200, 100), (100, 100, 100, 60))  # percent on top of `bears` for those of the embers and of the
# frost, and for sprites with something in them: sulfur, calcite, thermite. The last is that of spectral deer
KIN_NAMES: Final = ("", "ember", "frost", "sulfuric", "calcite", "thermite", "spectral")
CRYSTALS: Final = {"Horned Rabbit": (HORN_CRYSTAL, 15), "Slime": (SLIME_CRYSTAL, 18), "Skeleton": (BONE_CRYSTAL, 35), "Ghoul": (BLOOD_CRYSTAL, 45), "Bat": (WING_CRYSTAL, 25),
                   "Shark": (DEEP_CRYSTAL, 100), "Volcanic Slime": (EMBER_CRYSTAL, 30), "Sprite": (WING_CRYSTAL, 30)}  # what is left of them for a smith, and in how many of a hundred
KINS: Final = (0, EMBER_CRYSTAL, FROST_CRYSTAL, 0, 0, EMBER_CRYSTAL, 0)  # and this besides, in 60 of a hundred
KINDS: Final = (RABBIT, SLIME, SKELETON, GHOUL, BAT, SHARK, GUARD, VOLCANIC, SPRITE, DEER, WOLF, WARDEN, SHEEP)  # new ones go last: what is written down knows them by number

HIDES: Final = {1: INFERNAL_HIDE, 2: FROST_HIDE, 6: SPECTRAL_HIDE}  # what deer have on them, by kin. The rest is just hide
FLUIDS: Final = (STORM_FLUID, STORM_FLUID, STORM_FLUID, SULFUR_FLUID, CALCITE_FLUID, THERMITE_FLUID)  # what a flask catches of a sprite, by its kin
ORES: Final = (COAL, COPPER_ORE, TIN_ORE, IRON_ORE, IRON_ORE, SULFUR, MITHRIL_ORE)  # what a volcanic slime had swallowed
STONES: Final = (RUBY, RUBY, DIAMOND, SAPPHIRE, EMERALD, AMBER, QUARTZ)
SCRAP: Final = 9 * M // 20  # a slime smaller than this is nothing
LARGEST: Final = 3 * M
BITE: Final = 1 << 20  # volume a blow takes away, for each 64th of a point: a sword takes half a cubic metre
TURNS: Final = 32  # ticks from one slime's landing to the next. Less, and two could be in the air at once
SLIME_LEAP: Final = 20
SLIME_WINDUP: Final = 44
SLIME_REST: Final = 5 * BEATS // 4
JOLT, SETTLED = 7, 3 * BEATS  # beats that lightning in a blow holds something, and until it can again
BURNS: Final = 2 * BEATS  # beats something stays on fire
CALM: Final = 32  # ticks ahead that the end of an attacker is announced
REACHES: Final = 10 * M  # from the water's edge, a monk
WELLS: Final = 250 * M  # a pool this near someone is awake
ASLEEP: Final = 1 << 50  # what a slime adds to the number of somebody who sleeps, to tell them from who does not
REGROWN: Final = 600 * BEATS  # a nest that was emptied stays empty this long


@dataclass(frozen=True, slots=True)
class Glimpse:
    """What a player can see of a creature."""

    creature: int
    kind: int
    x: int
    y: int
    z: int
    heading: int  # clockwise from the grain's north, a full turn is 65536
    mood: int
    health: int  # of 256
    size: int  # how tall and wide
    burning: int = 0  # 1 if it is on fire
    most: int = 0  # the health it had at first, if that is not what its kind has
    level: int = 0  # of those that have one, and a name
    named: int = 0  # which: see elites.name_of. Of a guardian, 1 + its kind of spirit * 4 + its rank
    kin: int = 0  # of the embers, or of the frost
    kit: tuple[int, ...] = ()  # what one that fences has in its hands, and does with it: see duelists.kit
    bare: int = 0  # 1 for a sheep without its wool


VOLCANO_SLIME: Final = KINDS.index(VOLCANIC)


def heft(c: Creature) -> int:
    """What it weighs, in kilograms: a slime by the cube of its metres, and the rest by how tall they are."""
    kind = KINDS[c.kind]
    return max(kind.weighs * c.size ** 3 // M ** 3 if kind.hunts else kind.weighs * c.size // kind.size, 1)


def tough(level: int) -> int:
    """Percent of a blow it takes to do to a slime of this level what 100 do to one that has none."""
    return (160 + 14 * level) // 4


def glimpsed(glimpse: Glimpse) -> Kind:
    return KINDS[glimpse.kind]


def worth(glimpse: Glimpse) -> int:
    """The damage it would take to leave nothing of it: how much of a blow it can stop."""
    kind = glimpsed(glimpse)
    return glimpse.size ** 3 // BITE if kind.hunts else (glimpse.most or kind.health) * glimpse.health // 256


HOT: Final = (1, 5)  # what sets things alight: the wand and the ember staff


@dataclass(frozen=True, slots=True)
class Mark:
    """A player, as something flying sees them."""

    number: int
    x: int
    y: int
    z: int
    size: int = 18 * M // 10


@dataclass(slots=True)
class Creature:
    number: int
    kind: int
    x: int
    y: int
    z: int
    health: int
    breath: int
    heading: float = 0.0
    mood: Mood = Mood.GRAZE
    beats: int = 0  # in this mood
    after: int = 0  # who it is lunging at
    lands: int = 0  # and on which of their ticks
    size: int = M // 2
    pack: int = 0
    prey: int = 0  # the creature it is jumping at, when it is not a player
    aim: tuple[int, int] = (0, 0)
    by: frozenset[int] = frozenset()  # the players it will teach
    nest: Cell | None = None
    pool: Cell | None = None  # the one it came out of
    horde: bool = False  # it came when that overflowed: it goes looking
    way: tuple[tuple[int, int, int], ...] = ()  # out of the cave
    along: int = 0  # how far it has got on that
    burning: int = 0  # beats it goes on burning
    chilled: int = 0  # and is slow with cold
    lamed: int = 0  # or with a broken bone
    bleeding: int = 0  # harm that its wounds have yet to do
    drift: tuple[int, int] = (0, 0)  # how far a blow still shoves it
    jolted: int = 0  # beats that lightning still holds it, or below nothing, that it cannot again
    sore: int = 0  # beats that an animal minds what somebody did: see herds.py
    grudge: int = 0  # and who that was
    shorn: int = 0  # the beat at which the wool of a sheep has grown again
    foe: int = 0  # another creature that bit it
    sear: int = 0  # and what that does, every half second
    most: int = 0  # health it began with
    harm: int = 100  # percent of what its kind does
    elite: int = 0  # by which number it is written down: see elites.py
    level: int = 0
    named: int = 0
    post: tuple[int, int, int] | None = None  # what a guardian stands by
    owner: int = 0  # and for whom, as a mark
    body: int = 0  # and which piece of the world that is: see wards.py
    falls: int = 0  # how often the player it is going for had fallen before
    heard: tuple[int, int] | None = None  # where something drew it to, and until when
    kin: int = 0  # 1 if it is of the embers, 2 if of the frost: see KIN
    fights: Fighter | None = None  # what it is, if it fences: see duelists.py
    comes: tuple[int, int, int] | None = None  # the pack of the night it belongs to, by its square and its number there: see nights.py
    until: int = 0  # the beat it goes at, or for those of the night, the one until which it stays by day too

    @property
    def slow(self) -> bool:
        return self.chilled > 0 or self.lamed > 0

    def feel(self, mood: Mood) -> None:
        if mood != self.mood:
            self.mood, self.beats = mood, 0


@dataclass(frozen=True, slots=True)
class Prize:
    """What someone with a name left behind."""

    elite: Elite
    x: int
    y: int
    z: int
    by: frozenset[int]


@dataclass(frozen=True, slots=True)
class Mauled:
    """Something has got at somebody asleep. There is nothing to announce: nobody is there to meet it."""

    number: int  # of the sleeper
    creature: int
    damage: int
    energy: int


@dataclass(slots=True)
class Wild:
    """Every creature awake. They live around players and are forgotten when none is near."""

    ground: Ground
    dice: random.Random = field(default_factory=random.Random)
    scouts: Runner[Cell] = field(default_factory=InlineRunner[Cell])  # who works out the caves ahead
    creatures: dict[int, Creature] = field(default_factory=dict[int, Creature])
    _born: int = 0
    busy: dict[int, int] = field(default_factory=dict[int, int])  # player -> tick the last lunge at them lands
    _passed: dict[int, tuple[int, int]] = field(default_factory=lambda: dict[int, tuple[int, int]]())  # where everyone was a second ago
    _roused: dict[int, int] = field(default_factory=dict[int, int])  # pack -> beats it stays roused
    _heirs: dict[int, int] = field(default_factory=dict[int, int])  # a slime that came apart -> one of its pieces
    _felled: list[Creature] = field(default_factory=list[Creature])
    _calmed: list[tuple[int, int]] = field(default_factory=list[tuple[int, int]])  # player, creature that is no more
    faint: dict[int, int] = field(default_factory=dict[int, int])  # and by how many percent nearer something has to be to notice whom: see mods.unseen
    _flames: list[Flame] = field(default_factory=list[Flame])
    people: list[Mark] = field(default_factory=list[Mark])
    dozing: list[Mark] = field(default_factory=list[Mark])  # those of them who are asleep
    stung: list[tuple[int, int, int, tuple[int, int, int], int]] = field(
        default_factory=list[tuple[int, int, int, tuple[int, int, int], int]])  # players hit by what others let fly, and by what energy
    age: int = 0  # of the world, in beats: see heavens.py
    elites: dict[int, Elite] = field(default_factory=dict[int, Elite])  # everyone with a name, awake or not
    marked: set[int] = field(default_factory=set[int])  # those to write down, or to strike out
    left: list[Prize] = field(default_factory=lambda: list["Prize"]())  # what they left behind
    sparks: list[tuple[int, int, int]] = field(default_factory=list[tuple[int, int, int]])  # where lightning struck this beat
    fumes: list[tuple[int, int, int, int]] = field(default_factory=list[tuple[int, int, int, int]])  # where a sprite with something in it came apart, and what: see KIN_NAMES
    keen: list[Keen] = field(default_factory=list[Keen])  # critical hits, to be told
    freed: list[int] = field(default_factory=list[int])  # bodies whose guardian was beaten
    slain: list[tuple[int, Elite]] = field(default_factory=list[tuple[int, Elite]])  # players, and which of those did it
    hidden: frozenset[int] = frozenset()  # who is hard to find just now, asleep or awake, by number: see sleepers.py and totems.py
    abed: dict[int, Person] = field(default_factory=lambda: dict[int, "Person"]())  # who sleeps near somebody awake, for whatever hunts to find
    mauled: list[Mauled] = field(default_factory=lambda: list["Mauled"]())  # and what it did to them this beat
    dwellers: dict[int, Elite] = field(default_factory=dict[int, Elite])  # those awake at a pole. Nobody has to write them down: see fiends.py
    quiet: set[int] = field(default_factory=set[int])  # and those that were beaten, by number, until others take their places
    hushed: bool = False  # one more was, just now
    hosts: dict[Square, Host] = field(default_factory=lambda: dict[tuple[int, int], "Host"]())  # what is out at night, by the square: see nights.py
    counted: set[Square] = field(default_factory=set[tuple[int, int]])  # and which of those to write down
    rested: dict[tuple[int, int, int], int] = field(default_factory=dict[tuple[int, int, int], int])  # packs that have come, and the beat they may again
    words: list[tuple[int, str]] = field(default_factory=list[tuple[int, str]])  # what players hear of all that
    noises: list[tuple[int, int]] = field(default_factory=list[tuple[int, int]])  # where something burst this beat
    haven: tuple[tuple[int, int], ...] = ()  # near these places nothing comes up at night
    safe: frozenset[int] = frozenset()  # who is there now
    _bursts: list[Burst] = field(default_factory=list[Burst])
    _nests: dict[Cell, Nest] = field(default_factory=dict[Cell, Nest])
    beat: int = 0
    paths: Runner[None] | None = None  # who looks at the land before fast travellers get there
    pools: dict[Cell, Pool] = field(default_factory=dict[Cell, Pool])
    clock: Clock = time.time  # the world's own time, which runs while nobody plays
    changed: set[Cell] = field(default_factory=set[Cell])  # pools to write down
    _taught: list[tuple[int, Lesson]] = field(default_factory=list[tuple[int, Lesson]])
    _dug: list[Removal] = field(default_factory=list[Removal])
    _where: Moving[Creature] | None = None  # while they live through a beat: where each of them is
    _folk: Moving[tuple[int, Person]] | None = None  # and where the players are

    def others(self, x: int, y: int) -> Iterable[Creature]:
        """Every creature that may be within `SEEN` of here, and some that are not."""
        if self._where is None:
            return self.creatures.values()
        return [each for each in self._where.round(x, y) if each.number in self.creatures]

    def folk(self, x: int, y: int, people: Mapping[int, Person]) -> Iterable[tuple[int, Person]]:
        """Those of these people who may be within `FORGOTTEN` of here, and some who are not."""
        if self._folk is None:
            return people.items()
        return [each for each in self._folk.round(x, y) if each[0] in people]

    def _map(self, people: Mapping[int, Person]) -> None:
        self._where, self._folk = Moving(SEEN), Moving(FORGOTTEN)
        for each in self.creatures.values():
            self._where.put(each.number, each.x, each.y, each)
        for place, (number, person) in enumerate(people.items()):
            self._folk.put(place, person.body.x, person.body.y, (number, person))

    @property
    def born(self) -> int:
        """The last number given to anything."""
        return self._born

    def spares(self, x: int, y: int) -> bool:
        return any(max(map(abs, apart(*each, x, y))) < HAVEN for each in self.haven)

    def leaves(self, c: Creature, number: int) -> bool:
        """Does it let this player be? Near a start nothing begins to hunt anyone who has not struck it. What was after them already is not put off."""
        return number in self.safe and number not in c.by and c.mood not in (Mood.HUNT, Mood.LUNGE, Mood.SPENT)

    def add(self, kind: int, x: int, y: int, z: int | None = None, size: int = 0, pack: int = 0) -> Creature:
        self._born += 1
        x, y, _ = home(x, y)
        each = KINDS[kind]
        self.creatures[self._born] = born = Creature(
            self._born, kind, x, y, self.ground.height(x, y) if z is None else z,
            each.health, each.breath, self.dice.random() * math.tau,
            size=size or each.size, pack=pack or self._born, most=each.health)
        if self._where is not None:
            self._where.put(born.number, x, y, born)
        return born

    def mapped(self) -> Nearby[Creature]:
        """Where they all are now, for `near`."""
        return Nearby(SEEN, ((c.x, c.y, c) for c in self.creatures.values()))

    def near(self, body: Body, among: Nearby[Creature] | None = None, made: dict[int, Glimpse] | None = None) -> tuple[Glimpse, ...]:
        """What somebody sees of them. Whoever asks for many at once hands in the map, and what was `made` already: everybody sees the same of a creature."""
        made = {} if made is None else made
        found: list[Glimpse] = []
        for east, north, c in (among or self.mapped()).to(body.x, body.y):
            if math.hypot(east, north, body.z - c.z) < SEEN:
                if (each := made.get(c.number)) is None:
                    each = made[c.number] = Glimpse(
                        c.number, c.kind, c.x, c.y, c.z, round(c.heading / math.tau * FULL_TURN) % FULL_TURN,
                        int(c.mood), max(c.health, 0) * 256 // max(c.most, 1), c.size,
                        int(c.burning > 0), 0 if c.most == KINDS[c.kind].health else c.most, c.level, c.named, c.kin, duelists.kit(c), int(c.shorn > self.beat))
                found.append(each)
        return tuple(found)

    def hurt(self, number: int, blow: int, by: int = 0, sword: bool = False, toward: tuple[int, int] = (0, 0),
             fire: bool = False, energy: int = FORCE, parts: tuple[int, int, int] = (0, 0, 0), keen: bool = False, biter: int = 0, breaks: int = 0) -> None:
        """A blow the server has confirmed, by a player or by another creature, and which way it went. `parts` is how much of it is fire, cold and lightning, and
        `biter` the creature it came from. `breaks` is the percent that goes for the bones."""
        while number in self._heirs:  # struck before they saw it come apart
            number = self._heirs[number]
        creature = self.creatures.get(number)
        if creature is None or creature.mood == Mood.DOWN:
            return
        if by and KINDS[creature.kind].friend:
            return  # it takes no notice
        if energy == SHOCK and KINDS[creature.kind] is SPRITE:
            return  # that is what they are made of
        bears = tuple(own * each // 100 for own, each in zip(KINDS[creature.kind].bears, KIN[creature.kin], strict=True))
        if breaks >= 50 and KINDS[creature.kind].brittle:
            bears = (KINDS[creature.kind].brittle, *bears[1:])
        blow = ((blow - sum(parts)) * bears[HEAT if fire and energy == FORCE else min(energy, BLAST)] + parts[0] * bears[HEAT] + parts[1] * bears[COLD] + parts[2] * (0 if KINDS[creature.kind] is SPRITE else 100)) // 100
        if creature.fights:
            at = next(((each.x, each.y) for each in self.people if by and each.number == by), None) or next(((each.x, each.y) for each in (self.creatures.get(biter),) if each), (creature.x, creature.y))
            blow = duelists.takes(creature, blow, HEAT if fire and energy == FORCE else min(energy, SHOCK), *at)
        if biter and not (herds.hostile(creature) and (other := self.creatures.get(biter)) and herds.hostile(other)):  # an arrow that strays into a friend starts no quarrel
            creature.foe = biter
        if by and KINDS[creature.kind].manner == "roams":
            herds.struck(self, creature, by)
        if keen:
            self.keen.append(Keen(creature.x, creature.y, creature.z + creature.size // 2, by, blow))
        if by and (sword or not KINDS[creature.kind].by_sword):
            creature.by |= {by}
        if KINDS[creature.kind].hunts and creature.level:
            blow = blow * 100 // tough(creature.level)
        if KINDS[creature.kind].hunts and fire:  # boiled away, not cut: what is left is still one
            left = creature.size ** 3 - blow * BITE
            if left < SCRAP ** 3:
                self._fell(creature)
            else:
                creature.size = round(left ** (1 / 3))
            return
        if KINDS[creature.kind].hunts:
            # Its pieces fly the way the blade went, or straight back from whoever countered it.
            away = math.atan2(*toward) if any(toward) else creature.heading + math.pi
            self._come_apart(creature, blow, away)
            return
        creature.health -= blow
        if creature.health <= 0:
            self._fell(creature)

    def mark(self, number: int, blow: int, fire: bool, cold: bool, shock: bool = False) -> None:
        """What a blow leaves behind in what it met, if the weapon had it in it."""
        while number in self._heirs:
            number = self._heirs[number]
        c = self.creatures.get(number)
        if c is None or c.mood == Mood.DOWN or KINDS[c.kind].friend:
            return
        if fire:
            c.burning, c.sear = BURNS, max(c.sear if c.burning else 0, blow // 10)
        if cold:
            c.chilled = 2 * BEATS
        if shock and not c.jolted:
            c.jolted = JOLT

    def shake(self, number: int, blow: int, toward: tuple[int, int], push: int, gouges: int, breaks: int) -> None:
        """What else a blow does to something: shove it, open it, lame it. See blows.py. A slime has no bones and no blood, and its pieces fly anyway."""
        while number in self._heirs:
            number = self._heirs[number]
        c = self.creatures.get(number)
        if c is None or c.mood == Mood.DOWN or KINDS[c.kind].hunts or KINDS[c.kind].friend:
            return
        kind, long = KINDS[c.kind], round(math.hypot(*toward))
        if c.fights and c.fights.fended:  # a shield stops the harm, not the weight behind it
            gouges = breaks = 0
        if push and long:
            far = blows.slides(blows.speed(push, heft(c)))
            c.drift = blows.scaled(toward[0], long, far), blows.scaled(toward[1], long, far)
        if kind.bleeds:
            c.bleeding += blow * gouges // (100 * SEEPS)
        most = max(c.most, 1)
        if blow * 100 >= most * injuries.HEAVY and blow * breaks >= most * injuries.CRACKS:
            c.lamed = LAMED

    def _drift(self, c: Creature) -> None:
        """Half of what is left of a shove, each beat. A wall ends it, a ledge does not."""
        step = blows.scaled(c.drift[0], 2, 1), blows.scaled(c.drift[1], 2, 1)
        x, y = c.x + step[0], c.y + step[1]
        level = self.ground.footing(x, y, c.z)
        if max(map(abs, step)) < M // 50 or level - c.z > 6 * M // 10 or self.ground.solid(x, y, max(level, c.z) + M // 2) or (
                self.ground.works.all and self.barred(c.x, c.y, x, y, c.z)):
            c.drift = 0, 0
            return
        c.drift = c.drift[0] - step[0], c.drift[1] - step[1]
        c.x, c.y, turn = home(x, y)
        c.z = max(c.z, level)
        if turn:
            c.heading, c.drift = (c.heading - turn * math.pi / 2) % math.tau, (0, 0)

    def launch(self, cast: Cast, by: int, keen: bool = False) -> None:
        """A flame the server has confirmed, or one that a creature let go of: by its number, below nothing."""
        self._born += 1
        self._flames.append(replace(lit(cast, self._born, by), keen=keen))

    def dug_now(self) -> list[Removal]:
        done, self._dug = self._dug, []
        return done

    def pools_near(self, body: Body) -> tuple[PoolSeen, ...]:
        now = self.clock()
        return tuple((p.x, p.y, p.z, p.wide, p.part(now), min(int(p.burning(now) * 256 / p.price), 256 if p.clean else 255), int(p.molten))
                     for p in self.pools.values() if (not p.over or now - p.clean < CLEAN) and _flat(body, p) < WELLS)

    def at_a_pool(self, body: Body, what: str, amount: int, by: int) -> None:
        """What a monk does at the nearest pool in reach."""
        now = self.clock()
        near = [p for p in self.pools.values() if not p.over and _flat(body, p) < p.wide + REACHES and abs(body.z - p.z) < REACHES]
        if not near:
            return
        pool = min(near, key=lambda p: _flat(body, p))
        self.changed.add(pool.cell)
        if what == "still":
            for _ in range(max(amount // POINT, 1)):
                pool.hasten(now)
        elif pool.feed(amount, by, now):
            self._taught += [(number, Lesson(0, "cleansed", "wisdom", pool.price // 8)) for number in pool.fed_by]

    def ordered(self, body: Body, what: str, amount: int, kind: int, size: int) -> None:
        """What an admin asks for: creatures, a pool, or none of either anywhere near."""
        if what == "spawn":
            self._born += 1
            pack = self._born
            for i in range(amount):
                turn, far = math.tau * i / amount, (7 + i % 3 * 2) * M
                x, y = body.x + round(math.sin(turn) * far), body.y + round(math.cos(turn) * far)
                z = self.ground.footing(x, y, body.z + 2 * M)
                if KINDS[kind].manner == "roams":
                    herds.make(self, kind, x, y, z, pack, size if kind == herds.DEER else 0)
                elif KINDS[kind].manner:
                    fiends.make(self, kind, x, y, z + 3 * M * (KINDS[kind].manner == "flies"), size * M // 2 or KINDS[kind].size, pack).until = fiends.STAYS + self.beat
                else:
                    c = self.add(kind, x, y, z, size * M // 2, pack if KINDS[kind].hunts else 0)
                    if kind == VOLCANO_SLIME:
                        c.level = max(fiends.level_at(x, y), fiends.POLAR[0])
                        c.harm = elites.stronger(c.level, elites.ELITE)[1]
        elif what == "pool":
            x, y, _ = home(body.x, body.y + (kind + 5) * M)
            cell = x // CELL, y // CELL
            self.pools.pop(cell, None)
            made = dig(self.ground, cell, Spot(x, y, self.ground.footing(x, y, body.z + 2 * M), 1.0, 7 * M), self.dice, self.clock())
            if made:
                self.pools[cell], holes = made
                self.pools[cell].wide, self.pools[cell].ends = min(kind * M, made[0].wide), self.clock() + amount
                self.changed.add(cell)
                self._dug += holes
        else:
            self.creatures = {n: c for n, c in self.creatures.items() if far_from(body, c) > SEEN}
            for cell, pool in self.pools.items():
                if _flat(body, pool) < WELLS:
                    pool.over, pool.queue = True, []
                    self.changed.add(cell)

    def flames_near(self, body: Body) -> tuple[tuple[int, int, int, int, int, int], ...]:
        return tuple((f.by, f.x, f.y, f.z, f.power, f.kind) for f in self._flames
                     if max(map(abs, apart(body.x, body.y, f.x, f.y))) < 3 * SEEN)

    def alight(self) -> list[tuple[int, int, int, int]]:
        """Fire on its way through the air, or on something that runs: whose, and where."""
        return [(f.by, f.x, f.y, f.z) for f in self._flames if f.kind not in COLD_KINDS] + [
            (0, c.x, c.y, c.z) for c in self.creatures.values() if c.burning > 0] + [(0, *at) for at in self.sparks]

    def burst_now(self) -> list[Burst]:
        done, self._bursts = self._bursts, []
        return done

    def _burn(self) -> None:
        """Move every flame on, and let what is on fire burn."""
        alive = [c for c in self.creatures.values() if c.mood != Mood.DOWN]
        for flame in list(self._flames):
            burst = fly(flame, self.ground, [*(c for c in alive if -c.number != flame.by), *(each for each in self.people if each.number != flame.by)], BEAT)
            if burst is None:
                continue
            self._flames.remove(flame)
            self._bursts.append(burst)
            self.noises.append((burst.x, burst.y))
            for c in alive:
                hurt = scorched(burst, flame.hurt, self.ground, c) if -c.number != flame.by else 0
                hot = flame.kind in HOT
                if hurt:
                    if hot:
                        c.burning, c.sear = BURNS, max(c.sear if c.burning else 0, hurt // 8)
                    kind = ENERGY.get(flame.kind, HEAT)
                    self.hurt(c.number, hurt, max(flame.by, 0), fire=hot, energy=kind, keen=flame.keen, biter=max(-flame.by, 0))
                    self.shake(c.number, hurt, flame.way[:2], *blows.marks(SHOT if flame.kind == ARROW_KIND else BOLT, hurt, kind))
            for each in self.people:
                hurt = scorched(burst, flame.hurt, self.ground, each) if each.number != flame.by else 0
                if hurt:
                    self.stung.append((flame.by, each.number, hurt, (burst.x, burst.y, burst.z), ENERGY.get(flame.kind, HEAT)))
        for c in alive:
            if c.burning and c.mood != Mood.DOWN:
                c.burning -= 1
                if c.burning % (BEATS // 2) == 0:
                    self.hurt(c.number, c.sear, fire=True)

    def call_off(self, c: Creature) -> None:
        if c.mood == Mood.LUNGE and c.after:
            self._calmed.append((c.after, c.number))

    def _fell(self, c: Creature) -> None:
        self.call_off(c)
        c.feel(Mood.DOWN)
        self._felled.append(c)
        fiends.beaten(self, c)

    def _crystals(self, c: Creature) -> list[int]:
        """What one of those who felled it finds, now and then."""
        thing, often = CRYSTALS.get(KINDS[c.kind].name, (0, 0))
        found = [thing] * (self.dice.randrange(100) < often) + [KINS[c.kin]] * (KINS[c.kin] > 0 and self.dice.randrange(100) < 60)
        if KINDS[c.kind] is DEER:
            return [HIDES[c.kin]] * (1 + (self.dice.randrange(100) < 25 + c.level // 25)) if c.kin else [HIDE] * (2 + self.dice.randrange(2 + c.level // 20))
        if KINDS[c.kind] is SHEEP:
            return [HIDE] + [WOOL] * (c.shorn <= self.beat)
        if KINDS[c.kind] is VOLCANIC:  # and what it had swallowed on its way up, more of it the larger it was
            found += [self.dice.choice(ORES) for _ in range(1 + self.dice.randrange(1 + 2 * c.size // M))]
            found += [self.dice.choice(STONES)] * (self.dice.randrange(100) < 14 + c.level // 25)
        return found

    def _come_apart(self, c: Creature, blow: int, away: float) -> None:
        """Take away what the blow is worth. The harder it was, the more pieces are left."""
        left, least = c.size ** 3 - blow * BITE, SCRAP ** 3
        if left < least:
            self._fell(c)
            return
        pieces = min(2 + blow // (24 * POINT), 4, left // least)
        size = round((left / pieces) ** (1 / 3))
        self.call_off(c)
        del self.creatures[c.number]
        for i in range(pieces):
            way = away + (i - (pieces - 1) / 2) * 1.3 + self.dice.uniform(-0.2, 0.2)
            x, y = c.x + round(math.sin(way) * size / 2), c.y + round(math.cos(way) * size / 2)
            piece = self.add(c.kind, x, y, c.z, size, c.pack)
            piece.level, piece.harm = c.level, c.harm
            piece.heading, piece.by, piece.mood, piece.nest = way % math.tau, c.by, Mood.SPENT, c.nest
            piece.pool, piece.horde, piece.way, piece.along = c.pool, c.horde, c.way, c.along
            self._heirs[c.number] = piece.number

    def step(self, beat: int, people: Mapping[int, Person]) -> list[tuple[int, Coming]]:
        """One beat of every life. Returns the attacks begun and ended and the lessons learned, and by whom."""
        self._map(people)
        try:
            return self._step(beat, people)
        finally:
            self._where = self._folk = None  # until the next beat anybody may put them anywhere

    def _step(self, beat: int, people: Mapping[int, Person]) -> list[tuple[int, Coming]]:
        self.beat = beat
        self.safe = frozenset(number for number, person in people.items() if self.spares(person.body.x, person.body.y))
        self.people = [Mark(number, person.body.x, person.body.y, person.body.z) for number, person in people.items()] + self.dozing
        if beat % BEATS == 0:
            self._settle(people)
        self.sparks.clear()
        self._roused = {pack: left - 1 for pack, left in self._roused.items() if left > 0}
        self._burn()
        if beat % 6 == 0:
            for pool in self.pools.values():
                if pool.awake and pool.queue:
                    self._climb_out(pool)
        threats: list[tuple[int, Coming]] = [
            (number, Lesson(people[number].tick + WARNING, "famed" if c.elite else KINDS[c.kind].deed, KINDS[c.kind].teaches, KINDS[c.kind].lesson * (100 + 10 * c.level) // 100))
            for c in self._felled for number in c.by if number in people]
        threats += [(number, Gift(people[number].tick + WARNING, thing, 1)) for c in self._felled for number in sorted(c.by) if number in people
                    for thing in self._crystals(c)]
        threats += [(number, Gift(people[number].tick + WARNING, FLUIDS[c.kin], 1, FLASK)) for c in self._felled if KINDS[c.kind] is SPRITE for number in sorted(c.by) if number in people]
        threats += [(number, Calm(people[number].tick + CALM, creature)) for number, creature in self._calmed
                    if number in people]
        threats += [(number, replace(lesson, at=people[number].tick + WARNING)) for number, lesson in self._taught
                    if number in people]
        self._taught.clear()
        self._felled.clear()
        self._calmed.clear()
        seen = {number: person for number, person in people.items() if person.tick >= person.life.unseen and not person.life.down}
        for creature in list(self.creatures.values()):
            found = self._turn(creature, people, seen)
            if self._where is not None:
                self._where.put(creature.number, creature.x, creature.y, creature)  # nobody moves but whose turn it is
            if found:
                threats.append(found)
        return threats

    def _turn(self, creature: Creature, people: Mapping[int, Person], seen: Mapping[int, Person]) -> tuple[int, Threat] | None:
        """What one of them does with a beat."""
        creature.beats += 1
        creature.chilled, creature.lamed = max(creature.chilled - 1, 0), max(creature.lamed - 1, 0)
        if any(creature.drift):
            self._drift(creature)
        if creature.bleeding and creature.beats % (BEATS // 2) == 0:
            lost = min(max(creature.bleeding // 10, POINT // 4), creature.bleeding)
            creature.bleeding -= lost
            self.hurt(creature.number, lost)
        if creature.mood == Mood.DOWN:
            if creature.beats > 2 * BEATS:
                del self.creatures[creature.number]
            return None
        if creature.jolted:
            creature.jolted += 1 if creature.jolted < 0 else -1
            if not creature.jolted and creature.mood != Mood.LUNGE:
                creature.jolted = -SETTLED
            if creature.jolted > 0 and creature.mood != Mood.LUNGE:
                return None
        kind = KINDS[creature.kind]
        return herds.live(self, creature, people) if kind.manner == "roams" else fiends.live(self, creature, people) if kind.manner else self._hunt(creature, seen) if kind.hunts else self._live(creature, people)

    def _settle(self, people: Mapping[int, Person]) -> None:
        """Forget the far ones, and let new ones wander in out of nowhere in particular."""
        for number, creature in list(self.creatures.items()):
            if creature.pool is None and all(far_from(person.body, creature) > FORGOTTEN for _, person in self.folk(creature.x, creature.y, people)):
                del self.creatures[number]
                fiends.asleep(self, creature)
                if creature.nest in self._nests and creature.mood != Mood.DOWN:  # it goes on waiting there
                    self._nests[creature.nest].held.append(Spot(creature.x, creature.y, creature.z, 1.0, creature.size))
        for pool in self.pools.values():
            self._well(pool, any(_flat(person.body, pool) < WELLS for person in people.values()))
        passed, self._passed = self._passed, {number: (person.body.x, person.body.y) for number, person in people.items()}
        for number, person in people.items():
            body = person.body
            if number in passed and max(map(abs, apart(body.x, body.y, *passed[number]))) > FLEETING:
                if self.paths is not None and self.paths.room:
                    self.paths.drain()
                    self.paths.submit(partial(self.ground.scout, body.x, body.y, *(-part for part in apart(body.x, body.y, *passed[number]))))
                continue  # whoever flies past at this pace sees none of it, and finding out what is there takes long
            self.ground.rock_ahead(body.x, body.y, body.z)
            if not self.ground.known(body.x, body.y, 100 * M):
                continue  # in a world of one's own this is the thread that draws. A server of its own always knows: see caves.py
            seen = [c.kind for c in self.others(body.x, body.y) if far_from(body, c) < SEEN]
            for kind, each in enumerate(KINDS):
                if seen.count(kind) >= each.crowd:
                    continue
                turn, away = self.dice.random() * math.tau, self.dice.randint(35 * M, 80 * M)
                x, y, _ = home(body.x + round(math.sin(turn) * away), body.y + round(math.cos(turn) * away))
                level = self.ground.height(x, y)
                if (abs(level - body.z) < 60 * M and level > self.ground.water(x, y) + 3 * M // (1 if level < 4 * M else 8) and not self.ground.broken(x, y)
                        and any(word in each.homes for word in self.ground.biome(x, y).split())):
                    self.add(kind, x, y)
            self._wake_nests(body)
            fiends.gather(self, person, people)
            herds.gather(self, body)

    def _wake_nests(self, body: Body) -> None:
        """Show what waits in the nests around a player. A new one is looked into only once, one a
        second, and before it is close enough to see anything appear."""
        for cell in self.scouts.drain():
            self._nests[cell].scouted = True
        if abs(body.z - self.ground.height(body.x, body.y)) > SEEN:
            return  # flying over, or far too deep
        looked = False
        waiting: list[Spot] = []
        for i in (0, 1, -1):
            for j in (0, 1, -1):
                x, y, _ = home(body.x + i * CELL, body.y + j * CELL)
                cell = x // CELL, y // CELL
                nest = self._nests.setdefault(cell, Nest())
                near = i == j == 0
                if cell in self.pools:
                    continue
                if not nest.asked:
                    nest.asked = True
                    self.scouts.submit(partial(survey, self.ground, cell))
                elif nest.scouted and nest.ripe <= self.beat and not (near and nest.ripe) and not looked:
                    nest.ripe, looked = self.beat + REGROWN, True
                    if self.ground.ashen(x, y):
                        self._simmer(cell, nest)
                    elif self.dice.random() < CHANCE:
                        self._spring(cell)
                    else:
                        nest.held = gather(self.ground, cell, self.dice, SCRAP, LARGEST)
                pack = self._born + 1
                for spot in nest.held:
                    if math.hypot(*apart(body.x, body.y, spot.x, spot.y)) < FORGOTTEN - 20 * M:
                        self._condense(spot.x, spot.y, spot.z, spot.room, pack).nest = cell
                    else:
                        waiting.append(spot)
                nest.held, waiting = waiting, []

    # Pools.

    def _condense(self, x: int, y: int, z: int, size: int, pack: int, level: int = 0, molten: bool | None = None) -> Creature:
        """A slime. By the volcano it has a level, and unless it came out of water it is one of its own."""
        level = level or (fiends.level_at(x, y) if self.ground.ashen(x, y) else 0)
        c = self.add(VOLCANO_SLIME if level and molten is not False else 1, x, y, z, size, pack)
        if level:
            c.level, c.harm = level + self.dice.randrange(16), elites.stronger(level, elites.ELITE)[1]
        return c

    def _simmer(self, cell: Cell, nest: Nest) -> None:
        """What is on a patch of the volcano: a pool now and then, of magma mostly and else of water, a pack of what came out of one, or only ash."""
        luck = self.dice.random()
        for _ in range(4 if luck < 0.4 else 0):
            x, y, _ = home(cell[0] * CELL + self.dice.randrange(8 * M, CELL - 8 * M), cell[1] * CELL + self.dice.randrange(8 * M, CELL - 8 * M))
            z = self.ground.height(x, y)
            if z < self.ground.water(x, y) + M or self.ground.broken(x, y):
                continue
            if luck < 0.14:
                made = dig(self.ground, cell, Spot(x, y, z, 1.0, 7 * M), self.dice, self.clock())
                if made is None:
                    continue
                self.pools[cell], holes = made
                self.pools[cell].molten, self.pools[cell].level = luck < 0.09, fiends.level_at(x, y)
                self._dug += holes
                self.changed.add(cell)
                return
            nest.held = [Spot(x + self.dice.randint(-3 * M, 3 * M), y + self.dice.randint(-3 * M, 3 * M), z, 1.0, self.dice.randint(M, LARGEST)) for _ in range(self.dice.randint(2, 4))]
            return

    def _spring(self, cell: Cell) -> None:
        """A place that could be a pool, on the day somebody first comes near it."""
        spot = darkest(self.ground, cell, self.dice)
        if spot is None or self.dice.random() > spot.gloom:
            return
        made = dig(self.ground, cell, spot, self.dice, self.clock())
        if made:
            self.pools[cell], holes = made
            self._dug += holes
            self.changed.add(cell)

    def _well(self, pool: Pool, near: bool) -> None:
        """A second of a pool, or all the time since somebody last came."""
        now = self.clock()
        if near != pool.awake:
            (self._wake_pool if near else self.rest)(pool)
            self.changed.add(pool.cell)
        if not near or pool.over:
            return
        for count in pool.due(now):
            pool.queue += [self._size(pool, now) for _ in range(count)]
            self.changed.add(pool.cell)
        if now >= pool.ends:
            pool.queue += [self._size(pool, now) for _ in range(pool.horde)]
            pool.over, pool.way = True, self._way(pool)
            for c in self.creatures.values():  # those already out go with them
                if c.pool == pool.cell:
                    self._out_of(pool, c)
            self.changed.add(pool.cell)

    def _way(self, pool: Pool) -> tuple[tuple[int, int, int], ...]:
        under = self.ground.height(pool.x, pool.y) - pool.z > 2 * M
        return out_of(self.ground, pool.x, pool.y, pool.z) if under else ()

    def _size(self, pool: Pool, now: float) -> int:
        """The later, the larger."""
        return SCRAP + round((LARGEST - SCRAP) * float(self.dice.random() ** (6 - 3 * pool.part(now) / 256)))

    def _wake_pool(self, pool: Pool) -> None:
        """Somebody is back. Whatever came out meanwhile is standing about."""
        pool.awake, now = True, self.clock()
        if not pool.over:
            for count in pool.due(now):
                pool.held += [self._size(pool, now) for _ in range(count)]
            if now >= pool.ends:
                pool.over = True
                pool.held += [self._size(pool, now) for _ in range(pool.horde)]
        if pool.over and pool.held:
            pool.way = self._way(pool)
        pool.held.sort(reverse=True)
        pack = self._born + 1
        for size in pool.held[:WAITING]:
            turn, far = self.dice.random() * math.tau, pool.wide + self.dice.randint(M, 5 * M)
            x, y = pool.x + round(math.sin(turn) * far), pool.y + round(math.cos(turn) * far)
            floor = self.ground.footing(x, y, pool.z + 2 * M)
            if self.ground.solid(x, y, pool.z + M) or abs(floor - pool.z) > 6 * M:
                x, y, floor = pool.x, pool.y, self.ground.footing(pool.x, pool.y, pool.z)
            self._out_of(pool, self._condense(x, y, floor, size, pack, pool.level, pool.molten))
        pool.held = []

    def rest(self, pool: Pool) -> None:
        """Nobody is near. Remember only how many are out, and how large."""
        pool.awake = False
        for number, c in list(self.creatures.items()):
            if c.pool == pool.cell:
                del self.creatures[number]
                if c.mood != Mood.DOWN:
                    pool.held.append(c.size)
        pool.held += pool.queue
        pool.queue = []

    def _out_of(self, pool: Pool, c: Creature) -> Creature:
        c.pool, c.horde, c.way = pool.cell, pool.over, pool.way
        return c

    def _climb_out(self, pool: Pool) -> None:
        """The next one comes up in the middle, and walks."""
        if sum(c.pool == pool.cell for c in self.creatures.values()) >= CROWD:
            return
        x, y = pool.x + self.dice.randint(-M // 2, M // 2), pool.y + self.dice.randint(-M // 2, M // 2)
        c = self._out_of(pool, self._condense(x, y, self.ground.footing(x, y, pool.z), pool.queue.pop(0), 10**6 + pool.waves, pool.level, pool.molten))
        c.mood = Mood.EMERGE
        if c.way:
            c.heading = way_to(c, c.way[min(1, len(c.way) - 1)])

    def _wade(self, c: Creature, pool: Pool) -> None:
        """Out from the middle to dry ground, and a little on."""
        if math.hypot(*apart(pool.x, pool.y, c.x, c.y)) > pool.wide + M or c.beats > 7 * BEATS:
            c.feel(Mood.GRAZE)
            return
        for way in (0.0, 0.7, -0.7, 1.5, -1.5):
            if self.can_go(c, c.heading + way, M):
                c.heading = (c.heading + way) % math.tau
                self.move(c, 5 * M // 2)
                return
        c.heading = (c.heading + 2.4) % math.tau

    def _seek(self, c: Creature, people: Mapping[int, Person]) -> bool:
        """One of a horde: out of its cave, and then to whoever is nearest."""
        if c.along < len(c.way):
            goal = c.way[c.along]
            if math.hypot(*apart(c.x, c.y, *goal[:2])) < 2 * M:
                c.along += 1
                return True
            toward = way_to(c, goal)
        else:
            body = min((p.body for p in people.values()), key=lambda body: far_from(body, c), default=None)
            if body is None or far_from(body, c) > 2 * WELLS:
                return False
            toward = way_to(c, body)
        for way in (0.0, 0.5, -0.5, 1.0, -1.0, 1.6, -1.6, 2.4, -2.4):
            if self._clamber(c, (toward + way) % math.tau, 4 * M):
                return True
        c.along += self.beat % (2 * BEATS) == 0  # stuck: try for the next place instead
        return True

    def _clamber(self, c: Creature, way: float, speed: int) -> bool:
        """Over ledges that would stop anything with legs: a slime in a flood goes up them."""
        ahead = max(speed * BEAT // 64, M // 2)
        x, y = c.x + round(math.sin(way) * ahead), c.y + round(math.cos(way) * ahead)
        level = self.ground.footing(x, y, c.z + 3 * M // 2)
        if level < 0 or not -5 * M < level - c.z < 2 * M or self.ground.solid(x, y, level + M // 2):
            return False
        far = speed * BEAT // (128 if c.slow else 64)
        c.x, c.y, turn = home(c.x + round(math.sin(way) * far), c.y + round(math.cos(way) * far))
        c.heading = (way - turn * math.pi / 2) % math.tau
        c.z = max(c.z, level)
        return True

    def notices(self, far: float, number: int) -> float:
        """From how far something notices this one that would anybody else from `far`. Once it is after them that is no help any more."""
        return far * (100 - self.faint.get(number, 0)) / 100

    def _live(self, c: Creature, people: Mapping[int, Person]) -> tuple[int, Threat] | None:
        kind = KINDS[c.kind]
        self.settle(c)
        if c.mood == Mood.LUNGE:
            self.land(c, people)
            return None
        if not people:
            return None
        near = list(self.folk(c.x, c.y, people))
        far, number, person = min(((far_from(each.body, c), number, each) for number, each in near), key=lambda each: each[0], default=(math.inf, 0, None))
        hunters = [s for s in self.others(c.x, c.y) if KINDS[s.kind].hunts and s.mood != Mood.DOWN and far_from(s, c) < kind.wary]
        if hunters and far > kind.wary:  # nobody to fear but a slime
            way = self.way_out(c, hunters)
            c.feel(Mood.BAY if way is None else Mood.FLEE)
            if way is not None:
                c.heading = way
                self.move(c, kind.speed if c.breath else kind.tired_speed)
            c.breath = max(c.breath - 1, 0)
            return None
        if c.mood == Mood.SPENT and c.beats < BEATS:
            return None
        if person is None or far > (kind.wary * 2 if c.mood == Mood.FLEE else self.notices(kind.wary, number)):
            c.feel(Mood.GRAZE)
            c.breath = min(c.breath + 1, kind.breath)
            self._graze(c)
            return None

        # Someone who knows trapping cuts off more ways, from farther.
        reach = kind.close + person.life.able("trapping") * M // 4
        way = self.way_out(c, [*hunters, *(each.body for _, each in near)])
        # Once out of breath it stays put until a third of it is back.
        spent = c.breath <= 0 or (c.mood == Mood.BAY and c.breath < kind.breath // 3)
        if (way is None or spent) and far < reach:
            c.feel(Mood.BAY)
            c.heading = way_to(c, person.body)
            c.breath = min(c.breath + 1, kind.breath // 3)
            if c.beats > BEATS // 2 and person.tick > self.busy.get(number, -1):
                c.feel(Mood.LUNGE)
                c.after, c.lands = number, person.tick + WARNING
                self.busy[number] = c.lands + LEAP
                worse = elites.savage(self.dice, 0, 0, 0)
                hurts = kind.damage * worse // 100
                return number, Threat(c.number, c.lands, c.x, c.y, c.z, hurts, kind.defence, keen=worse > 100, weighs=heft(c), **blows.marks(kind.hit, hurts)._asdict())
            return None
        if way is None:
            c.feel(Mood.BAY)
            c.heading = way_to(c, person.body)
            return None
        c.feel(Mood.FLEE)
        c.heading = way
        c.breath = max(c.breath - 1, 0)
        self.move(c, kind.speed if c.breath else kind.tired_speed)
        return None

    def land(self, c: Creature, people: Mapping[int, Person]) -> bool:
        """Come down where the leap ended, once the player's own time has reached it. True when it has."""
        person = people.get(c.after)
        if person is not None and person.tick < c.lands and c.beats < 5 * BEATS:
            return False
        c.feel(Mood.SPENT)
        c.breath = KINDS[c.kind].breath // 3
        if person is None:
            return True
        if KINDS[c.kind].stuns:
            x, y, z = aim_of(person.life, c.lands)[1:]
            self.sparks.append((x, y, z + M))
            return True  # it threw something, and stays where it is
        x, y, z = aim_of(person.life, c.lands)[1:]  # and not where they are: whoever fell meanwhile woke up somewhere else
        dx, dy = apart(c.x, c.y, x, y)
        length, short = math.hypot(dx, dy), c.size // 2 + 3 * M // 4
        if short < length < 12 * M:
            part = (length - short) / length
            c.x, c.y, turn = home(c.x + round(dx * part), c.y + round(dy * part))
            c.heading -= turn * math.pi / 2
            c.z = max(c.z, z)
        return True

    def _graze(self, c: Creature) -> None:
        """A hop now and then, one way or another."""
        if c.beats % 24 == 0:
            c.heading = (c.heading + self.dice.uniform(-1.5, 1.5)) % math.tau
        if c.beats % 24 < 7 and self.can_go(c, c.heading, M):
            self.move(c, 2 * M)

    def _hunt(self, c: Creature, people: Mapping[int, Person]) -> tuple[int, Threat] | None:
        """A slime's beat: find the nearest thing alive, get near it, and wait for a turn to jump."""
        kind = KINDS[c.kind]
        self.settle(c)
        if c.mood == Mood.LUNGE:
            self.land(c, people) if c.after else self._pounce(c)
            return None
        if c.mood == Mood.EMERGE and c.pool in self.pools:
            self._wade(c, self.pools[c.pool])
            return None
        if c.mood == Mood.SPENT and c.beats < SLIME_REST:
            if c.beats <= 4 and c.by and self.can_go(c, c.heading, M // 2):  # thrown aside by the blow
                self.move(c, 5 * M)
            return None
        # Players first: they count as a little nearer than they are.
        near: list[tuple[float, int, Body | Creature]]
        near = [(far_from(person.body, c) * 0.8, number, person.body) for number, person in self.folk(c.x, c.y, people) if not self.leaves(c, number)]
        near += [(far_from(other, c), -other.number, other) for other in self.others(c.x, c.y)
                 if not KINDS[other.kind].hunts and KINDS[other.kind].manner in ("", "roams") and other.mood != Mood.DOWN]
        near += [(far_from(person.body, c) * (3 if number in self.hidden else 1), ASLEEP + number, person.body) for number, person in self.abed.items()]
        near = [each for each in near if abs(each[2].z - c.z) < 8 * M]  # not through a hill
        if c.horde and c.along < len(c.way):  # still in its cave: only what it can jump on, or the walls would hold it
            near = [each for each in near if each[0] < kind.close and abs(each[2].z - c.z) < 3 * M]
        far, number, prey = min(near, key=lambda each: each[0], default=(math.inf, 0, None))
        if prey is None or far > (kind.wary * 1.5 if c.pack in self._roused else kind.wary if c.mood == Mood.HUNT else self.notices(kind.wary, number)):
            if c.horde and self._seek(c, {number: person for number, person in people.items() if number not in self.safe}):
                c.feel(Mood.HUNT)
                return None
            c.feel(Mood.GRAZE)
            if c.beats % 96 < 60:  # mostly it sits and waits
                return None
            self._graze(c)
            return None
        self._roused[c.pack] = 3 * BEATS
        c.feel(Mood.HUNT)
        toward = way_to(c, prey)
        if math.hypot(*apart(c.x, c.y, prey.x, prey.y)) < kind.close + c.size // 2 and abs(prey.z - c.z) < 3 * M:
            c.heading = toward
            if number < 0:
                c.feel(Mood.LUNGE)
                c.after, c.prey = 0, -number
            elif number >= ASLEEP:
                if fiends.clear(self, c, prey):
                    c.feel(Mood.LUNGE)
                    c.after, c.prey = 0, ASLEEP - number
            elif people[number].tick + WARNING >= self.busy.get(number, -TURNS) + TURNS:
                c.feel(Mood.LUNGE)
                c.after, c.lands = number, people[number].tick + WARNING
                self.busy[number] = c.lands
                worse = elites.savage(self.dice, 15 if c.level else 0, 0, 0)
                hurts = kind.damage * c.size // M * c.harm // 100 * worse // 100
                return number, Threat(c.number, c.lands, c.x, c.y, c.z, hurts, kind.defence + c.level,
                                      SLIME_LEAP, SLIME_WINDUP, _splash(c), soft=True, energy=kind.energy, keen=worse > 100, weighs=heft(c),
                                      **blows.marks(kind.hit, hurts, kind.energy)._asdict())
            return None
        # Toward the prey, but not into one another.
        east, north = math.sin(toward), math.cos(toward)
        for other in self.others(c.x, c.y):
            if other.pack == c.pack and other is not c and other.mood != Mood.DOWN:
                dx, dy = apart(other.x, other.y, c.x, c.y)
                gap = math.hypot(dx, dy) or 1.0
                room = (c.size + other.size) / 2 + M
                if gap < room:
                    east, north = east + dx / gap * 1.5 * (1 - gap / room), north + dy / gap * 1.5 * (1 - gap / room)
        c.heading = math.atan2(east, north) % math.tau
        if c.beats % 9 < 7:  # a hop, and a wobble
            for way in (c.heading, c.heading + 1.0, c.heading - 1.0):
                if self.can_go(c, way, M):
                    c.heading = way % math.tau
                    self.move(c, kind.speed)
                    break
        return None

    def _pounce(self, c: Creature) -> None:
        """Jump at another creature. No player's clock is in it, so it is simply done here."""
        bed = self.abed.get(-c.prey)
        prey = bed.body if bed else self.creatures.get(c.prey)
        gather, leap = (SLIME_WINDUP - SLIME_LEAP) // BEAT, SLIME_LEAP // BEAT
        if prey is None:
            c.feel(Mood.SPENT)
        elif c.beats <= gather:
            c.heading, c.aim = way_to(c, prey), (prey.x, prey.y)
        elif c.beats <= gather + leap:
            dx, dy = apart(c.x, c.y, *c.aim)
            self.move(c, round(math.hypot(dx, dy)) // (gather + leap + 1 - c.beats) * BEATS)
        else:
            if math.hypot(*apart(c.x, c.y, prey.x, prey.y)) < _splash(c):
                damage = KINDS[c.kind].damage * c.size // M * c.harm // 100
                if isinstance(prey, Creature):
                    self.hurt(prey.number, damage, biter=c.number, energy=KINDS[c.kind].energy)
                else:
                    self.mauled.append(Mauled(-c.prey, c.number, damage, KINDS[c.kind].energy))
            c.feel(Mood.SPENT)

    def way_out(self, c: Creature, scares: Sequence[Body | Creature]) -> float | None:
        """The best way to run, or nothing if there is none."""
        threats = [apart(c.x, c.y, each.x, each.y) for each in scares]
        threats = [each for each in threats if math.hypot(*each) < 30 * M]
        if not threats:  # far enough already
            return c.heading if self.can_go(c, c.heading, M) else None
        best, chosen = 0.0, None
        for i in range(16):
            way = c.heading + i * math.tau / 16
            ox, oy = math.sin(way), math.cos(way)
            # How much farther from everyone two and a half metres that way would be.
            gain = min(math.hypot(tx - ox * 2.5 * M, ty - oy * 2.5 * M) - math.hypot(tx, ty) for tx, ty in threats)
            if gain <= 0.3 * M:
                continue
            score = gain + 0.6 * M * math.cos(way - c.heading) + self.dice.random() * 0.2 * M
            if score > best and self.can_go(c, way, M) and self.can_go(c, way, 5 * M // 2):
                best, chosen = score, way % math.tau
        return chosen

    def can_go(self, c: Creature, way: float, far: int) -> bool:
        """Can it get there? Not up walls, not off ledges, not into the sea."""
        x, y = c.x + round(math.sin(way) * far), c.y + round(math.cos(way) * far)
        level = self.ground.stand(x, y, c.z)
        if self.ground.works.all and self.barred(c.x, c.y, x, y, c.z):
            return False
        return level is not None and -far - M // 4 < level - c.z < max(far, 6 * M // 10) and (
            not self.ground.broken(x, y) or (level - c.z <= 6 * M // 10 and self.ground.fits(x, y, level)))

    def barred(self, x: int, y: int, to_x: int, to_y: int, z: int) -> bool:
        """Did somebody build something in between? Walls are thinner than a stride is long."""
        works, (dx, dy) = self.ground.works, apart(x, y, to_x, to_y)
        parts = max(max(abs(dx), abs(dy)) * 5 // M, 1)
        return any(works.at(x + dx * i // parts, y + dy * i // parts, z + 4 * M // 5, solid=True) is not None for i in range(1, parts + 1))

    def move(self, c: Creature, speed: int) -> None:
        far = speed * BEAT // (128 if c.slow else 64)
        x, y = c.x + round(math.sin(c.heading) * far), c.y + round(math.cos(c.heading) * far)
        level = self.ground.stand(x, y, c.z)
        if level is None:
            level = self.ground.footing(x, y, c.z)
        if level - c.z > 6 * M // 10 and level - c.z > far:
            return  # a wall
        c.x, c.y, turn = home(x, y)
        c.heading = (c.heading - turn * math.pi / 2) % math.tau
        if level > c.z:
            c.z = level

    def settle(self, c: Creature) -> None:
        """Down to whatever is under it, half a metre a beat."""
        c.z = max(self.under(c.x, c.y, c.z), c.z - M // 2)

    def under(self, x: int, y: int, z: int) -> int:
        """What would hold something here: the ground, or ice, or the bed of whatever water there is."""
        level = self.ground.stand(x, y, z)
        return self.ground.footing(x, y, z) if level is None else level


def _splash(c: Creature) -> int:
    """How far from its aim a slime still hits. A sprint gets clear of any of them, a walk of none."""
    return min((3 * M + c.size) // 2, 5 * M // 2)


def far_from(body: Body | Creature, c: Creature) -> float:
    dx, dy = apart(body.x, body.y, c.x, c.y)
    return math.hypot(dx, dy, body.z - c.z)


def _flat(body: Body, pool: Pool) -> float:
    return math.hypot(*apart(body.x, body.y, pool.x, pool.y))


def way_to(c: Creature, to: Body | Creature | tuple[int, int, int]) -> float:
    dx, dy = apart(c.x, c.y, *(to[:2] if isinstance(to, tuple) else (to.x, to.y)))
    return math.atan2(dx, dy) % math.tau


from . import duelists, fiends, herds  # it needs what is up there
