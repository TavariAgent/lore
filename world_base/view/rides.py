"""Draws what carries people, see world/rides.py: boats, and engines with carriages behind them on rails of light."""

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Final

import numpy as np

from ..world.figures import CLOTH, EMPTY, HORN, LEATHER, METAL, PALE, Box, Figure, Part
from ..world.ground import Ground
from ..world.planet import apart, home
from ..world.rides import IN_BLIMP, IN_BOAT, ON_ENGINE
from ..world.ring import STEPS_PER_M as M
from . import gl
from .bodies import Turn, standing
from .cast import Cast
from .scene import aim
from .shaders import LINE_FRAGMENT, LINE_VERTEX

CARRIAGES: Final = 2
_BEHIND_M: Final = 5.6  # from the middle of one to the middle of the next
_PIECE: Final = 3 * M // 4
_AHEAD: Final = 18  # pieces of rail that lie ready before an engine
_SHOWN: Final = 110  # and all that show at once, a few of them fading
_GAUGE: Final = 0.95  # metres from the middle to a rail
_UNDER: Final = 0.68
type Spot = tuple[int, int, int]

_WOODS: Final = ((0.42, 0.29, 0.18), (1.0, 0.86, 0.50), (0.30, 0.20, 0.13), (0.1, 0.1, 0.1), (0.24, 0.31, 0.44), (0.50, 0.35, 0.21), (0.66, 0.50, 0.30),
                 (0.78, 0.58, 0.28))
SKIN: Final = 0
_OAR: Final = Part("oar_left", (-6, 0, 4), (Box(-17, 0, 3, -5, 1, 4, HORN), Box(-21, 0, 2, -16, 1, 5, LEATHER)), "hull")
BOAT: Final = Figure(128, (
    Part("hull", (0, 0, 0), (
        Box(-5, -12, -2, 5, 11, 0, SKIN), Box(-6, -13, -1, -5, 11, 4, LEATHER), Box(5, -13, -1, 6, 11, 4, LEATHER), Box(-6, -14, -1, 6, -12, 5, LEATHER),
        Box(-5, 11, -1, 5, 13, 4, LEATHER), Box(-3, 13, 0, 3, 15, 5, LEATHER), Box(-1, 15, 1, 1, 17, 7, HORN), Box(-5, -6, 1, 5, -4, 2, HORN))),
    _OAR, _OAR.mirrored("oar_right")), _WOODS)
ENGINE: Final = Figure(128, (
    Part("frame", (0, 0, 0), (
        Box(-8, -18, -3, 8, 18, 0, HORN), Box(-9, -15, -5, -7, 15, -3, METAL), Box(7, -15, -5, 9, 15, -3, METAL),
        Box(-5, 6, 0, 5, 17, 8, METAL), Box(-6, 9, 1, 6, 10, 9, HORN), Box(-6, 14, 1, 6, 15, 9, HORN), Box(-2, 11, 8, 2, 13, 11, HORN),
        Box(-8, -18, 0, -7, 5, 7, CLOTH), Box(7, -18, 0, 8, 5, 7, CLOTH), Box(-8, -18, 0, 8, -17, 7, CLOTH), Box(-8, -18, 7, -7, 5, 8, HORN),
        Box(7, -18, 7, 8, 5, 8, HORN), Box(-3, -18, 1, 3, -17, 7, EMPTY))),), _WOODS)
CARRIAGE: Final = Figure(128, (
    Part("frame", (0, 0, 0), (
        Box(-8, -19, -3, 8, 19, 0, HORN), Box(-9, -16, -5, -7, 16, -3, METAL), Box(7, -16, -5, 9, 16, -3, METAL), Box(-1, 19, -2, 1, 23, -1, METAL),
        Box(-8, -19, 0, -7, 19, 7, CLOTH), Box(7, -19, 0, 8, 19, 7, CLOTH), Box(-8, -19, 0, 8, -18, 7, CLOTH), Box(-8, 18, 0, 8, 19, 7, CLOTH),
        *(Box(x, y, 7, x + 1, y + 1, 17, LEATHER) for x in (-8, 7) for y in (-19, 0, 18)), Box(-9, -20, 17, 9, 20, 18, LEATHER), Box(-7, -20, 18, 7, 20, 19, LEATHER),
        *(Box(-7, y, 2, 7, y + 3, 3, LEATHER) for y in (-13, -2, 9)))),), _WOODS)
