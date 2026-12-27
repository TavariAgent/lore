"""Fire as it looks: embers made of cells, and the light they throw.

Nothing here counts for anything. It is only for the eye, so it may use floats and luck, and
one day Warp. What burns is decided by the rules in world/magic.py.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from ..world.magic import ARROW_KIND, Burst
from ..world.planet import apart
from ..world.ring import STEPS_PER_M
from . import gl
from .shaders import EMBER_FRAGMENT, EMBER_VERTEX

type F64 = npt.NDArray[np.float64]
type Spot = tuple[int, int, int]  # in steps
type Light = tuple[float, float, float, float]  # metres from the camera, and strength

M: Final = STEPS_PER_M
MOST: Final = 3000  # embers at once
LIGHTS: Final = 8  # as many as the shaders take
MARKS: Final = 24
FADES: Final = 90.0  # seconds a scorch takes to grow over


@dataclass(slots=True)
class Mark:
    x: int
    y: int
    z: int
    wide: float  # metres
    made: float


class Fire:
    def __init__(self, ctx: gl.Context) -> None:
        self._ctx = ctx
        self._luck = np.random.default_rng()
        self._from: Spot = (0, 0, 0)  # what the embers' places are counted from
        self._place: F64 = np.zeros((0, 3))
        self._speed: F64 = np.zeros((0, 3))
        self._age: F64 = np.zeros(0)
        self._life: F64 = np.zeros(0)
        self._size: F64 = np.zeros(0)
        self._blue: F64 = np.zeros(0)
        self.program = ctx.program(vertex_shader=EMBER_VERTEX, fragment_shader=EMBER_FRAGMENT)
        self._spots = ctx.buffer(reserve=MOST * 24, dynamic=True)
        self._vao = ctx.vertex_array(self.program, [(self._spots, "4f 1f 1f/i", "in_spot", "in_heat", "in_blue")])
        self._flashes: list[tuple[Spot, float, float]] = []  # where, how strong, when
        self._steady: list[tuple[Spot, float]] = []  # lights for this frame only
        self.marks: list[Mark] = []

    def _metres(self, at: Spot) -> F64:
        dx, dy = apart(*self._from[:2], *at[:2])
        if not len(self._age) or math.hypot(dx, dy) > 2000 * M:  # a fresh start, near enough for floats
            self._from, dx, dy = at, 0, 0
            self._place = self._place[:0]
            self._speed, self._age, self._life = self._speed[:0], self._age[:0], self._life[:0]
            self._size, self._blue = self._size[:0], self._blue[:0]
        out: F64 = np.array([dx, dy, at[2] - self._from[2]], dtype=np.float64) / M
        return out

    def throw(self, at: Spot, count: int, spread: float, speed: float, size: float, lasts: float, rise: float = 0.0,
              blue: float = 0.0) -> None:
        """Embers from one place. `spread` and `size` in metres, `lasts` in seconds."""
        middle = self._metres(at)
        count = min(count, MOST - len(self._age))
        if count <= 0:
            return
        way = self._luck.normal(size=(count, 3))
        way /= np.linalg.norm(way, axis=1, keepdims=True)
        out = self._luck.random((count, 1))
        self._place = np.concatenate([self._place, middle + way * spread * out ** 0.5])
        self._speed = np.concatenate([self._speed, way * speed * (0.3 + 0.7 * out) + (0, 0, rise)])
        self._age = np.concatenate([self._age, np.zeros(count)])
        self._life = np.concatenate([self._life, lasts * self._luck.uniform(0.5, 1.2, count)])
        self._size = np.concatenate([self._size, size * self._luck.uniform(0.5, 1.3, count)])
        self._blue = np.concatenate([self._blue, np.full(count, blue)])

    def glow(self, at: Spot, strength: float) -> None:
        """A light for this frame."""
        self._steady.append((at, strength))

    def burst(self, burst: Burst, now: float) -> None:
        at, wide = (burst.x, burst.y, burst.z), burst.wide / M
        hue = HUES.get(burst.kind, 0.0)
        if burst.kind == ARROW_KIND:
            self.throw(at, 14, 0.05, 2.5, 0.05, 0.4, blue=3.0)
            return
        self.throw(at, 90 + burst.power // 2, wide * 0.35, wide * 3.2, 0.10 + wide * 0.045, 0.65, rise=1.0 if hue < 1 else -2.0, blue=hue)
        self.throw(at, 24, wide * 0.3, wide * 0.8, 0.22 + wide * 0.05, 1.3, rise=1.6 if hue < 1 else 0.0, blue=hue)
        if hue >= 1:  # nothing is scorched by water or leaves
            self._flashes.append((at, -(2.0 + 3.0 * burst.power / 256), now))
            return
        self._flashes.append((at, 3.5 + 5.0 * burst.power / 256, now))
        self.marks.append(Mark(*at, wide * 0.6, now))
        del self.marks[:-MARKS]

    def update(self, passed: float, now: float) -> None:
        self._age = self._age + passed
        keep = self._age < self._life
        self._place, self._speed, self._age = self._place[keep], self._speed[keep], self._age[keep]
        self._life, self._size, self._blue = self._life[keep], self._size[keep], self._blue[keep]
        self._speed = self._speed * math.exp(-3.2 * passed) + (0, 0, 2.4 * passed)  # air holds it back, heat lifts it
        self._place = self._place + self._speed * passed
        self._flashes = [each for each in self._flashes if now - each[2] < 0.5]
        self.marks = [mark for mark in self.marks if now - mark.made < FADES]

    def lights(self, eye: Spot, now: float) -> list[Light]:
        """The strongest there are, for this frame. Asking uses up the steady ones."""
        every = [(at, strength * (1 - (now - when) / 0.5) ** 2) for at, strength, when in self._flashes if now - when < 0.5]
        every += self._steady
        self._steady = []
        found = [(*_from_eye(eye, at), strength) for at, strength in every]
        found.sort(key=lambda each: (abs(each[3]) % 100) / (1 + math.hypot(*each[:3])), reverse=True)
        return found[:LIGHTS]

    def scorches(self, eye: Spot, now: float) -> list[Light]:
        """Where the ground is burnt: from the camera, how wide, less as it grows over."""
        return [(*_from_eye(eye, (mark.x, mark.y, mark.z)), mark.wide * (1 - (now - mark.made) / FADES) ** 0.5)
                for mark in self.marks if now - mark.made < FADES]

    def draw(self, eye: Spot) -> None:
        """The caller has aimed the program's camera."""
        count = len(self._age)
        if not count:
            return
        part = self._age / self._life
        offset = np.array(_from_eye(eye, self._from))
        rows = np.column_stack([self._place + offset, self._size * (1 - part * 0.6), 1 - part, self._blue])
        self._spots.write(rows.astype(np.float32).tobytes())
        self._vao.render(gl.TRIANGLES, vertices=36, instances=count)


def _from_eye(eye: Spot, at: Spot) -> tuple[float, float, float]:
    dx, dy = apart(*eye[:2], *at[:2])
    return dx / M, dy / M, (at[2] - eye[2]) / M


HUES: Final = {6: 1.0, 7: 2.0, 41: 1.0, 43: 1.0}  # what flies from the tide staff and the moss staff
CANOPY: Final[list[tuple[float, float, float]]] = [(0.0, 0.0, 0.0)]  # where the trees' shade lies this frame: see woods.py


def shine(programs: Sequence[gl.Program], lights: list[Light], marks: list[Light]) -> None:
    """Tell the shaders what is burning, and what has burnt."""
    for program in programs:
        if "canopy_at" in program:
            program["canopy_at"] = CANOPY[0]
        for name, held, most in (("fires", lights, LIGHTS), ("scorches", marks, MARKS)):
            if name in program:
                rows = np.zeros((most, 4), dtype=np.float32)
                if held:
                    rows[: len(held)] = held[:most]
                program[name] = rows.tobytes()
