"""What a metal does by itself, besides protecting.

Each number is for a full suit, in thousandths, and each of the four pieces brings a quarter of it. They are knobs: turn one here, and the rules, the menu and the tests follow.

- **Instral** takes the edge off blows: less of a shove, less of what goes for bones and head, and a little off the joules of everything.
- **Mistral** does the same, and makes void modifiers on it twice as strong (`lifted`).
- **Orichalcum** disturbs magic both ways. It has a *Magic Diffusion Rating*: so much is taken off what a spell does as it hits, and nothing off what works on afterwards. And it makes one's own pools smaller.
- **Resonium** lets go of less: of health, stamina and magic, whatever takes them.
- **Astral-steel** makes the modifiers on it stronger, which is asked of the piece alone (`lifted`), and shines a little (`glimmer`).

Whatever is to have one of these, a trim or a shield, needs nothing but a row in `NATURES`.
"""

from functools import lru_cache
from typing import Final, NamedTuple

from .things import ARMOUR, ORB, RUNE, TIERS, broken, family_of, tier_of

SUIT: Final = len(ARMOUR)  # pieces
DIFFUSION: Final = 100  # the Magic Diffusion Rating of a full suit of orichalcum: 10%
LIFTS: Final = 50  # percent that the modifiers on a piece of astral-steel are stronger
VOID_LIFTS: Final = 100  # and those of the void on one of mistral
SHINES: Final = 0.34  # how bright a full suit of it is. A lantern in a mine is 0.55, and what one carries 1 and more


class Gift(NamedTuple):
    word: str  # what rules ask about
    most: int  # thousandths, for a full suit
    says: str


_STEADY: Final = (Gift("shoved", 400, "{}% less shoved about"), Gift("bones", 400, "{}% less of a blow goes into bones and head"), Gift("joules", 50, "{}% off the energy of every attack"))
NATURES: Final[dict[int, tuple[Gift, ...]]] = {TIERS.index(name): gifts for name, gifts in (
    ("instral", _STEADY), ("mistral", _STEADY),
    ("orichalcum", (Gift("diffusion", DIFFUSION, "Magic Diffusion Rating: {}%"), Gift("pools", 400, "Mana and focus {}% smaller"))),
    ("resonium", (Gift("keeps", 120, "{}% less loss of health, stamina and magic"),)))}
ASTRAL_STEEL, MISTRAL = TIERS.index("astral-steel"), TIERS.index("mistral")


@lru_cache(maxsize=4096)
def _given(worn: tuple[int, ...]) -> dict[str, int]:
    """All that a suit does, by its word, in thousandths."""
    out: dict[str, int] = {}
    for thing in worn:
        if family_of(thing) in ARMOUR and not broken(thing):
            for gift in NATURES.get(tier_of(thing), ()):
                out[gift.word] = out.get(gift.word, 0) + gift.most
    return {word: much // SUIT for word, much in out.items()}


def gives(worn: tuple[int, ...], word: str) -> int:
    """How much of one thing what they wear does, in thousandths."""
    return _given(worn).get(word, 0) if worn else 0


def less(worn: tuple[int, ...], word: str, amount: int) -> int:
    """What is left of so much. It never becomes nothing by being rounded."""
    much = gives(worn, word)
    return amount - amount * much // 1000 if much else amount


def less_of(worn: tuple[int, ...], word: str, amount: int, before: int) -> int:
    """The same for what goes a few grains at a time, where none of them would ever be worth a saving. `before` is what has gone already, so that it comes out right in the long run."""
    much = gives(worn, word)
    return amount - ((before + amount) * much // 1000 - before * much // 1000) if much else amount


def lifted(thing: int, much: int, void: bool = False) -> int:
    """How strong a modifier is on this piece, and if it is one of the `void`. On a rune it is only as strong as it will be elsewhere."""
    more = LIFTS if tier_of(thing) == ASTRAL_STEEL else VOID_LIFTS if void and tier_of(thing) == MISTRAL else 0
    return much * (100 + more) // 100 if more and family_of(thing) != RUNE else much


def glimmer(worn: tuple[int, ...]) -> float:
    """How bright somebody is by what they wear. Only for the eye."""
    return SHINES * sum(tier_of(thing) == ASTRAL_STEEL and family_of(thing) in ARMOUR and not broken(thing) for thing in worn) / SUIT


def says(thing: int) -> list[str]:
    """What a piece does by itself, in words."""
    if family_of(thing) in (-1, RUNE, ORB):
        return []
    worn = family_of(thing) in ARMOUR
    out = [gift.says.format(f"{gift.most / SUIT / 10:g}") for gift in NATURES.get(tier_of(thing), ())] if worn else []
    if tier_of(thing) == ASTRAL_STEEL:
        out += [f"Modifiers on it are {LIFTS}% stronger"] + ["Shines faintly, as one sees in the dark"] * worn
    if tier_of(thing) == MISTRAL:
        out.append(f"Void modifiers on it are {VOID_LIFTS}% stronger")
    return out


def whole(worn: tuple[int, ...], rating: int = 0) -> list[str]:
    """And all that is worn together. `rating` is their Magic Diffusion Rating, if modifiers bring some of it: see mods.py."""
    found, have = {gift.word: gift.says for gifts in NATURES.values() for gift in gifts}, dict(_given(worn))
    have["diffusion"] = max(have.get("diffusion", 0), rating)
    return [found[word].format(f"{much / 10:g}") for word, much in have.items() if much]
