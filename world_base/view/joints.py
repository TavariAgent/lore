"""Where pieces join: on the edge of a floor, at the end of a wall, on top of it.

Nobody writes these places down. What a piece is follows from its boxes (`sort_of`), and what goes where follows from what both are
(`_joints`). So a new row in `works.PIECES` joins by itself, if it has the measures of what is there. Furniture does not, on purpose.

Only the screen knows any of this. The rules take a piece anywhere on the grid, and are asked again about each place before it is shown.

All of it is asked in every picture, so what stands near is gathered once, and again only when something is built or one has walked on.
"""

from collections.abc import Iterator
from functools import cache, lru_cache
from itertools import groupby
from typing import Final, NamedTuple

import numpy as np
import numpy.typing as npt

from ..world.crafts import FAR_PLAN
from ..world.ring import STEPS_PER_M
from ..world.shapes import Box
from ..world.works import PIECES, Piece, Work, Works, solid_boxes, spun
from .homes import Spot

EIGHTH: Final = STEPS_PER_M // 8  # what boxes are measured in
SNAPS: Final = 3 * STEPS_PER_M // 2  # how far from where one looks a joint may be
_SQUARE: Final = 12  # what is near is gathered afresh every 4 m
_AROUND: Final = FAR_PLAN + 4 * STEPS_PER_M
_CLOSE: Final = 3 * STEPS_PER_M // 4  # what is nearer to the eye than this is not what one looks at
_TURNED: Final = STEPS_PER_M // 4  # a joint that wants the piece turned has to be this much nearer
_SHARED: Final = STEPS_PER_M // 8  # and one that several pieces offer may be this much farther, for each
_TRIED: Final = 12  # joints, before we give up
_WAYS: Final = ((0, 1), (-1, 0), (0, -1), (1, 0))  # which way a piece that climbs goes, by its quarter turns

type Floats = npt.NDArray[np.float64]
type Whole = npt.NDArray[np.int64]
type Point = tuple[float, float, float]
type Joint = tuple[int, int, int, int, tuple[Point, ...]]  # where the new piece goes, how it is turned, and where one looks to have it there


def hull(piece: Piece) -> Box:
    boxes = (*piece.boxes, *piece.panes)
    x0, y0, z0, x1, y1, z1 = zip(*boxes, strict=True)
    return min(x0), min(y0), min(z0), max(x1), max(y1), max(z1)


@cache
def sort_of(kind: int) -> str:
    """What a piece is to whoever builds with it, by its measures. Nothing, if it stands wherever one likes."""
    piece = PIECES[kind]
    if piece.name == "wall torch":
        return "torch"
    if piece.wild or piece.rolls or piece.station or piece.holds or piece.glow:
        return ""
    x0, y0, z0, x1, y1, z1 = hull(piece)
    wide, deep, tall = x1 - x0, y1 - y0, z1 - z0
    if piece.opens:
        return "leaf"
    if wide == deep == 24:
        return "roof" if z1 > 0 else "floor"
    if wide == 24 and deep <= 6:
        return "wall"
    if deep == 24:
        return "stairs"
    return "block" if wide == deep == tall else "post" if wide == deep and tall == 24 else ""


@cache
def period(kind: int) -> int:
    """After how many quarter turns it looks the same again."""
    boxes = (*PIECES[kind].boxes, *PIECES[kind].panes)
    return next(turn for turn in (1, 2, 4) if sorted(spun(box, turn) for box in boxes) == sorted(boxes))


def fills(work: Work, kind: int, turn: int, strictly: bool) -> bool:
    """Is the place of this piece taken by that one, whose foot is there already? Strictly, only by the very same."""
    sort = sort_of(kind)
    if strictly or not sort:
        return work.kind == kind and (work.turn - turn) % period(kind) == 0
    return sort_of(work.kind) == sort and (sort not in ("wall", "leaf", "torch") or (work.turn - turn) % (4 if sort == "torch" else 2) == 0)


def _behind(boxes: tuple[Box, ...], x0: int, x1: int, z0: int, z1: int) -> bool:
    """Is there anything of a wall in this part of it?"""
    return any(box[0] < x1 and box[3] > x0 and box[2] < z1 and box[5] > z0 for box in boxes)


