"""Draws what hangs in the air: the clouds that fluids give off, a metre to a cell, and the fog over lakes.

A cloud comes from the server as whole numbers, twice a second, and is drawn on its way from one to the next. Fog is nobody's doing. It lies
wherever water is warmer than the air of the moment, which everyone works out alike (world/air.py), so nothing has to be sent.
"""

import math
from dataclasses import dataclass
from functools import partial
from typing import Final

import numpy as np
import numpy.typing as npt

from ..world.air import DEGREE, holds, mean, warmth
from ..world.clouds import ACROSS, DAMP, TALL, Mist, opened
from ..world.fog import TILE, standing
from ..world.ground import Ground
from ..world.planet import apart, home
from ..world.ring import QUAD_BITS, STEPS_PER_M as M
from ..world.runner import Runner, SisterRunner
from . import gl
from .fire import Light, shine
from .scene import aim
from .shaders import MIST_FRAGMENT, MIST_VERTEX

type Spot = tuple[int, int, int]
type Dense = npt.NDArray[np.float32]

MOST: Final = 6000  # puffs in one picture
TAKES_S: Final = 0.5  # from one word of the server to the next
FOG_FAR: Final = 27  # quads each way from the eye
_SHOWS: Final = 300.0  # vapour in a cell at which one hardly sees through it any more


@dataclass(slots=True)
class _Cloud:
    at: Spot
    gas: int
    was: Dense
    now: Dense
    since: float


def _dense(cells: bytes) -> Dense:
    out = np.zeros((ACROSS, ACROSS, TALL), dtype=np.float32)
    at, thick = opened(cells)
    out[at[:, 0], at[:, 1], at[:, 2]] = thick
    return out


def _noise(i: npt.NDArray[np.float64], j: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """Smooth lumps, 0 to 1."""
    a, b = np.floor(i).astype(np.int64), np.floor(j).astype(np.int64)
    u, v = i - a, j - b
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)

    def luck(p: npt.NDArray[np.int64], q: npt.NDArray[np.int64]) -> npt.NDArray[np.float64]:
        mixed = (p * 374761393 + q * 668265263) & 0xFFFFFFFF
        mixed = (mixed ^ mixed >> 13) * 1274126177 & 0xFFFFFFFF
        out: npt.NDArray[np.float64] = ((mixed ^ mixed >> 16) & 0xFFFF) / 65535
        return out
    low, high = luck(a, b) * (1 - u) + luck(a + 1, b) * u, luck(a, b + 1) * (1 - u) + luck(a + 1, b + 1) * u
    return low * (1 - v) + high * v


def fogged(seed: int, clime: int, x: int, y: int, z: int, beat: int) -> float:
    """How thick the fog over a lake is, 0 to 1. The water is as warm as the place usually is, but never ice."""
    air = warmth(seed, clime, x, y, z, beat)
    over = (max(mean(clime, z), 3 * DEGREE) - air) / DEGREE
    return min(max((over - 1.5) / 5.0, 0.0), 1.0) * min(max(16 / holds(air), 0.25), 1.0)


_DRY: Final = np.zeros((0, 3))  # nothing known yet


