"""Draws the rock of cliffs: see world/bluffs.py for what it is made of.

Squares of four sizes, the smallest close by. A larger one stays until all four that take its place are there, so nothing blinks.
It is painted as the land is, by the same shader, so one cannot tell where the one ends and the other begins.
"""

import math
from collections.abc import Callable
from functools import partial
from typing import Final, NamedTuple, Protocol

import numpy as np
import numpy.typing as npt

from ..world.bluffs import NOTHING, SIZES, STANDS, TAKEN, WIDE_BITS, Crust, Square, crust
from ..world.plants import CELL_BITS as PATCH_BITS
from ..world.ring import FACE_QUADS, I64, QUAD_BITS, STEPS_PER_M
from ..world.runner import Runner, SisterRunner
from . import gl

REACHES: Final = (7.0, 26.0, 105.0, 258.0)  # metres: nearer than this, squares of that size
HIGH_M: Final = 400.0  # from up there nobody sees any of it
_AT_ONCE: Final = 10
_LOOKS: Final = 12  # in one frame so many squares look up what they are made of, or a step would show
_TAKES: Final = 2  # and so many go to the card
_STEP: Final = 2 * STEPS_PER_M  # one has to go so far before the sizes are chosen anew

type Told = tuple[I64, I64, I64]  # what each patch of 8 m is, where ore sits, and what juts out: see `build`


class Grown(Protocol):
    """What knows the cliffs: see woods.py. Asked from which patch on, and for how many each way. None if some of that is not known yet."""

    as_of: int  # counts up whenever any of it may have changed

    def stamp(self, across: int, along: int, many: int) -> tuple[int, ...] | None: ...  # another one whenever just this may have changed
    def patches(self, across: int, along: int, many: int) -> Told | None: ...


class _Made(NamedTuple):
    told: bytes  # of what it was made
    crust: Crust | None
    parts: tuple[gl.Buffer, gl.Buffer, gl.VertexArray, gl.VertexArray] | None
    middle: tuple[float, float, float]  # metres, from its corner and the sea
    reach: float


