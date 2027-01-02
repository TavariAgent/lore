"""Blades of grass, each a few small cells one on top of the other.

All that is worked out here is which patches of 2 m have any, how lush, and how the ground lies under them. The graphics card makes up the blades of
a patch out of its own number, bends them in the wind and out of the way of whoever walks there, and leaves most of them out farther off,
where the ones that stay are wider for it.
"""

import math
import time as clock
from typing import Final

import numpy as np
import numpy.typing as npt

from ..world.cells import CHUNK_BITS
from ..world.terrain import DRY
from ..world.grass import BITS, PATCH
from ..world.ground import Ground
from ..world.planet import home
from ..world.ring import STEPS_PER_M as M
from ..world.seasons import AUTUMN
from . import gl
from .fire import Light, shine
from .scene import aim
from .shaders import GRASS_FRAGMENT, GRASS_VERTEX

FAR: Final = 22  # patches each way
BLADE: Final = 24  # corners of one: four cells, each a face
# Up to so many patches away, a patch has so many blades, and each is so many times as wide.
_BANDS: Final = ((5.0, 84, 1.0), (11.0, 40, 1.45), (FAR + 0.0, 16, 2.3))
_STRAW: Final = 100  # how humid autumn grass looks, of 255: it is half straw
_NEW: Final = 90  # patches asked about in one picture
_LONGEST: Final = 0.005  # and seconds. Where nobody has been, each may have to look at the land first
_COLUMN: Final = CHUNK_BITS - BITS
_ROUND: Final = 6  # patches each way that something new may change: the largest pieces and holes, and a little more


