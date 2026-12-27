"""The water in a pool. Only a surface for now: water that runs is still to come."""

import math


from ..world.planet import apart
from ..world.pools import PoolSeen
from ..world.ring import STEPS_PER_M
from . import gl
from .shaders import POOL_FRAGMENT, POOL_VERTEX

AROUND = 48  # sides


class Water:
    def __init__(self, ctx: gl.Context) -> None:
        self.program = ctx.program(vertex_shader=POOL_VERTEX, fragment_shader=POOL_FRAGMENT)
        self._vao = ctx.vertex_array(self.program, [])

    def draw(self, eye: tuple[int, int, int], pools: list[tuple[PoolSeen, tuple[float, float]]],
             time: float) -> None:
        """Each pool, and how much sky and sun reaches it. The caller has aimed the camera and set blending."""
        far = [(math.hypot(*apart(*eye[:2], *pool[:2])), pool, light) for pool, light in pools]
        for _, (x, y, z, wide, part, _, molten), light in sorted(far, reverse=True):
            dx, dy = apart(*eye[:2], x, y)
            self.program["spot"] = dx / STEPS_PER_M, dy / STEPS_PER_M, (z - eye[2]) / STEPS_PER_M, wide / STEPS_PER_M
            self.program["part"] = part / 256
            self.program["time"] = time
            self.program["magma"] = bool(molten)
            self.program["light"] = light
            self._vao.render(gl.TRIANGLES, vertices=AROUND * 3)
