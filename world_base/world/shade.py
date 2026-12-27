"""GAO, global ambient occlusion: every surface starts black, and only light may add.

This file measures how dark the ground makes itself. For each open cell it asks how much
sky it can see, whether it can see the sun, and how crowded it is by solid cells. Those
are the shade factors the renderer works from:

    seen = colour * (sky light * sky * corner + sunlight * sun + every lamp)

Occlusion only ever holds back the light it blocks. A dark corner is dark because the sky
does not reach it, so a lamp held up to it lights it fully. Nothing subtracts from a lamp.

Drawing only: floats are fine here, and nothing in this file is ever signed or agreed.
"""

from typing import Final

import numpy as np
import numpy.typing as npt

from .cells import SIDE, Bools

type F32 = npt.NDArray[np.float32]

WIDE: Final = SIDE  # cells of neighbouring ground a column looks through on every side
type Vec = tuple[float, float, float]

# Ways to look for sky: the step across, how many cells to climb for each step, how much of
# the sky it stands for, and how many cells it may climb. None can cross more ground than a
# column can see.
_WAYS: Final = (
    ((0, 0), 1, 1.00, 200),
    *(((dx, dy), 3, 0.90, 3 * WIDE) for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1))),
    *(((dx, dy), 2, 0.85, 2 * WIDE) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))),
    *(((dx, dy), 1, 0.70, WIDE) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))),
    *(((dx, dy), 1, 0.55, WIDE) for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1))),
    *(((dx, dy), 1, 0.40, WIDE // 2) for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2))),
)
_FAR: Final = 10_000.0


def _slide(layer: F32, dx: int, dy: int, out: F32) -> None:
    """Write the layer as seen one step along, (x + dx, y + dy), over the part of `out` it covers."""
    nx, ny = layer.shape
    out[max(-dx, 0) : nx - max(dx, 0), max(-dy, 0) : ny - max(dy, 0)] = (
        layer[max(dx, 0) : nx - max(-dx, 0), max(dy, 0) : ny - max(-dy, 0)]
    )


def reach(solid: Bools, outside: Bools, toward_sun: Vec) -> tuple[F32, F32]:
    """Sky and sun, 0 to 1, for every cell. `outside` marks cells above the untouched ground.
    The sun must stand higher than halfway up.

    One sweep from the top down for each direction: a cell sees the sky that way if it is
    open and the cell one step along sees it. So the light runs down shafts and into cave
    mouths as far as it really could.
    """
    # Layer first, so each layer lies together in memory.
    wall, air = (np.ascontiguousarray(a.transpose(2, 0, 1)) for a in (solid, outside))
    sky, sun = air.astype(np.float32), air.astype(np.float32)
    # Only layers with a hole in them have anything to work out.
    holes = np.flatnonzero((~wall & ~air).any(axis=(1, 2)))
    if len(holes):
        low, high = int(holes[0]), int(holes[-1])
        above = np.where(air[high + 1], 0.0, _FAR).astype(np.float32)
        beyond = np.where(air, 0.0, _FAR).astype(np.float32)  # what lies past the edge of the view
        inside = np.zeros((high - low + 1, *above.shape), dtype=np.float32)
        total = sum(weight for _, _, weight, _ in _WAYS)
        for (dx, dy), every, weight, longest in _WAYS:
            steps = above
            slope = 1.0 / (0.6 * longest)
            for k in range(high, low - 1, -1):
                here = beyond[k].copy()
                across = k % every == 0
                _slide(steps, dx if across else 0, dy if across else 0, here)
                here += 1.0
                np.putmask(here, wall[k], _FAR)
                np.putmask(here, air[k], 0.0)
                steps = here
                # Clear for most of its reach, then fading: light tires, it does not stop dead.
                seen = (longest - here) * slope
                np.clip(seen, 0.0, 1.0, out=seen)
                inside[k - low] += seen * (weight / total)
        sky[low : high + 1] = inside

        # The sun comes from one side, so its rays fall between cells: blend the four nearest.
        east, north = abs(toward_sun[0]) / toward_sun[2], abs(toward_sun[1]) / toward_sun[2]
        ex, ny = (1 if toward_sun[0] > 0 else -1), (1 if toward_sun[1] > 0 else -1)
        shares = ((0, 0, (1 - east) * (1 - north)), (ex, 0, east * (1 - north)),
                  (0, ny, (1 - east) * north), (ex, ny, east * north))
        lit = air[high + 1].astype(np.float32)
        for k in range(high, low - 1, -1):
            total_light = np.zeros_like(lit)
            for dx, dy, share in shares:
                part = air[k].astype(np.float32)
                _slide(lit, dx, dy, part)
                total_light += part * share
            np.putmask(total_light, wall[k], 0.0)
            np.putmask(total_light, air[k], 1.0)
            lit = total_light
            sun[k] = lit
    return sky.transpose(1, 2, 0), sun.transpose(1, 2, 0)


def crowding(solid: Bools) -> F32:
    """How much of the 5 x 5 x 5 cells around each cell is open."""
    space = (~solid).astype(np.float32)
    for axis in range(3):
        padded = np.concatenate([np.take(space, [0, 0, 0], axis), space, np.take(space, [-1, -1], axis)], axis)
        total = np.cumsum(padded, axis=axis, dtype=np.float32)
        count = space.shape[axis]
        space = (np.take(total, range(5, count + 5), axis) - np.take(total, range(count), axis)) / 5.0
    return space


def sample(field: F32, at: npt.NDArray[np.float64]) -> F32:
    """Blend a cell field at points given in cells, where cell i has its middle at i + 0.5."""
    at = at - 0.5
    low = np.floor(at).astype(np.int64)
    part = (at - low).astype(np.float32)
    out = np.zeros(at.shape[:-1], dtype=np.float32)
    for corner in range(8):
        weight = np.ones_like(out)
        index: list[npt.NDArray[np.int64]] = []
        for axis in range(3):
            far = corner >> axis & 1
            weight = weight * (part[..., axis] if far else 1.0 - part[..., axis])
            index.append(np.clip(low[..., axis] + far, 0, field.shape[axis] - 1))
        out += weight * field[index[0], index[1], index[2]]
    return out
