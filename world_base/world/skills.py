"""World skills: what the world makes of you for what you do.

An attribute is always there and grows with use. A world skill sleeps until a quest wakes
it, and grows by meeting the creatures that live by it: every creature has one to teach
(creatures.py). The world counts from the start, so a skill may wake already grown.
"""

from dataclasses import dataclass
from typing import Final

from .life import Life
from .quests import QUESTS


@dataclass(frozen=True, slots=True)
class Skill:
    name: str  # also the field of a `Life` that holds what was learned
    about: str


FLEETING: Final = Skill("fleeting", "Running takes less out of you.")
PREDATION: Final = Skill("predation", "Your blade bites deeper.")
WISDOM: Final = Skill("wisdom", "Mana gathers in you when you sit.")
SKILLS: Final = (FLEETING, PREDATION, WISDOM)


def level(life: Life, skill: Skill) -> int:
    """What it does for them now: 0 while it sleeps, then 1 and up, with everything that raises it."""
    return 1 + life.able(skill.name) if awake(life, skill) else 0


def learned(life: Life, skill: Skill) -> int:
    """The same without that."""
    return 1 + life.level(skill.name) if awake(life, skill) else 0


def awake(life: Life, skill: Skill) -> bool:
    return any(quest.gives == skill.name and quest.done(life) for quest in QUESTS)