class Grass:
    def __init__(self, ctx: gl.Context, ground: Ground) -> None:
        self._ctx, self._ground = ctx, ground
        self.program = ctx.program(vertex_shader=GRASS_VERTEX, fragment_shader=GRASS_FRAGMENT)
        self._rows = ctx.buffer(reserve=(2 * FAR + 1) ** 2 * 36, dynamic=True)
        self._vao = ctx.vertex_array(self.program, [(self._rows, "2f 4f 3f/i", "in_corner", "in_high", "in_look")])
        self._known: dict[tuple[int, int], tuple[int, ...]] = {}
        self._doubt: set[tuple[int, int]] = set()  # and which of those have to be asked again
        self._deeds = self._digs = 0  # as far as we have looked at what changed
        self._round = sorted(((a, b) for a in range(-FAR, FAR + 1) for b in range(-FAR, FAR + 1) if math.hypot(a, b) <= FAR), key=lambda at: math.hypot(*at))
        self._lay: npt.NDArray[np.int64] = np.zeros((0, 9), dtype=np.int64)
        self._at: tuple[int, int, int] = (0, 0, -1)

    def _ask(self, i: int, j: int) -> tuple[int, ...]:
        ground = self._ground
        x, y = i << BITS, j << BITS
        turned = home(x + M, y + M)
        # Patches are named by the grain of the face they lie on, and beyond an edge of it there are none to see until one is there.
        much = ground.grass(i, j) if turned[2] == 0 else 0
        if not much:
            return 0, 0, 0, 0, 0, 0, 0
        humid = ground.climate(x + M, y + M)[0]
        a, b, c, d = (ground.height(x + p * (PATCH - 1), y + q * (PATCH - 1)) for p, q in ((0, 0), (1, 0), (0, 1), (1, 1)))
        which, share = ground.season(x + M, y + M)
        if which == AUTUMN:
            humid -= max(humid - _STRAW, 0) * share >> 8
        return a, b, c, d, much, humid, ground.turf(i, j)

    def _hear(self) -> None:
        """What has changed since the last picture? Only the patches round it are asked again, and until then each stays as it was: nothing flickers."""
        ground = self._ground
        deeds, digs = ground.changes, ground.field.digs
        if (deeds, digs) == (self._deeds, self._digs):
            return
        done, dug = ground.log.since(self._deeds), ground.field.log.since(self._digs)
        self._deeds, self._digs = deeds, digs
        if done is None or dug is None:
            doubted = set(self._known)
        else:
            doubted = {at for i, j in {(x >> BITS, y >> BITS) for x, y in (*done, *dug)}
                       for a in range(-_ROUND, _ROUND + 1) for b in range(-_ROUND, _ROUND + 1) if (at := (i + a, j + b)) in self._known}
        if doubted:
            self._doubt |= doubted
            self._at = (0, 0, -1)

    def draw(self, target: gl.Framebuffer, eye: tuple[int, int, int], feet: tuple[float, float, float], yaw: float, pitch: float, time: float,
             wind: tuple[float, float], lantern: float, lights: list[Light], thin: bool = False) -> None:
        """`thin` is for slower graphics cards: half as many."""
        x, y, z = eye
        self._hear()
        if len(self._known) > 12_000:
            self._known = {at: known for at, known in self._known.items() if max(abs(at[0] - (x >> BITS)), abs(at[1] - (y >> BITS))) <= 2 * FAR}
            self._doubt &= self._known.keys()
        mid_i, mid_j = x >> BITS, y >> BITS
        high = z - self._ground.height(x, y)
        if high > 90 * M or high < -4 * M:
            return
        if self._at != (mid_i, mid_j, 1):
            new, until = 0, clock.perf_counter() + _LONGEST
            found: list[tuple[int, ...]] = []
            sure: dict[tuple[int, int], bool] = {}  # by column: whether its caves are known. Where they are not, grass comes a little later
            for a, b in self._round:
                at = mid_i + a, mid_j + b
                known = self._known.get(at)
                if known is None or at in self._doubt:
                    if new < _NEW and clock.perf_counter() > until:
                        new = _NEW  # the rest in the next one
                    if new < _NEW:
                        column = at[0] >> _COLUMN, at[1] >> _COLUMN
                        if column not in sure:
                            sure[column] = self._ground.known(at[0] << BITS, at[1] << BITS)
                        if sure[column]:
                            new += 1
                            known = self._known[at] = self._ask(*at)
                            self._doubt.discard(at)
                if known and known[4]:
                    found.append((*at, *known))
            self._lay = np.array(found, dtype=np.int64).reshape(-1, 9)
            self._at = mid_i, mid_j, int(new < _NEW and all(sure.values()))
        lay = self._lay
        if not len(lay):
            return
        east, north = ((lay[:, 0] << BITS) - x) / M, ((lay[:, 1] << BITS) - y) / M
        far = np.hypot(east + 1, north + 1)
        ahead = (east + 1) * math.sin(yaw) + (north + 1) * math.cos(yaw)
        seen = (ahead > -3) | (far < 4) if abs(pitch) < 0.9 else np.ones(len(lay), dtype=np.bool_)
        dry = np.clip((lay[:, 7] * 65536 // 255 - DRY) / 9000.0, 0, 1)
        rows = np.column_stack([east, north, (lay[:, 2:6] - z) / M, lay[:, 6] / 255, 1 - dry, lay[:, 8]]).astype(np.float32)
        program = self.program
        aim(program, target, *eye, yaw, pitch)
        shine((program,), lights, [])
        for name, value in (("lantern", lantern), ("time", time), ("wind", wind), ("feet", feet), ("reach", FAR * PATCH / M),
                            ("afloat", ((x >> BITS) % 512, (y >> BITS) % 512, (x & PATCH - 1) / M, (y & PATCH - 1) / M))):
            if name in program:
                program[name] = value
        self._ctx.enable(gl.DEPTH_TEST)
        self._ctx.disable(gl.CULL_FACE | gl.BLEND)
        near = 0.0
        for reach, blades, wide in _BANDS:
            part = rows[seen & (far >= near) & (far < reach * PATCH / M)]
            near = reach * PATCH / M
            if len(part):
                self._rows.write(part.tobytes())
                program["wide"] = wide
                self._vao.render(gl.TRIANGLES, vertices=(blades // 2 if thin else blades) * BLADE, instances=len(part))
