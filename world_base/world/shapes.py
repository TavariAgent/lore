"""What grows, as cells: trunks that shrink upward, branches, and square bushels of leaves at their ends.

A few shapes of each kind are made once, from whole numbers, so that every machine has the same
ones. Some are several stems close together. The sides-modulator (`_join`) adds cells round their
feet until they are one thick tree.
"""

import math
from dataclasses import dataclass, field
from functools import cache
from typing import Final

from .ring import STEPS_PER_M

type Box = tuple[int, int, int, int, int, int]  # low corner, high corner, in cells
type Leaves = tuple[int, int, int, int, int]  # middle, half its width and half its height, in cells
type Stem = tuple[int, int, int, int]  # where, half its width and its height, in steps: what one walks into

_WAYS: Final = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Dice:
    """Luck that is the same everywhere: splitmix64."""

    def __init__(self, seed: int) -> None:
        self._at = seed * 0x9E3779B97F4A7C15 & (1 << 64) - 1

    def roll(self, low: int, high: int) -> int:
        """From low to high, both included."""
        self._at = self._at + 0x9E3779B97F4A7C15 & (1 << 64) - 1
        h = self._at
        h = (h ^ h >> 30) * 0xBF58476D1CE4E5B9 & (1 << 64) - 1
        h = (h ^ h >> 27) * 0x94D049BB133111EB & (1 << 64) - 1
        return low + (h ^ h >> 31) % (high - low + 1)


@dataclass(slots=True)
class Shape:
    cells: int  # to a metre
    solid: list[Box] = field(default_factory=list[Box])
    leaves: list[Leaves] = field(default_factory=list[Leaves])
    stems: list[Stem] = field(default_factory=list[Stem])
    skin: str = "bark"
    leaf: str = "leaf"
    caps: list[Box] = field(default_factory=list[Box])  # solid too, but with a look of their own
    cap: str = "cap"

    @property
    def tall(self) -> int:
        """In steps."""
        tops = [box[5] for box in (*self.solid, *self.caps)] + [leaf[2] + leaf[4] for leaf in self.leaves]
        return max(tops) * STEPS_PER_M // self.cells


@dataclass(frozen=True, slots=True)
class Growth:
    """How one kind of tree grows, in eighths of a metre."""

    tall: tuple[int, int]
    wide: tuple[int, int]  # half the foot
    bend: int  # how far it may lean at each joint
    bare: int  # percent of the height without branches
    reach: tuple[int, int]
    bushel: tuple[int, int]  # half a bushel
    flat: int = 100  # its height as a percent of its width
    roots: tuple[int, int] = (2, 4)


OAK: Final = Growth((60, 92), (3, 4), 1, 38, (9, 16), (5, 8))
BIRCH: Final = Growth((80, 116), (2, 3), 1, 42, (6, 10), (4, 7), 120, (1, 2))
KAPOK: Final = Growth((120, 190), (5, 8), 1, 62, (16, 28), (8, 13), 70, (6, 12))
MANGROVE: Final = Growth((44, 70), (3, 4), 3, 45, (8, 14), (5, 8), 70, (6, 10))
ACACIA: Final = Growth((40, 60), (2, 3), 2, 60, (12, 20), (9, 14), 28)


