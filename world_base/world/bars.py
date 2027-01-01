"""The bars: health, stamina, mana, and whatever comes after them.

Two laws hold for every one:

- It has no ceiling. How much there can be comes from what has been learned, all of it sealed.
- It never fills by itself. It fills while someone sits in meditation, or by something done
  for it: a counter that lands, one day a potion, a healer, a night's sleep.

A new bar, such as focus or rage, is a field in `Life` and a row here.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from . import metals, mods, skills, things
from .guardians import TIDE, gift, mend
from .life import POINT, Life, easing

ROBED: Final = 5  # percent more mana and focus from each piece of cloth somebody wears
EVERY: Final = 8  # ticks between one breath of meditation and the next
SETTLE: Final = 64  # ticks of sitting before it does anything


@dataclass(frozen=True, slots=True)
class Bar:
    name: str
    field: str  # of `Life`: how much is left
    most: Callable[[Life], int]  # 0 for someone who does not have it at all
    sitting: int  # points a second that meditation gives back, to begin with
    hue: tuple[float, float, float]
    open: bool = False  # there is no such thing as full: it is only as long as what there is


def most_mana(life: Life) -> int:
    """None without Wisdom, and more with every level of it."""
    return mods.total(life, "mana").of(20 * (4 + easing(wise)) * life.kind.mana * POINT * _robes(life) // 10_000, 6) if (wise := skills.level(life, skills.WISDOM)) else 0


def _robes(life: Life) -> int:
    """Percent of both that is left them by what they wear."""
    return 100 + ROBED * things.robed(life) - metals.gives(life.worn, "pools") // 10


def most_focus(life: Life) -> int:
    """It wakes together with mana, and grows with Meditation."""
    return 20 * (5 + easing(life.able("meditation"))) * POINT * _robes(life) // 100 if skills.awake(life, skills.WISDOM) else 0


HEALTH: Final = Bar("Health", "vigour", lambda life: life.most_vigour, 2, (0.80, 0.16, 0.14))
STAMINA: Final = Bar("Stamina", "stamina", lambda life: life.most_stamina, 8, (0.36, 0.72, 0.28))
MANA: Final = Bar("Mana", "mana", most_mana, 3, (0.25, 0.45, 0.95))
FOCUS: Final = Bar("Focus", "focus", most_focus, 0, (0.88, 0.72, 0.26))
SPIRIT: Final = Bar("Spirit", "spirit", lambda life: life.spirit, 0, (0.45, 0.92, 0.80), open=True)
BARS: Final = (HEALTH, STAMINA, MANA, FOCUS, SPIRIT)


def fill(life: Life, bar: Bar, amount: int) -> int:
    """Give some back. Returns how much there was room for."""
    had = getattr(life, bar.field)
    given = max(min(amount, bar.most(life) - had), 0)
    setattr(life, bar.field, had + given)
    return given


def reckon(life: Life) -> None:
    """Once a second: how a life is spent, for skills that ask about all of it. It cannot be worked out
    afterwards, so it is counted from the first day, and it is under the seal like everything else."""
    life.lived += 1
    for bar, count in ((HEALTH, "over_health"), (STAMINA, "over_stamina"), (MANA, "over_mana"), (FOCUS, "over_focus")):
        most = bar.most(life)
        if most and getattr(life, bar.field) * 3 >= most:
            setattr(life, count, getattr(life, count) + 1)


def meditate(life: Life, together: int = 0) -> bool:
    """One breath, a quarter more of it for each spirit in the chain it is shared with, up to four times
    as much. Says whether there was nothing left to get back.

    What it gives back is also what it teaches, so sitting still for nothing teaches
    nothing; but someone who sits on past rest is on the way to something else."""
    given, eased = 0, mods.total(life, "rest")
    for bar in BARS:
        got = fill(life, bar, eased.of(bar.sitting * POINT * EVERY * (20 + life.able("meditation"))
                   * (4 + min(together, 12)) * (10 + gift(life, TIDE)) * life.nourished) // (20 * 64 * 4 * 10 * 100))
        given += got
        if bar is MANA:
            life.learn("wisdom", got // 4)
    life.learn("meditation", given // 8)
    if life.stamina * 4 >= life.most_stamina:
        life.winded = 0
    mend(life)
    life.rested += EVERY
    if not given:
        life.stillness += EVERY
    return not given