GLOW: Final = Figure(128, (Part("lamp", (0, 0, 0), (Box(-3, 17, 1, 3, 19, 7, PALE), Box(-2, 19, 2, 2, 20, 6, PALE)),),), _WOODS)


def _bag() -> tuple[Box, ...]:
    """The part that holds a blimp up: an egg, in cells of half a metre."""
    boxes: list[Box] = []
    for z in range(-5, 5):
        for x in range(1, 6):
            left = 1 - ((z + 0.5) / 5) ** 2 - ((x - 0.5) / 5.4) ** 2
            if left > 0:
                long = round(12 * math.sqrt(left))
                boxes.append(Box(-x, -long, z, x, long, z + 1, CLOTH if z in (-1, 0) else PALE))
    fins = (Box(-7, -13, -1, 7, -9, 1, CLOTH), Box(-1, -13, -6, 1, -9, 7, CLOTH))
    return *fins, *boxes


_CANVAS: Final = ((0.80, 0.74, 0.60), (0.86, 0.81, 0.68), (0.62, 0.30, 0.24), (0.1, 0.1, 0.1), (0.66, 0.28, 0.22), (0.50, 0.35, 0.21), (0.66, 0.50, 0.30), (0.78, 0.58, 0.28))
BLIMP: Final = Figure(512, (Part("bag", (0, 0, 0), _bag()),), _CANVAS)
_BLADE: Final = Box(-1, -29, 1, 1, -28, 15, HORN)
GONDOLA: Final = Figure(128, (
    Part("car", (0, 0, 0), (
        Box(-10, -20, -3, 10, 14, 0, LEATHER), Box(-8, 14, -3, 8, 17, 0, LEATHER), Box(-7, -22, -5, 7, 12, -3, HORN),
        *(Box(x, -20, 0, x + 1, 14, 6, CLOTH) for x in (-10, 9)), Box(-10, -20, 0, 10, -19, 6, CLOTH), Box(-9, 14, 0, 9, 15, 6, CLOTH), Box(-7, 16, 0, 7, 17, 6, CLOTH),
        Box(-10, -20, 6, -9, 14, 7, HORN), Box(9, -20, 6, 10, 14, 7, HORN), Box(-9, 14, 6, 9, 15, 7, HORN), Box(-10, -20, 6, 10, -19, 7, HORN),
        *(Box(x, y, 7, x + 1, y + 1, 30, METAL) for x in (-10, 9) for y in (-20, 13)), Box(-3, -28, 5, 3, -20, 11, METAL), Box(-4, -26, 4, 4, -25, 12, HORN))),
    Part("fan", (0, -28.5, 8), (_BLADE, Box(-7, -29, 7, 7, -28, 9, HORN)), "car")), _WOODS)
_HANGS: Final = 11 * M // 2  # from the floor of the car to the middle of the bag


@dataclass(slots=True)
class _Ride:
    """What the screen remembers of one of them."""

    kind: int
    heading: float
    at: Spot = (0, 0, 0)
    speed: float = 0.0
    stroke: float = 0.0
    run: float = 0.0  # metres of rail that are gone already, so that the light in them runs on
    laid: int = 0
    trail: deque[Spot] = field(default_factory=lambda: deque[Spot](maxlen=160))
    seen: float = 0.0


