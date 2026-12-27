"""What is seen over an anvil: the runes that come round, each a sign made of cells, in the colour of what it does."""

import math
from typing import Final

from ..world import runes
from ..world.blade import LOOK, length
from ..world.confirm import Person
from ..world.mods import MODS
from ..world.monsters import sign
from .bodies import Bodies, standing

AWAY: Final = 1.5  # metres: before the anvil, not in it


def short(which: int) -> str:
    """What it is for, in a few words."""
    if MODS[which - 1].struck:
        return MODS[which - 1].name.removeprefix("of ").removeprefix("the ").capitalize()
    return MODS[which - 1].says.replace("{}% ", "").replace("+{} ", "").replace("{}", "some").split(",")[0].capitalize()


def draw(bodies: Bodies, who: Person, time: float, owed: float) -> list[tuple[str, str, tuple[float, float, float]]]:
    """Draw them round the smith's eyes. Returns what to write over each, and where, in metres from the eye."""
    life, said = who.life, list[tuple[str, str, tuple[float, float, float]]]()
    now, after = runes.here(life, who.tick), runes.here(life, who.tick + 1)
    left = 1 - (who.tick + owed - life.beat_at) / runes.window(life) if life.beat_at else 1.0
    for which, way, on in zip(runes.around(life), now, after, strict=False):
        long = max(length(way), 1)
        east, north, up = ((a + (b - a) * owed) / long * AWAY for a, b in zip(way, on, strict=True))
        mine, sway = which == life.rune, 0.12 * math.sin(time * 2.4 + which)
        size = 0.58 * (1.0 if mine or not life.rune else 0.85) * (0.75 + 0.25 * max(left, 0.0))
        bodies.draw(sign(which), {}, standing(sign(which), east, north, up - 0.18 * size, math.atan2(-east, -north) + sway, size=size), (1.0, 0.0),
                    flash=-1.25 if mine or not life.rune else -0.8)
        said.append((short(which), "", (east, north, up + 0.14)))
    return said if not life.rune else [(short(life.rune), f"{max(math.ceil(left * 5), 0) * '|'}   {life.struck_true} true, {runes.BEATS - life.beat + 1} to go", (
        life.face_x / LOOK * AWAY, life.face_y / LOOK * AWAY, 0.62))]
