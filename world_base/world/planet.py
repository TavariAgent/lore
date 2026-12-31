"""Six square faces, folded into a planet.

                    +-------+
                    | north |  4
    +-------+-------+-------+-------+
    |   3   |   0   |   1   |   2   |      0 to 3 run eastward round the middle
    +-------+-------+-------+-------+
                    | south |  5           (north and south are drawn over 0's column
                    +-------+               in the code: they share its grain)

Flat ground folds over an edge without stretching, so every tile is a true square
everywhere, and crossing an edge is at most a quarter turn: exact in whole numbers.
Walk straight on from anywhere and you come home after four faces, 268,435 km later.

Only the eight corners, where three faces meet instead of four, cannot lie flat. Each
is sunk in the middle of an ocean (see terrain.py), where the fold cannot be seen.

COORDINATES. x carries the face:   x = face * 2 * size + place along the face
The spare half on either side is room to step off a face and still say where you are.
Such a place is real, it just has a better name on the face next door. `home` finds it.
So neighbours are plain addition, and only looking something up needs `home`. The same
rule serves steps, quads, chunks, tiles and segments; `size` is how many cross a face.
"""

import math
from typing import Final

import numpy as np

from .ring import FACE_STEPS, I64, N, TILE_M

type Way = tuple[int, int, int]

FACES: Final = 6
AROUND_M: Final = 4 * N * TILE_M  # once round the planet
RADIUS_M: Final = AROUND_M / math.tau

# Outward, east and north of each face, in the planet's own axes. North on face 0 leads
# straight on into face 4, and south into face 5.
_FRAMES: Final[tuple[tuple[Way, Way, Way], ...]] = (
    ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    ((0, 1, 0), (-1, 0, 0), (0, 0, 1)),
    ((-1, 0, 0), (0, -1, 0), (0, 0, 1)),
    ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
    ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
    ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
)
SIDES: Final = ((1, 0), (0, 1), (-1, 0), (0, -1))  # east, north, west, south


def turned(dx: int, dy: int, turn: int) -> tuple[int, int]:
    """A direction after `turn` quarter turns to the left."""
    for _ in range(turn % 4):
        dx, dy = -dy, dx
    return dx, dy


def _joins() -> dict[tuple[int, int], tuple[int, int]]:
    """(face, side) -> the face beyond, and the quarter turns a direction makes on the way."""
    joins: dict[tuple[int, int], tuple[int, int]] = {}
    for face, (out, east, north) in enumerate(_FRAMES):
        for side, (dx, dy) in enumerate(SIDES):
            ahead = tuple(dx * e + dy * n for e, n in zip(east, north, strict=True))
            there = next(f for f, frame in enumerate(_FRAMES) if frame[0] == ahead)
            # Going on over the edge means going down the back of the face we left.
            _, east2, north2 = _FRAMES[there]
            after = (-sum(a * b for a, b in zip(out, east2, strict=True)),
                     -sum(a * b for a, b in zip(out, north2, strict=True)))
            joins[face, side] = there, next(t for t in range(4) if turned(dx, dy, t) == after)
    return joins


JOINS: Final = _joins()
_SIDE_TO: Final = {(face, there): (side, turn) for (face, side), (there, turn) in JOINS.items()}