class Rides:
    def __init__(self, ctx: gl.Context, ground: Ground, cast: Cast) -> None:
        self._ctx, self._ground, self._cast = ctx, ground, cast
        self.program = ctx.program(vertex_shader=LINE_VERTEX, fragment_shader=LINE_FRAGMENT)
        self._ends = ctx.buffer(reserve=1 << 14, dynamic=True)
        self._vao = self._arrange()
        self._rides: dict[int, _Ride] = {}

    def _arrange(self) -> gl.VertexArray:
        return self._ctx.vertex_array(self.program, [(self._ends, "3f 3f 1f 2f/i", "in_from", "in_to", "in_start", "in_show")])

    def _laid(self, ride: _Ride, eye: Spot) -> list[tuple[float, ...]]:
        """The rails an engine runs on: they come out of nothing ahead of it, and are gone again behind its last carriage."""
        point = math.sin(ride.heading), math.cos(ride.heading)
        spots = [*ride.trail, *((ride.at[0] + round(point[0] * n * _PIECE), ride.at[1] + round(point[1] * n * _PIECE), ride.at[2])
                                for n in range(1, _AHEAD + 1))]
        if len(spots) < 2:
            return []
        points = [(*(at / M for at in apart(*eye[:2], *spot[:2])), (spot[2] - eye[2]) / M - _UNDER) for spot in spots]
        many, rows, run = len(points), list[tuple[float, ...]](), ride.run
        show = [min((many - 1 - n) / _AHEAD, 1.0) * min(max(n - many + _SHOWN, 0) / 24, 1.0) for n in range(many)]
        for n in range(max(many - _SHOWN, 0), many - 1):
            (ax, ay, az), (bx, by, bz) = points[n], points[n + 1]
            long = math.hypot(bx - ax, by - ay)
            if not 0.01 < long < 12:
                continue
            aside = (by - ay) / long * _GAUGE, -(bx - ax) / long * _GAUGE
            for side in (-1, 1):
                rows.append((ax + side * aside[0], ay + side * aside[1], az, bx + side * aside[0], by + side * aside[1], bz, run, show[n], show[n + 1]))
            if (ride.laid + n) % 3 == 0:  # and what lies across, under both
                rows.append((ax - 1.5 * aside[0], ay - 1.5 * aside[1], az - 0.05, ax + 1.5 * aside[0], ay + 1.5 * aside[1], az - 0.05, run, show[n] * 0.7, show[n] * 0.7))
            run += long
        return rows

    def lines(self, target: gl.Framebuffer, eye: Spot, yaw: float, pitch: float, time: float) -> None:
        """The rails of light. Call it last: they hide nothing."""
        rows = [row for ride in self._rides.values() if ride.kind == ON_ENGINE for row in self._laid(ride, eye)]
        if not rows:
            return
        data = np.array(rows, dtype=np.float32).tobytes()
        if len(data) > self._ends.size:
            self._ends.release()
            self._ends = self._ctx.buffer(reserve=2 * len(data), dynamic=True)
            self._vao.release()
            self._vao = self._arrange()
        self._ends.write(data)
        aim(self.program, target, *eye, yaw, pitch)
        self.program["wide"], self.program["time"] = 0.10, time % 3600.0
        self._ctx.enable(gl.DEPTH_TEST | gl.BLEND)
        self._ctx.disable(gl.CULL_FACE)
        self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE
        self._ctx.depth_mask = False
        self._vao.render(gl.TRIANGLES, vertices=6, instances=len(rows))
        self._ctx.depth_mask = True
        self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        self._ctx.disable(gl.BLEND)

    def move(self, number: int, kind: int, at: Spot, facing: float, time: float, passed: float, way: float | None = None) -> None:
        """Where somebody's ride is now, under their feet. `facing` is the way they look, which it takes until it moves; `way` where
        its bow points, if it says so itself. Move them all before asking for a `seat` in one."""
        ride = self._rides.get(number)
        if ride is None or ride.kind != kind:
            ride = self._rides[number] = _Ride(kind, facing, at)
        ride.seen = time
        dx, dy = (part / M for part in apart(*ride.at[:2], *at[:2]))
        moved = math.hypot(dx, dy)
        if moved > 0.02:
            ride.speed += (min(moved / max(passed, 1e-3), 60.0) - ride.speed) * min(1.0, passed * 4)
            if moved < 30:
                gap = (math.atan2(dx, dy) - ride.heading + math.pi) % math.tau - math.pi
                if kind != IN_BLIMP:  # that one drifts, whichever way it points
                    ride.heading += gap * min(1.0, passed * (3 if kind == IN_BOAT else 9))
            ride.at = at
            if not ride.trail or math.hypot(*apart(*ride.trail[-1][:2], *at[:2])) > (_PIECE if kind == ON_ENGINE else M // 4):
                if len(ride.trail) == ride.trail.maxlen:
                    ride.run += math.hypot(*apart(*ride.trail[0][:2], *ride.trail[1][:2])) / M
                    ride.laid += 1
                ride.trail.append(at)
        else:
            ride.speed *= max(0.0, 1.0 - passed * 4)
        if kind == IN_BLIMP and way is not None:
            ride.heading += ((way - ride.heading + math.pi) % math.tau - math.pi) * min(1.0, passed * 3)
        ride.stroke = (ride.stroke + passed * (min(ride.speed / 7, 1.4) if kind == IN_BOAT else 0.25 + ride.speed / 6)) % 1.0

    def seat(self, number: int, seat: int) -> tuple[Spot, float] | None:
        """Where a passenger sits, and the way it faces. A carriage follows the rails, so it is not simply straight behind."""
        ride = self._rides.get(number)
        if ride is None or ride.kind not in (ON_ENGINE, IN_BLIMP):
            return None
        if ride.kind == ON_ENGINE:
            spot, heading = self._along(ride, (1 + seat // 6) * _BEHIND_M)
            ahead, aside = (1 - seat % 6 // 2) * 1.5, 0.45 if seat % 2 else -0.45
        else:
            spot, heading = ride.at, ride.heading
            ahead, aside = ((0.0, -0.75), (0.0, 0.75), (-1.25, -0.75), (-1.25, 0.75), (-1.25, 0.0))[seat % 5]
        east, north = math.sin(heading) * ahead + math.cos(heading) * aside, math.cos(heading) * ahead - math.sin(heading) * aside
        x, y, _ = home(spot[0] + round(east * M), spot[1] + round(north * M))
        return (x, y, spot[2]), heading

    def draw(self, eye: Spot, time: float) -> None:
        for ride in self._rides.values():
            if time - ride.seen < 0.5:
                self._one(ride, eye, time)

    def _one(self, ride: _Ride, eye: Spot, time: float) -> None:
        kind, at = ride.kind, ride.at
        if kind == IN_BLIMP:
            sway = round(0.05 * M * math.sin(time * 0.9))
            self._figure(GONDOLA, (at[0], at[1], at[2] + sway), ride.heading, eye, {"fan": Turn(roll=ride.stroke * 360)})
            self._figure(BLIMP, (at[0], at[1], at[2] + _HANGS + sway), ride.heading, eye, {"bag": Turn(roll=1.2 * math.sin(time * 0.7))})
        elif kind == IN_BOAT:
            row, up = 34 * math.sin(ride.stroke * math.tau), 16 * max(math.cos(ride.stroke * math.tau), -0.4)
            self._figure(BOAT, (at[0], at[1], at[2] + round(0.03 * M * math.sin(time * 1.7))), ride.heading, eye, {
                "oar_left": Turn(yaw=row, roll=up), "oar_right": Turn(yaw=-row, roll=-up), "hull": Turn(roll=1.5 * math.sin(time * 1.3))})
        elif kind == ON_ENGINE:
            hover = round(0.025 * M * math.sin(time * 2.1))
            self._figure(ENGINE, (at[0], at[1], at[2] + hover), ride.heading, eye, {})
            self._figure(GLOW, (at[0], at[1], at[2] + hover), ride.heading, eye, {}, -1.25)
            for n in range(1, CARRIAGES + 1):
                spot, heading = self._along(ride, n * _BEHIND_M)
                self._figure(CARRIAGE, spot, heading, eye, {})

    def _along(self, ride: _Ride, back_m: float) -> tuple[Spot, float]:
        """Where something this far behind is, on the way it came. Before there is one, straight behind."""
        left, front = back_m * M, ride.at
        for spot in reversed(ride.trail):
            dx, dy = apart(*spot[:2], *front[:2])
            far = math.hypot(dx, dy)
            if far >= left:
                part = left / max(far, 1.0)
                x, y, z = (a + round((b - a) * part) for a, b in zip(front, spot, strict=True))
                return (x, y, z), math.atan2(dx, dy)
            left, front = left - far, spot
        heading = ride.heading if len(ride.trail) < 2 else math.atan2(*apart(*ride.trail[0][:2], *ride.trail[1][:2]))
        x, y = front[0] - round(math.sin(heading) * left), front[1] - round(math.cos(heading) * left)
        return (x, y, max(front[2], self._ground.top(x, y) + M // 2)), heading

    def _figure(self, figure: Figure, at: Spot, heading: float, eye: Spot, pose: dict[str, Turn], flash: float = 0.0) -> None:
        east, north, turn = self._cast.from_eye(at[0], at[1], eye)
        self._cast.bodies.draw(figure, pose, standing(figure, east, north, (at[2] - eye[2]) / M, heading + turn), self._cast.light_on(*at), flash)

    def forget(self, time: float) -> None:
        """Whoever got off has nothing under them any more."""
        self._rides = {number: ride for number, ride in self._rides.items() if time - ride.seen < 0.5}
