"""What hangs in the air: clouds of whole numbers, in cells of a metre.

A cloud is given off by a fluid and belongs to the place where that happened. Every quarter of a second it rises, spreads, and thins as the
air takes it up. How much the air takes depends on how warm it is, so the same boiling pot is a wisp over a desert and a fog bank in the snow. It
stops at walls and gathers under roofs.

Every cell has two numbers: its *density*, how much is in it, and its *strength*, how hard that pushes at whoever stands in it. For steam the
strength is its heat above what skin can bear, so it scalds over the pot and is only fog a few metres on. What the two do to a body is in needs.py.
Another gas is another row in `GASES`, and whoever let it out is as much in it as anyone.
"""

import zlib
from dataclasses import dataclass, field
from typing import Final

import numpy as np
import numpy.typing as npt

from .air import DEGREE, holds
from .ring import STEPS_PER_M

type Thick = npt.NDArray[np.int32]
type Solid = npt.NDArray[np.bool_]
type Push = npt.NDArray[np.int64]

ACROSS, TALL = 32, 32  # metres
EVERY: Final = 2  # beats between two steps
THIN: Final = 6  # less than this is nothing
SKIN: Final = 45 * DEGREE  # hotter than this, and it hurts


@dataclass(frozen=True, slots=True)
class Gas:
    name: str
    rises: int  # of 256, how much of a cell goes up each step. Below nothing it sinks
    spreads: int  # one part in so many of the difference goes to the thinner of two
    keeps: int  # percent. How much longer than steam it hangs about before the air has it
    kind: int = 0  # what it does: heat, something toxic, or healing. See `EMISSIONS` in needs.py
    fades: int = 0  # one part in so many of its strength goes with each step, or none
    burns: int = 0  # joules in one of it, if fire sets it off: see damp.py


STEAM, BALM, DAMP = range(3)
GASES: Final[list[Gas]] = [Gas("steam", 110, 6, 100, 0, 5), Gas("balm", -8, 8, 160, 2), Gas("bad air", -20, 7, 60, 1, burns=450)]


@dataclass(frozen=True, slots=True)
class Mist:
    """A cloud as it is sent. Nothing in it: it is gone."""

    number: int
    x: int  # the corner of its first cell, in steps
    y: int
    z: int
    gas: int
    cells: bytes


