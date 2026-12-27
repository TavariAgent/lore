"""Abandoned mines: galleries that somebody dug into the greatest mountains, long before there was anyone to ask.

A mine is laid out from the hash of its patch of land. A gallery goes level into the slope. Cuts leave it to both sides, wherever
there is rock enough overhead, and at its end a ramp leads down to the next level, which runs back underneath. The digging is balls, like
every other hole in the world, so the walls, the shade and the ground underfoot need know nothing about it. What is left standing in it,
timber and rails and lanterns, is only looks. And along the cuts there are veins that were laid bare and never dug out.

Nothing of it is stored or sent: see caves.py, which asks for it.
"""

from dataclasses import dataclass
from typing import Final, NamedTuple

import numpy as np
import numpy.typing as npt

from .noise import lattice
from .ring import I64, STEPS_PER_M
from .shapes import Dice

type Cube = tuple[int, int, int]
type Lode = tuple[int, int, int, int]  # a point in the open, and which way the vein lies: see `_WAYS` in veins.py

M: Final = STEPS_PER_M
CHANCE: Final = 110  # of 256 patches of 960 m in a giant that have a mine
WIDE: Final = 2 * M  # half as wide as a gallery
DEEP: Final = 13 * M  # from one level to the next
COVER: Final = 9 * M  # rock over a cut, or it ends there
_WAYS: Final = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Prop(NamedTuple):
    x: int
    y: int
    z: int
    kind: str
    turn: int  # quarter turns


@dataclass(slots=True)
class Mine:
    """All in steps from the corner of its patch."""

    balls: I64  # (n, 4)
    props: list[Prop]
    lodes: list[Lode]
    adit: tuple[int, int, int]


def dig(seed: int, px: int, py: int, height: I64, allowed: npt.NDArray[np.bool_], grain: int, margin: int) -> Mine | None:
    """The mine of a patch, if it has one. `height` is read every `grain` steps, from `margin` readings before the patch on."""
    luck = int(lattice(seed, 130, np.array([px]), np.array([py]))[0])
    if (luck & 0xFF) >= CHANCE:
        return None
    dice = Dice(luck >> 8)
    size = len(height) - 2 * margin - 1  # readings across the patch
    inside = height[margin : margin + size, margin : margin + size]
    ways = [(turn, way) for turn, way in enumerate(_WAYS)]
    long = 300 * M // grain
    best: tuple[int, int, int, int] | None = None  # how steep, where, and which way in
    for turn, (dx, dy) in ways:
        every = np.arange(4, size - 4, dtype=np.int64)
        a, b = np.meshgrid(every, every, indexing="ij")
        ok = (a + dx * long >= 4) & (a + dx * long < size - 4) & (b + dy * long >= 4) & (b + dy * long < size - 4) & allowed[margin + a, margin + b]
        a, b = a[ok], b[ok]
        if not len(a):
            continue
        # It has to be under good rock soon, and stay there.
        rises = np.array([inside[a + dx * far, b + dy * far] - inside[a, b] - need * M for far, need in (
            (16 * M // grain, 7), (32 * M // grain, 14), (64 * M // grain, 20), (120 * M // grain, 24), (200 * M // grain, 26), (long, 26))], dtype=np.int64).min(axis=0)
        rises = np.minimum(rises, 40 * M) - ((a * 7919 + b * 104729 + luck % 1009) % 97) * M // 16  # not always at the very steepest spot
        n = int(rises.argmax())
        if rises[n] > -M and (best is None or rises[n] > best[0]):
            best = int(rises[n]), int(a[n]), int(b[n]), turn
    if best is None:
        return None
    _, i, j, turn = best
    made = Mine(np.zeros((0, 4), dtype=np.int64), [], [], (0, 0, 0))
    balls: list[tuple[int, int, int, int]] = []

    def over(x: int, y: int) -> int:
        """Ground above a place."""
        across, along = min(max(x // grain, 0), size - 1), min(max(y // grain, 0), size - 1)
        return int(inside[across : across + 2, along : along + 2].min())

    def gallery(x: int, y: int, z: int, way: int, far: int, railed: bool, first: int = 0) -> int:
        """Dig on from here, and say how far it got."""
        dx, dy = _WAYS[way]
        across = 1 if dx else 0  # a frame stands across x: turned, if one walks along it
        for at in range(first, far, M):
            ax, ay = x + dx * at, y + dy * at
            if at > (20 if railed else 8) * M and over(ax, ay) < z + COVER:
                return at
            balls.append((ax, ay, z + 3 * M // 2, WIDE))
            if at % (6 * M) == 0 and at >= 0:
                made.props.append(Prop(ax, ay, z - M // 4, "timber", across))
                if at % (18 * M) == 0:
                    made.props.append(Prop(ax, ay, z - M // 2, "lantern", across))
            if railed and at % (4 * M) == 2 * M:
                made.props.append(Prop(ax, ay, z - M // 3, "rail", across))
        return far

    x, y = i * grain, j * grain
    z = over(x, y) // (M // 2) * (M // 2) + M // 2
    made.adit = x - _WAYS[turn][0] * 3 * M, y - _WAYS[turn][1] * 3 * M, z + M
    for level in range(dice.roll(2, 3)):
        dx, dy = _WAYS[turn]
        far = gallery(x, y, z, turn, dice.roll(200, 280) * M // (1 + level // 2), True, 0 if level else -8 * M)
        side = 0
        for at in range(24 * M, far - 6 * M, dice.roll(20, 30) * M):
            side ^= 1
            off = (2 if side else 3) if dx else (0 if side else 1)
            sx, sy = _WAYS[off]
            cx, cy = x + dx * at, y + dy * at
            cut = gallery(cx, cy, z, off, dice.roll(26, 84) * M, False)
            for spot in range(9 * M, cut - 2 * M, dice.roll(9, 13) * M):  # to its left or right
                left = dice.roll(0, 1)
                made.lodes.append((cx + sx * spot, cy + sy * spot, z + dice.roll(3, 8) * M // 4, (0 if left else 1) if sy else (2 if left else 3)))
            if cut > 40 * M and dice.roll(0, 2) == 0:  # at its end they had found something
                balls.append((cx + sx * cut, cy + sy * cut, z + 4 * M, 6 * M))
        ex, ey = x + dx * (far - 2 * M), y + dy * (far - 2 * M)
        balls.append((ex, ey, z + 3 * M, 5 * M))
        if z - DEEP < 6 * M:
            break
        # A ramp to one side, down and back the way one came.
        ox, oy = (0, 1) if dx else (1, 0)
        for part in range(12):
            balls.append((ex + ox * part * M, ey + oy * part * M, z + 3 * M // 2, WIDE))
        rx, ry, run = ex + ox * 12 * M, ey + oy * 12 * M, 40 * M
        for at in range(0, run, M // 2):
            balls.append((rx - dx * at, ry - dy * at, z + 3 * M // 2 - DEEP * at // run, WIDE))
        turn ^= 1
        x, y, z = rx - dx * run, ry - dy * run, z - DEEP
    made.balls = np.array(balls, dtype=np.int64)
    return made
