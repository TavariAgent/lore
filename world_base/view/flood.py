"""Draws fluid as its cells say: tops that slope from cell to cell, and sides where it ends.

Its cells are level steps, and the land is not. So whatever lies on the ground is drawn down to the ground, and the thinner it is, the more its top lies along it."""

from dataclasses import dataclass, field
from typing import Final

import numpy as np
import numpy.typing as npt

from ..world.flow import MAGMA
from ..world.fluids import CELL, DEEP, WIDE, Wet, opened
from ..world.ground import Ground
from ..world.planet import apart
from ..world.ring import STEPS_PER_M
from . import gl
from .shaders import FLOOD_FRAGMENT, FLOOD_VERTEX

type Rows = npt.NDArray[np.float32]
CELL_M: Final = 0.5
_NONE: Final = -1 << 60
_ROUND: Final = ((0, 0), (1, 0), (1, 1), (0, 1))
_SIDES: Final = (((1, 0), (1, 0), (1, 1)), ((-1, 0), (0, 1), (0, 0)), ((0, 1), (1, 1), (0, 1)), ((0, -1), (0, 0), (1, 0)))  # next cell, two corners


_LOW: Final = 1.5  # cells that the ground may lie under and over the foot of what stands on it
_HIGH: Final = 1.0
_SKIN: Final = 0.06  # and this much of it always shows


def lowest(at: npt.NDArray[np.int64]) -> npt.NDArray[np.bool_]:
    """Which have no other right below them."""
    names = (at[:, 0] * WIDE + at[:, 1]) * DEEP + at[:, 2]
    out: npt.NDArray[np.bool_] = (at[:, 2] == 0) | ~np.isin(names - 1, names)
    return out