@dataclass(slots=True)
class Cloud:
    number: int
    x: int  # the corner of its first cell, in steps
    y: int
    z: int
    gas: int = STEAM
    warm: int = 0  # the air round it
    thick: Thick = field(default_factory=lambda: np.zeros((ACROSS, ACROSS, TALL), np.int32))
    push: Push = field(default_factory=lambda: np.zeros((ACROSS, ACROSS, TALL), np.int64))  # strength times density, so that it mixes
    solid: Solid = field(default_factory=lambda: np.zeros((ACROSS, ACROSS, TALL), np.bool_))
    version: int = 1
    still: bool = False  # it neither moves nor thins, for as long as something keeps it there

    def step(self) -> bool:
        """A quarter of a second. Says whether there is anything left."""
        if self.still:
            return True
        here = np.argwhere(self.thick > 0)
        if not len(here):
            return False
        low, high = np.maximum(here.min(axis=0) - 1, 0), np.minimum(here.max(axis=0) + 2, self.thick.shape)
        box = tuple(slice(int(a), int(b)) for a, b in zip(low, high, strict=True))
        thick, push, open_ = self.thick[box], self.push[box], ~self.solid[box]
        kind = GASES[self.gas]

        def move(one: tuple[slice, ...], two: tuple[slice, ...], goes: npt.NDArray[np.int32]) -> None:
            """So much from one side to the other, or if it is less than nothing, back. What it can do goes along."""
            took = np.where(goes > 0, push[one] * goes // np.maximum(thick[one], 1), push[two] * goes // np.maximum(thick[two], 1))
            push[one] -= took
            push[two] += took
            thick[one] -= goes
            thick[two] += goes
        up = np.where(open_[:, :, 1:] & open_[:, :, :-1], (thick[:, :, :-1] if kind.rises > 0 else thick[:, :, 1:]) * abs(kind.rises) >> 8, 0)
        move((slice(None), slice(None), slice(None, -1)), (slice(None), slice(None), slice(1, None)), up if kind.rises > 0 else -up)
        for axis in range(3):
            one: list[slice] = [slice(None)] * 3
            two: list[slice] = [slice(None)] * 3
            one[axis], two[axis] = slice(None, -1), slice(1, None)
            p, q = tuple(one), tuple(two)
            differ = thick[p] - thick[q]
            goes = np.where(open_[p] & open_[q], np.sign(differ) * (np.abs(differ) // kind.spreads), 0)
            move(p, q, goes)
        # Every face of a cloud that meets air loses to it, and what is thick loses from its rim inward: so it frays, and does not fade.
        before = np.maximum(thick, 1)
        thick -= np.minimum(thick, max(holds(self.warm) * 100 // kind.keeps, 1) + (thick >> 7))
        thick[thick < THIN] = 0
        push[:] = push * thick // before
        if kind.fades:
            push -= push // kind.fades
        self.thick[:, :, -1] = 0
        self.version += 1
        return True

    def give(self, cells: npt.NDArray[np.int64], much: npt.NDArray[np.int64], strength: npt.NDArray[np.int64] | int = 0) -> None:
        """Let so much out into these cells, and this strong."""
        cells = np.minimum(np.maximum(cells, 0), np.array(self.thick.shape) - 1)
        much = np.minimum(much, 1 << 24)
        np.add.at(self.thick, tuple(cells.T), much.astype(np.int32))
        np.add.at(self.push, tuple(cells.T), much * strength)

    def at(self, x: int, y: int, z: int) -> int:
        """How thick it is at a place."""
        return self.strong(x, y, z)[0]

    def take(self, x: int, y: int, z: int) -> int:
        """All that hangs at a place, which is then gone from there."""
        much = self.at(x, y, z)
        if much:
            at = (x - self.x) // STEPS_PER_M, (y - self.y) // STEPS_PER_M, (z - self.z) // STEPS_PER_M
            self.thick[at] = self.push[at] = 0
            self.version += 1
        return much

    def strong(self, x: int, y: int, z: int) -> tuple[int, int]:
        """How thick, and how strong."""
        i, j, k = (x - self.x) // STEPS_PER_M, (y - self.y) // STEPS_PER_M, (z - self.z) // STEPS_PER_M
        inside = 0 <= i < ACROSS and 0 <= j < ACROSS and 0 <= k < TALL
        if not inside:
            return 0, 0
        thick = int(self.thick[i, j, k])
        return thick, int(self.push[i, j, k]) // max(thick, 1)

    def sent(self) -> Mist:
        flat = self.thick.ravel()
        at = np.flatnonzero(flat)
        thin = np.minimum(np.sqrt(flat[at]) * 3, 255).astype(np.uint8)
        body = zlib.compress(at.astype("<u2").tobytes() + thin.tobytes(), 1) if len(at) else b""
        return Mist(self.number, self.x, self.y, self.z, self.gas, body)


def opened(cells: bytes) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int32]]:
    """Cells as x, y and z in the cloud, and how thick each is."""
    raw = zlib.decompressobj().decompress(cells, ACROSS * ACROSS * TALL * 3) if cells else b""
    many = len(raw) // 3
    at = np.frombuffer(raw, "<u2", many).astype(np.int64) % (ACROSS * ACROSS * TALL)
    thin = np.frombuffer(raw, np.uint8, many, many * 2).astype(np.int32)
    return np.column_stack([at // (ACROSS * TALL), at // TALL % ACROSS, at % TALL]), thin * thin // 9
