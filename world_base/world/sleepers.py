"""Those who are not playing. Nobody leaves the world by leaving the game: they lie down where they are, and sleep there until they are back.

Every profile the world knows has a body in it, always. Others see it, and may do to it what they may do to anyone (`Server._hit_asleep`), so a wall and a door are
worth having, and so is a bed near one of the starts, where nobody can be hurt. Nobody gets hungry in their sleep.

**What hunts finds them too,** as it finds anyone. If somebody awake is near, it all happens as it would: a ghoul has to get to the bed. If nobody is, one would have to run a world for each
sleeper to know. So then `nights` asks now and then whether something came by in the dark, whether it could get in (`sheltered`), and what became of it. Fire and light keep it off, and so do walls.

**Whoever leaves at rest sleeps better** (`rests`): in meditation, once they have sat for ten seconds, or beside a bed, and either way with no wound in the last half minute. A
`shield` lies round them that takes every blow first, until it is used up. What hunts finds them a quarter as often. And what they built themselves within `BASE` of
there takes half as much again to break, or more with Meditation, for as long as they are away (`toughness`). Being knocked out ends all three.

**Their guardians stay awake.** They take every blow upon themselves for as long as they live, go for whatever comes near, a player who strikes them too, and heal slowly.

Whoever sleeps in a ride goes on sitting in it. A blimp with an orb that has somewhere to go keeps going (orbs.py), and takes everyone aboard with it.

**Profiles.** Who somebody is, is a row in the save: a place and a life. Each has a seal, a hash of all of it with a key that is kept beside the save and not in it (store.py). A row that
somebody changed by hand no longer fits its seal, and the server says so. That a name is really theirs, a player shows with a key of their own: see net.py.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from random import Random
from typing import TYPE_CHECKING, Final

from . import elites, fiends, guardians, heavens, mods, nights, orbs, rides, totems
from .body import TICKS, Body
from .creatures import BEATS, KINDS, Wild
from .planet import apart, home
from .ring import STEPS_PER_M
from .terrain import FROZEN

if TYPE_CHECKING:
    from .confirm import Person
    from .ground import Ground
    from .life import Life

M: Final = STEPS_PER_M
SEEN_FROM: Final = 6000 * M  # somebody this near sees a blimp move, so it moves as it would
FINE: Final = 10_000 * M  # and so it does near where it is going


FADES: Final = 14 * 86400  # seconds away, after which somebody no longer lies there
ASKS: Final = 20 * BEATS  # so often it is asked whether something came by
A_NIGHT: Final = heavens.DAY * 45 // 100  # beats that are dark enough, about
REACH: Final = 8 * M  # whoever gets this far from a bed on foot could have come that way, too
WATCHES: Final = 9 * M  # how near something may come before their guardians go for it
STILL: Final = 10 * TICKS  # so long one has to have sat
CALM: Final = 30 * TICKS  # and so long without a wound
IN_MEDITATION, BY_A_BED = 1, 2  # `Life.camped`
HIDDEN: Final = 4  # so many times as seldom they are found
HEALS: Final = 60  # breaths until a guardian is whole again, with one every ten seconds


def rests(who: "Person") -> int:
    """How they would leave the game now: at rest in meditation, at rest by a bed, or 0."""
    life, body = who.life, who.body
    if life.riding or life.down or life.hurt > 0 and who.tick - life.hurt < CALM:
        return 0
    if life.sitting and who.tick - life.sitting >= STILL:
        return IN_MEDITATION
    beds = (work for work in who.ground.works.near(body.x, body.y, 2 * M) if work.stands and work.piece.name == "bed")
    return BY_A_BED if any(abs(work.z - body.z) < 2 * M for work in beds) else 0


def shield(who: "Person") -> int:
    """What it takes before they do: a fifth of their health, and with Meditation up to three quarters. Half as much again by a ward."""
    life = who.life
    much = life.most_vigour * min(20 + life.able("meditation"), 75) // 100
    return much * 3 // 2 if totems.near(who.ground, who.body, totems.WARD) else much


def toughness(life: "Life") -> int:
    """Percent more that their walls take: half as much again, and a percent for each level of Meditation up to twice as much."""
    return 50 + min(life.able("meditation"), 50)


@dataclass(slots=True)
class Sleeper:
    name: str
    person: "Person"
    title: str = ""
    icon: str = ""
    colours: tuple[int, ...] = ()
    heading: int = 0
    since: float = 0.0  # when they left, by the clock on the wall
    bit: int = -99  # the beat their guardians last went for a player
    tale: list[str] = field(default_factory=list[str])  # what happened meanwhile, to be told when they wake


@dataclass(slots=True)
class Sleepers:
    all: dict[int, Sleeper] = field(default_factory=dict[int, Sleeper])  # by number

    def of(self, name: str) -> int:
        """The number of the one with this name, or 0."""
        return next((number for number, each in self.all.items() if each.name.lower() == name.lower()), 0)

    def near(self, x: int, y: int, far: int) -> list[int]:
        return [number for number, each in self.all.items() if max(map(abs, apart(x, y, each.person.body.x, each.person.body.y))) < far]

    def fly(self, beat: int, awake: Iterable[tuple[int, int]], ticks: int, everyone: dict[int, "Person"]) -> None:
        """A beat for those whose blimp has somewhere to go, and for whoever sleeps in the ride of another."""
        awake = list(awake)
        for number, each in self.all.items():
            who, life = each.person, each.person.life
            if life.riding == rides.IN_BLIMP and life.course == orbs.GOING and life.charge > 0:
                fine = orbs.far_to(who.body.x, who.body.y, life.goal_x, life.goal_y) < FINE or any(
                    max(map(abs, apart(who.body.x, who.body.y, *at))) < SEEN_FROM for at in awake)
                if fine:
                    for _ in range(ticks):
                        rides.carry_on(who, 0, 0, False)
                elif (beat + number) % 16 == 0:
                    orbs.far_on(who, 1)
        for each in self.all.values():
            life = each.person.life
            if life.riding == rides.ABOARD:
                host = everyone.get(life.host)
                if host is None or host.life.riding not in rides.SEATS:
                    rides.get_off(each.person)
                    continue
                body, long = host.body, 1 << 16
                rides.seated(each.person, host.life.riding, body.x, body.y, body.z, host.life.way_x * 1024 // long, host.life.way_y * 1024 // long)


# What comes in the night.


def sheltered(ground: "Ground", x: int, y: int, z: int) -> bool:
    """Is there no way in, on foot? Goes from the bed outward, half a metre at a time, and looks whether it gets anywhere."""
    half, todo = M // 2, [(0, 0, z)]
    seen = {(0, 0)}
    while todo:
        i, j, level = todo.pop()
        if max(abs(i), abs(j)) * half >= REACH:
            return False
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            at = i + di, j + dj
            if at in seen:
                continue
            here, there = home(x + i * half, y + j * half), home(x + at[0] * half, y + at[1] * half)
            floor = ground.stand(there[0], there[1], level)
            if floor is None or not -3 * M < floor - level <= 6 * M // 10:
                continue
            dx, dy = apart(here[0], here[1], there[0], there[1])
            if any(ground.solid(here[0] + dx * part // 2, here[1] + dy * part // 2, max(floor, level) + up) for part in (1, 2) for up in (4 * M // 5, 3 * M // 2)):
                continue
            seen.add(at)
            todo.append((*at, floor))
    return True


def abroad(wild: Wild, body: Body) -> float:
    """How much is about at night where somebody sleeps, of 1 where it is crowded: see nights.py."""
    host = wild.hosts.get(nights.square_of(body.x, body.y))
    return min(len(host.packs) if host else nights.FIRST, nights.CROWDED) / nights.CROWDED


def visitor(wild: Wild, each: Sleeper, beat: int, number: int, dice: Random) -> int:
    """Does something find them now? By its kind, or 0. It is asked every so often of everyone nobody is near."""
    if (beat + number * 7) % ASKS:
        return 0
    body, life, ground = each.person.body, each.person.life, wild.ground
    if life.safe or life.riding or life.down or wild.spares(body.x, body.y):
        return 0
    polar = ground.cold(body.x, body.y) >= FROZEN
    if not polar and not fiends.dark(wild, body.x, body.y):
        return 0
    likely = 3.0 if polar else (0.6 + 0.1 * elites.danger(ground, body.x, body.y)) * abroad(wild, body)  # of them in a night
    if life.camped or totems.near(ground, body, totems.WATCH):
        likely /= HIDDEN
    if dice.random() > likely * ASKS / A_NIGHT or fiends.lit_up(wild, body.x, body.y) or sheltered(ground, body.x, body.y, body.z):
        return 0
    return dice.choice([kind for kind, own in enumerate(KINDS) for _ in range(own.nightly)])


def fight(wild: Wild, each: Sleeper, kind: int, dice: Random) -> tuple[int, int, bool]:
    """How it goes: how often it strikes them, how hard, and whether their guardians were the end of it. Without one it loses interest after a while, or it would be the end of them every time."""
    life, own, body = each.person.life, KINDS[kind], each.person.body
    hard = elites.danger(wild.ground, body.x, body.y)
    left, harm = own.health * (100 + 12 * hard) // 100, own.damage * (100 + 5 * hard) // 100
    if wild.ground.cold(body.x, body.y) >= FROZEN:
        health, worse = elites.stronger(fiends.level_at(body.x, body.y), elites.ELITE)
        left, harm = own.health * health // 100, own.damage * worse // 100
    bites = mods.mighty(life, guardians.fangs(life))
    most = dice.randint(2, 5) + hard // 2 if not bites else 60
    strikes = 0
    while strikes < most:
        left -= bites
        if left <= 0:
            return strikes, harm, True
        strikes += 1
    return strikes, harm, False