def _joints(kind: int, old: int) -> Iterator[Joint]:
    """Every place a piece may have at another one that is not turned, in eighths of a metre from its foot."""
    new, there = sort_of(kind), sort_of(old)
    top, high = hull(PIECES[old])[5], hull(PIECES[kind])[5]
    boxes = (*PIECES[old].boxes, *PIECES[old].panes)
    match new, there:
        case "floor", "floor":
            for a, b in _WAYS:
                yield 24 * a, 24 * b, 0, 0, ((12 * a, 12 * b, 0), (24 * a, 24 * b, 0))
        case "wall", "floor":
            for turn, (a, b) in enumerate(_WAYS):
                yield 12 * a, 12 * b, 0, turn % 2, ((12 * a, 12 * b, 0),)
        case "post", "floor":
            for a, b in ((-12, -12), (12, -12), (-12, 12), (12, 12)):
                yield a, b, 0, 0, ((a, b, 0),)
        case "roof", "floor":
            for turn in range(4):
                yield 0, 0, 0, turn, ((0, 0, 0),)
        case "stairs", "floor":
            for turn, (a, b) in enumerate(_WAYS):
                for aside in (-4, 0, 4):  # within it, along one wall or the other
                    yield aside * abs(b), aside * abs(a), 0, turn, ((aside * abs(b), aside * abs(a), 0),)
                yield -24 * a, -24 * b, -16, turn, ((-12 * a, -12 * b, 0),)  # up to it
                yield 24 * a, 24 * b, 0, turn, ((12 * a, 12 * b, 0), (24 * a, 24 * b, 0))  # and up from it
        case "wall", "wall":
            half = min(top, high) / 2
            for a in (-12, 12):
                end: tuple[Point, ...] = ((a, 0, half), (a, 0, 0))
                yield 2 * a, 0, 0, 0, (*end, (2 * a, 0, 0))
                for b in (-12, 12):
                    yield a, b, 0, 1, (*end, (a, b, 0))
            yield 0, 0, top, 0, ((0, 0, top),)
        case "floor", "wall":  # its top is level with theirs, so that the next floor's walls stand on both
            for b in (-12, 12):
                for z in (0, top):
                    yield 0, b, z, 0, ((0, 0, z), (0, b, z))
        case "roof", "wall":
            for b in (-12, 12):
                for turn in range(4):
                    yield 0, b, top, turn, ((0, 0, top), (0, b, top))
        case "post", "wall":
            for a in (-12, 12):
                yield a, 0, 0, 0, ((a, 0, 0), (a, 0, top / 2))
                yield a, 0, top, 0, ((a, 0, top),)
        case "leaf", "wall":
            x0, _, _, x1, _, z1 = hull(PIECES[kind])
            if top >= z1 and not _behind(boxes, x0, x1, 0, z1):  # there is a hole for it
                for turn in (0, 2):
                    yield 0, 0, 0, turn, ((0, 0, 0), (0, 0, z1 / 2), (0, 0, z1))
        case "torch", "wall":
            thick = hull(PIECES[old])[4]
            for x in range(-8, 9, 4):
                for z in range(2, top - 8, 4):
                    if _behind(boxes, x - 1, x, z, z + 3):
                        yield x, -4, z, 0, ((x, -thick, z + 2),)
                    if _behind(boxes, x, x + 1, z, z + 3):
                        yield x, 4, z, 2, ((x, thick, z + 2),)
        case "torch", "post":
            for turn, (a, b) in enumerate(_WAYS):  # with its back to where it does not look
                for z in range(2, top - 8, 4):
                    yield -4 * a, -4 * b, z, turn, ((-2 * a, -2 * b, z + 2),)
        case "wall", "post":
            for turn, (a, b) in enumerate(_WAYS):
                for z in (0, top):
                    yield 12 * a, 12 * b, z, (turn + 1) % 2, ((4 * a, 4 * b, z), (12 * a, 12 * b, z))
        case "floor" | "roof", "post":
            for a, b in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                for z in (0, top) if new == "floor" else (top,):
                    for turn in range(4) if new == "roof" else (0,):
                        yield 12 * a, 12 * b, z, turn, ((4 * a, 4 * b, z), (12 * a, 12 * b, z))
        case "post", "post":
            yield 0, 0, top, 0, ((0, 0, top),)
            for a, b in _WAYS:
                yield 24 * a, 24 * b, 0, 0, ((24 * a, 24 * b, 0),)
        case "roof", "roof":
            for a in (-1, 1):
                yield 24 * a, 0, 0, 0, ((12 * a, 0, 9), (24 * a, 0, 9))
            yield 0, 24, 18, 0, ((0, 12, 18), (0, 24, 27))
            yield 0, -24, -18, 0, ((0, -12, 0), (0, -24, -9))
            yield 0, 24, 0, 2, ((0, 12, 18), (0, 24, 9))  # down again on the other side
        case "stairs", "stairs":
            yield 0, 24, 16, 0, ((0, 12, 16), (0, 24, 24))
            yield 0, -24, -16, 0, ((0, -12, 0), (0, -24, -8))
            for a in (-1, 1):
                yield 12 * a, 0, 0, 0, ((6 * a, 0, 8), (12 * a, 0, 8))
        case "floor", "stairs":
            yield 0, 24, 16, 0, ((0, 12, 16), (0, 24, 16))
            yield 0, -24, 0, 0, ((0, -12, 0), (0, -24, 0))
        case "block", "block":
            yield 0, 0, top, 0, ((0, 0, top),)
            if top == high:
                yield 0, 0, -top, 0, ((0, 0, 0),)
                for a, b in _WAYS:
                    yield top * a, top * b, 0, 0, ((top * a / 2, top * b / 2, top / 2),)
        case _:
            pass


