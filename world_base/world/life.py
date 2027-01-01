"""What a player is made of: species, health, stamina, and what they have learned.

Nobody picks a class. A species gives a few numbers and a gift, and everything after that
is learned by doing: strike and Attacking grows, get hurt and Health does.

Whole numbers only. Health, stamina, mana and learning count in 64ths of a point, so that a
tick, a 64th of a second, can cost or give a little.
"""

from dataclasses import dataclass, fields
from math import isqrt
from typing import Final

POINT: Final = 64

_TENTH: Final = 6  # 64ths of a point in a tenth of one, near enough


@dataclass(frozen=True, slots=True)
class Species:
    """A row in a table. A new species is a new row, and a body in figures.py.

    The numbers are percent of a human's. Gifts are switches the rules look at.
    """

    name: str
    about: str
    health: int = 100
    stamina: int = 100
    strength: int = 100
    learning: int = 100
    mana: int = 100
    free_block: bool = False  # a raised shield costs no stamina
    glides: bool = False  # a counter in the air turns into a glide


SPECIES: Final = (
    Species("Human", "Learns a quarter faster than anyone.", learning=125),
    Species("Shelled", "Blocks for free, and takes some stopping.", health=120, stamina=90, mana=80, free_block=True),
    Species("Avian", "Counter in the air to glide.", health=85, stamina=115, glides=True),
)

HOUR: Final = 3600  # seconds
STAGE: Final = 50  # how far levels go for now. It rises with what there is to do in the world: 100 next, and 1,000 one day. See `eased`
ENDLESS: Final = ("health", "endurance", "meditation", "wisdom")  # what the bars grow with. Nothing slows these
ATTRIBUTES: Final = ("attacking", "defending", "health", "endurance", "trapping", "magics", "meditation", "ranging", "gathering", "woodcutting", "mining", "crafting", "smithing",
                       "fletching", "building", "alchemy")


def asks(attribute: str, level: int) -> int:
    """How many points a level takes, all together: 20 for the first, 50,000 for 50."""
    steps = level * level
    if level > STAGE and attribute not in ENDLESS:  # the least that `eased` makes this level of
        steps = round((level ** 8 / STAGE ** 2) ** (1 / 3))
        while eased(steps) >= level:
            steps -= 1
        while eased(steps) < level:
            steps += 1
    return 20 * steps


def easing(level: int) -> int:
    """What a level is worth to the size of a bar: see `eased`."""
    return level if level <= STAGE else eased(level * level)


def eased(square: int) -> int:
    """One curve for all that slows down past `STAGE`, from the square of what it would be without: each time that doubles, this becomes 1.68 times as large and not
    twice. 100 becomes 84, 200 becomes 141 and 1,000 becomes 472. It never stops and never runs away, it begins without a step, and when the stage rises nobody has
    less than before."""
    return isqrt(isqrt(isqrt(square ** 3 * STAGE * STAGE)))


