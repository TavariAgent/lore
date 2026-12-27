"""What a counter raises round a body: a bubble for the wand, a ring of beads for the beads. Both are the same
ball of cells, and only differ in which of them there are. Nothing here decides anything."""

import math
from typing import Final

import numpy as np

from ..world.combat import CASTERS, EMBER_STAFF, MOSS_STAFF, TIDE_STAFF, WAND
from . import gl
from .shaders import WARD_FRAGMENT, WARD_VERTEX

ACROSS: Final = 9  # cells along each side of a face. The planet is made the same way
WIDE: Final = 1.75  # metres from its middle to its edge

HUES: Final = {WAND: (0.32, 0.85, 0.96), EMBER_STAFF: (1.0, 0.48, 0.14), TIDE_STAFF: (0.20, 0.50, 1.0), MOSS_STAFF: (0.42, 0.85, 0.28)}


def _ball() -> bytes:
    """Six faces of cells pushed out onto a ball: for each corner where it is, and where its cell's middle is."""
    corners = ((0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1))
    rows: list[tuple[float, ...]] = []
    for face in range(6):
        axis, side = face // 2, 1.0 if face % 2 else -1.0
        for i in range(ACROSS):
            for j in range(ACROSS):
                def out(u: float, v: float, axis: int = axis, side: float = side, i: int = i, j: int = j) -> list[float]:
                    # The tangent keeps the cells near enough the same size.
                    a, b = (math.tan(((at / ACROSS) * 2 - 1) * math.pi / 4) for at in (i + u, j + v))
                    way = [0.0, 0.0, 0.0]
                    way[axis], way[(axis + 1) % 3], way[(axis + 2) % 3] = side, a, b
                    long = math.sqrt(sum(part * part for part in way))
                    return [part / long for part in way]

                middle = out(0.5, 0.5)
                rows += [(*out(*corner), *middle, *corner) for corner in corners]
    return np.array(rows, dtype=np.float32).tobytes()


class Ward:
    def __init__(self, ctx: gl.Context) -> None:
        self._ctx = ctx
        self.program = ctx.program(vertex_shader=WARD_VERTEX, fragment_shader=WARD_FRAGMENT)
        self._vao = ctx.vertex_array(self.program, [(ctx.buffer(_ball()), "3f 3f 2f", "in_way", "in_middle", "in_corner")])

    def draw(self, held: int, middle: tuple[float, float, float], up: float, met: float, time: float) -> None:
        """`up` is how much of it stands, and `met` how lately it turned something back, both 0 to 1. The caller has
        aimed the camera."""
        if up <= 0 and met <= 0:
            return
        program = self.program
        program["middle"], program["wide"] = middle, WIDE * (1 + 0.5 * (1 - met) if met > 0 else 0.9 + 0.1 * up)
        program["up"], program["met"], program["time"] = max(up, met), met, time
        program["ring"], program["tint"] = held not in CASTERS, HUES.get(held, HUES[WAND])
        self._ctx.enable(gl.DEPTH_TEST | gl.BLEND)
        self._ctx.disable(gl.CULL_FACE)
        self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE
        self._ctx.depth_mask = False  # it hides nothing
        self._vao.render(gl.TRIANGLES)
        self._ctx.depth_mask = True
        self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        self._ctx.disable(gl.BLEND)
