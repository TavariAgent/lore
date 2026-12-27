"""The hand on the weapon: mouse clicks and swipes, made into a swing.

Two ways to do the same thing, and no setting to pick one:

    click, swipe, click         the first click holds the weapon there, the second throws it
    press, swipe, let go        the same, in one stroke

While it is held the view turns only half as far as the mouse, so what you swing at stays in
sight while the blade goes past it.
"""

import math
from dataclasses import dataclass, field
from typing import Final

from ..world.blade import LOOK, Way

FOLLOW: Final = 0.5  # of a swipe, how much the view turns with it
FARTHEST: Final = 2.4  # radians a swipe may turn: any farther and there is no one way round
STARTED: Final = 0.05  # and this much means it has begun
WAITS: Final = 24  # ticks a throw waits for hands that are still busy

type Angles = tuple[float, float]  # yaw and pitch


def way_of(yaw: float, pitch: float) -> Way:
    """A direction the way the rules take it."""
    level = math.cos(pitch)
    return round(math.sin(yaw) * level * LOOK), round(math.cos(yaw) * level * LOOK), round(math.sin(pitch) * LOOK)


@dataclass(slots=True)
class Grip:
    held: bool = False  # the weapon is held back
    start: Angles = (0.0, 0.0)
    at: Angles = (0.0, 0.0)  # where the swipe has got to
    begun: bool = False  # the swipe is under way
    pressed: float = -9.0
    fresh: bool = False  # the button that began it is still down
    thrown: int = field(default=-1)  # the tick a throw was asked for, while it waits

    def take(self, look: Angles, now: float) -> None:
        self.held, self.start, self.at, self.begun = True, look, look, False
        self.pressed, self.fresh, self.thrown = now, True, -1

    def drop(self) -> None:
        self.held, self.thrown = False, -1

    @property
    def swiped(self) -> float:
        """How far, in radians or near enough."""
        return math.hypot((self.at[0] - self.start[0]) * math.cos(self.start[1]), self.at[1] - self.start[1])

    def swipe(self, yaw: float, pitch: float) -> bool:
        """Follow the mouse. True on the one call where it stops being a wait and becomes a swipe."""
        if self.thrown >= 0:
            return False  # it has left the hand, only the hands are not free yet
        self.at = (min(max(self.at[0] + yaw, self.start[0] - FARTHEST), self.start[0] + FARTHEST),
                   min(max(self.at[1] + pitch, -1.55), 1.55))
        if self.begun or self.swiped < STARTED:
            return False
        self.begun = True
        return True

    def let_go(self, now: float) -> bool:
        """The button came up. Was that a stroke, or only the first click of two?"""
        stroke = self.held and self.fresh and (self.swiped > 2 * STARTED or now - self.pressed > 0.35)
        self.fresh = False
        return stroke
