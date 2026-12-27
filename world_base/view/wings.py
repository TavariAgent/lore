"""Spirit wings, on whoever has them open: see leaps.py for what they do.

A wing is a sheet of points along an arm and back from it, bent in the vertex shader: it opens, it beats, and its tips trail behind. The feathers are not
geometry. The fragment shader draws them on the sheet, each with a quill, a rounded end, and light running down it. It is only light, added to what is behind,
so nothing has to be sorted.
"""

import math
from dataclasses import dataclass
from typing import Final


from . import gl
from .shaders import WING_FRAGMENT, WING_VERTEX

OPENS: Final = 0.35  # seconds
SPAN, CHORD = 26, 6  # quads along a wing, and back from its arm, as the shader has them


@dataclass(slots=True)
class _Pair:
    """One player's."""

    open: float = 0.0
    beat: float = -9.0  # when they last beat
    rise: float = 0.0
    z: float = 0.0
    now: float = -9.0
    spread: bool = False
    place: tuple[float, float, float] = (0.0, 0.0, 0.0)
    heading: float = 0.0
    strong: float = 1.0
    within: bool = False


class Wings:
    def __init__(self, ctx: gl.Context) -> None:
        self._ctx = ctx
        self.program = ctx.program(vertex_shader=WING_VERTEX, fragment_shader=WING_FRAGMENT)
        self._vao = ctx.vertex_array(self.program, [])
        self._pairs: dict[int, _Pair] = {}

    def see(self, number: int, spread: bool, place: tuple[float, float, float], height: float, heading: float, now: float, strong: float = 1.0, within: bool = False) -> bool:
        """Say where somebody is this frame, `height` in metres above the sea, and whether theirs are spread. True if they beat just now, which one sees by how they rise."""
        if not spread and number not in self._pairs:
            return False
        pair = self._pairs.setdefault(number, _Pair(z=height, now=now))
        passed = min(max(now - pair.now, 1e-3), 0.1)
        rise = pair.rise + ((height - pair.z) / passed - pair.rise) * min(passed * 25, 1.0)
        beats = spread and rise > 1.5 and pair.rise <= 1.5 and now - pair.beat > 0.2
        if beats:
            pair.beat = now
        pair.open = min(max(pair.open + (passed if spread else -passed * 1.4) / OPENS, 0.0), 1.0)
        pair.rise, pair.z, pair.now, pair.spread, pair.place, pair.heading, pair.strong, pair.within = rise, height, now, spread, place, heading, strong, within
        if not spread and not pair.open:
            del self._pairs[number]
        return beats

    def draw(self, now: float) -> None:
        """After everything solid. The caller has aimed the camera."""
        self._pairs = {number: pair for number, pair in self._pairs.items() if now - pair.now < 0.5}
        if not self._pairs:
            return
        program, ctx = self.program, self._ctx
        ctx.enable(gl.DEPTH_TEST | gl.BLEND)
        ctx.disable(gl.CULL_FACE)
        ctx.blend_func = gl.ONE, gl.ONE
        ctx.depth_mask = False
        program["time"] = now % 3600.0
        for pair in self._pairs.values():
            since = (now - pair.beat) / 0.55
            program["beat"] = math.sin(min(since, 1.0) * math.tau) * (1 - min(since, 1.0) * 0.5) if since < 1 else 0.0
            program["place"], program["heading"] = pair.place, pair.heading
            program["open"], program["strong"], program["within"] = pair.open, pair.strong, float(pair.within)
            self._vao.render(gl.TRIANGLES, vertices=SPAN * CHORD * 12)
        ctx.depth_mask = True
        ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        ctx.disable(gl.BLEND)
