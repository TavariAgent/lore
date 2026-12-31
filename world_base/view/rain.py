"""Rain, snow and what is worse, falling round the eye.

There are a few thousand drops in a box that goes with the eye, and each falls through the same place in the world again and again, a little
hash of the moment telling it where. The graphics card moves them. All it has to be told is how high the roof is over each patch of two metres,
since nothing falls through one.
"""

from typing import Final

import numpy as np

from ..world.changes import Watch
from ..world.ground import Ground
from ..world.ring import STEPS_PER_M as M
from ..world.weather import Sky
from . import gl
from .scene import aim
from .shaders import RAIN_FRAGMENT, RAIN_VERTEX

SIDE: Final = 16  # patches
PATCH: Final = 2 * M
MOST: Final = 12000  # drops in the hardest rain
MOST_FLAKES: Final = 9000
MOST_SPLASHES: Final = 700
_NEW: Final = 48  # patches looked at in one picture


class Rain:
    def __init__(self, ctx: gl.Context, ground: Ground) -> None:
        self._ctx, self._ground = ctx, ground
        self.program = ctx.program(vertex_shader=RAIN_VERTEX, fragment_shader=RAIN_FRAGMENT)
        self._vao = ctx.vertex_array(self.program, [])
        self._roofs = ctx.texture((SIDE, SIDE), 1, dtype="f4")
        self._known: dict[tuple[int, int], int] = {}
        self._watch = Watch(ground.log)
        self._turn = 0
        self._drift, self._when = (0.0, 0.0), 0.0

    def _roof(self, i: int, j: int) -> int:
        """How high the last thing is that a drop on this patch falls onto."""
        ground = self._ground
        x, y = i * PATCH + PATCH // 2, j * PATCH + PATCH // 2
        top = ground.top(x, y)
        if ground.works.all and ground.works.near(x, y, 4 * M):
            for up in range(24, 0, -1):
                if ground.works.at(x, y, top + up * M // 2, solid=True) is not None:
                    return top + up * M // 2
        return top

    def draw(self, target: gl.Framebuffer, eye: tuple[int, int, int], yaw: float, pitch: float, time: float, sky: Sky, snows: bool,
             wind: tuple[float, float], hue: tuple[float, float, float]) -> None:
        if sky.falls < 4 or eye[2] > 4000 * M:
            return
        if (turn := self._watch.look(eye[0], eye[1], 2 * SIDE * PATCH)) != self._turn or len(self._known) > 4000:
            self._turn = turn
            self._known.clear()
        passed, self._when = min(max(time - self._when, 0.0), 0.1), time
        part = 0.5 if snows else 0.8
        self._drift = (self._drift[0] + wind[0] * part * passed) % 32.0, (self._drift[1] + wind[1] * part * passed) % 32.0
        x, y, z = eye
        low_i, low_j = (x - SIDE * PATCH // 2) // PATCH, (y - SIDE * PATCH // 2) // PATCH
        page, new = np.full((SIDE, SIDE), 1e6, dtype=np.float32), 0
        for off in sorted(range(SIDE * SIDE), key=lambda n: abs(n % SIDE - SIDE // 2) + abs(n // SIDE - SIDE // 2)):
            i, j = low_i + off % SIDE, low_j + off // SIDE
            roof = self._known.get((i, j))
            if roof is None:
                if new >= _NEW:
                    continue
                new += 1
                roof = self._known[i, j] = self._roof(i, j)
            page[off // SIDE, off % SIDE] = (roof - z) / M
        self._roofs.write(page.tobytes())
        self._roofs.use(1)
        program = self.program
        aim(program, target, *eye, yaw, pitch)
        for name, value in (("roofs_at", ((low_i * PATCH - x) / M, (low_j * PATCH - y) / M)), ("time", time % 3600.0), ("snows", snows),
                            ("afloat", tuple(at % (3600 * 32 * M) / M % 32.0 for at in (x, y, z))), ("wind", wind), ("drift", self._drift), ("hue", hue), ("sick", sky.toxic / 256),
                            ("height", float(target.height))):
            if name in program:
                program[name] = value
        self._ctx.enable(gl.DEPTH_TEST | gl.BLEND)
        self._ctx.disable(gl.CULL_FACE)
        self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        self._ctx.depth_mask = False
        program["splash"] = False
        self._vao.render(gl.TRIANGLES, vertices=6, instances=(MOST_FLAKES if snows else MOST) * sky.falls // 256)
        if not snows:
            program["splash"] = True
            self._vao.render(gl.TRIANGLES, vertices=6, instances=MOST_SPLASHES * sky.falls // 256)
        self._ctx.depth_mask = True
        self._ctx.disable(gl.BLEND)
