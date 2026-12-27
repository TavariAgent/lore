"""Draws fluid as its cells say: tops that slope from cell to cell, and sides where it ends."""

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from ..world.flow import MAGMA
from ..world.fluids import DEEP, WIDE, Wet, opened
from ..world.planet import apart
from ..world.ring import STEPS_PER_M
from . import gl
from .shaders import FLOOD_FRAGMENT, FLOOD_VERTEX

type Rows = npt.NDArray[np.float32]
CELL_M: Final = 0.5
_ROUND: Final = ((0, 0), (1, 0), (1, 1), (0, 1))
_SIDES: Final = (((1, 0), (1, 0), (1, 1)), ((-1, 0), (0, 1), (0, 0)), ((0, 1), (1, 1), (0, 1)), ((0, -1), (0, 0), (1, 0)))  # next cell, two corners


def surface(at: npt.NDArray[np.int64], mass: npt.NDArray[np.int32], kind: npt.NDArray[np.uint8], glow: npt.NDArray[np.uint8]) -> Rows:
    """Triangles, as place in metres from the basin's first cell, kind, how deep it is there, and how hot."""
    full = np.zeros((WIDE + 2, WIDE + 2, DEEP + 2), dtype=np.float32)
    what = np.zeros(full.shape, dtype=np.uint8)
    i, j, k = at[:, 0] + 1, at[:, 1] + 1, at[:, 2] + 1
    full[i, j, k], what[i, j, k] = mass / 256, kind
    covered = what[i, j, k + 1] == kind
    level = np.where(covered, 1.0, full[i, j, k]).astype(np.float32)
    full[i, j, k] = level
    corners = np.zeros((len(at), 4), dtype=np.float32)
    for n, (a, b) in enumerate(_ROUND):  # a corner stands as high as the cells round it do on average
        total, many = np.zeros(len(at), dtype=np.float32), np.zeros(len(at), dtype=np.float32)
        for p in (a - 1, a):
            for q in (b - 1, b):
                same = what[i + p, j + q, k] == kind
                total += np.where(same, full[i + p, j + q, k], 0)
                many += same
        corners[:, n] = np.where(covered, 1.0, total / np.maximum(many, 1))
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
    nought = np.zeros(len(at), dtype=np.float32)
    for (di, dj), one, two in _SIDES:
        open_ = what[i + di, j + dj, k] == 0
        high_one, high_two = corners[:, _ROUND.index(one)], corners[:, _ROUND.index(two)]
        quad(open_, [(*one, nought), (*two, nought), (*two, high_two), (*one, high_one)])
    return np.concatenate(out) if out else np.zeros((0, 6), dtype=np.float32)


@dataclass(slots=True)
class _Drawn:
    wet: Wet
    buffer: gl.Buffer
    vao: gl.VertexArray
    many: int
    hot: list[tuple[tuple[int, int, int], float]]  # a few places where magma shines, and how bright
    magma: set[tuple[int, int, int]]  # and every cell of it, by its place in the world


class Flood:
    def __init__(self, ctx: gl.Context) -> None:
        self._ctx = ctx
        self.program = ctx.program(vertex_shader=FLOOD_VERTEX, fragment_shader=FLOOD_FRAGMENT)
        self.drawn: dict[int, _Drawn] = {}

    def hear(self, wet: Wet) -> None:
        old = self.drawn.pop(wet.number, None)
        if old:
            old.vao.release()
            old.buffer.release()
        if not wet.cells:
            return
        at, mass, kind, glow = opened(wet.cells)
        rows = surface(at, mass, kind, glow)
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
