"""Turns cells into broken-looking walls: bevels on outer edges, filled triangles on inner.

One rule makes both. Every wall face pulls back from each of its edges that is not flat,
and the gap is stitched shut:

    outer edge (one solid cell of four)     the stitch cuts the corner: a bevel
    inner edge (three solid cells of four)  the stitch bridges the notch: a fill

Where edges meet, the pulled-back points around the corner form a small polygon, and it
closes the same way. The result has no holes, whatever cells meet there.

Everything about a corner follows from which of its eight cells are solid, so all 256
cases are worked out once, below.
"""

from collections.abc import Callable
from typing import Final

import numpy as np
import numpy.typing as npt

from . import kernels
from .cells import Bools
from .ring import I64

type Vec = tuple[int, int, int]

# A quarter face at a corner: its normal axis, and the way it lies along the other two.
_OTHERS: Final = ((1, 2), (2, 0), (0, 1))
QUARTERS: Final = [(n, sb, sc) for n in range(3) for sb in (1, -1) for sc in (1, -1)]
_ID: Final = {quarter: i for i, quarter in enumerate(QUARTERS)}
_ARMS: Final = [(axis, sign) for axis in range(3) for sign in (1, -1)]  # edges leaving a corner


def _octant(signs: dict[int, int]) -> int:
    """Which of the eight cells, as a bit number: bit a is set on the + side of axis a."""
    return sum((signs[axis] > 0) << axis for axis in range(3))


def _around(arm: tuple[int, int]) -> list[tuple[int, int]]:
    """The four quadrants around an edge, anticlockwise seen from its far end."""
    ring = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
    return ring if arm[1] > 0 else ring[::-1]


def _links(case: int, arm: tuple[int, int]) -> list[tuple[int, int]]:
    """Pairs of quarter faces joined across an edge, each pair wrapping one run of solid."""
    axis, sign = arm
    b, c = _OTHERS[axis]
    cells = [case >> _octant({axis: sign, b: sb, c: sc}) & 1 for sb, sc in _around(arm)]

    def face(i: int) -> int:
        """The quarter face between quadrant i and the next one round."""
        b0, c0 = _around(arm)[i]
        if b0 == _around(arm)[(i + 1) % 4][0]:  # crossing c, so the face's normal is c
            along = {axis: sign, b: b0}
            normal = c
        else:
            along = {axis: sign, c: c0}
            normal = b
        first, second = _OTHERS[normal]
        return _ID[normal, along[first], along[second]]

    pairs: list[tuple[int, int]] = []
    for start in range(4):
        if cells[start] and not cells[start - 1]:
            end = start
            while cells[(end + 1) % 4]:
                end += 1
            pairs.append((face((start - 1) % 4), face(end % 4)))
    return pairs


def _is_flat(case: int, arm: tuple[int, int]) -> bool:
    axis, sign = arm
    b, c = _OTHERS[axis]
    q = [case >> _octant({axis: sign, b: sb, c: sc}) & 1 for sb, sc in _around(arm)]
    return sum(q) == 2 and q[0] != q[2]


def _exists(case: int, quarter: tuple[int, int, int]) -> bool:
    n, sb, sc = quarter
    b, c = _OTHERS[n]
    sides = [case >> _octant({n: s, b: sb, c: sc}) & 1 for s in (1, -1)]
    return sides[0] != sides[1]


def _pull(case: int, quarter: tuple[int, int, int]) -> Vec:
    """How far a face corner moves, in bevel widths: away from each edge that is not flat."""
    n, sb, sc = quarter
    b, c = _OTHERS[n]
    move = [0, 0, 0]
    if not _is_flat(case, (c, sc)):
        move[b] = sb
    if not _is_flat(case, (b, sb)):
        move[c] = sc
    return move[0], move[1], move[2]


def _tables() -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64], 
                        list[list[tuple[int, int, int]]], npt.NDArray[np.int64]]:
    pull = np.zeros((256, 12, 3), dtype=np.int64)
    # Points a flat neighbour puts on our edge, along b and along c. Taking them in keeps
    # both sides of the edge identical, so no crack can open there.
    guest = np.zeros((256, 12, 2, 3), dtype=np.int64)
    links = np.full((256, 3, 2, 2), -1, dtype=np.int64)
    fans: list[list[tuple[int, int, int]]] = [[] for _ in range(256)]
    for case in range(256):
        for i, quarter in enumerate(QUARTERS):
            if not _exists(case, quarter):
                continue
            n, sb, sc = quarter
            b, c = _OTHERS[n]
            own = _pull(case, quarter)
            pull[case, i] = own
            guest[case, i] = own
            for which, arm, other in ((0, (b, sb), (n, sb, -sc)), (1, (c, sc), (n, -sb, sc))):
                if _is_flat(case, arm):
                    theirs = _pull(case, other)
                    if abs(theirs[arm[0]]) > abs(own[arm[0]]):
                        guest[case, i, which] = theirs
        after: dict[int, int] = {}
        for arm in _ARMS:
            pairs = _links(case, arm)
            after.update(pairs)
            if arm[1] > 0 and not _is_flat(case, arm):
                for slot, pair in enumerate(pairs):
                    links[case, arm[0], slot] = pair
        while after:
            loop = [next(iter(after))]
            while (following := after.pop(loop[-1])) != loop[0]:
                loop.append(following)
            fans[case].extend((loop[0], loop[k], loop[k + 1]) for k in range(1, len(loop) - 1))
    return pull, guest, fans, links


