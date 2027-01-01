"""Paints far land once for each dot of the picture, and not once for each layer of it.

What a picture costs is the paint of the land (see "What a picture costs" in how-it-is-built.md), and each dot of far land would get it about three times. So it goes in three steps:

    the spots   which place of the land lies in front, by dot: cheap, and nothing is painted yet
    the paint   each of those spots once. In low-end mode, from `MERGES_M` on, one spot is painted for four dots
    the land    is drawn as always, smooth edges and all, and takes its colour from there

Where a dot of the land finds no spot that is as far off as itself, it is painted as it used to be. So nothing is ever taken from
the picture before, and nothing smears. Land of the finest size, which is what one stands on, is always painted that way.
"""

from typing import Final

from . import gl
from .shaders import GROUND_VERTEX, PAINT_FRAGMENT, SKY_VERTEX, SPOT_FRAGMENT

MERGES_M: Final = (600.0, 1000.0)  # in low-end mode: from the first on four dots begin to merge into one, and by the second they have. Nearer is faster, and softer
NEVER: Final = (1e9, 2e9)


class Slices:
    def __init__(self, ctx: gl.Context) -> None:
        self._ctx = ctx
        self.spot = ctx.program(vertex_shader=GROUND_VERTEX, fragment_shader=SPOT_FRAGMENT)
        self.paint = ctx.program(vertex_shader=SKY_VERTEX, fragment_shader=PAINT_FRAGMENT)
        self._all = ctx.vertex_array(self.paint, [])
        self._size = (0, 0)
        self._pages: list[gl.Texture] = []
        self._targets: list[gl.Framebuffer] = []
        self.merges = NEVER

    def _make(self, size: tuple[int, int]) -> None:
        """Room for a picture of this size."""
        self.release()
        small = (size[0] + 1) // 2, (size[1] + 1) // 2
        places, looks = (self._ctx.texture(size, 4, dtype="i4") for _ in range(2))
        front = self._ctx.texture(size, 1, dtype="d4")
        fine, merged = self._ctx.texture(size, 4), self._ctx.texture(small, 4)
        for page in (fine, merged):
            page.looked_at(min_filter=gl.NEAREST, mag_filter=gl.NEAREST)
        self._pages = [places, looks, front, fine, merged]
        self._targets = [self._ctx.framebuffer([places, looks, front]), self._ctx.framebuffer([fine]), self._ctx.framebuffer([merged])]
        self._size = size

    def look(self, size: tuple[int, int]) -> None:
        """What is drawn from now on, with `spot`, says what lies in front."""
        if size != self._size:
            self._make(size)
        self._targets[0].clear(depth=1.0)

    def fill(self) -> None:
        """Paint what does."""
        for name, page in zip(("places", "looks", "front"), self._pages, strict=False):
            page.use(gl.UNITS[name])
        self._ctx.disable(gl.DEPTH_TEST | gl.CULL_FACE | gl.BLEND)
        for target, each, span in ((self._targets[1], 1, (0.0, self.merges[1] * 1.02)), (self._targets[2], 2, (self.merges[0] * 0.98, 1e9))):
            if each == 2 and self.merges == NEVER:
                continue
            target.clear()
            self.paint["each"], self.paint["span"] = each, span
            self._all.render(gl.TRIANGLES, vertices=3)
        self._pages[3].use(gl.UNITS["fine"])
        self._pages[4].use(gl.UNITS["merged"])

    def release(self) -> None:
        for target in self._targets:
            target.release()
        for page in self._pages:
            page.release()
        self._targets, self._pages, self._size = [], [], (0, 0)
