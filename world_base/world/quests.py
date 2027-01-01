"""The tutorial, as quests that turn up at the side of the screen when they fit.

A quest is read straight off a life: what opens it and what finishes it are deeds and
levels the server has already agreed to. So there is nothing more to keep or to send,
and a quest cannot be claimed without being done.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from .life import POINT, Life
from .things import (ARROW, AXE, BLUE, BRONZE, CHARCOAL, COPPER_ORE, CORD, GREEN, LEATHER, PICK, PLANK, RED, STICK, STONE, TIN_ORE, WOOD, gear)


@dataclass(frozen=True, slots=True)
class Step:
    text: str
    have: Callable[[Life], int]
    need: int = 1

    def done(self, life: Life) -> bool:
        return self.have(life) >= self.need


@dataclass(frozen=True, slots=True)
class Quest:
    name: str
    steps: tuple[Step, ...]
    opens: Callable[[Life], bool] = lambda life: True
    gives: str = ""  # the world skill it wakes: see skills.py
    brings: tuple[tuple[int, int], ...] = ()  # and what comes with it, in the tutorial

    def done(self, life: Life) -> bool:
        return all(step.done(life) for step in self.steps)


QUESTS: Final = (
    Quest("Complete the Counter", (
        Step("Corner a horned rabbit: run it breathless, or trap it", lambda life: life.cornered),
        Step("Press [counter] as it leaps", lambda life: life.countered))),
    Quest("Catch Your Breath", (
        Step("Sit with [meditate]: nothing comes back by itself", lambda life: life.rested // 64, 5),),
        lambda life: life.endurance >= 5 * POINT or life.health > 0),
    Quest("Be Still", (  # only for someone who sits on when there is nothing left to sit for
        Step("Stay in meditation, past being rested", lambda life: life.stillness // 64, 30),),
        lambda life: life.stillness >= 3 * 64, gives="wisdom"),
    Quest("First Flame", (
        Step("Take the wand with [2]. Hold left click [left], and let go", lambda life: life.casts, 3),),
        lambda life: life.stillness >= 30 * 64),
    Quest("Five Spirits", (
        Step("Sit with [meditate] until all is full, and click [left] what comes", lambda life: life.touches),
        Step("Touch five in a row, before it all blurs away", lambda life: life.best, 5)),
        lambda life: life.stillness >= 30 * 64),
    Quest("Clean Water", (
        Step("Take the beads with [3], and feed a fire over a pool", lambda life: life.cleansed),),
        lambda life: life.best >= 5 and life.stillness >= 30 * 64),
    Quest("Behind the Shield", (
        Step("Hold right click [right] through a lunge", lambda life: life.blocked),),
        lambda life: life.countered >= 1),
    Quest("No Way Out", (
        Step("Corner ten", lambda life: life.cornered, 10),),
        lambda life: life.level("trapping") >= 1),
    Quest("Read the Horn", (
        Step("Counter ten", lambda life: life.countered, 10),),
        lambda life: life.level("defending") >= 2, gives="fleeting"),
    Quest("Cut Down to Size", (
        Step("Cut slimes with your sword", lambda life: life.cuts, 20),
        Step("Leave nothing of ten", lambda life: life.burst, 10)),
        lambda life: life.cuts >= 1, gives="predation"),  # nobody is led to it: it is chosen, blade in hand
    Quest("One That Stays", (
        Step("Follow one kind of spirit, and leave alone what it cannot bear", lambda life: life.sworn),),
        lambda life: life.best >= 20),
    Quest("Empty Pockets", (
        Step("Hold [use] on herbs, bushes, branches and loose stones, and find four different things", lambda life: life.found.bit_count(), 4),),
        lambda life: life.countered >= 1 or life.rested >= 5 * 64 or life.found > 0,
        brings=((gear(AXE, 1), 1), (gear(PICK, 1), 1), (CORD, 4))),
    Quest("Timber", (
        Step("Hold [use] on a tree until it gives", lambda life: life.found >> WOOD & 1 and life.woodcutting),),
        lambda life: life.found.bit_count() >= 4, brings=((PLANK, 40), (STICK, 12), (CORD, 6))),
    Quest("A Place to Be", (
        Step("Press [build] and choose a piece. Click to outline it, then hold [use] to bring it what it needs", lambda life: life.building),),
        lambda life: life.woodcutting > 0, brings=((STONE, 40), (CHARCOAL, 16), (COPPER_ORE, 16), (TIN_ORE, 8), (WOOD, 4), (LEATHER, 4))),
    Quest("Fire and Metal", (
        Step("Build a furnace, press [use] on it, lay in wood or charcoal, and make bronze", lambda life: life.found >> BRONZE & 1),
        Step("Build an anvil, and put on armour you made with [bag]", lambda life: len(life.worn))),
        lambda life: life.building > 0, brings=((ARROW, 60), (RED, 2), (GREEN, 2), (BLUE, 2))),
    Quest("After Dark", (
        Step("Lay three skeletons to rest. A few come every night, away from any fire", lambda life: life.laid, 3),
        Step("Outlast a ghoul. They drink what they draw, and burn well", lambda life: life.staked, 1),
        Step("Bring down five bats", lambda life: life.winged, 5)),
        lambda life: life.laid + life.staked + life.winged >= 1),
    Quest("One With a Name", (
        Step("Best one of those that glow purple", lambda life: life.famed),),
        lambda life: life.laid + life.staked + life.winged >= 5),
)


def waiting(life: Life) -> list[Quest]:
    """Those that are done, and whose gifts nobody has taken yet. In survival they bring nothing."""
    return [] if life.survival else [quest for i, quest in enumerate(QUESTS) if quest.brings and not life.claimed >> i & 1 and quest.done(life)]


def current(life: Life, most: int = 3) -> list[Quest]:
    """What to show now. In survival nobody is told what there is to do: a quest shows once they have begun it themselves."""
    return [quest for quest in QUESTS if quest.opens(life) and not quest.done(life)
            and (not life.survival or any(step.have(life) for step in quest.steps))][:most]