def surface(at: npt.NDArray[np.int64], mass: npt.NDArray[np.int32], kind: npt.NDArray[np.uint8], glow: npt.NDArray[np.uint8],
            bed: npt.NDArray[np.float32] | None = None) -> Rows:
    """Triangles, as place in metres from the basin's first cell, kind, how deep it is there, and how hot.
    `bed` is how high the ground lies at the four corners of each, in cells, for those with none below them."""
    full = np.zeros((WIDE + 2, WIDE + 2, DEEP + 2), dtype=np.float32)
    what = np.zeros(full.shape, dtype=np.uint8)
    i, j, k = at[:, 0] + 1, at[:, 1] + 1, at[:, 2] + 1
    full[i, j, k], what[i, j, k] = mass / 256, kind
    covered = what[i, j, k + 1] == kind
    level = np.where(covered, 1.0, full[i, j, k]).astype(np.float32)
    foot = at[:, 2].astype(np.float32)
    bed = np.repeat(foot[:, None], 4, 1) if bed is None else bed
    lies = lowest(at) & (np.abs(bed.mean(1) - foot) < 0.8)  # on the ground, and not on a floor or in the air
    under = np.where(lies[:, None], np.clip(bed, foot[:, None] - _LOW, foot[:, None] + _HIGH), foot[:, None])
    own = np.where(covered, 1.0, level)[:, None] + foot[:, None]
    own = own + (under - foot[:, None]) * np.where(lies & ~covered, 1 - level, 0)[:, None]
    own = np.where((lies & ~covered)[:, None], np.maximum(own, under + _SKIN), own)  # it never sinks into the slope
    which_ = np.full(full.shape, -1, dtype=np.int64)
    which_[i, j, k] = np.arange(len(at))

    def beside(p: int, q: int) -> npt.NDArray[np.int64]:
        """The one in that column that this one runs into: at its own height, or on a slope one step up or down. -1 for none."""
        found = which_[i + p, j + q, k]
        found = np.where((found >= 0) & (kind[found] == kind), found, -1)
        for step in (-1, 1):
            next_ = which_[i + p, j + q, k + step]
            fits = (found < 0) & (what[i + p, j + q, k] == 0) & (next_ >= 0) & lies & lies[next_] & ~covered & ~covered[next_] & (kind[next_] == kind)
            found = np.where(fits, next_, found)
        return found
    corners = np.zeros((len(at), 4), dtype=np.float32)
    for n, (a, b) in enumerate(_ROUND):  # a corner stands as high as the cells round it do on average
        total, many = np.zeros(len(at), dtype=np.float32), np.zeros(len(at), dtype=np.float32)
        for p in (a - 1, a):
            for q in (b - 1, b):
                other = beside(p, q)
                total += np.where(other >= 0, own[other, _ROUND.index((a - p, b - q))], 0)
                many += other >= 0
        high = total / np.maximum(many, 1)
        thin = np.where(lies, under[:, n] + _SKIN + (high - under[:, n] - _SKIN) * many / 4, high)  # on the ground it runs out toward its edge
        corners[:, n] = np.where(covered, 1.0, thin - foot)
    under = np.minimum(under - foot[:, None] - np.where(lies, _SKIN, 0)[:, None], corners).astype(np.float32)
    out: list[Rows] = []

    def quad(which: npt.NDArray[np.bool_], points: list[tuple[float, float, npt.NDArray[np.float32]]]) -> None:
        if not which.any():
            return
        rows = np.zeros((int(which.sum()), 6, 6), dtype=np.float32)
        for n, m in enumerate((0, 1, 2, 0, 2, 3)):
            a, b, high = points[m]
            rows[:, n, 0] = (at[which, 0] + a - 0.5) * CELL_M
            rows[:, n, 1] = (at[which, 1] + b - 0.5) * CELL_M
            rows[:, n, 2] = (at[which, 2] + high[which]) * CELL_M
            rows[:, n, 3], rows[:, n, 4], rows[:, n, 5] = kind[which], level[which], glow[which] / 15
        out.append(rows.reshape(-1, 6))
    quad(~covered, [(a, b, corners[:, n]) for n, (a, b) in enumerate(_ROUND)])
    for (di, dj), one, two in _SIDES:
        open_ = (what[i + di, j + dj, k] == 0) & (beside(di, dj) < 0)
        first, second = _ROUND.index(one), _ROUND.index(two)
        quad(open_, [(*one, under[:, first]), (*two, under[:, second]), (*two, corners[:, second]), (*one, corners[:, first])])
    return np.concatenate(out) if out else np.zeros((0, 6), dtype=np.float32)


@dataclass(slots=True)
class _Drawn:
    wet: Wet
    buffer: gl.Buffer
    vao: gl.VertexArray
    many: int
    hot: list[tuple[tuple[int, int, int], float]]  # a few places where magma shines, and how bright
    magma: set[tuple[int, int, int]]  # and every cell of it, by its place in the world


@dataclass(slots=True)
class _Bed:
    """The ground at the corners of a basin's cells, as far as somebody has asked: how high its simple surface is, and where it is dug."""

    high: npt.NDArray[np.int64] = field(default_factory=lambda: np.full((WIDE + 1, WIDE + 1), _NONE, dtype=np.int64))
    asked: npt.NDArray[np.bool_] = field(default_factory=lambda: np.zeros((WIDE + 1, WIDE + 1), dtype=np.bool_))
    dug: npt.NDArray[np.bool_] = field(default_factory=lambda: np.zeros((WIDE + 1, WIDE + 1), dtype=np.bool_))
    seen: tuple[int, bool] = (-1, False)


