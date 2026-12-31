"""Draws glass by how much of it one looks through.

Every pane is a box, and each spot on it knows which. So the shader follows the line of sight in through one side and out through
another, and the way between is how deep the glass is there: clear through a pane, green along its edge, deep green through a block.
First the picture behind is multiplied by what gets through, then what the glass itself reflects is added. Neither depends on which
pane comes first, so nothing has to be sorted, however many stand behind each other.
"""

from typing import Final

import numpy as np
import numpy.typing as npt

from ..world.changes import Watch
from ..world.fluids import CELL
from ..world.ground import Ground
from ..world.planet import apart
from ..world.ring import STEPS_PER_M
from ..world.works import PIECES
from . import gl
from .fire import Light, shine
from .roots import Roots
from .scene import aim
from .shaders import GLASS_FRAGMENT, GLASS_VERTEX

SEEN_M: Final = 160.0
type Rows = npt.NDArray[np.float32]


def _box(low: tuple[float, ...], high: tuple[float, ...]) -> Rows:
    """Twelve triangles: place, normal, and the box they belong to."""
    rows: list[list[float]] = []
    for axis in range(3):
        a, b = (axis + 1) % 3, (axis + 2) % 3
        for sign in (-1, 1):
            order = ((0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1))
            for u, v in order if sign > 0 else order[::-1]:
                at, normal = [0.0] * 3, [0.0] * 3
                at[axis], normal[axis] = (high if sign > 0 else low)[axis], float(sign)
                at[a], at[b] = (high if u else low)[a], (high if v else low)[b]
                rows.append([*at, *normal, *low, *high])
    return np.array(rows, dtype=np.float32)


class Glass:
    def __init__(self, ctx: gl.Context, ground: Ground) -> None:
        self._ctx, self._ground, self._roots = ctx, ground, Roots(ground)
        self.program = ctx.program(vertex_shader=GLASS_VERTEX, fragment_shader=GLASS_FRAGMENT)
        self._mesh: dict[int, tuple[gl.Buffer, int]] = {}
        for kind, piece in enumerate(PIECES):
            if piece.panes:
                rows = np.concatenate([_box(tuple(part / 8 for part in pane[:3]), tuple(part / 8 for part in pane[3:])) for pane in piece.panes])
                self._mesh[kind] = ctx.buffer(rows.tobytes()), len(rows)
        self._spots: dict[int, tuple[gl.VertexArray, gl.Buffer, int, int]] = {}  # by kind: to draw, where, corners, how many
        self._was: object = None
        self._watch = Watch(ground.works.log)
        self._anchor, self._base = (0, 0), 0

    def update(self, x: int, y: int) -> None:
        now = self._watch.look(x, y, round((SEEN_M + 40) * STEPS_PER_M)), x >> 13, y >> 13
        if now == self._was:
            return
        self._was, self._anchor = now, (x, y)
        for vao, buffer, _, _ in self._spots.values():
            vao.release()
            buffer.release()
        self._spots.clear()
        near = [work for work in self._ground.works.near(x, y, round(SEEN_M * STEPS_PER_M)) if work.stands and work.kind in self._mesh]
        self._base = near[0].z if near else 0
        for kind, (mesh, corners) in self._mesh.items():
            rows = [(*(part / STEPS_PER_M for part in apart(x, y, work.x, work.y)), (work.z - n * CELL - self._base) / STEPS_PER_M, work.turn)
                    for work in near if work.kind == kind for n in range(self._roots.of(work)[1] + 1)]
            if rows:
                buffer = self._ctx.buffer(np.array(rows, dtype=np.float32).tobytes())
                vao = self._ctx.vertex_array(self.program, [(mesh, "3f 3f 3f 3f", "in_place", "in_normal", "in_low", "in_high"),
                                                            (buffer, "4f/i", "in_spot")])
                self._spots[kind] = vao, buffer, corners, len(rows)

    def draw(self, target: gl.Framebuffer, eye: tuple[int, int, int], yaw: float, pitch: float, lantern: float, lights: list[Light], now: float = 0.0) -> None:
        """After everything solid, and after the water."""
        if not self._spots:
            return
        program, ctx = self.program, self._ctx
        aim(program, target, *eye, yaw, pitch)
        shine((program,), lights, [])
        program["lantern"], program["time"] = lantern, now
        program["shift"] = tuple((a - b) / STEPS_PER_M for a, b in zip((*self._anchor, self._base), eye, strict=True))
        ctx.enable(gl.DEPTH_TEST | gl.BLEND | gl.CULL_FACE)
        ctx.depth_mask = False  # it hides nothing
        for adds, blend in ((False, (gl.ZERO, gl.SRC_COLOR)), (True, (gl.ONE, gl.ONE))):
            program["adds"], ctx.blend_func = adds, blend
            for kind, (vao, _, corners, many) in self._spots.items():
                program["icy"], program["ghostly"] = PIECES[kind].name.startswith("ice"), PIECES[kind].name.startswith("ghost")
                vao.render(gl.TRIANGLES, vertices=corners, instances=many)
        ctx.depth_mask = True
        ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        ctx.disable(gl.BLEND | gl.CULL_FACE)