PULL, GUEST, _FANS, LINKS = _tables()
FANS: Final[list[list[tuple[int, int, int]]]] = _FANS


type Pair = tuple[bool, bool]
type Bevel = I64 | Callable[[I64], I64]

# The same fans in one table: how many triangles a corner of each case has, and which three points each of them joins.
_MANY: Final = np.array([len(fan) for fan in FANS], dtype=np.int64)
_JOINED: Final = np.array([fan + [(0, 0, 0)] * (int(_MANY.max()) - len(fan)) for fan in FANS], dtype=np.int64)
# A point is pulled one way, the other or not at all along each axis. So it has one of 27 numbers, and 13 is one that stays where it is.
_PULLS: Final = (PULL + 1) @ np.array([9, 3, 1])
_GUESTS: Final = (GUEST + 1) @ np.array([9, 3, 1])
_WAYS: Final = np.stack(np.unravel_index(np.arange(27), (3, 3, 3)), axis=1).astype(np.int64) - 1
# The same again for the kernels: what a quarter face is called at the far end of an edge, and the rim of a face: on which side of it each corner
# lies, which quarter face that is there, and whose point it takes (-1 for its own).
_FLIPS: Final = np.array([[_ID[n, -sb if _OTHERS[n][0] == axis else sb, -sc if _OTHERS[n][1] == axis else sc] for n, sb, sc in QUARTERS] for axis in range(3)], dtype=np.int64)
_ROUND: Final = ((1, 1, (1, -1, 0)), (-1, 1, (0, -1, 1)), (-1, -1, (1, -1, 0)), (1, -1, (0, -1, 1)))
_RIMS: Final = np.array([[(sb < 0, sc < 0, _ID[axis, sb, sc], side) for sb, sc, order in _ROUND for side in order] for axis in range(3)], dtype=np.int64)


