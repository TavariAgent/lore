"""Pixel effects: flat pictures that stand in the world and face whoever looks.

They come from the kit. Without it, asking for one does nothing.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np

from ..world.planet import apart
from ..world.ring import STEPS_PER_M
from . import gl
from .kit import SHEETS, Kit
from .shaders import SPRITE_FRAGMENT, SPRITE_VERTEX

SIDE: Final = 64  # pixels: every picture fits
MOST: Final = 256

type Spot = tuple[int, int, int]


@dataclass(slots=True)
class Shown:
    sheet: str
    at: Spot
    tall: float  # metres
    began: float
    spin: float = 0.0  # radians on the screen
    lit: float = 1.0
    speed: float = 1.0
    stand: bool = False  # its foot is at the place, not its middle


class Sprites:
    def __init__(self, ctx: gl.Context, kit: Kit) -> None:
        self._ctx = ctx
        self._first: dict[str, tuple[int, int, float]] = {}  # layer, pictures, how many a second
        layers: list[bytes] = []
        self._fits: dict[str, float] = {}
        for name in SHEETS:
            frames, rate = kit.sheet(name)
            if not frames:
                continue
            self._first[name] = len(layers), len(frames), rate
            self._fits[name] = SIDE / max(frames[0].size)
            for frame in frames:
                page = np.zeros((SIDE, SIDE, 4), dtype=np.uint8)
                picture = np.array(frame)
                x, y = (SIDE - picture.shape[1]) // 2, SIDE - picture.shape[0]  # feet on the lower edge
                page[y:, x : x + picture.shape[1]] = picture
                layers.append(page[::-1].tobytes())
        self.showing: list[Shown] = []
        self.program = ctx.program(vertex_shader=SPRITE_VERTEX, fragment_shader=SPRITE_FRAGMENT)
        self._texture = ctx.texture_array((SIDE, SIDE, max(len(layers), 1)), 4, b"".join(layers) or bytes(SIDE * SIDE * 4))
        self._texture.looked_at(min_filter=gl.NEAREST, mag_filter=gl.NEAREST)
        self._spots = ctx.buffer(reserve=MOST * 32, dynamic=True)
        self._vao = ctx.vertex_array(self.program, [(self._spots, "4f 4f/i", "in_spot", "in_look")])

    def show(self, sheet: str, at: Spot, tall: float, now: float, spin: float = 0.0, lit: float = 1.0, speed: float = 1.0,
             stand: bool = False) -> None:
        if sheet in self._first and len(self.showing) < MOST:
            self.showing.append(Shown(sheet, at, tall, now, spin, lit, speed, stand))

    def draw(self, eye: Spot, now: float) -> None:
        """The caller has aimed the program's camera."""
        rows: list[tuple[float, ...]] = []
        going: list[Shown] = []
        for each in self.showing:
            first, count, rate = self._first[each.sheet]
            frame = max(int((now - each.began) * rate * each.speed), 0)
            if frame >= count:
                continue
            going.append(each)
            dx, dy = apart(*eye[:2], *each.at[:2])
            tall = each.tall * self._fits[each.sheet]
            up = (each.at[2] - eye[2]) / STEPS_PER_M + (tall / 2 if each.stand else 0.0)
            rows.append((dx / STEPS_PER_M, dy / STEPS_PER_M, up, tall, first + frame, each.spin, each.lit, 0.0))
        self.showing = going
        if rows:
            self._texture.use(0)
            self._spots.write(np.array(rows, dtype=np.float32).tobytes())
            self._vao.render(gl.TRIANGLES, vertices=6, instances=len(rows))
