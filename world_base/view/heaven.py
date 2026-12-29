"""The sky: what light there is at an hour, and the picture of the stars behind it.

Where the sun and the moons stand comes from world/heavens.py and how cloudy it is from world/weather.py, the same for everyone. This file
turns that into the colour of the light, which every shader asks for, and draws no more than it has to: the stars, the band of light
across them and its clouds of gas are painted once, from the seed, on a map of the whole sky.
"""

import math
from collections.abc import Sequence
from typing import Final


from ..world import heavens
from ..world.ring import STEPS_PER_M
from ..world.weather import CEILING, Sky
from . import gl
from .shaders import DAYLIGHT, HEAVEN_FRAGMENT, HEAVEN_VERTEX

type Hue = tuple[float, float, float]

MAP: Final = (2048, 1024)  # of the whole sky
UNIT: Final = 8  # of the textures: nothing else uses it
_NIGHT: Final[Hue] = (0.36, 0.44, 0.66)  # of the light of day, with no moon
_HIGH_M: Final = 60_000.0  # from up here one sees by the sun whatever hour it is below


def _step(low: float, high: float, at: float) -> float:
    part = min(max((at - low) / (high - low), 0.0), 1.0)
    return part * part * (3 - 2 * part)


def _mix(a: Sequence[float], b: Sequence[float], part: float) -> Hue:
    x, y, z = (p + (q - p) * part for p, q in zip(a, b, strict=True))
    return x, y, z


def _grey(hue: Sequence[float], part: float) -> Hue:
    level = sum(hue) / 3
    return _mix(hue, (level, level, level), part)


class Heaven:
    """Works out the light once a picture, and leaves it in `DAYLIGHT` for every program."""

    def __init__(self, ctx: gl.Context, seed: int) -> None:
        self._ctx = ctx
        self._map: gl.Texture | None = None
        self._seed = seed
        self.wet = self.snow = 0.0  # what lies on the ground, as far as one can see

    def paint(self) -> None:
        """The map of the stars. It is only ever done once."""
        ctx = self._ctx
        self._map = ctx.texture(MAP, 4, dtype="f2")
        self._map.looked_at(min_filter=gl.LINEAR, mag_filter=gl.LINEAR, wrap_y="clamp_to_edge")
        program = ctx.program(vertex_shader=HEAVEN_VERTEX, fragment_shader=HEAVEN_FRAGMENT)
        program["seed"] = self._seed % 991 + 0.5
        page, was = ctx.framebuffer([self._map]), ctx.fbo
        page.use()
        ctx.disable(gl.DEPTH_TEST | gl.CULL_FACE | gl.BLEND)
        ctx.vertex_array(program, []).render(gl.TRIANGLES, vertices=3)
        page.release()
        program.release()
        if was:
            was.use()

    def update(self, eye: tuple[int, int, int], beat: float, sky: Sky, open_: float, passed: float, snows: bool, flash: float = 0.0) -> None:
        """`open_` is how much of the sky one sees from where one is: rain is not heard of deep in a cave."""
        if self._map is None:
            self.paint()
        assert self._map is not None
        self._map.use(UNIT)
        x, y, z = eye
        whole = int(beat)
        sun = heavens.sun(whole, x, y)
        high = min(max(z / STEPS_PER_M / _HIGH_M, 0.0), 1.0)
        above = _step(CEILING * 0.8, CEILING * 1.2, z)
        cover, sick = sky.cover / 256 * (1 - above), sky.toxic / 256 * (1 - above)
        up = sun[2]
        day = max(_step(-0.20, 0.13, up), high)
        shining = max(_step(-0.03, 0.14, up), high)
        low = 1 - _step(0.02, 0.42, abs(up))  # how much air its light comes through
        moons = [(heavens.moon_at(each, whole, x, y), heavens.full(each, whole), each) for each in heavens.MOONS]
        lights = [each.light * full * _step(-0.02, 0.25, way[2]) for way, full, each in moons]
        best = max(range(len(moons)), key=lights.__getitem__)
        dusk = low * (1 - high)
        key: Hue
        if shining > 0.02:
            hue = _mix((1.0, 1.0, 1.0), (1.18, 0.66, 0.36), dusk)
            way, key = sun, _mix((0, 0, 0), hue, shining * (1 - 0.86 * cover))
        else:
            way, key = moons[best][0], _mix((0, 0, 0), moons[best][2].hue, lights[best] * 1.6 * (1 - shining / 0.02) * (1 - 0.8 * cover))
        night = tuple((part + 0.9 * sum(lights) * hue) * (1 + 0.45 * cover) for part, hue in zip(_NIGHT, (0.75, 0.9, 1.2), strict=True))
        dome = _mix(night, _mix((1.0, 1.0, 1.0), (1.02, 0.82, 0.80), dusk * 0.8), day)
        dome = _grey(_mix(dome, tuple(part * 0.90 for part in dome), cover), 0.5 * cover)
        air = _mix(tuple(0.32 * part for part in night), _mix((1.0, 1.0, 1.0), (1.20, 0.84, 0.66), dusk), day)
        air = _grey(_mix(air, tuple(part * 0.74 for part in air), cover), 0.6 * cover)
        if sick:
            dome, air = (_mix(each, tuple(part * tint for part, tint in zip(each, (0.90, 1.02, 0.60), strict=True)), sick) for each in (dome, air))
            key = _mix(key, tuple(part * tint for part, tint in zip(key, (0.95, 1.0, 0.66), strict=True)), sick)
        falls = sky.falls / 256 * (1 - above)
        fast = min(passed / 25, 1.0)
        self.wet += ((0.0 if snows else min(falls * 2, 1.0)) - self.wet) * fast
        self.snow += ((min(falls * 1.6, 1.0) if snows else 0.0) - self.snow) * min(passed / 60, 1.0)
        if flash:  # lightning, that flickers as it goes out
            flash *= 0.55 + 0.45 * math.sin(flash * 29)
            dome, air = _mix(dome, (2.1, 2.2, 2.5), flash * 0.7), _mix(air, (1.15, 1.2, 1.35), flash * 0.7)
        one, two, pole = heavens.stars(whole, x, y)
        DAYLIGHT.update(
            sun=way, key=key, dome=dome, airlight=air, murky=(falls * (0.0011 if snows else 0.0006) + 0.00012 * cover * cover) * open_, laid=(self.wet, self.snow),
            true_sun=sun, moon_0=(*moons[0][0], moons[0][2].wide), moon_1=(*moons[1][0], moons[1][2].wide),
            moonlight=(moons[0][2].hue, moons[1][2].hue), night=1 - _step(-0.18, 0.06, up) * (1 - high), dusk=dusk * _step(-0.22, 0.0, up),
            cover=(cover, sick, beat / 16 % 36000.0), stars_by=(*one, *two, *pole), daylight=day)