def stitched(solid: Bools, bevel: Bevel, cell: int, low: Pair = (True, True), high: Pair = (False, False), shift: npt.NDArray[np.integer] | None = None) -> tuple[I64, I64]:
    """What lies between solid and empty cells: points in steps, and triangles, as three numbers of points each.

    `solid` has one extra cell on every side; the origin is the first inner cell's low
    corner. `bevel` is the pull-back at each inner grid corner, (nx + 1, ny + 1, nz + 1),
    and at most half a cell. Or it is what tells it of the corners it is asked about, (n, 3).

    What stands exactly on a side shared with the next block belongs to only one of them:
    to us on our low sides and not on our high ones, unless `low` and `high`, for x and y,
    say otherwise. `shift` moves whole grid corners, in steps, and whatever hangs on them comes along.

    Only corners with both rock and air round them are worked with, and each point once. Those are few, and large arrays are dear:
    they come as new memory from the system, and while it hands that out every other thread of the game has to wait.
    """
    nx, ny, nz = (n - 2 for n in solid.shape)
    planes = [range(0 if low[0] else 1, nx + high[0]), range(0 if low[1] else 1, ny + high[1]), range(nz)]
    if kernels.on[0]:
        sides = np.array([(each.start, each.stop) for each in planes], dtype=np.int64)
        mixed, joined, round_, up = kernels.join(np.ascontiguousarray(solid).astype(np.bool_), sides, _MANY, _JOINED, _PULLS, _GUESTS, LINKS, _FLIPS, _RIMS)
        place, wide = _placed(mixed, bevel, cell, shift)
        made: tuple[I64, I64] = kernels.place(place, wide, _WAYS, joined, round_, up)
        return made
    grid = np.zeros((nx + 1, ny + 1, nz + 1), dtype=np.uint8)
    cells = solid.view(np.uint8)
    for octant in range(8):
        i, j, k = octant & 1, octant >> 1 & 1, octant >> 2 & 1
        grid |= cells[i : nx + 1 + i, j : ny + 1 + j, k : nz + 1 + k] << octant
    spots = np.flatnonzero(grid.ravel() - np.uint8(1) < 254)  # neither 0 nor 255, for 0 goes round to 255
    case = grid.ravel()[spots]
    mixed = np.stack(np.unravel_index(spots, grid.shape), axis=1).astype(np.int64)
    number = np.zeros(grid.size, dtype=np.int32)  # which of them stands at a grid corner
    number[spots] = np.arange(len(spots), dtype=np.int32)
    on = ((ny + 1) * (nz + 1), nz + 1, 1)  # so far it is from one grid corner to the next, along each axis
    ours = np.stack([(mixed[:, a] >= planes[a].start) & (mixed[:, a] < planes[a].stop) for a in range(3)])

    # Every point is named by 27 times its corner and the way it is pulled.
    live = np.flatnonzero(ours.all(axis=0))
    many = _MANY[case[live]]
    who = np.repeat(live, many)
    joined = _JOINED[case[who], np.arange(len(who)) - np.repeat(many.cumsum() - many, many)]
    faces: list[I64] = [27 * who[:, None] + _PULLS[case[who][:, None], joined]]  # corners

    rims: list[I64] = []
    ups: list[Bools] = []
    for axis in range(3):
        b, c = _OTHERS[axis]

        # Edges: the stitch between the two faces that meet there.
        live = np.flatnonzero(ours[b] & ours[c] & (mixed[:, axis] < (nx, ny, nz)[axis]))
        flip = _FLIPS[axis]
        for slot in range(2):
            pair = LINKS[case[live], axis, slot]
            has = pair[:, 0] >= 0
            at, (f, g) = live[has], pair[has].T
            far = number[spots[at] + on[axis]].astype(np.int64)
            near_f, near_g, far_f, far_g = (27 * which + _PULLS[case[which], side] for which, side in ((at, f), (at, g), (far, flip[f]), (far, flip[g])))
            faces += [np.stack([near_g, near_f, far_f], axis=1), np.stack([near_g, far_f, far_g], axis=1)]

        # Faces: a fan from the middle through every point on the rim.
        start, stop = planes[axis].start, planes[axis].stop
        above = solid[tuple(slice(start + 1, stop + 1) if a == axis else slice(1, -1) for a in range(3))]
        below = solid[tuple(slice(start, stop) if a == axis else slice(1, -1) for a in range(3))]
        x, y, z = np.nonzero(above != below)
        ups.append(below[x, y, z])  # solid behind, open ahead: faces the + side
        first = x * on[0] + y * on[1] + z + start * on[axis]
        rim: list[I64] = []
        for at_b, at_c, quarter, side in _RIMS[axis].tolist():
            corner = number[first + on[b] * at_b + on[c] * at_c].astype(np.int64)
            rim.append(27 * corner + (_PULLS[case[corner], quarter] if side < 0 else _GUESTS[case[corner], quarter, side]))
        rims.append(np.stack(rim, axis=1))

    round_, up = np.concatenate(rims), np.concatenate(ups)
    joined = np.concatenate(faces)
    named = np.zeros(27 * len(spots), dtype=np.bool_)
    named[joined.ravel()] = named[round_.ravel()] = True
    names = np.flatnonzero(named)
    which = np.zeros(len(named), dtype=np.int64)
    which[names] = np.arange(len(names))
    corner, way = names // 27, names % 27
    place, wide = _placed(mixed, bevel, cell, shift)
    points = place[corner] + _WAYS[way] * wide[corner][:, None]
    round_ = which[round_]
    middles = sum((points[round_[:, i]] for i in (4, 7, 10)), points[round_[:, 1]]) // 4
    after = np.roll(round_, -1, axis=1)
    middle = np.repeat(len(points) + np.arange(len(round_)), round_.shape[1])
    fans = np.stack([middle, np.where(up[:, None], round_, after).ravel(), np.where(up[:, None], after, round_).ravel()], axis=1)
    return np.concatenate([points, middles]), np.concatenate([which[joined], fans])


def _placed(mixed: I64, bevel: Bevel, cell: int, shift: npt.NDArray[np.integer] | None) -> tuple[I64, I64]:
    """Where these corners are, in steps, and how far each is cut back."""
    x, y, z = mixed.T
    wide = bevel(mixed) if callable(bevel) else bevel[x, y, z]
    place = mixed * cell
    if shift is not None:
        place += shift[x, y, z]
    return place, np.ascontiguousarray(wide, dtype=np.int64)


def wall(solid: Bools, bevel: Bevel, cell: int, low: Pair = (True, True), high: Pair = (False, False), shift: npt.NDArray[np.integer] | None = None) -> I64:
    """The same as (n, 3, 3) points, without the triangles that are none."""
    points, faces = stitched(solid, bevel, cell, low, high, shift)
    if shift is None and kernels.on[0]:
        from .hewing import real
        found: I64 = real(points, faces)
        return found
    every = points[faces]
    if shift is not None:  # three corners in a line stay, for whoever bends that line later would tear it open
        whole: I64 = every[(every != every[:, [1, 2, 0]]).any(axis=2).all(axis=1)]
        return whole
    flat = np.cross(every[:, 1] - every[:, 0], every[:, 2] - every[:, 0])
    kept: I64 = every[(flat != 0).any(axis=1)]
    return kept