def face_of(x: int, size: int = FACE_STEPS) -> int:
    return (x + size // 2) // (2 * size)


def _cross(x: int, y: int, face: int, side: int, size: int, last: int) -> tuple[int, int, int]:
    """The same place, named on the face beyond one side."""
    there, turn = JOINS[face, side]
    dx, dy = SIDES[side]
    # Twice the distance from the middle of the face, so halves stay whole.
    a, b = 2 * (x - 2 * size * face) - last - 2 * size * dx, 2 * y - last - 2 * size * dy
    a, b = turned(a, b, turn)
    return (a + last) // 2 + 2 * size * there, (b + last) // 2, turn


def home(x: int, y: int, size: int = FACE_STEPS) -> tuple[int, int, int]:
    """A cell's proper name, and the quarter turns directions make on the way there."""
    along = x % (2 * size)
    if along < size and 0 <= y < size:
        return x, y, 0
    total = 0
    for _ in range(4):
        face = face_of(x, size)
        along = x - 2 * size * face
        over = [(far, side) for side, far in enumerate((along - size + 1, y - size + 1, -along, -y)) if far > 0]
        if not over:
            break
        # Off two sides at once is past a corner. Take the nearer side first.
        x, y, turn = _cross(x, y, face, min(over)[1], size, size - 1)
        total += turn
    return x, y, total % 4


def past_a_corner(x: int, y: int, size: int) -> bool:
    """Off two sides at once. Three faces meet at a corner, so there is no such place."""
    return x % (2 * size) >= size and not 0 <= y < size


def seen_from(face: int, x: int, y: int, size: int = FACE_STEPS, points: bool = True) -> tuple[int, int, int] | None:
    """A place on some face, named by the grain of `face`, and the turn back to it.

    None from the far side of the planet. `points` are corners between cells: they reach
    from 0 to size. Without it these are cells, from 0 to size - 1.
    """
    there = face_of(x, size)
    if there == face:
        return x, y, 0
    if (face, there) not in _SIDE_TO:
        return None
    # Crossing back over the side of theirs that touches us.
    side, _ = _SIDE_TO[there, face]
    return _cross(x, y, there, side, size, size if points else size - 1)


def apart(x: int, y: int, to_x: int, to_y: int) -> tuple[int, int]:
    """Steps east and north from one place to another, by the first one's grain."""
    if 0 <= y < FACE_STEPS and 0 <= to_y < FACE_STEPS:  # nearly always both are on one face, and called by their proper names
        face, along = divmod(x, 2 * FACE_STEPS)
        there, beside = divmod(to_x, 2 * FACE_STEPS)
        if face == there and along < FACE_STEPS and beside < FACE_STEPS:
            return to_x - x, to_y - y
    x, y, _ = home(x, y)
    seen = seen_from(face_of(x), *home(to_x, to_y)[:2])
    return (seen[0] - x, seen[1] - y) if seen else (2 * FACE_STEPS, 2 * FACE_STEPS)


def home_all(x: I64, y: I64, size: int) -> tuple[I64, I64]:
    """`home` for many cells of one kind. Those past a corner keep the name they have."""
    x, y = x.copy(), y.copy()
    face = (x + size // 2) // (2 * size)
    along = x - 2 * size * face
    for f in np.unique(face).tolist():
        beyond = (along >= size, y >= size, along < 0, y < 0)
        aside = beyond[0] | beyond[2], beyond[1] | beyond[3]
        for side in range(4):
            at = np.flatnonzero((face == f) & beyond[side] & ~aside[1 - side % 2])
            if len(at):
                x[at], y[at] = _cross_all(x[at], y[at], f, side, size, size - 1)
    return x, y


def _cross_all(x: I64, y: I64, face: int, side: int, size: int, last: int) -> tuple[I64, I64]:
    there, turn = JOINS[face, side]
    dx, dy = SIDES[side]
    a, b = 2 * (x - 2 * size * face) - last - 2 * size * dx, 2 * y - last - 2 * size * dy
    for _ in range(turn):
        a, b = -b, a
    return (a + last) // 2 + 2 * size * there, (b + last) // 2


def beyond(x: I64, y: I64, face: int, side: int, size: int) -> tuple[I64, I64]:
    """Corners named on `face`, named on the face past one side instead."""
    return _cross_all(x, y, face, side, size, size)


def seen_all(face: int, x: I64, y: I64, size: I64) -> tuple[I64, I64, I64]:
    """Where cells stand by the grain of `face`: x, y, and the turn from their grain to ours.

    Cells may be of many sizes. A turn of -1 marks one that cannot be seen from here.
    """
    there = (x + size // 2) // (2 * size)
    out_x, out_y = x.copy(), y.copy()
    turn = np.where(there == face, 0, -1)
    for other in range(FACES):
        if (other, face) not in _SIDE_TO:
            continue
        side, quarter = _SIDE_TO[other, face]
        off = (x % (2 * size) >= size) | (y < 0) | (y >= size)  # past a corner of theirs
        at = np.flatnonzero((there == other) & ~off)
        for each in np.unique(size[at]).tolist():
            some = at[size[at] == each]
            out_x[some], out_y[some] = _cross_all(x[some], y[some], other, side, each, each - 1)
        turn[at] = quarter
    return out_x, out_y, turn


# From here on, floats: for the sky, the compass and the map. Never for the ground.

type Vec = tuple[float, float, float]


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _unit(a: Vec) -> Vec:
    length = math.sqrt(_dot(a, a)) or 1.0
    return a[0] / length, a[1] / length, a[2] / length


def _mix(*parts: tuple[float, Vec | Way]) -> Vec:
    x, y, z = (math.fsum(share * v[i] for share, v in parts) for i in range(3))
    return x, y, z


def frame_at(x: int, y: int) -> tuple[Vec, Vec, Vec]:
    """Up, and the grain's east and north, at a place on the round planet.

    A place just over an edge keeps the grain of the face it is named from.
    """
    face = face_of(x)
    out, east, north = _FRAMES[face]
    a = ((x - 2 * FACE_STEPS * face) / FACE_STEPS - 0.5) * math.pi / 2
    b = (y / FACE_STEPS - 0.5) * math.pi / 2
    up = _unit(_mix((1.0, out), (math.tan(a), east), (math.tan(b), north)))
    # Lines that run along an edge agree from both sides of it; lines that cross it bend.
    # So lean on the ones along the nearer edge, and nothing jumps when a face ends.
    level_e = _unit(_mix((1.0, east), (-_dot(east, up), up)))
    level_n = _unit(_mix((1.0, north), (-_dot(north, up), up)))
    from_n: Vec = (level_n[1] * up[2] - level_n[2] * up[1], level_n[2] * up[0] - level_n[0] * up[2],
                   level_n[0] * up[1] - level_n[1] * up[0])
    here_e = _unit(_mix((math.cos(2 * a) + 1e-9, level_e), (math.cos(2 * b) + 1e-9, from_n)))
    here_n: Vec = (up[1] * here_e[2] - up[2] * here_e[1], up[2] * here_e[0] - up[0] * here_e[2],
                   up[0] * here_e[1] - up[1] * here_e[0])
    return up, here_e, here_n


def latitude_longitude(x: int, y: int) -> tuple[float, float]:
    """Degrees north of the middle, and east of the middle of face 0."""
    up, _, _ = frame_at(x, y)
    return math.degrees(math.asin(max(-1.0, min(1.0, up[2])))), math.degrees(math.atan2(up[1], up[0]))


def north_from(x: int, y: int) -> float:
    """Which way the north pole lies, as an angle from the grain's north toward its east."""
    _, east, north = frame_at(x, y)
    return math.atan2(east[2], north[2])


# Until there is a day, it is afternoon everywhere. The sun leans the same way over the
# whole planet and straight up at two places, which a ball cannot do without.
_LEAN: Final[Vec] = (0.0, 0.8, 0.6)


def sun_at(x: int, y: int) -> Vec:
    """Toward the sun: east, north and up."""
    _, east, north = frame_at(x, y)
    return _unit((0.6 * _dot(_LEAN, east), 0.6 * _dot(_LEAN, north), 0.8))
