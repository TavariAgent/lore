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

from typing import Final

import numpy as np
import numpy.typing as npt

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


def wall(solid: Bools, bevel: I64, cell: int, low: Pair = (True, True), high: Pair = (False, False), shift: I64 | None = None) -> I64:
    """Triangles between solid and empty cells, as (n, 3, 3) points in steps.

    `solid` has one extra cell on every side; the origin is the first inner cell's low
    corner. `bevel` is the pull-back at each inner grid corner, (nx + 1, ny + 1, nz + 1),
    and at most half a cell.

    What stands exactly on a side shared with the next block belongs to only one of them:
    to us on our low sides and not on our high ones, unless `low` and `high`, for x and y,
    say otherwise. `shift` moves whole grid corners, in steps, and whatever hangs on them comes along.
    """
    nx, ny, nz = (n - 2 for n in solid.shape)
    planes = [range(0 if low[0] else 1, nx + high[0]), range(0 if low[1] else 1, ny + high[1]), range(nz)]
    case = np.zeros((nx + 1, ny + 1, nz + 1), dtype=np.int64)
    for octant in range(8):
        i, j, k = octant & 1, octant >> 1 & 1, octant >> 2 & 1
        case |= solid[i : nx + 1 + i, j : ny + 1 + j, k : nz + 1 + k].astype(np.int64) << octant

    def point(at: I64, move: I64) -> I64:
        """Grid corners pulled by a table entry."""
        wide: I64 = bevel[at[:, 0], at[:, 1], at[:, 2]]
        out: I64 = at * cell + move * wide[:, None]
        return out if shift is None else out + shift[at[:, 0], at[:, 1], at[:, 2]]

    def case_at(at: I64) -> I64:
        out: I64 = case[at[:, 0], at[:, 1], at[:, 2]]
        return out

    triangles: list[I64] = []
    mixed = np.argwhere((case != 0) & (case != 255))
    if not len(mixed):
        return np.zeros((0, 3, 3), dtype=np.int64)
    ours = np.stack([(mixed[:, a] >= planes[a].start) & (mixed[:, a] < planes[a].stop) for a in range(3)])

    # Corners.
    live = mixed[ours.all(axis=0)]
    cases = case_at(live)
    for one in sorted({int(c) for c in np.unique(cases)}):
        at = live[cases == one]
        for p, q, r in FANS[one]:
            triangles.append(np.stack([point(at, PULL[one, corner]) for corner in (p, q, r)], axis=1))

    for axis in range(3):
        b, c = _OTHERS[axis]
        step = np.zeros((3, 3), dtype=np.int64)
        step[(0, 1, 2), (0, 1, 2)] = 1

        # Edges: the stitch between the two faces that meet there.
        live = mixed[ours[b] & ours[c] & (mixed[:, axis] < (nx, ny, nz)[axis])]
        cases = case_at(live)
        for slot in range(2):
            pair = LINKS[cases, axis, slot]
            has = pair[:, 0] >= 0
            at, (f, g) = live[has], pair[has].T
            far = at + step[axis]
            near_case, far_case = case_at(at), case_at(far)
            flip = np.array([_ID[n, -sb if _OTHERS[n][0] == axis else sb, -sc if _OTHERS[n][1] == axis else sc]
                             for n, sb, sc in QUARTERS])
            near_f, near_g = point(at, PULL[near_case, f]), point(at, PULL[near_case, g])
            far_f, far_g = point(far, PULL[far_case, flip[f]]), point(far, PULL[far_case, flip[g]])
            triangles += [np.stack([near_g, near_f, far_f], axis=1), np.stack([near_g, far_f, far_g], axis=1)]

        # Faces: a fan from the middle through every point on the rim.
        start, stop = planes[axis].start, planes[axis].stop
        above = solid[tuple(slice(start + 1, stop + 1) if a == axis else slice(1, -1) for a in range(3))]
        below = solid[tuple(slice(start, stop) if a == axis else slice(1, -1) for a in range(3))]
        at = np.argwhere(above != below)
        if not len(at):
            continue
        up = below[at[:, 0], at[:, 1], at[:, 2]]  # solid behind, open ahead: faces the + side
        at = at + start * step[axis]
        rim: list[I64] = []
        for sb, sc, order in ((1, 1, (1, None, 0)), (-1, 1, (0, None, 1)),
                              (-1, -1, (1, None, 0)), (1, -1, (0, None, 1))):
            corner = at + step[b] * (sb < 0) + step[c] * (sc < 0)
            here, quarter = case_at(corner), _ID[axis, sb, sc]
            for which in order:
                move = PULL[here, quarter] if which is None else GUEST[here, quarter, which]
                rim.append(point(corner, move))
        middle = (rim[1] + rim[4] + rim[7] + rim[10]) // 4
        for i, first in enumerate(rim):
            second = rim[(i + 1) % len(rim)]
            a = np.where(up[:, None], first, second)
            z = np.where(up[:, None], second, first)
            triangles.append(np.stack([middle, a, z], axis=1))

    every = np.concatenate(triangles)
    if shift is not None:  # three corners in a line stay, for whoever bends that line later would tear it open
        whole: I64 = every[(every != every[:, [1, 2, 0]]).any(axis=2).all(axis=1)]
        return whole
    flat = np.cross(every[:, 1] - every[:, 0], every[:, 2] - every[:, 0])
    kept: I64 = every[(flat != 0).any(axis=1)]
    return kept
