"""Energy: what every blow, flame and blast is counted in.

Whatever hurts has a kind of energy and an amount of it in joules, the same joules that break rock (impact.py). What they do to a body
depends on the kind: a blade puts all it has into one place, while of a flame or a blast most goes past. So each kind has its own price for a
point of harm, and with that price harm and joules are two ways to say one thing.

On the way in, two things happen, in this order:

- **Deflection.** Something hard turns the first so many joules aside. It is a fixed amount, so light blows glance off and heavy ones hardly notice.
- **Resistance.** Of what is left, a part is taken by what is worn, by what it is made of: metal stops a blade and leads heat straight in, and lightning even more so. Leather does
  the opposite.

To add a kind of energy, add a name and a row to each table here.
"""

from typing import Final

from . import metals, mods
from .life import POINT, Life
from .things import ARMOUR, GUARD, WORTH, broken, family_of, tier_of

KINDS: Final = ("force", "heat", "cold", "blast", "shock")
FORCE, HEAT, COLD, BLAST, SHOCK = range(len(KINDS))

PRICE: Final = (40, 1500, 1800, 250, 600)  # joules for a point of harm, by kind. A sword's 8 points are 320 J, a full fireball's 48 are 72 kJ
# What a point of guard (things.GUARD) is worth against each kind, in percent of what it is against a blade: leather, then metals by tier.
_LEATHER: Final = (100, 170, 220, 80, 200)
_METAL: Final = (100, 45, 60, 110, 20)
_TURNS: Final = (4, 0, 0, 14, 0)  # joules that a point of guard of metal turns aside, by kind. Leather gives way, and turns nothing
BRACED: Final = (240, 6000, 6000, 3000, 5000)  # and what a raised shield does


def joules(kind: int, harm: int) -> int:
    """The energy of so much harm, in 64ths of a point."""
    return harm * PRICE[kind] // POINT


def harm(kind: int, joules_: int) -> int:
    """And the harm of so much energy."""
    return joules_ * POINT // PRICE[kind]


def guards(life: Life, kind: int, breaks: int = 0) -> tuple[int, int]:
    """What their armour does against one kind: the joules it turns aside, and how heavily it weighs on the rest, as `softened` counts it. `breaks` is the percent of a
    blow that goes for the bones: metal passes half of that on."""
    turned = heavy = 0
    for thing in life.worn:
        if family_of(thing) in ARMOUR and not broken(thing):
            tier = tier_of(thing)
            guard = GUARD[family_of(thing)] * WORTH[tier]
            heavy += guard * _LEATHER[kind] if tier < 2 else guard * _METAL[kind] * (200 - breaks) // 200
            turned += guard * _TURNS[kind] if tier >= 2 else 0
    better = mods.total(life, "guard")
    return better.of(turned) // 100, better.of(heavy) // 10_000


def lands(life: Life, kind: int, harm_: int, braced: bool = False, breaks: int = 0) -> int:
    """What is left of a blow behind armour, and behind a shield if one is up, in 64ths of a point."""
    turned, heavy = guards(life, kind, breaks)
    left = max(metals.less(life.worn, "joules", joules(kind, harm_)) - turned - (BRACED[kind] if braced else 0), 0)
    return harm(kind, left) * 40 // (40 + heavy)


def said(joules_: int) -> str:
    """As one would write it."""
    for size, unit in ((10**9, "GJ"), (10**6, "MJ"), (10**3, "kJ")):
        if joules_ >= size:
            return f"{joules_ / size:.3g} {unit}"
    return f"{joules_} J"
