"""Which segments exist around a player, at which level, in which order.

Every segment, at every level, is 31 x 31 quads = 32 x 32 corners = 2**10
vertices, so the GPU only ever sees one mesh shape. Only the stride changes.

A tile is 16 quads, so the first levels step by 4. Beyond a tile the strides are
factors of a face (N = 31 * 3 * 5 * 5 * 11 * 41), because N is odd and cannot be
halved. Every level tiles a face exactly and nests exactly inside the next, so no
segment ever hangs over an edge of the planet.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np

from .planet import RADIUS_M, home_all
from .ring import FACE_QUADS, I64, N, QUAD_BITS, QUAD_M, STEPS_PER_M, TILE_M

QUADS: Final = 31
STRIDES: Final = (1, 4, 16, 48, 240, 1200, 13200)  # 4 m quads per mesh quad
WIDTH_M: Final = tuple(QUADS * s * QUAD_M for s in STRIDES)
COUNT: Final = tuple(FACE_QUADS // (QUADS * s) for s in STRIDES)  # segments across a face

_FLAT_LIMIT_M: Final = N * TILE_M / 2 - WIDTH_M[-1]  # never see one place twice


def horizon_m(altitude_m: float, peak_m: float = 0.0) -> float:
    """Ground distance to the horizon. Peaks extend it: they poke up from beyond."""

    def arc(height: float) -> float:
        height = max(height, 0.0)
        tangent = math.sqrt(height * (2 * RADIUS_M + height))
        return RADIUS_M * math.atan2(tangent, RADIUS_M)

    return min(arc(altitude_m) + arc(peak_m), _FLAT_LIMIT_M)


type Band = tuple[float, float]

BANDS: Final = 3  # to the octave
SLACK: Final = 1.25  # how far past an edge one must go to leave a band


def band(height_m: float, was: Band | None = None) -> Band:
    """The band a height sits in, so climbing re-plans rarely.

    Whoever is in a band stays in it until well past its edge. So bobbing about at
    any height, however unlucky, changes nothing.
    """
    height_m = max(height_m, 16.0)
    if was is not None and was[0] / SLACK <= height_m < was[1] * SLACK:
        return was
    index = math.floor(BANDS * math.log2(height_m))
    return 2 ** (index / BANDS), 2 ** ((index + 1) / BANDS)


def spiral_index(dx: I64, dy: I64) -> I64:
    """Place of each cell on the square spiral that starts at 0 on (0, 0)."""
    ring = np.maximum(np.abs(dx), np.abs(dy))
    inner = (2 * ring - 1) ** 2
    side = np.select(
        [(dx == ring) & (dy > -ring), dy == ring, dx == -ring],
        [dy + ring - 1, 3 * ring - dx - 1, 5 * ring - dy - 1],
        default=7 * ring + dx - 1,
    )
    return np.where(ring == 0, 0, inner + side)


@dataclass(frozen=True, slots=True)
class Plan:
    """Segments covering the visible disc once each, nearest first.

    Signatures are agreed in this order. Props go to the GPU in reverse, so the
    horizon stands first and detail closes in on the player.
    """

    address: I64  # (n, 3) level, x, y, by the name each has at home (planet.py)


FAR_LEVEL: Final = 3
DETAIL: Final = 2.0  # a segment splits while closer than this many of its widths
COARSE: Final = 1.0  # and in low-end mode one of COARSE_FROM or larger only while closer than this many: so far off a triangle is smaller than a dot, and costs as much
COARSE_FROM: Final = 4  # not sooner: up to 12 km one sees which hill is steep enough for rock
LAG_M: Final = WIDTH_M[COARSE_FROM] / 4  # and that is asked again only when somebody has gone this far, so that nobody can walk to and fro over the edge of it


def finest_level(clearance_m: float, detail: float = DETAIL, coarse: bool = False) -> int:
    """The sharpest level still used straight below someone this high up."""
    level = 0
    while level + 1 < len(WIDTH_M) and clearance_m >= (COARSE if coarse and level + 1 >= COARSE_FROM else detail) * WIDTH_M[level + 1]:
        level += 1
    return level


FAR_DETAIL: Final = 6.0  # one that carries a giant splits sooner: its outline stands against the sky

type Landmark = tuple[float, float, float]  # middle and size, in metres, by the grain of whoever sees it


def plan(x: int, y: int, range_m: float, clearance_m: float = 0.0, detail: float = DETAIL,
         landmarks: Sequence[Landmark] = (), far_from: tuple[int, int] | None = None, coarse: bool = False) -> Plan:
    """Cover everything within range_m of a position given in steps.

    A segment splits into the next level down while it is closer than
    `detail` times its own width. Height above the ground counts as distance, so
    detail underfoot melts away on the way up.

    Landmarks are seen from beyond the range, and are covered however far they are.

    Large segments split by how far they are from `far_from`, which may lag behind by up to LAG_M, and with `coarse` only half as far off.
    """
    px, py = x / STEPS_PER_M, y / STEPS_PER_M
    fx, fy = (at / STEPS_PER_M for at in far_from or (x, y))
    top = len(STRIDES) - 1
    quad_x, quad_y = x >> QUAD_BITS, y >> QUAD_BITS

    span = QUADS * STRIDES[top]
    farthest = max([range_m, *(math.hypot(ax - px, ay - py) + size for ax, ay, size in landmarks)])
    reach = math.ceil(farthest / WIDTH_M[top]) + 1
    offsets = np.arange(-reach, reach + 1, dtype=np.int64)
    gx, gy = np.meshgrid(quad_x // span + offsets, quad_y // span + offsets)
    sx, sy = gx.ravel(), gy.ravel()

    found: list[I64] = []
    for level in range(top, -1, -1):
        width = WIDTH_M[level]
        away_x = np.maximum(np.maximum(sx * width - px, px - (sx + 1) * width), 0.0)
        away_y = np.maximum(np.maximum(sy * width - py, py - (sy + 1) * width), 0.0)
        away = np.hypot(away_x, away_y)
        marked = np.zeros(len(sx), dtype=np.bool_)
        for ax, ay, size in landmarks:
            aside = np.maximum(np.maximum(sx * width - ax, ax - (sx + 1) * width), 0.0)
            below = np.maximum(np.maximum(sy * width - ay, ay - (sy + 1) * width), 0.0)
            marked |= np.hypot(aside, below) < size
        seen = (away <= range_m) | marked
        if level >= COARSE_FROM:
            away = np.hypot(np.maximum(np.maximum(sx * width - fx, fx - (sx + 1) * width), 0.0), np.maximum(np.maximum(sy * width - fy, fy - (sy + 1) * width), 0.0))
        near = np.where(marked & (level > FAR_LEVEL), max(FAR_DETAIL, detail), COARSE if coarse and level >= COARSE_FROM else detail) * width
        split = seen & (np.hypot(away, clearance_m) < near) if level else np.zeros_like(seen)
        keep = seen & ~split

        kx, ky = sx[keep], sy[keep]
        span = QUADS * STRIDES[level]
        order = np.argsort(spiral_index(kx - quad_x // span, ky - quad_y // span))
        hx, hy = home_all(kx[order], ky[order], COUNT[level])
        found.append(np.stack([np.full(len(kx), level), hx, hy], axis=1))
        if level:
            ratio = STRIDES[level] // STRIDES[level - 1]
            child = np.arange(ratio, dtype=np.int64)
            cx, cy = np.meshgrid(child, child)
            sx = (sx[split][:, None] * ratio + cx.ravel()).ravel()
            sy = (sy[split][:, None] * ratio + cy.ravel()).ravel()
    return Plan(np.concatenate(found[::-1]))
