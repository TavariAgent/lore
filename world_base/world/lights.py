"""The light one carries: what there is to make, what it burns, and how long that lasts.

**A hand torch** is made by hand of cotton and jelly, and burns up itself. **A slime lantern** burns jelly, which slimes leave, and they live outside of caves. **A crystal lantern**
burns ember crystals. Whatever burns goes on by itself with the next of its fuel in the bag, and goes out once there is none.

To add one, write a row in `LIGHTS`, a field of that name in `Life`, and a recipe. Both sides count the seconds, in `needs.live`. How bright each is matters only to the eye.
"""

from typing import TYPE_CHECKING, Final, NamedTuple

from .things import CRYSTAL_LANTERN, EMBER_CRYSTAL, HAND_TORCH, JELLY, SLIME_LANTERN, count, with_more

if TYPE_CHECKING:
    from .life import Life


class Light(NamedTuple):
    thing: int
    left: str  # the field of a life that knows for how many seconds the one that is burning still does
    fuel: int  # or itself
    lasts: int  # seconds for each of those
    bright: float


LIGHTS: Final = (Light(HAND_TORCH, "torch_left", HAND_TORCH, 600, 1.0), Light(SLIME_LANTERN, "slime_left", JELLY, 300, 1.25),
                 Light(CRYSTAL_LANTERN, "ember_left", EMBER_CRYSTAL, 3600, 1.6))  # the better ones last. A night is some twelve minutes
TORCH: Final = 1  # its number in `Life.light`, which is its place in here plus one
BY_THING: Final = {each.thing: i for i, each in enumerate(LIGHTS, 1)}


def could(life: "Life", which: int) -> bool:
    """Do they have it, and something to burn in it?"""
    each = LIGHTS[which - 1]
    return bool(count(life.bag, each.thing) and (getattr(life, each.left) or count(life.bag, each.fuel)))


def best(life: "Life") -> int:
    """The brightest they could light, or 0."""
    return next((which for which in range(len(LIGHTS), 0, -1) if could(life, which)), 0)


def seconds(life: "Life", which: int) -> int:
    """For how long it would burn with all they carry."""
    each = LIGHTS[which - 1]
    left = int(getattr(life, each.left))
    more = count(life.bag, each.fuel) - (each.fuel == each.thing and left > 0)  # a torch is in the bag until it is burnt up
    return left + max(more, 0) * each.lasts if count(life.bag, each.thing) else 0


def bright(which: int) -> float:
    return LIGHTS[which - 1].bright if 0 < which <= len(LIGHTS) else 0.0


def burn(life: "Life", under: bool = False) -> bool:
    """A second of it. Says whether it went out. `under` water a torch does, and a lantern is shut."""
    if not life.light:
        return False
    each = LIGHTS[life.light - 1]
    if not could(life, life.light) or under and life.light == TORCH:
        life.light = 0
        return True
    if life.safe:
        return False
    left = int(getattr(life, each.left))
    if not left:
        left = each.lasts
        if each.fuel != each.thing:
            life.bag = with_more(life.bag, each.fuel, -1) or ()
    if left == 1 and each.fuel == each.thing:
        life.bag = with_more(life.bag, each.thing, -1) or ()
    setattr(life, each.left, left - 1)
    return False