class Bluffs:
    def __init__(self, ctx: gl.Context, seed: int, paint: gl.Program, spot: gl.Program) -> None:
        self._ctx, self._seed, self._paint, self._spot = ctx, seed, paint, spot
        self._jobs: Runner[tuple[int, Crust]] = SisterRunner("bluffs")
        self._made: dict[Square, _Made] = {}
        self._told: dict[Square, tuple[tuple[int, ...], bytes, Told]] = {}  # what each is to be made of, and as of when
        self._looks = 0
        self._asked: dict[int, tuple[Square, bytes]] = {}
        self._come: list[tuple[int, Crust]] = []  # made, but not taken in yet
        self._number = 0
        self._at: tuple[int, int] | None = None
        self._as_of, self._far = -1, False
        self._wanted: dict[Square, float] = {}
        self.shown: list[Square] = []
        self.changed = False  # since somebody last looked at what is in sight

    @property
    def settled(self) -> bool:
        return not self._asked and not self._wanted

    def update(self, x: int, y: int, grown: Grown, far: bool = False) -> None:
        """`far`: nobody up here sees any of it."""
        new = False
        self._come += self._jobs.drain()
        for number, made in self._come[:_TAKES]:
            if number in self._asked:
                square, told = self._asked.pop(number)
                self._take_in(square, told, made)
                new = True
        del self._come[:_TAKES]
        if not new and not self._wanted and far == self._far and self._at and grown.as_of == self._as_of and max(abs(x - self._at[0]), abs(y - self._at[1])) < _STEP:
            return
        self._at, self._as_of, self._far, self._wanted, self._looks = (x, y), grown.as_of, far, {}, 0
        shown: list[Square] = []
        bits, reach = WIDE_BITS[-1], int(REACHES[-1] * STEPS_PER_M)
        for i in range(x - reach >> bits, (x + reach >> bits) + 1) if not far else ():
            for j in range(y - reach >> bits, (y + reach >> bits) + 1):
                if self._away((SIZES - 1, i, j)) < REACHES[-1]:
                    self._pick((SIZES - 1, i, j), grown, shown)
        for square in [each for each in self._made if far or self._is_behind(each)]:
            self._let_go(square)
            self._told.pop(square, None)
        shown = [square for square in shown if square in self._made and self._made[square].parts]
        if shown != self.shown or new:
            self.shown, self.changed = shown, True
        for square in sorted(self._wanted, key=self._wanted.__getitem__)[: max(_AT_ONCE - len(self._asked), 0)]:
            self._ask(square)
        busy = {square for square, _ in self._asked.values()}
        self._wanted = {square: away for square, away in self._wanted.items() if square not in busy}

    def _away(self, square: Square) -> float:
        assert self._at
        (size, i, j), (x, y) = square, self._at
        wide = 1 << WIDE_BITS[size]
        east, north = i * wide, j * wide
        east = east - x if x < east else max(x - east - wide, 0)
        north = north - y if y < north else max(y - north - wide, 0)
        return math.sqrt(east * east + north * north) / STEPS_PER_M

    def _is_behind(self, square: Square) -> bool:
        """Is it of no more use? A small one is asked for when the larger one it is part of is near, so that is what counts here too, or it would be made and let go for ever."""
        size, i, j = square
        return self._away((size + 1, i >> 1, j >> 1) if size < SIZES - 1 else square) > REACHES[size] * 1.3 + 8

    def _pick(self, square: Square, grown: Grown, out: list[Square]) -> bool:
        """Put into `out` what stands for this square, and say whether that is all of it."""
        size, i, j = square
        four = [(size - 1, 2 * i + a, 2 * j + b) for a in (0, 1) for b in (0, 1)]
        if size and self._away(square) < REACHES[size - 1]:
            inner: list[Square] = []
            whole = [self._pick(each, grown, inner) for each in four if self._away(each) < REACHES[size]]
            if not all(whole) and square in self._made:
                out.append(square)
                return True
            out += inner
            return all(whole)
        if self._is_ready(square, grown) or square in self._made:
            out.append(square)
            return True
        if size and all(each in self._made for each in four):  # one has gone away from it: the small ones do until it is there
            out += four
            return True
        return False

    def _is_ready(self, square: Square, grown: Grown) -> bool:
        """Does it stand as it should? If not, it is wanted."""
        known = self._told.get(square)
        shift = WIDE_BITS[square[0]] - PATCH_BITS
        where = (square[1] << shift) - 1, (square[2] << shift) - 1, (1 << shift) + 2
        stamp = grown.stamp(*where)
        if stamp is None:  # what grows there is not known yet
            self._wanted[square] = 1e9
            return False
        if known is None or known[0] != stamp:
            self._looks += 1
            found = grown.patches(*where) if self._looks <= _LOOKS else None
            if found is None:
                self._wanted[square] = 1e9
                return False
            known = self._told[square] = stamp, b"|".join(each.tobytes() for each in found), found
        made = self._made.get(square)
        if made and made.told == known[1]:
            return True
        if not (known[2][0] == STANDS).any() and not len(known[2][2]):
            self._take_in(square, known[1], None)
            return True
        if (square, known[1]) not in self._asked.values():
            self._wanted[square] = self._away(square)
        return False

    def _ask(self, square: Square) -> None:
        known = self._told.get(square)
        if known is not None and self._wanted[square] < 1e9:
            self._number += 1
            self._asked[self._number] = square, known[1]
            self._jobs.submit(partial(crust, self._seed, square, *known[2], self._number))

    def _take_in(self, square: Square, told: bytes, made: Crust | None) -> None:
        self._let_go(square)
        if made is None or not len(made.faces):
            self._made[square] = _Made(told, None, None, (0.0, 0.0, 0.0), 0.0)
            return
        corners, faces = self._ctx.buffer(made.corners.tobytes()), self._ctx.index(made.faces.astype(np.uint32).tobytes())
        names = "in_position", "in_above", "in_climate", "in_look"
        one, other = (self._ctx.vertex_array(program, [(corners, "3f 1f 1f 1f", *names)], index_buffer=faces) for program in (self._paint, self._spot))
        low, high = made.corners[:, :3].min(axis=0), made.corners[:, :3].max(axis=0)
        middle = (low + high) / 2
        self._made[square] = _Made(told, made, (corners, faces, one, other), (float(middle[0]), float(middle[1]), float(middle[2]) + made.base / STEPS_PER_M), float(np.linalg.norm(high - low)) / 2)

    def _let_go(self, square: Square) -> None:
        had = self._made.pop(square, None)
        if had and had.parts:
            for part in reversed(had.parts):
                part.release()

    def balls(self, x: int, y: int, z: int) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
        """Of each that is shown the middle, in metres from here, and how far it reaches."""
        made = [self._made[square] for square in self.shown]
        corner = np.array([[(at << WIDE_BITS[square[0]]) - here for at, here in zip(square[1:], (x, y), strict=True)] + [-z] for square in self.shown], dtype=np.float64) / STEPS_PER_M
        return corner.reshape(-1, 3) + np.array([each.middle for each in made]).reshape(-1, 3), np.array([each.reach for each in made])

    def draw(self, eye: tuple[int, int, int], seen: npt.NDArray[np.bool_], spots: bool) -> None:
        """Those of `shown` that are in sight, to be painted, or only as what lies in front."""
        program = self._spot if spots else self._paint
        x, y, z = eye
        for square, here in zip(self.shown, seen.tolist(), strict=True):
            made = self._made[square]
            if not here or not made.parts or not made.crust:
                continue
            bits = WIDE_BITS[square[0]]
            program["corner"] = ((square[1] << bits) - x) / STEPS_PER_M, ((square[2] << bits) - y) / STEPS_PER_M, (made.crust.base - z) / STEPS_PER_M
            program["base"] = made.crust.base / STEPS_PER_M
            program["first"] = (square[1] << bits - QUAD_BITS) % (2 * FACE_QUADS), square[2] << bits - QUAD_BITS
            (made.parts[3] if spots else made.parts[2]).render(gl.TRIANGLES)

    def release(self) -> None:
        for square in list(self._made):
            self._let_go(square)


def closed(patches: I64, corner: tuple[int, int], is_open: Callable[[int, int], bool]) -> I64:
    """The same, but what runs out over the edge of a cliff is not to run over a hole, nor into somebody's yard."""
    beside = np.zeros_like(patches, dtype=np.bool_)
    stands = np.pad(patches == STANDS, 1)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            beside |= stands[1 + i : stands.shape[0] - 1 + i, 1 + j : stands.shape[1] - 1 + j]
    quad, half = 1 << QUAD_BITS, 1 << QUAD_BITS - 1
    out = patches.copy()
    for i, j in np.argwhere(beside & (patches == NOTHING)).tolist():
        x, y = corner[0] + i << PATCH_BITS, corner[1] + j << PATCH_BITS
        if any(is_open(x + half + a * quad, y + half + b * quad) for a in (0, 1) for b in (0, 1)):
            out[i, j] = TAKEN
    return out