class Flood:
    def __init__(self, ctx: gl.Context, ground: Ground) -> None:
        self._ctx, self._ground = ctx, ground
        self._beds: dict[int, _Bed] = {}  # by basin
        self.program = ctx.program(vertex_shader=FLOOD_VERTEX, fragment_shader=FLOOD_FRAGMENT)
        self.drawn: dict[int, _Drawn] = {}

    def hear(self, wet: Wet) -> None:
        old = self.drawn.pop(wet.number, None)
        if old:
            old.vao.release()
            old.buffer.release()
        if not wet.cells:
            self._beds.pop(wet.number, None)
            return
        at, mass, kind, glow = opened(wet.cells)
        rows = surface(at, mass, kind, glow, self._bed(wet, at))
        if not len(rows):
            return
        buffer = self._ctx.buffer(rows.tobytes())
        burns = (kind == MAGMA) & (glow > 1)
        magma, bright = at[burns], ((0.35 + 0.65 * glow[burns] / 15) ** 4 * 0.9).tolist()  # with the fourth power of its heat
        half = STEPS_PER_M // 2
        every = max(len(magma) // 4, 1)
        hot = [((wet.x + i * half, wet.y + j * half, wet.z + (k + 1) * half), shines)
               for (i, j, k), shines in zip(magma[::every][:4].tolist(), bright[::every][:4], strict=True)]
        self.drawn[wet.number] = _Drawn(wet, buffer, self._ctx.vertex_array(self.program, [(buffer, "3f 1f 2f", "in_place", "in_kind", "in_deep")]),
                                        len(rows), hot, {(wet.x // half + i, wet.y // half + j, wet.z // half + k)
                                                         for i, j, k in at[kind == MAGMA].tolist()})

    def _bed(self, wet: Wet, at: npt.NDArray[np.int64]) -> npt.NDArray[np.float32]:
        """How high the ground lies under the corners of every cell that has none below it, in cells over the basin's floor."""
        ground, low = self._ground, at[lowest(at)]
        bed = _Bed() if (old := self._beds.get(wet.number)) is None else old
        self._beds[wet.number] = bed
        middle, half = WIDE * CELL // 2, CELL // 2
        whole = ground.known(wet.x + middle, wet.y + middle, middle + CELL)
        if bed.seen != (seen := (ground.changes, whole)):  # somebody has dug since, or more is known of the caves
            bed.seen = seen
            bed.asked[:] = False
        spots = low[:, None, :2] + np.array(_ROUND, dtype=np.int64)
        fresh = spots[~bed.asked[spots[..., 0], spots[..., 1]]]
        for i, j in np.unique(fresh, axis=0).tolist():
            x, y = wet.x + i * CELL - half, wet.y + j * CELL - half
            if bed.high[i, j] == _NONE:
                bed.high[i, j] = ground.height(x, y)
            bed.dug[i, j], bed.asked[i, j] = whole and ground.broken(x, y), True
        high = bed.high[spots[..., 0], spots[..., 1]]
        for n, corner in np.argwhere(bed.dug[spots[..., 0], spots[..., 1]]).tolist():
            i, j = spots[n, corner].tolist()
            high[n, corner] = ground.soil(wet.x + i * CELL - half, wet.y + j * CELL - half, wet.z + int(low[n, 2]) * CELL, True)
        out = np.repeat(at[:, 2:].astype(np.float32), 4, 1)
        out[lowest(at)] = (high - wet.z) / CELL
        return out

    def magma_at(self, x: int, y: int, z: int) -> bool:
        """Is there any at this spot?"""
        half = STEPS_PER_M // 2
        cell = (x + half // 2) // half, (y + half // 2) // half, z // half
        return any(cell in each.magma for each in self.drawn.values())

    def draw(self, eye: tuple[int, int, int], time: float, light: tuple[float, float]) -> None:
        """The caller has aimed the camera and set the lights."""
        self.program["time"], self.program["light"] = time, light
        self._ctx.disable(gl.CULL_FACE)
        for each in self.drawn.values():
            dx, dy = apart(*eye[:2], each.wet.x, each.wet.y)
            self.program["shift"] = dx / STEPS_PER_M, dy / STEPS_PER_M, (each.wet.z - eye[2]) / STEPS_PER_M
            each.vao.render(gl.TRIANGLES)