def _stem(shape: Shape, d: Dice, grow: Growth, x: int, y: int) -> int:
    """One trunk from here up, with its branches. Gives back half the width of its foot."""
    tall, wide, z = d.roll(*grow.tall), d.roll(*grow.wide), -8
    for east, north in _WAYS:  # roots, melded into the foot
        far = wide + d.roll(*grow.roots)
        shape.solid.append((x + min(0, east * far) - 1, y + min(0, north * far) - 1, -8,
                            x + max(0, east * far) + 1, y + max(0, north * far) + 1, d.roll(1, 1 + wide)))
    shape.stems.append((x * STEPS_PER_M // 8, y * STEPS_PER_M // 8, (2 * wide + 1) * STEPS_PER_M // 16, tall * STEPS_PER_M // 8))
    foot, half, tips = wide, wide, list[tuple[int, int, int]]()
    while z < tall:
        up = d.roll(6, 10)
        shape.solid.append((x - half, y - half, z, x + half, y + half, z + up + 1))
        if z * 100 > tall * grow.bare and half < foot:
            for _ in range(d.roll(1, 2)):
                east, north = _WAYS[d.roll(0, 3)]
                far, thick, at = d.roll(*grow.reach), max(half - 1, 1), z + d.roll(0, up - 1)
                ex, ey, rise = x + east * far, y + north * far, d.roll(4, 9)
                shape.solid.append((min(x, ex) - thick, min(y, ey) - thick, at, max(x, ex) + thick, max(y, ey) + thick, at + 2 * thick))
                shape.solid.append((ex - thick, ey - thick, at, ex + thick, ey + thick, at + rise))
                tips.append((ex, ey, at + rise))
        z += up
        x, y = x + d.roll(-grow.bend, grow.bend), y + d.roll(-grow.bend, grow.bend)
        half = max(1, min(half, foot - (foot - 1) * max(z, 0) // tall))
    for tx, ty, tz in (*tips, (x, y, z)):
        big = d.roll(*grow.bushel)
        shape.leaves.append((tx, ty, tz + big // 3, big, max(big * grow.flat // 100, 2)))
        for _ in range(d.roll(2, 4)):
            small = big * d.roll(45, 75) // 100
            shape.leaves.append((tx + (2 * d.roll(0, 1) - 1) * big * d.roll(50, 100) // 100, ty + (2 * d.roll(0, 1) - 1) * big * d.roll(50, 100) // 100,
                                 tz + big // 3 + big * grow.flat * d.roll(-35, 70) // 10_000, small, max(small * grow.flat // 100, 2)))
    return foot


def _join(shape: Shape, feet: list[tuple[int, int, int]]) -> None:
    """The sides-modulator: cells between feet that are close, wide at the ground and gone higher up."""
    for i, (ax, ay, aw) in enumerate(feet):
        for bx, by, bw in feet[:i]:
            far = max(abs(ax - bx), abs(ay - by))
            top = 5 * (aw + bw)
            for step in range(1, max(far // 3, 2)):
                part = step * 256 // max(far // 3, 2)
                x, y = ax + (bx - ax) * part // 256, ay + (by - ay) * part // 256
                middle = min(part, 256 - part)  # lowest half way across, like a saddle
                for low in range(-6, top - top * middle // 512, 7):
                    half = max((aw + bw) * (top - max(low, 0)) // (2 * top), 1)
                    shape.solid.append((x - half, y - half, low, x + half, y + half, low + 8))
            for part in (64, 128, 192):  # and one walks into them too
                shape.stems.append(((ax + (bx - ax) * part // 256) * STEPS_PER_M // 8, (ay + (by - ay) * part // 256) * STEPS_PER_M // 8,
                                    (aw + bw) * STEPS_PER_M // 20, top * STEPS_PER_M // 12))


def _tree(d: Dice, grow: Growth, stems: int, leaf: str, skin: str = "bark") -> Shape:
    shape = Shape(8, skin=skin, leaf=leaf)
    spots = [(0, 0), (d.roll(8, 12), d.roll(-5, 5)), (d.roll(-6, 4), d.roll(8, 13))][:stems]
    _join(shape, [(x, y, _stem(shape, d, grow, x, y)) for x, y in spots])
    return shape


def _pine(d: Dice, stems: int, leaf: str) -> Shape:
    shape = Shape(8, leaf=leaf)
    feet = list[tuple[int, int, int]]()
    for x, y in [(0, 0), (d.roll(9, 12), d.roll(-6, 6))][:stems]:
        tall, half = d.roll(80, 130), d.roll(2, 3)
        shape.stems.append((x * STEPS_PER_M // 8, y * STEPS_PER_M // 8, (2 * half + 1) * STEPS_PER_M // 16, tall * STEPS_PER_M // 8))
        for part in range(4):
            wide = max(half * (4 - part) // 4, 1)
            shape.solid.append((x - wide, y - wide, tall * part // 5 - 8 * (part == 0), x + wide, y + wide, tall * (part + 1) // 5 + 1))
        z, first = tall // 4, d.roll(13, 17)
        while z < tall:  # skirts of needles, each a little smaller than the one below
            wide = max(first * (tall - z) // (tall - tall // 4), 2)
            shape.leaves.append((x + d.roll(-1, 1), y + d.roll(-1, 1), z, wide, 3))
            z += d.roll(6, 8)
        shape.leaves.append((x, y, tall, 2, 5))
        feet.append((x, y, half))
    _join(shape, feet)
    return shape


def _cactus(d: Dice) -> Shape:
    shape, tall = Shape(8, skin="cactus"), d.roll(18, 34)
    shape.solid.append((-2, -2, -6, 2, 2, tall))
    shape.stems.append((0, 0, 5 * STEPS_PER_M // 16, tall * STEPS_PER_M // 8))
    for east, north in _WAYS[: d.roll(1, 3)]:
        at, far, up = d.roll(7, tall - 8), d.roll(5, 7), d.roll(5, 10)
        shape.solid.append((min(0, east * far) - 1, min(0, north * far) - 1, at, max(0, east * far) + 1, max(0, north * far) + 1, at + 3))
        shape.solid.append((east * far - 1, north * far - 1, at, east * far + 1, north * far + 1, at + up))
    return shape


def _boulder(d: Dice, skin: str, size: int) -> Shape:
    shape = Shape(8, skin=skin)
    for _ in range(4):
        a, b, c = d.roll(size // 2, size), d.roll(size // 2, size), d.roll(size // 2, size)
        x, y = d.roll(-size // 3, size // 3), d.roll(-size // 3, size // 3)
        shape.solid.append((x - a, y - b, -5, x + a, y + b, c))
    if size > 4:
        shape.stems.append((0, 0, size * STEPS_PER_M // 9, size * STEPS_PER_M // 9))
    return shape


ROCKS: Final = 4  # shapes of each that cliffs are made of. Every one in sight costs a moment, and there are many of each
CRUST: Final = 6  # blocks each way in one patch of it


def _crust(d: Dice) -> Shape:
    """Small jagged blocks side by side, eight metres of a cliff at once. On a cliff it is not drawn as this, but bent to the slope: see bluffs.py."""
    shape, wide = Shape(8, skin="crag"), 64 // CRUST + 1
    for i in range(CRUST):
        for j in range(CRUST):
            x, y, a, b = i * 64 // CRUST - 27 + d.roll(-2, 2), j * 64 // CRUST - 27 + d.roll(-2, 2), wide // 2 + d.roll(0, 3), wide // 2 + d.roll(0, 3)
            up = d.roll(4, 13) + (d.roll(2, 7) if d.roll(0, 3) == 0 else 0)
            shape.solid.append((x - a, y - b, up - 34, x + a, y + b, up))
    return shape


def _crag(d: Dice, half: int, blocks: int) -> Shape:
    """Rock that juts out of a cliff, in blocks as in the walls of caves. It looks along x, down the slope: what is behind lies in the hill, and what is before hangs over it."""
    shape = Shape(8, skin="crag")
    top = d.roll(half // 4, half * 2 // 3)
    shape.solid.append((-half, -half, -half * 5 // 2, half, half, top))
    for n in range(blocks):
        side = (-1, 1)[n & 1]
        a, b, at = d.roll(half // 2, half * 3 // 4), d.roll(half // 2, half * 3 // 4), side * d.roll(half * 2 // 3, half)
        x, up = (d.roll(-half, -half // 3), d.roll(half * 2 // 3, half * 3 // 2)) if n < blocks // 2 else (d.roll(0, half // 2), d.roll(-half, 0))  # higher behind, lower before
        shape.solid.append((x - a, at - b, up - half * 3, x + a, at + b, up))
    shape.stems.append((0, 0, half * STEPS_PER_M // 9, max(top, half // 2) * STEPS_PER_M // 8))
    return shape


def _crystals(d: Dice, skin: str) -> Shape:
    """A handful of them, out of a bed of rock, every which way: it may sit in a floor or in a wall."""
    shape = Shape(10, skin=skin)
    for _ in range(d.roll(6, 9)):
        x, y, z, half, tall = d.roll(-6, 6), d.roll(-6, 6), d.roll(-2, 5), d.roll(1, 2), d.roll(4, 9)
        lean = d.roll(0, 4)
        dx, dy, dz = ((0, 0, 1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))[lean]
        far = tall if not lean else tall * 2 // 3
        shape.solid.append((x - half + min(dx, 0) * far, y - half + min(dy, 0) * far, z - half, x + half + max(dx, 0) * far, y + half + max(dy, 0) * far, z + half + dz * far))
    return shape


def _timber(d: Dice) -> Shape:
    """A frame that holds a gallery up: two posts and a beam, across x."""
    shape, sag = Shape(8, skin="wood"), d.roll(0, 1)
    shape.solid += [(-13, -1, -4, -11, 1, 18), (11, -1, -4, 13, 1, 18), (-14, -1, 18 - sag, 14, 1, 21 - sag)]
    if d.roll(0, 2) == 0:  # and here one gave way
        shape.solid.append((-6, -3, -2, 9, -1, 0))
    return shape


def _rail(d: Dice) -> Shape:
    """Four metres of track along y, some of it gone."""
    shape = Shape(8, skin="wood")
    shape.solid += [(-7, y, -1, 7, y + 2, 1) for y in range(-15, 16, 6) if d.roll(0, 5)]
    shape.solid += [(x, -16, 0, x + 1, d.roll(8, 16), 2) for x in (-5, 4)]
    return shape


def _lantern(_: Dice) -> Shape:
    shape = Shape(16, skin="lamp")
    shape.solid += [(-2, -2, 26, 2, 2, 32), (-3, -3, 32, 3, 3, 33), (-1, -1, 33, 1, 1, 42)]
    return shape


def _bush(d: Dice, leaf: str) -> Shape:
    shape = Shape(8, leaf=leaf)
    for _ in range(d.roll(4, 6)):
        half = d.roll(2, 4)
        shape.leaves.append((d.roll(-4, 4), d.roll(-4, 4), half + d.roll(-1, 2), half, half))
    return shape


def _stalks(d: Dice, leaf: str, tall: int) -> Shape:
    """Thin things on stems: flax, and flowers."""
    shape = Shape(16, skin="stalk", leaf=leaf)
    for _ in range(d.roll(5, 8)):
        x, y, up = d.roll(-7, 7), d.roll(-7, 7), d.roll(tall // 2, tall)
        shape.solid.append((x, y, -3, x + 1, y + 1, up))
        shape.leaves.append((x, y, up, 2, 1))
    return shape


def _cotton(d: Dice) -> Shape:
    """Low branches, with a white tuft at the end of each."""
    shape = Shape(16, skin="stalk", leaf="cotton")
    for _ in range(d.roll(2, 3)):
        x, y, up = d.roll(-6, 6), d.roll(-6, 6), d.roll(9, 13)
        shape.solid.append((x, y, -3, x + 1, y + 1, up))
        shape.leaves.append((x, y, up, 1, 1))
        for east, north in _WAYS:
            high = d.roll(4, up - 2)
            shape.solid.append((min(x, x + east * 3), min(y, y + north * 3), high, max(x, x + east * 3) + 1, max(y, y + north * 3) + 1, high + 1))
            shape.leaves.append((x + east * 3, y + north * 3, high + 1, 1, 1))
    return shape


def _greens(d: Dice) -> Shape:
    """Broad leaves, close to the ground, round a heart."""
    shape = Shape(16, skin="stalk", leaf="leaf")
    for _ in range(d.roll(2, 3)):
        x, y = d.roll(-7, 7), d.roll(-7, 7)
        shape.solid.append((x - 1, y - 1, -3, x + 1, y + 1, 4))
        for east, north in _WAYS:
            shape.leaves.append((x + east * 3, y + north * 3, d.roll(2, 3), 2, 1))
        shape.leaves.append((x, y, 4, 2, 2))
    return shape


def _bramble(d: Dice) -> Shape:
    """A low tangle, red with berries."""
    shape = Shape(16, skin="berry", leaf="leaf")
    for _ in range(d.roll(5, 7)):
        half = d.roll(3, 5)
        x, y, z = d.roll(-8, 8), d.roll(-8, 8), half
        shape.leaves.append((x, y, z, half, half))
        for _ in range(3):
            east, north = _WAYS[d.roll(0, 3)]
            bx, by = x + east * half + (d.roll(-2, 2) if north else 0), y + north * half + (d.roll(-2, 2) if east else 0)
            at = z + d.roll(0, half)
            shape.solid.append((bx - 1, by - 1, at, bx + 1, by + 1, at + 2))
    return shape


CORAL: Final = 10  # cells to a metre in all that stands in a reef


def _coral(d: Dice) -> Shape:
    """Antlers of it out of one foot, each a little higher and thinner than the last."""
    shape = Shape(CORAL, skin=("coral", "sun coral")[d.roll(0, 1)])
    shape.solid.append((-5, -5, -8, 5, 5, 2))
    for _ in range(d.roll(4, 6)):
        x, y, z, half = d.roll(-4, 4), d.roll(-4, 4), 0, 2
        for _ in range(d.roll(2, 4)):
            east, north = _WAYS[d.roll(0, 3)]
            far, up = d.roll(2, 5), d.roll(4, 8)
            ex, ey = x + east * far, y + north * far
            shape.solid.append((min(x, ex) - half, min(y, ey) - half, z, max(x, ex) + half, max(y, ey) + half, z + 2 * half))
            shape.solid.append((ex - half, ey - half, z, ex + half, ey + half, z + up + half))
            x, y, z, half = ex, ey, z + up, max(half - d.roll(0, 1), 1)
    return shape


def _brain(d: Dice) -> Shape:
    """A dome, or two that have grown together."""
    shape = Shape(CORAL, skin="brain coral")
    for n in range(d.roll(1, 2)):
        wide = d.roll(7, 13) - 3 * n
        x, y, up = n * d.roll(8, 12), n * d.roll(-8, 8), wide * d.roll(85, 110) // 100
        shape.solid += [(x - w, y - w, -4, x + w, y + w, up * tall // 100) for w, tall in ((wide, 45), (wide * 7 // 8, 75), (wide * 5 // 8, 100))]
    return shape


def _table(d: Dice) -> Shape:
    """Plates on a stalk, each wider than the one below."""
    shape, x, y, z = Shape(CORAL, skin="table coral"), 0, 0, -6
    for n in range(d.roll(1, 3)):
        up, wide, deep = z + d.roll(5, 9) + 4 * (n == 0), d.roll(7, 10) + 3 * n, d.roll(6, 9) + 3 * n
        shape.solid += [(x - 2, y - 2, z, x + 2, y + 2, up), (x - wide, y - deep + 2, up, x + wide, y + deep - 2, up + 2), (x - wide + 3, y - deep, up, x + wide - 3, y + deep, up + 2)]
        x, y, z = x + d.roll(-3, 3), y + d.roll(-3, 3), up + 1
    return shape


def _fan(d: Dice) -> Shape:
    """Ribs that fork in one plane, across whatever flows by."""
    shape = Shape(CORAL, skin="sea fan")
    shape.solid.append((-2, -1, -6, 2, 1, 5))
    for side in (-1, 1):
        x, z = 0, 3
        for _ in range(d.roll(3, 4)):
            far, up = d.roll(3, 5), d.roll(5, 9)
            ex = x + side * far
            shape.solid += [(min(x, ex) - 1, -1, z, max(x, ex) + 1, 1, z + 2), (ex - 1, -1, z, ex + 1, 1, z + up + d.roll(4, 9))]
            z += up * 2 // 3
            x = ex - side * d.roll(1, 3)
    shape.solid.append((-1, -1, 4, 1, 1, d.roll(20, 27)))
    return shape


def _sponge(d: Dice) -> Shape:
    """Tubes side by side, each with a lip."""
    shape = Shape(CORAL, skin="tube sponge")
    for n in range(d.roll(4, 6)):
        x, y, half, up = _WAYS[n % 4][0] * d.roll(3, 6), _WAYS[n % 4][1] * d.roll(3, 6), d.roll(2, 3), d.roll(7, 20)
        shape.solid += [(x - half, y - half, -5, x + half, y + half, up), (x - half - 1, y - half - 1, up - 1, x + half + 1, y + half + 1, up + 1)]
    return shape


def _kelp(d: Dice) -> Shape:
    """Stems from the bed of the sea toward the light, with blades all the way up. No taller than five and a half metres: where they begin it is deeper than that."""
    shape = Shape(16, skin="kelp")
    for _ in range(d.roll(4, 6)):
        x, y, tall, turn = d.roll(-30, 30), d.roll(-30, 30), d.roll(44, 84), d.roll(0, 3)
        shape.solid.append((x, y, -6, x + 1, y + 1, tall))
        for n, z in enumerate(range(d.roll(6, 12), tall + 1, 7)):
            (east, north), long, up = _WAYS[(turn + n + n // 2) % 4], d.roll(5, 9) * (tall + 30 - z // 2) // (tall + 30), d.roll(2, 3)
            low_x, low_y = x + min(east * long, 0), y + min(north * long, 0)
            shape.solid.append((low_x, low_y, z, low_x + max(abs(east) * long, 1), low_y + max(abs(north) * long, 1), z + up))
    return shape


def _seagrass(d: Dice) -> Shape:
    """Blades three centimetres wide, some bent over at the tip."""
    shape = Shape(32, skin="seagrass")
    for _ in range(d.roll(15, 20)):
        x, y, up, (east, north) = d.roll(-34, 34), d.roll(-34, 34), d.roll(12, 30), _WAYS[d.roll(0, 3)]
        shape.solid.append((x, y, -4, x + 1 + abs(north), y + 1 + abs(east), up))
        if d.roll(0, 1):
            shape.solid.append((x + min(east * 5, 0), y + min(north * 5, 0), up - 1, x + max(east * 5, 1 + abs(north)), y + max(north * 5, 1 + abs(east)), up + 1))
    return shape


def _driftwood(d: Dice) -> Shape:
    """A trunk the sea has had for a long time: no bark, its branches broken short, half in the sand. Low enough to step over."""
    shape, half = Shape(16, skin="driftwood"), d.roll(4, 5)
    x, y, far = -d.roll(20, 32), 0, d.roll(20, 36)
    foot = x
    while x < far:
        on = min(x + d.roll(9, 15), far)
        shape.solid.append((x - 1, y - half, -2, on, y + half, 2 * half - 2))
        x, y, half = on, y + d.roll(-1, 1), max(half - d.roll(0, 1), 2)
    for east, north in ((-3, 3), (-4, -2), (-2, 0)):  # what is left of its roots
        shape.solid.append((foot + east - 1, north - 2 + d.roll(-2, 2), -2, foot + 2, north + 2, d.roll(4, 9)))
    for _ in range(d.roll(1, 3)):
        at, side, long = d.roll(foot + 10, far - 6), 1 if d.roll(0, 1) else -1, d.roll(5, 10)
        shape.solid.append((at, min(side * long, 0), 1, at + 2, max(side * long, 0), 3))
    return shape


def _wrack(d: Dice) -> Shape:
    """Seaweed that the sea threw out: ragged mats on the sand, and ribbons that hang out of them."""
    shape = Shape(16, skin="kelp", leaf="wrack")
    for _ in range(d.roll(4, 6)):
        shape.leaves.append((d.roll(-9, 9), d.roll(-7, 7), d.roll(0, 1), d.roll(4, 7), 1))
    for _ in range(d.roll(4, 6)):
        x, y, long, side = d.roll(-9, 9), d.roll(-7, 7), d.roll(5, 9), d.roll(0, 1)
        shape.solid.append((x, y, -1, x + (long if side else 1), y + (1 if side else long), d.roll(1, 2)))
    return shape


def _mushrooms(d: Dice) -> Shape:
    shape = Shape(16, skin="mushroom")
    for _ in range(d.roll(3, 5)):
        x, y, up, wide = d.roll(-8, 8), d.roll(-8, 8), d.roll(4, 10), d.roll(2, 4)
        shape.solid.append((x - 1, y - 1, -3, x + 1, y + 1, up))
        shape.solid.append((x - wide - 1, y - wide - 1, up, x + wide + 1, y + wide + 1, up + 2))
        shape.solid.append((x - wide, y - wide, up + 2, x + wide, y + wide, up + 3))
    return shape


def _disc(half: int, low: int, high: int, x: int, y: int) -> list[Box]:
    """About round, out of three blocks."""
    return [(x - a, y - b, low, x + a, y + b, high) for a, b in ((half, half * 2 // 5), (half * 2 // 5, half), (half * 3 // 4, half * 3 // 4))]


def _hat(shape: Shape, d: Dice, x: int, y: int, z: int, half: int, high: int) -> None:
    """The cap of a mushroom from here up: a dome in steps, pale below, with pale warts."""
    shape.solid += _disc(half * 9 // 10, z - 1, z + 1, x, y)
    layers = max(high // 4, 3)
    for n in range(layers):
        wide = half * math.isqrt((layers * layers - n * n) * 4096 // (layers * layers)) // 64
        low = z + n * high // layers
        shape.caps += _disc(max(wide, 2), low - (high // 6 if n == 0 else 0), z + (n + 1) * high // layers, x, y)
        if n < layers - 1:
            inner = half * math.isqrt((layers * layers - (n + 1) * (n + 1)) * 4096 // (layers * layers)) // 64
            for _ in range(d.roll(2, 4)):  # they sit on a step, half sunk into the next one
                east, north = _WAYS[d.roll(0, 3)]
                size, aside = d.roll(max(half // 16, 1), max(half // 10, 1)), d.roll(-inner // 3, inner // 3)
                wx, wy, up = x + east * inner + north * aside, y + north * inner + east * aside, z + (n + 1) * high // layers
                shape.solid.append((wx - size, wy - size, up - 1, wx + size, wy + size, up + size))
    top = max(half // 8, 1)
    shape.solid.append((x - top, y - top, z + high - 1, x + top, y + top, z + high + top // 2 + 1))


def _mushroom_tree(d: Dice, stems: int) -> Shape:
    """As tall as a small tree, by itself or with a smaller one or two beside it."""
    shape = Shape(8, skin="stem")
    for n, (x, y) in enumerate([(0, 0), (d.roll(13, 17), d.roll(-7, 7)), (d.roll(-8, 4), d.roll(-18, -14))][:stems]):
        tall, half, wide = (d.roll(32, 66), d.roll(3, 4), d.roll(16, 27)) if n == 0 else (d.roll(14, 26), 2, d.roll(8, 12))
        shape.stems.append((x * STEPS_PER_M // 8, y * STEPS_PER_M // 8, (2 * half + 1) * STEPS_PER_M // 16, tall * STEPS_PER_M // 8))
        shape.solid += _disc(half + 2, -6, 3, x, y)
        z = -6
        while z < tall:
            up = d.roll(8, 13)
            shape.solid.append((x - half, y - half, z, x + half, y + half, min(z + up + 1, tall + 1)))
            z += up
            x, y = x + d.roll(-1, 1), y + d.roll(-1, 1)
        shape.solid += _disc(half + 2, tall * 2 // 3, tall * 2 // 3 + 2, x, y)  # its ring
        _hat(shape, d, x, y, tall, wide, wide * d.roll(50, 75) // 100)
    return shape


ROOM: Final = 16, 21  # eighths of a metre from the middle of a great mushroom to the inside of its wall, and to the outside
DOOR: Final = 7, 22  # half as wide, and as high


def _great_mushroom(d: Dice) -> Shape:
    """As tall as a church. Its foot is hollow, and a door leads in, along x."""
    shape, (inner, outer), (door, lintel), tall, wide = Shape(8, skin="stem"), ROOM, DOOR, d.roll(112, 150), d.roll(58, 76)
    corner, high = outer * 7 // 10, 40
    for side in (-1, 1):
        shape.solid.append((-corner, min(side * inner, side * outer), -14, corner, max(side * inner, side * outer), high))
        shape.solid.append((inner, min(side * door, side * corner), -14, outer, max(side * door, side * corner), high))
        for east in (-1, 1):  # its corners are cut, so it is nearly round
            shape.solid.append((min(east * (corner - 3), east * (inner + 2)), min(side * (corner - 3), side * (inner + 2)), -14,
                                max(east * (corner - 3), east * (inner + 2)), max(side * (corner - 3), side * (inner + 2)), high))
    shape.solid.append((-outer, -corner, -14, -inner, corner, high))
    shape.solid.append((inner, -door, lintel, outer, door, high))
    half, x, y, z = outer - 2, 0, 0, high - 2
    while z < tall:
        up = d.roll(7, 11)
        shape.solid += _disc(half, z, min(z + up + 1, tall + 1), x, y)
        z, half = z + up, max(half - 1, 11)
        x, y = x + d.roll(-1, 1), y + d.roll(-1, 1)
    shape.solid += _disc(half + 9, tall * 3 // 4, tall * 3 // 4 + 3, x, y)
    _hat(shape, d, x, y, tall, wide, wide * d.roll(48, 62) // 100)
    middle, thick = (inner + outer) // 2, (outer - inner) * STEPS_PER_M // 16
    for along in range(-corner, corner + 1, 4):
        for east, north in ((along, middle), (along, -middle), (-middle, along), (middle, along)):
            if (east, abs(north) < door) != (middle, True):
                shape.stems.append((east * STEPS_PER_M // 8, north * STEPS_PER_M // 8, thick, high * STEPS_PER_M // 8))
    return shape


def _branch(d: Dice) -> Shape:
    """Fallen wood."""
    shape, far = Shape(16), d.roll(9, 15)
    shape.solid += [(-far, -1, 0, far, 1, 2), (d.roll(-6, 0), 0, 0, d.roll(2, 4), d.roll(6, 9), 2)]
    return shape


SHAPES: Final = 8  # of every kind


@cache
def shapes(kind: str) -> tuple[Shape, ...]:
    """Every shape a kind comes in. Of the trees the last three are joined ones."""
    made: list[Shape] = []
    for n in range(SHAPES):
        d = Dice(sum(ord(letter) * 131**i for i, letter in enumerate(kind)) + n)
        stems = 1 if n < 5 else 2 if n < 7 else 3
        match kind:
            case "oak":
                shape = _tree(d, OAK, stems, "leaf")
            case "kapok":
                shape = _tree(d, KAPOK, stems, "jungle")
            case "mangrove":
                shape = _tree(d, MANGROVE, stems, "moss")
            case "acacia":
                shape = _tree(d, ACACIA, min(stems, 2), "dry")
            case "pine":
                shape = _pine(d, min(stems, 2), "needle")
            case "blossom tree":
                shape = _tree(d, OAK, stems, "blossom")
            case "autumn oak":
                shape = _tree(d, OAK, stems, "autumn")
            case "spring oak":
                shape = _tree(d, OAK, stems, "spring leaf")
            case "maple":
                shape = _tree(d, OAK, stems, "maple leaf")
            case "birch":
                shape = _tree(d, BIRCH, stems, "birch leaf", "birch bark")
            case "snowy oak":
                shape = _tree(d, OAK, stems, "snowy leaf")
            case "snowy pine":
                shape = _pine(d, min(stems, 2), "snowy needle")
            case "mushroom tree":
                shape = _mushroom_tree(d, stems)
            case "great mushroom":
                shape = _great_mushroom(d)
            case "cactus":
                shape = _cactus(d)
            case "bush":
                shape = _bush(d, "leaf")
            case "flax":
                shape = _stalks(d, "dry", 16)
            case "cotton":
                shape = _cotton(d)
            case "herb":
                shape = _stalks(d, "petal", 9)
            case "greens":
                shape = _greens(d)
            case "bramble":
                shape = _bramble(d)
            case "mushroom":
                shape = _mushrooms(d)
            case "branch":
                shape = _branch(d)
            case "stone":
                shape = _boulder(d, "stone", 3)
            case "boulder":
                shape = _boulder(d, "stone", d.roll(8, 13))
            case "diamond" | "ruby" | "sapphire" | "emerald" | "quartz" | "void":
                shape = _crystals(d, kind)
            case "coral":
                shape = _coral(d)
            case "brain coral":
                shape = _brain(d)
            case "table coral":
                shape = _table(d)
            case "fan coral":
                shape = _fan(d)
            case "tube sponge":
                shape = _sponge(d)
            case "kelp":
                shape = _kelp(d)
            case "seagrass":
                shape = _seagrass(d)
            case "driftwood":
                shape = _driftwood(d)
            case "wrack":
                shape = _wrack(d)
            case "ledge":
                shape = _crag(d, 8 + len(made) % ROCKS * 2, 3)  # each larger than the last, from two metres across to four
            case "crag":
                shape = _crag(d, 17 + len(made) % ROCKS * 3, 5)  # to seven
            case "tor":
                shape = _crag(d, 32 + len(made) % ROCKS * 4, 7)  # and to eleven
            case "crust":
                shape = _crust(d)
            case "timber":
                shape = _timber(d)
            case "rail":
                shape = _rail(d)
            case "lantern":
                shape = _lantern(d)
            case _:  # an ore, by its own name
                shape = _boulder(d, kind, d.roll(6, 9))
        made.append(shape)
    return tuple(made)