@dataclass(slots=True)
class Life:
    """One player's life. Every field is sealed, so both sides must agree on all of it."""

    species: int = 0
    vigour: int = 100 * POINT  # health left
    stamina: int = 100 * POINT
    winded: int = 0  # 1 from running dry until a quarter is back
    mana: int = 0
    focus: int = 0
    held: int = 0  # which weapon: see combat.py

    attacking: int = 0  # what each attribute has learned
    defending: int = 0
    health: int = 0
    endurance: int = 0
    trapping: int = 0
    magics: int = 0
    meditation: int = 0
    ranging: int = 0
    gathering: int = 0
    woodcutting: int = 0
    mining: int = 0
    crafting: int = 0
    smithing: int = 0
    fletching: int = 0
    building: int = 0
    alchemy: int = 0

    cornered: int = 0  # deeds, which quests are made of
    countered: int = 0
    blocked: int = 0
    falls: int = 0
    felled: int = 0  # creatures, not slimes
    cuts: int = 0  # into slimes
    burst: int = 0  # slimes, down to nothing
    casts: int = 0
    rested: int = 0  # ticks of meditation
    stillness: int = 0  # and of those, how many with nothing left to get back
    touches: int = 0  # spirits touched
    best: int = 0  # and the most in a row
    cleansed: int = 0  # pools

    fleeting: int = 0  # what each world skill has learned: see skills.py
    predation: int = 0
    wisdom: int = 0

    ember: int = 0  # what each kind of spirit has been drawn by: see guardians.py
    tide: int = 0
    moss: int = 0
    gale: int = 0
    dawn: int = 0
    dusk: int = 0
    ally_0: int = 0  # who follows, one for each pair of kinds: 0, or 1 + kind * 4 + rank
    ally_1: int = 0
    ally_2: int = 0
    hale_0: int = 0  # and the health they have left
    hale_1: int = 0
    hale_2: int = 0
    met_0: int = 0  # spirits of each kind ever touched, one by one: legends are counted by these
    met_1: int = 0
    met_2: int = 0
    met_3: int = 0
    met_4: int = 0
    met_5: int = 0
    low_0: int = 0  # and where the range begins that its legend waits in. At the top of it, none ever comes
    low_1: int = 0
    low_2: int = 0
    low_3: int = 0
    low_4: int = 0
    low_5: int = 0
    masks: int = 0  # wrong ones met in the right colour
    fooled: int = 0  # and touched
    bound: int = 0  # legends won, a bit for each kind. Nothing takes them away
    walks: int = 0  # 1 + the kind of the one that is out, or 0
    hale_3: int = 0  # its health
    back: int = 0  # if it is spent, the second of `lived` it comes back
    sworn: int = 0  # how many ever came
    mourned: int = 0  # and how many of those died
    crossed: int = 0  # spirits touched that their own kind could not bear

    bag: tuple[int, ...] = ()  # what they carry: a thing, how many, a thing, how many. See things.py
    worn: tuple[int, ...] = ()  # and wear
    keys: tuple[int, ...] = ()  # the locks they have opened, by the piece's number
    found: int = 0  # a bit for each material they ever held
    picked: tuple[int, ...] = ()  # pieces they use before any other of their kind, by number when new
    fed: int = 100 * POINT  # see needs.py for these five: food in them
    watered: int = 100 * POINT  # and water
    breath: int = 100 * POINT
    toxin: int = 0  # here nothing is best
    chill: int = 0  # how far from as warm as a body should be: below nothing is cold, above is hot
    survival: int = 0  # 1 if nothing is given to them: see to_hand
    light: int = 0  # which light of theirs burns, or 0: see lights.py
    torch_left: int = 0  # and for how many seconds more, before the next of its fuel
    slime_left: int = 0
    ember_left: int = 0
    steam: int = 0  # how many steps the spirit in their engine still drives: see rides.py
    toil: int = 0  # stamina spent that the body has not yet paid for in food and water: see needs.py
    burn: int = 0  # and what is owed of either that is not yet a 64th of a point
    sweat: int = 0
    eaten: int = 0  # since their day began, in 64ths of a point: food taken in, and burnt
    burnt: int = 0
    drunk: int = 0  # and water in, and lost
    lost: int = 0
    eaten_was: int = 0  # the same on the day before
    burnt_was: int = 0
    drunk_was: int = 0
    lost_was: int = 0
    day: int = 0  # how many of their days are over
    steady: int = 1 << 16  # how much of the last days they had enough of both, of 65536
    diet: int = 60 << 8  # how good what they ate was, in 256ths of a percent
    meal: int = 0  # the last thing they ate
    laid: int = 0  # skeletons, to rest
    staked: int = 0  # ghouls
    winged: int = 0  # bats
    netted: int = 0  # sharks
    warded: int = 0  # guardians of what others dropped
    famed: int = 0  # and those with a name
    physique: int = 0  # seconds they were strong for: see needs.py. An hour of it is a percent
    doused: int = 0  # volcanic slimes
    unlit: int = 0  # and sprites
    hunted: int = 0  # deer
    culled: int = 0  # wolves, which is a pity
    clung: int = 0  # the second of `lived` from which their coat can save them again: see mods.py, last breath
    spared: int = 0  # the second of `lived` from which a spirit has the strength to raise them again: see wards.py

    hitched: int = 0  # the wagon they have aboard, by the number of the work it is: see wagons.py
    lived: int = 0  # seconds, and of those, how many with a third or more of each bar: see `reckon`
    orb: int = 0  # the one in their blimp: see orbs.py for these. What is left in it, in steps
    charge: int = 0
    course: int = 0  # 1 while it has somewhere to go, 2 once it is there
    goal_x: int = 0
    goal_y: int = 0
    over_health: int = 0
    over_stamina: int = 0
    over_mana: int = 0
    over_focus: int = 0
    bleeding: int = 0  # seconds it still goes on: see injuries.py for these three
    sprain: int = 0  # and until that has healed
    numb: int = 0  # seconds the cold has been in their legs
    tonic: int = 0  # the last draught that raises skills, see tonics.py
    tonic_to: int = 0  # and the second of `lived` it wears off
    arm: int = 0  # seconds until a broken one has healed, and a leg: see injuries.py for these four
    leg: int = 0
    concussed: int = 0  # how badly, from 0 to 3
    reels: int = 0  # and seconds until that is one less
    camped: int = 0  # how they left the game: 1 in meditation, 2 by a bed. See sleepers.py for these two
    shield: int = 0  # and what is left of what that put round them
    totem: int = 0  # the one they have set up, by its number: see totems.py

    guarding: int = 0  # from here on, only what is going on this moment
    sitting: int = 0  # the tick meditation began, or 0
    raised: int = -1000  # the tick of the last counter
    hurt: int = -1000  # and of the last wound
    gliding: int = 0  # the tick a glide ends
    leapt: int = 0  # 1 while they hold the jump key: see leaps.py for these
    wings: int = 0  # 1 while spirit wings are open
    slab: int = -1000  # and the one of the last slab under their feet
    struck: int = 0  # the last twenty slimes cut, ten bits each: they are not there any more
    aimed: int = 0  # 1 while something is in the air toward `aim`
    aim_x: int = 0
    aim_y: int = 0
    aim_z: int = 0
    led: int = 0  # the tick the last blow lands that was aimed ahead of them, and where: it has an aim of its own, so two at once do not mix
    led_x: int = 0
    led_y: int = 0
    led_z: int = 0
    led_on: int = 0  # 1 if anything could come through to there
    led_far: int = 0  # how far ahead that was
    trod: tuple[int, ...] = ()  # where they were at the last three eighths of a second, the oldest first
    bed_x: int = 0  # where to wake after a fall
    bed_y: int = 0
    bed_z: int = 0

    cocked: int = -1  # the tick a weapon was held back, or -1
    cock_x: int = 0  # and the way it was held: see blade.py
    cock_y: int = 0
    cock_z: int = 0
    swung: int = -1000  # the tick of the last swing
    from_x: int = 0  # which went from here
    from_y: int = 0
    from_z: int = 0
    to_x: int = 0  # to here
    to_y: int = 0
    to_z: int = 0
    force: int = 0  # as hard as this, of 256
    flow: int = 0  # swings that met something, one running into the next

    spirit: int = 0  # see spirits.py for all of these
    sit_x: int = 0  # the way they sat down facing
    sit_y: int = 0
    spot: int = 0  # what decides where the spirit is
    called: int = 0  # the tick it came, or 0
    calls: int = 0  # the tick the next may come
    chain: int = 0  # touched in a row
    harmony: int = 0  # the longest chain near
    joined: int = 0  # the tick that wears off
    wants: int = 0  # 1 while waiting for the server to deal a round
    deal: int = 0  # what decides everything about this one
    left: int = 0  # rings to go in it
    round: int = 0  # how many there have been
    rate: int = 256  # how fast it runs, of 256, before the streak
    haste: int = 256  # and what is added because this player's time ran slow
    rings: int = 0  # touched in it
    spent: int = 0  # ticks that took
    allowed: int = 0  # and ticks there were
    seen: int = 0  # the tick we last knew where the hand was
    watched: int = 0  # how often, since this ring came
    leaning: int = 0  # 1 + the kind being followed, or 0
    streak: int = 0  # how many of it, one after another
    dizzy: int = 0  # the tick that wears off
    loom: int = 0  # 1 + the spirit a hand is creeping up on
    looming: int = 0  # ticks it has been
    loomed: int = 0  # the tick we last knew
    hops: int = 0  # how often each has jumped aside, two bits for each
    hopper: int = 0  # which did last
    hopped: int = 0  # and when
    safe: int = 0  # 1 while an admin has said that nothing hurts
    claimed: int = 0  # quests whose gifts are taken, a bit each
    task_x: int = 0  # what they are working on, a plant by its name, and how far along that is
    task_y: int = 0
    task_z: int = 0
    worked: int = 0
    pounced: int = -1000  # the tick guardians last struck

    shoved_x: int = 0  # how fast a blow still pushes them along, in steps a second: see blows.py
    shoved_y: int = 0
    met_point: int = -1  # the last blade held back that something leapt onto, by the tick it was: see points.py
    steadied: int = 0  # the tick until which no other bone breaks, and no blow to the head adds to the last

    unseen: int = 0  # the tick until which nothing that hunts takes notice of them, unless they raise a hand first
    dragging: int = 0  # the body they pull along, by the number of the work it is: see wards.py
    sheet: int = 0  # 1 + how good the metal is that lies on the anvil: see runes.py for all of these
    brew: tuple[int, ...] = ()  # and what was thrown on it
    forge: int = 0  # what decides where the runes are, or 0 while it is not hot yet
    beat: int = 0  # how often they came round
    beat_at: int = 0  # the tick they did last
    rune: int = 0  # the one that was chosen
    struck_true: int = 0  # and how often it was struck since
    anvil_x: int = 0
    anvil_y: int = 0
    face_x: int = 0  # the way the smith looks
    face_y: int = 0
    down: int = 0  # the tick a spirit has them back on their feet, while they lie where they fell

    air_warm: int = 72  # what the air does to them, as the server last said: see needs.py. Quarters of a degree
    air_good: int = 100  # percent of what one needs to breathe
    emitted: tuple[int, ...] = ()  # what shines or drifts on them, by threes: the kind, its strength, its density

    riding: int = 0  # what carries them, see rides.py
    host: int = 0  # whoever's ride it is, if it is not their own
    seat: int = 0  # and which place in it
    drift_x: int = 0  # how fast a boat goes, in 256ths of a step each tick
    drift_y: int = 0
    pace: int = 0  # and an engine
    way_x: int = 0  # and which way it points
    way_y: int = 0
    stunned: int = 0  # the tick until which they can do nothing at all
    steeled: int = 0  # and the one until which that cannot happen again
    pace_x: int = 0  # where they were a second ago: see needs.py
    pace_y: int = 0

    @property
    def kind(self) -> Species:
        return SPECIES[self.species]

    def level(self, attribute: str) -> int:
        """1 at 20 points learned, 2 at 80, 3 at 180: each costs more than the last."""
        learned: int = getattr(self, attribute)
        steps = learned // POINT // 20  # the square of the level, for whatever is not slowed
        return isqrt(steps) if steps <= STAGE * STAGE or attribute in ENDLESS else eased(steps)

    def able(self, attribute: str) -> int:
        """What a level *does* asks for this: the learned one, with what they wear, hold and drank on top. What a level *allows*, a recipe or a quest, asks
        for `level`. Whatever multiplies all of a skill, such as a Power, goes last of all in here, and reads nothing it has made itself."""
        from . import mods, tonics
        whole = self.level(attribute) + mods.levels(self, attribute) + tonics.gives(self, attribute)
        return whole * (100 + tonics.clarity(self)) // 100 if attribute == "wisdom" else whole

    def learn(self, attribute: str, amount: int) -> None:
        from . import mods  # which reads bags, and those are part of a life
        setattr(self, attribute, getattr(self, attribute) + mods.total(self, "learn").of(amount * self.kind.learning // 100))

    @property
    def most_vigour(self) -> int:
        from . import mods
        return mods.total(self, "health").of((100 + 5 * easing(self.able("health"))) * self.kind.health * POINT // 100, _TENTH)

    @property
    def most_stamina(self) -> int:
        from . import mods
        return mods.total(self, "stamina").of((100 + 5 * easing(self.able("endurance"))) * self.kind.stamina * POINT // 100, _TENTH)

    @property
    def nourished(self) -> int:
        """Percent of what rest usually gives back: less for whoever is hungry or thirsty, more for whoever has had enough."""
        least = min(self.fed, self.watered) // POINT
        return 125 if least >= 70 else 100 if least >= 25 else 40 + 60 * least // 25

    @property
    def brawn(self) -> int:
        """Percent that Physique adds to what they carry, and to every blow they strike with their arms."""
        return self.physique // HOUR

    def spend(self, amount: int) -> None:
        """Use stamina up. Running dry leaves you winded for a while."""
        from . import metals
        self.stamina -= metals.less_of(self.worn, "keeps", amount, self.toil)  # the body has to pay for all of it all the same
        self.toil += amount
        if self.stamina <= 0:
            self.stamina, self.winded = 0, 1

    def spend_magic(self, mana: int, focus: int = 0) -> None:
        """Use mana and focus up. Whoever asks for it has made sure that there is so much."""
        from . import metals
        self.mana -= metals.less(self.worn, "keeps", mana)
        self.focus -= metals.less(self.worn, "keeps", focus)

    def heal_fully(self) -> None:
        self.vigour, self.stamina, self.winded = self.most_vigour, self.most_stamina, 0
        self.fed = self.watered = self.breath = 100 * POINT
        self.toxin = self.chill = 0


NAMES: Final = tuple(each.name for each in fields(Life))
KEPT: Final = NAMES[:NAMES.index("guarding")] + ("bed_x", "bed_y", "bed_z", "riding", "host", "seat", "way_x", "way_y")  # what a save remembers


def born(species: int, bed: tuple[int, int, int], survival: bool = False) -> Life:
    life = Life(species=species, survival=int(survival), held=9 if survival else 0, bed_x=bed[0], bed_y=bed[1], bed_z=bed[2])
    life.heal_fully()
    return life
