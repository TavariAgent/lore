"""Runes: what a smith beats into a sheet of metal, on purpose.

It takes an anvil, an **infused blacksmith's hammer**, which is a hammer that crystals were thrown at (mods.py), two bars and some crystals. They
decide which runes show themselves over the anvil: those of the modifiers that they draw. The smith strikes the one they want, and from then on
only that one. Ten times it comes round among others, quicker each time.

The metal then holds that very modifier and no other. Only how strongly is left to luck, and the range is far wider than anything the world makes by
itself: from next to nothing up to nearly twice as much. Now and then, and more often the more is thrown on, one of those that come is a **unique** one. Each true strike is another chance at the better end of it, and so is a better hammer.

Where each rune is follows from a number the server deals and from the tick, so both sides judge a strike alike, as with the spirits (spirits.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import blake2b
from random import Random
from typing import TYPE_CHECKING, Final

from . import mods
from .blade import LOOK, Way, dot, length
from .life import Life
from .mods import BEST, MODS, SINGULAR
from .planet import apart
from .ring import STEPS_PER_M
from .spirits import FULL, SINE
from .things import RANK, RUNE, Make, Mod, chosen, gear, make_of

if TYPE_CHECKING:
    from .confirm import Person

BEATS: Final = 10  # times it comes round
BARS: Final = 2  # of metal in a sheet
LEAST: Final = 10  # what has to be thrown in, as mods.REAGENTS counts it
FIRST: Final = 6 * 64  # ticks to choose one
LONG: Final = 3 * 64  # and for the second. Each after that has a tenth less
PAUSE: Final = 20
OFFERED: Final = 7
MOST_UNIQUE: Final = 400  # in a thousand sheets, that have a unique one among those
AROUND: Final = 5  # at once, once one is chosen
TOUCH: Final = LOOK // 9
FAR: Final = 5 * STEPS_PER_M  # from the anvil, and the sheet is lost


@dataclass(frozen=True, slots=True)
class Sheet:
    """The metal is hot. Told ahead."""

    at: int
    seed: int


def _luck(*of: int | str) -> int:
    return int.from_bytes(blake2b(repr(of).encode(), digest_size=8).digest())


def offered(life: Life) -> tuple[int, ...]:
    """The modifiers that can be struck into this sheet, by their numbers."""
    tags, much = mods.drawn(life.brew)
    fit = sorted((which for which, kind in enumerate(MODS, 1) if mods.strikes(which) and any(tag in tags for tag in kind.tags)), key=lambda which: _luck(life.forge, which))
    unique = [which for which in fit if MODS[which - 1].place == SINGULAR][:_luck(life.forge, "unique") % 1000 < rarely(much)]
    return tuple(sorted((*unique, *[which for which in fit if MODS[which - 1].place != SINGULAR][:OFFERED - len(unique)])))


def rarely(much: int) -> int:
    """In a thousand, how likely one of the runes that come is a unique one, by how much was thrown on the sheet."""
    return min(much, MOST_UNIQUE)


def around(life: Life) -> tuple[int, ...]:
    """Which are there on this beat."""
    if not life.forge:
        return ()
    found = offered(life)
    if not life.rune:
        return found
    others = sorted((which for which in found if which != life.rune), key=lambda which: _luck(life.forge, life.beat, which))
    return tuple(sorted((life.rune, *others[:AROUND - 1]), key=lambda which: _luck(life.beat, which, life.forge)))


def window(life: Life) -> int:
    return max(LONG * 9 ** (life.beat - 1) // 10 ** (life.beat - 1), 24) if life.beat else FIRST


def here(life: Life, tick: int) -> list[Way]:
    """Which way each is from the smith's eyes, none of any set length."""
    kinds = around(life)
    if not kinds or tick < life.beat_at:
        return []
    age, seed = tick - life.beat_at, _luck(life.forge, life.beat)
    way, pace = 1 if seed & 1 else -1, 3 + life.beat // 2 if life.rune else 1
    out: list[Way] = []
    for i in range(len(kinds)):
        turn = (seed >> 8) % FULL + FULL * i // len(kinds) + way * pace * age // 2
        aside, above = SINE[turn % FULL] * 42 // 100, SINE[(turn + FULL // 4) % FULL] * 26 // 100
        out.append((life.face_x + life.face_y * aside // LOOK, life.face_y - life.face_x * aside // LOOK, above))
    return out


def begin(who: Person, sheet: Sheet) -> None:
    life = who.life
    if life.sheet and not life.forge:
        life.forge, life.beat, life.beat_at, life.rune, life.struck_true = sheet.seed, 0, who.tick, 0, 0


def let_go(life: Life) -> None:
    """The metal is cold, one way or another."""
    life.sheet = life.forge = life.beat = life.beat_at = life.rune = life.struck_true = 0
    life.brew = ()


def drift(who: Person) -> int:
    """A tick of it. Says how many true strikes there were once it is over, or -1."""
    life = who.life
    if max(map(abs, apart(who.body.x, who.body.y, life.anvil_x, life.anvil_y))) > FAR:
        let_go(life)
        return 0
    if life.forge and who.tick > life.beat_at + window(life):
        return _next(who) if life.rune else 0 if _over(life) else -1
    return -1


def _over(life: Life) -> bool:
    let_go(life)  # nothing was chosen
    return True


def _next(who: Person) -> int:
    life = who.life
    life.beat, life.beat_at = life.beat + 1, who.tick + PAUSE
    return life.struck_true if life.beat > BEATS else -1


def struck(who: Person, look: Way) -> tuple[int, int] | None:
    """Strike where one looks. Which rune that was, and as `drift` says; or nothing, if none is there."""
    life, found = who.life, list[tuple[int, int]]()
    for which, way in zip(around(life), here(life, who.tick), strict=False):
        long, along = length(way), dot(way, look)
        off = (long * LOOK) ** 2 - along * along
        if along > 0 and off <= (TOUCH * long) ** 2:
            found.append((off // max(long, 1) ** 2, which))
    if not found:
        return None
    which = min(found)[1]
    if not life.rune:
        life.rune = which
    life.struck_true += which == life.rune and life.beat > 0
    return which, _next(who)


def hammer_of(life: Life) -> int:
    """The infused hammer they would use, or 0."""
    from .things import HAMMER
    tool = chosen(life, HAMMER)
    return tool if tool and make_of(tool).mods else 0


def made(tier: int, which: int, strikes: int, smith: int, dice: Random) -> int:
    """What the metal holds in the end. `smith` is how much better the hammer makes it, in percent."""
    chances = 100 + strikes * 30 * (100 + smith) // 100  # hundredths of a try
    tries = chances // 100 + (dice.randrange(100) < chances % 100)
    roll = max(dice.randint(0, BEST) for _ in range(tries))
    return Make(gear(RUNE, tier), 0, 0, (), 0, (Mod(which, min(roll + 2 * RANK[tier], BEST)),)).number


def reach(which: int) -> tuple[str, str]:
    """The least and the most one of these can say, in a plain piece."""
    kind = MODS[which - 1]
    return mods.shown(kind, mods.worth(kind, 0, 0)), mods.shown(kind, mods.worth(kind, BEST, 0))


