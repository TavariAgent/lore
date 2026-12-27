"""The six kinds of spirit, in three pairs that cannot bear each other.

A kind is a colour, a shape, and four beasts it may one day turn out to be: a creature anyone
knows, one from the stars, one from the old stories, and a legend. The one it cannot
bear stands next to it: 0 with 1, 2 with 3, 4 with 5.

To add a beast, put it in a row here and give it a figure in beasts.py.
"""

from dataclasses import dataclass
from typing import Final

type Hue = tuple[float, float, float]

RANKS: Final = ("beast", "constellation", "myth", "legend")


@dataclass(frozen=True, slots=True)
class Kind:
    name: str
    skin: Hue
    pale: Hue
    beasts: tuple[str, str, str, str]  # by rank
    gift: str  # what a guardian of this kind does besides what they all do


KINDS: Final = (
    Kind("Ember", (1.00, 0.45, 0.16), (1.00, 0.86, 0.45), ("Rooster", "Lion", "Phoenix", "Dragon"), "your flames burn harder"),
    Kind("Tide", (0.22, 0.48, 1.00), (0.72, 0.90, 1.00), ("Crab", "Dolphin", "Hippocampus", "Leviathan"), "meditation gives back faster"),
    Kind("Moss", (0.42, 0.82, 0.25), (0.85, 1.00, 0.62), ("Goat", "Great Bear", "World Tortoise", "Behemoth"), "it takes more of each blow"),
    Kind("Gale", (0.55, 0.95, 0.95), (1.00, 1.00, 1.00), ("Hare", "Eagle", "Griffin", "Pegasus"), "running costs less"),
    Kind("Dawn", (1.00, 0.58, 0.78), (1.00, 0.95, 0.80), ("Hound", "Swan", "Unicorn", "Qilin"), "you stir up more spirit"),
    Kind("Dusk", (0.50, 0.25, 0.92), (0.82, 0.68, 1.00), ("Raven", "Wolf", "Nine-Tailed Fox", "Cerberus"), "it bites harder"),
)
PULLS: Final = tuple(kind.name.lower() for kind in KINDS)  # the sums in a `Life`, one for each


def opposite(kind: int) -> int:
    return kind ^ 1