class Mists:
    def __init__(self, ctx: gl.Context, ground: Ground) -> None:
        self._ctx, self._ground = ctx, ground
        self.program = ctx.program(vertex_shader=MIST_VERTEX, fragment_shader=MIST_FRAGMENT)
        self._puffs = ctx.buffer(reserve=MOST * 28, dynamic=True)
        self._vao = ctx.vertex_array(self.program, [(self._puffs, "4f 3f/i", "in_spot", "in_look")])
        self.clouds: dict[int, _Cloud] = {}
        self._water: dict[tuple[int, int], npt.NDArray[np.float64]] = {}  # by square: every quad that is under water
        self._asked: set[tuple[int, int]] = set()
        self._jobs: Runner[tuple[tuple[int, int], npt.NDArray[np.float64]]] = SisterRunner("fog")

    def hear(self, mist: Mist, now: float) -> None:
        old = self.clouds.get(mist.number)
        if not mist.cells and old is None:
            return
        was = self._between(old, now) if old else np.zeros((ACROSS, ACROSS, TALL), dtype=np.float32)
        at = (mist.x, mist.y, mist.z) if mist.cells or old is None else old.at
        self.clouds[mist.number] = _Cloud(at, mist.gas, was, _dense(mist.cells), now)

    @staticmethod
    def _between(cloud: _Cloud, now: float) -> Dense:
        part = min(max((now - cloud.since) / TAKES_S, 0.0), 1.0)
        return (cloud.was + (cloud.now - cloud.was) * np.float32(part)).astype(np.float32, copy=False)

    def _clouds(self, eye: Spot, now: float) -> list[npt.NDArray[np.float64]]:
        rows: list[npt.NDArray[np.float64]] = []
        for number, cloud in list(self.clouds.items()):
            if now - cloud.since > TAKES_S and not cloud.now.any():
                del self.clouds[number]
                continue
            dense = self._between(cloud, now)
            dx, dy = apart(*eye[:2], *cloud.at[:2])
            corner = np.array((dx / M, dy / M, (cloud.at[2] - eye[2]) / M))
            seen = dense > 6
            core = dense > _SHOWS * 2
            deep = core.copy()  # what is thick all round cannot be seen, unless one stands in it
            for axis in range(3):
                deep &= np.roll(core, 1, axis) & np.roll(core, -1, axis)
            axes: list[npt.NDArray[np.float64]] = [np.arange(size, dtype=np.float64) + 0.5 + corner[axis] for axis, size in enumerate((ACROSS, ACROSS, TALL))]
            i, j, k = axes
            deep &= i[:, None, None] ** 2 + j[None, :, None] ** 2 + k[None, None, :] ** 2 > 36
            cells = np.argwhere(seen & ~deep)
            if not len(cells):
                continue
            place = cells + 0.5 + corner
            solid = 1 - np.exp(-dense[tuple(cells.T)] / _SHOWS)
            # Light comes from above and gets lost on its way down, so a big cloud has a dark belly.
            hides = np.minimum(dense, _SHOWS * 2)
            over = hides[:, :, ::-1].cumsum(axis=2)[:, :, ::-1] - hides
            lit = 0.42 + 0.58 * np.exp(-over[tuple(cells.T)] / (_SHOWS * 7))
            if cloud.gas == DAMP:  # told apart by its sign: see the shader
                solid, lit = solid * 0.45, -lit
            rows.append(np.column_stack([place, np.full(len(cells), 2.3), solid, (cells * (13, 57, 91)).sum(axis=1) % 97, lit]))
        return rows

    @property
    def settled(self) -> bool:
        return not self._asked

    def _fog(self, eye: Spot, now: float, beat: int, least: float) -> npt.NDArray[np.float64] | None:
        """Low over the water round here, in lumps that drift."""
        x, y, _ = home(eye[0], eye[1])
        i, j = x >> QUAD_BITS, y >> QUAD_BITS
        for name, level in self._jobs.drain():
            self._asked.discard(name)
            self._water[name] = level
        thick = max(fogged(self._ground.seed, self._ground.clime(x, y), x, y, max(eye[2], 0), beat), least)
        if thick <= 0.02:
            return None
        found: list[npt.NDArray[np.float64]] = []
        for a in range(i - FOG_FAR >> TILE, (i + FOG_FAR >> TILE) + 1):
            for b in range(j - FOG_FAR >> TILE, (j + FOG_FAR >> TILE) + 1):
                known = self._water.get((a, b), _DRY)
                if len(known):
                    found.append(known)
                elif known is _DRY and (a, b) not in self._asked and len(self._asked) < 4 and home(a << TILE + QUAD_BITS, b << TILE + QUAD_BITS)[2] == 0:
                    self._asked.add((a, b))
                    self._jobs.submit(partial(standing, self._ground.seed, a, b))
        if len(self._water) > 600:
            self._water.clear()
        if not found:
            return None
        at = np.concatenate(found)
        level = at[:, 2] / M - eye[2] / M
        far = np.hypot(at[:, 0] - i, at[:, 1] - j)
        near = (far < FOG_FAR) & (level > -60)
        at, level, far = at[near], level[near], far[near]
        drift = now * 0.06
        lumps = _noise(at[:, 0] / 6 + drift, at[:, 1] / 6 - drift * 0.6) * 0.75 + _noise(at[:, 0] / 2.6 - drift, at[:, 1] / 2.6) * 0.25
        solid = np.clip((lumps - 0.62 + 0.55 * thick) * 2.2, 0, 1) * 0.5 * min(1.0, 0.35 + thick)
        solid *= np.clip((FOG_FAR - far) / 6, 0, 1)
        shown = solid > 0.02
        at, solid = at[shown], solid[shown]
        seeds = (at[:, 0] * 13 + at[:, 1] * 57) % 97
        own = (np.sin(seeds * 12.9898) * 43758.5453) % 1.0  # out of line, each by its own bit
        quad = 1 << QUAD_BITS
        east = (at[:, 0] * quad - x) / M + (0.5 + own) * quad / M
        north = (at[:, 1] * quad - y) / M + (0.5 + own * 7 % 1.0) * quad / M
        rows: npt.NDArray[np.float64] = np.column_stack(
            [east, north, level[shown] + 1.0 + lumps[shown], np.full(len(at), 10.0), solid, seeds, np.ones(len(at))])
        return rows

    def draw(self, target: gl.Framebuffer, eye: Spot, yaw: float, pitch: float, now: float, beat: int, lantern: float, lights: list[Light], least: float = 0.0) -> None:
        """`least` is how thick the fog is at the very least, wherever there is water."""
        rows = self._clouds(eye, now)
        fog = self._fog(eye, now, beat, least)
        if fog is not None and len(fog):
            rows.append(fog)
        if not rows:
            return
        puffs = np.concatenate(rows)
        # Only what is before the eye, the farthest first, since one shows through another.
        ahead = puffs[:, 0] * math.sin(yaw) * math.cos(pitch) + puffs[:, 1] * math.cos(yaw) * math.cos(pitch) + puffs[:, 2] * math.sin(pitch)
        puffs = puffs[(ahead > -puffs[:, 3])]
        puffs = puffs[np.argsort(-(puffs[:, :3] ** 2).sum(axis=1), kind="stable")[-MOST:]]
        if not len(puffs):
            return
        self._puffs.write(puffs.astype(np.float32).tobytes())
        program = self.program
        aim(program, target, *eye, yaw, pitch)
        shine((program,), lights, [])
        program["canopy_at"] = 0.0, 0.0, 0.0
        program["lantern"], program["time"] = lantern, now % 3600.0
        self._ctx.enable(gl.DEPTH_TEST | gl.BLEND)
        self._ctx.disable(gl.CULL_FACE)
        self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        self._ctx.depth_mask = False
        self._vao.render(gl.TRIANGLES, vertices=6, instances=len(puffs))
        self._ctx.depth_mask = True
        self._ctx.disable(gl.BLEND)