@cache
def _table(kind: int, old: int, turned: int) -> Whole:
    """The same as rows, in steps, for one that is turned: where to look, where the piece goes, how it is turned, and whether that place is new."""
    rows: list[tuple[int, ...]] = []
    for x, y, z, turn, looks in _joints(kind, old):
        for i, (a, b, c) in enumerate(looks):
            for _ in range(turned):
                a, b = -b, a
            at = x, y
            for _ in range(turned):
                at = -at[1], at[0]
            rows.append((*(round(part * EIGHTH) for part in (a, b, c, *at, z)), (turn + turned) % period(kind), int(i == 0)))
    return np.array(rows, dtype=np.int64).reshape(-1, 8)


@cache
def _box_table(kind: int, turn: int) -> Whole:
    return np.array(solid_boxes(kind, turn, False), dtype=np.int64).reshape(-1, 6)


class Offers(NamedTuple):
    """Every joint near for one kind of piece."""

    looks: Floats  # from the corner of our square
    places: Whole  # x, y, z and turn
    bonus: Floats


class Around:
    """What is built near one square, ready to be asked where a look lands."""

    def __init__(self, works: Works, across: int, along: int) -> None:
        self.corner = across << _SQUARE, along << _SQUARE, 0
        half = 1 << _SQUARE - 1
        near = [work for work in works.near(self.corner[0] + half, self.corner[1] + half, _AROUND) if not work.moves and not work.aboard]
        near.sort(key=lambda work: (work.kind, work.turn))
        self.works: list[Work] = []
        self._groups: list[tuple[int, int, Whole]] = []
        boxes: list[Whole] = [np.zeros((0, 6), dtype=np.int64)]
        whose: list[Whole] = [np.zeros(0, dtype=np.int64)]
        for (kind, turn), those in groupby(near, key=lambda work: (work.kind, work.turn)):
            group = list(those)
            at = np.array([(work.x, work.y, work.z) for work in group], dtype=np.int64) - self.corner
            box = _box_table(kind, turn)
            boxes.append((np.tile(at, 2)[:, None] + box[None]).reshape(-1, 6))
            whose.append(np.repeat(np.arange(len(group)) + len(self.works), len(box)))
            self._groups.append((kind, turn, at))
            self.works += group
        found = np.concatenate(boxes).astype(np.float64)
        self._low, self._high, self._whose = found[:, :3], found[:, 3:], np.concatenate(whose)
        self._firm = np.array([work.stands for work in self.works], dtype=np.bool_)[self._whose]
        self._struck: tuple[object, Floats, npt.NDArray[np.bool_]] | None = None
        self._offers: dict[int, Offers] = {}

    def _from(self, eye: tuple[int, int, int]) -> Floats:
        return np.array([at - corner for at, corner in zip(eye, self.corner, strict=True)], dtype=np.float64)

    def _enters(self, eye: tuple[int, int, int], look: tuple[int, int, int]) -> tuple[Floats, npt.NDArray[np.bool_]]:
        """How far off a look goes into each box, without end if it does not, and whether it does so from above."""
        if self._struck is None or self._struck[0] != (eye, look):
            way = np.array(look, dtype=np.float64)
            way /= max(float(np.sqrt(way @ way)), 1.0)
            way[np.abs(way) < 1e-9] = 1e-9
            one, other = (self._low - self._from(eye)) / way, (self._high - self._from(eye)) / way
            into = np.minimum(one, other)
            enter = into.max(axis=1)
            hits = (enter <= np.maximum(one, other).min(axis=1)) & (enter > 0)
            self._struck = (eye, look), np.where(hits, enter, np.inf), (into[:, 2] >= enter) & (way[2] < 0)
        return self._struck[1], self._struck[2]

    def stops(self, eye: tuple[int, int, int], look: tuple[int, int, int], outlines: bool) -> tuple[float, int | None]:
        """How far a look gets before something stands in its way. With `outlines` it also lands on top of those, and then that is told too. It goes through their sides."""
        if not self.works:
            return np.inf, None
        enter, above = self._enters(eye, look)
        far = np.where(self._firm | above, enter, np.inf) if outlines else np.where(self._firm, enter, np.inf)
        first = int(far.argmin())
        return float(far[first]), int(self._high[first, 2]) if far[first] < np.inf and not self._firm[first] else None

    def outlines(self, eye: tuple[int, int, int], look: tuple[int, int, int]) -> Iterator[tuple[float, Work]]:
        """Those one looks at, the nearest first, up to where something stands in the way."""
        if self.works:
            enter, _ = self._enters(eye, look)
            most = float(np.where(self._firm, enter, np.inf).min())
            for i in np.argsort(enter).tolist():
                if enter[i] >= most:
                    return
                yield float(enter[i]), self.works[self._whose[i]]

    def _offered(self, kind: int) -> Offers:
        """Each place once for every spot one may look at to have it, and better the more pieces offer it: so a roof goes over the room, and not beside it."""
        if kind not in self._offers:
            rows: list[Whole] = [np.zeros((0, 8), dtype=np.int64)]
            for old, turn, at in self._groups:
                table = _table(kind, old, turn)
                if len(table):
                    row = np.repeat(table[None], len(at), axis=0)
                    row[..., :3] += at[:, None]
                    row[..., 3:6] += at[:, None]
                    rows.append(row.reshape(-1, 8))
            every = np.concatenate(rows)
            places = every[:, 3:7]
            name = ((places[:, 0] // EIGHTH + 1024) << 34) + ((places[:, 1] // EIGHTH + 1024) << 22) + (((places[:, 2] // EIGHTH) & 0xFFFFF) << 2) + places[:, 3]
            _, which = np.unique(name, return_inverse=True)
            many = np.bincount(which, weights=every[:, 7])[which] if len(every) else np.zeros(0)
            self._offers[kind] = Offers(every[:, :3].astype(np.float64), places, np.minimum(many - 1, 4) * _SHARED)
        return self._offers[kind]

    def fits(self, kind: int, eye: tuple[int, int, int], look: tuple[int, int, int], far: float, turn: int, firm: bool) -> Iterator[Spot]:
        """Places for a piece at what is there, the one nearest to the middle of the picture first. The look ends `far` off.
        It is turned to fit, unless whoever builds is `firm` about how it should be."""
        offers = self._offered(kind)
        if not len(offers.looks):
            return
        way = np.array(look, dtype=np.float64)
        way /= max(float(np.sqrt(way @ way)), 1.0)
        there = offers.looks - self._from(eye)
        along = there @ way
        upto = np.clip(along, 0.0, far)
        beside = there - upto[:, None] * way
        off = np.sqrt(np.einsum("ij,ij->i", beside, beside))
        same = (offers.places[:, 3] - turn) % period(kind) == 0
        good = (off < SNAPS) & (along > _CLOSE)
        some = np.flatnonzero(good & same if firm else good)
        # What is far off looks small, so there a joint has to be less near to the look, and close by more so.
        worth = off[some] * (4 * STEPS_PER_M / (upto[some] + STEPS_PER_M)) + np.where(same[some], 0, _TURNED) - offers.bonus[some]
        tried: set[tuple[int, ...]] = set()
        for i in some[np.argsort(worth, kind="stable")].tolist():
            x, y, z, turned = place = tuple(offers.places[i].tolist())
            if place not in tried:
                tried.add(place)
                yield kind, x + self.corner[0], y + self.corner[1], z, turn if (turned - turn) % period(kind) == 0 else turned
                if len(tried) >= _TRIED:
                    return


@lru_cache(maxsize=2)
def _gathered(works: Works, _version: int, across: int, along: int) -> Around:
    return Around(works, across, along)


def around(works: Works, eye: tuple[int, int, int]) -> Around:
    """What is built round here, as it is now."""
    return _gathered(works, works.version, eye[0] >> _SQUARE, eye[1] >> _SQUARE)
