"""Two places to begin that look at one another over a sea, so that there is somewhere to sail to.

First the whole neighbourhood is looked at from afar, one spot every 4 km: where is green land by the water, and where does more of it lie straight across?
Then each of the two shores is gone over more closely, for a spot with room for homes round it. All distances here are in quads, but for what ends in `_KM`.
"""

from concurrent.futures import ThreadPoolExecutor
from typing import Final

import numpy as np
import numpy.typing as npt

from .biomes import doorstep
from .ring import I64, QUAD_BITS, STEPS_PER_M
from .seasons import WINTER, shares
from .terrain import ARID, DRY, MILD, WET, Land, giants, grow

type Bools = npt.NDArray[np.bool_]
type Spot = tuple[int, int]  # in steps

M: Final = STEPS_PER_M
KM: Final = 1000 * M >> QUAD_BITS
LOOKS: Final = 4 * KM  # from one spot to the next, from afar
FAR: Final = 400  # and so many of them each way: 1,600 km
ACROSS_KM: Final = 28, 88  # from one start to the other. In a boat that is half an hour to an hour and three quarters
BEST_KM: Final = 44
SEA_KM: Final = 15  # of open water at least, in one piece
WALK_KM: Final = 7  # and no farther from a start to the water, the way the other one lies
OCEAN: Final = 12, 50  # out to so many spots from the middle of it, this much of a hundred is sea: no bay, and no lake
ROUND_IT: Final = 50  # and nobody gets from one to the other over land in so many spots, 200 km
BEACH: Final = 2  # spots from a start to the open sea, at most
AREAS: Final = 4  # of 3,200 km, each way from the middle
HANDS: Final = 8  # so many areas at once
TRIES: Final = 300  # pairs that are looked at closely
NEAR: Final = KM // 2  # from one spot to the next, close by
REACH: Final = 4 * KM // NEAR  # a door is looked for so far each way
ROUND: Final = 9 * KM // NEAR  # as far as the homes go, in those
CLEAR: Final = 2 * KM // NEAR  # nothing wild nearer to the door than this
DRY_FOR: Final = KM // NEAR  # and no sea than this
SHORE: Final = 6 * KM // NEAR  # and the sea is no farther than this
MILD_FOR: Final = 3 * KM // NEAR  # so far round the door whoever is new has to get by
HARD: Final = 8  # percent of it that may be land for the stronger: swamp, forest, desert
ROOM: Final = 55  # percent of the land round a start that homes can stand on, at least


def _gentle(land: Land) -> Bools:
    return np.asarray((land.height > 6 * M) & (land.height < 250 * M) & (land.mountain == 0) & (land.ravine == 0), dtype=np.bool_)


def _grass(land: Land) -> Bools:
    return np.asarray(_gentle(land) & (land.humidity > DRY) & (land.humidity < MILD))


def _moved(what: Bools, across: int, along: int) -> Bools:
    """What each spot has so far from it. Beyond the edge there is nothing."""
    out = np.zeros_like(what)
    wide, high = what.shape
    out[max(-across, 0) : wide - max(across, 0), max(-along, 0) : high - max(along, 0)] = what[max(across, 0) : wide - max(-across, 0), max(along, 0) : high - max(-along, 0)]
    return out


def _many(what: Bools, by: int) -> I64:
    """How many spots that have it lie so near to each, each way."""
    counted: I64 = np.cumsum(np.cumsum(np.pad(what, ((by + 1, by), (by + 1, by))).astype(np.int64), 0), 1)
    side = 2 * by + 1
    return np.asarray(counted[side:, side:] - counted[:-side, side:] - counted[side:, :-side] + counted[:-side, :-side])


def _wider(what: Bools, by: int) -> Bools:
    """All that is so near to it, each way."""
    return np.asarray(_many(what, by) > 0)


def _pairs(sea: Bools, green: Bools) -> I64:
    """Spots on two shores with nothing but sea between them: across and along for each, and how many spots of 4 km lie between."""
    shore = green & _wider(sea, BEACH) & (_many(~sea, BEACH) >= 13)  # no mere islets
    found: list[I64] = []
    for turn in range(24):  # half the compass: from the other shore it is the other half
        way = np.array([np.cos(turn * np.pi / 24), np.sin(turn * np.pi / 24)])
        open_sea = shore.copy()
        for far in range(BEACH + 1, ACROSS_KM[1] // 4 + 1):
            if far * 4 >= ACROSS_KM[0]:
                there = np.rint(way * far).astype(np.int64)
                at = np.argwhere(open_sea & _moved(shore, *there.tolist()))
                found.append(np.column_stack((at, at + there, np.full(len(at), far))))
            if far >= BEACH + 1:  # one step behind, so that the last `BEACH` may be land already
                behind = np.rint(way * (far - BEACH + 1)).astype(np.int64)
                open_sea &= _moved(sea, *behind.tolist())
    return np.concatenate(found)


def _door(seed: int, x: int, y: int) -> Spot | None:
    """The best spot near this one: grass, with the sea a walk away and as much land as there can be for homes."""
    good = _welcoming(seed, x, y)
    if not good.any():  # so it is nearly everywhere, and that took a tenth of what comes now
        return None
    row = np.arange(-REACH - ROUND, REACH + ROUND + 1, dtype=np.int64) * NEAR
    qx, qy = np.meshgrid(x + row, y + row, indexing="ij")
    firm = (grow(seed, qx, qy, wet=False).height > 2 * M).reshape(qx.shape)
    room = np.where(good, _many(firm, ROUND)[ROUND:-ROUND, ROUND:-ROUND] * 100 // (2 * ROUND + 1) ** 2, -1)
    for n in np.argsort(-room, axis=None, kind="stable")[:6].tolist():
        i, j = divmod(n, room.shape[1])
        if room[i, j] < ROOM:
            return None
        spot = doorstep(seed, x + (i - REACH) * NEAR, y + (j - REACH) * NEAR)
        if spot:
            return spot
    return None


def _welcoming(seed: int, x: int, y: int) -> Bools:
    """Which spots near this one somebody new could begin at, whatever lies farther out."""
    edge = max(CLEAR, DRY_FOR, SHORE, MILD_FOR)
    row = np.arange(-REACH - edge, REACH + edge + 1, dtype=np.int64) * NEAR
    qx, qy = np.meshgrid(x + row, y + row, indexing="ij")
    land = grow(seed, qx, qy, wet=False)
    shape = qx.shape
    height, wild = land.height.reshape(shape), (np.maximum(land.mountain, land.ravine) > 0).reshape(shape)
    hard = (height > 0) & ((land.humidity >= MILD) | (land.humidity < ARID)).reshape(shape)
    good = _grass(land).reshape(shape) & (_many(hard, MILD_FOR) * 100 <= HARD * (2 * MILD_FOR + 1) ** 2)
    snow: Bools = np.asarray(shares(seed, qx, qy, land.humidity.reshape(shape))[..., WINTER] > 0)
    good &= ~snow & ~_wider(wild, CLEAR) & ~_wider(height <= 3 * M, DRY_FOR) & _wider(height < 0, SHORE)
    return np.asarray(good[edge:-edge, edge:-edge])


def _parted(seed: int, one: Spot, other: Spot) -> bool:
    """Is there one wide water between them, and no long walk to it from either door? Seen from so close that no strip of land is missed."""
    spots = int(max(abs(one[0] - other[0]), abs(one[1] - other[1])) >> QUAD_BITS) // 25  # of 100 m
    qx, qy = ((a + (b - a) * np.arange(spots + 1, dtype=np.int64) // spots) >> QUAD_BITS for a, b in zip(one, other, strict=True))
    wet = np.flatnonzero(np.diff(np.pad(grow(seed, qx, qy, wet=False).height < -M, 1).astype(np.int8)))
    if not len(wet):
        return False
    whole = float(np.hypot(one[0] - other[0], one[1] - other[1])) / (1000 * M)
    begins, ends = wet[::2] * whole / spots, wet[1::2] * whole / spots
    return bool((ends - begins).max() >= SEA_KM and begins[0] <= WALK_KM and whole - ends[-1] <= WALK_KM)


def _by_land(land: Bools, one: tuple[int, int], other: tuple[int, int]) -> bool:
    """Can one walk from one shore to the other without going all too far? Seen from afar."""
    (i, j), (a, b) = one, other
    left, low = max(min(i, a) - ROUND_IT, 0), max(min(j, b) - ROUND_IT, 0)
    window = land[left : max(i, a) + ROUND_IT + 1, low : max(j, b) + ROUND_IT + 1]
    been = np.zeros_like(window)
    been[i - left, j - low] = True
    for _ in range(ROUND_IT):
        on = (_wider(been, 1) & window) | been
        if on[a - left, b - low]:
            return True
        if (on == been).all():
            break
        been = on
    return False


def facing(seed: int, x: int, y: int) -> tuple[Spot, Spot] | None:
    """Two starts on the two sides of one sea, in quads, as near to here as there are any. Nothing if there are none within some 14,000 km."""
    wide, out = 2 * FAR * LOOKS, range(-AREAS, AREAS + 1)
    near = sorted(((i, j) for i in out for j in out), key=lambda each: (each[0] ** 2 + each[1] ** 2, each))
    with ThreadPoolExecutor(HANDS, "coasts") as hands:
        for n in range(0, len(near), HANDS):
            looks = [hands.submit(_round_here, seed, x + across * wide, y + along * wide) for across, along in near[n : n + HANDS]]
            for found in [each.result() for each in looks]:
                if found:  # the nearest of them, whoever was done first
                    return found
    return None


def _round_here(seed: int, x: int, y: int) -> tuple[Spot, Spot] | None:
    row = np.arange(-FAR, FAR + 1, dtype=np.int64) * LOOKS
    qx, qy = np.meshgrid(x + row, y + row, indexing="ij")
    land = grow(seed, qx, qy, LOOKS // 4, wet=False)
    sea = (land.height < -10 * M).reshape(qx.shape)
    pairs = _pairs(sea, (_gentle(land) & (land.humidity > DRY) & (land.humidity < WET)).reshape(qx.shape))
    wide = _many(sea, OCEAN[0]) * 100 >= OCEAN[1] * (2 * OCEAN[0] + 1) ** 2
    pairs = pairs[wide[tuple(((pairs[:, :2] + pairs[:, 2:4]) // 2).T)]]
    if not len(pairs):
        return None
    dry = (land.height > 0).reshape(qx.shape)
    middle = (pairs[:, :2] + pairs[:, 2:4]) // 2 * LOOKS - FAR * LOOKS  # from here
    away = np.hypot(*middle.T.astype(np.float64)) / KM
    great = [(each.x - x, each.y - y) for each in giants(seed, x, y, 2_000_000) if each.tall > 30_000]
    seen = np.min([np.hypot(middle[:, 0] - east, middle[:, 1] - north) for east, north in great], axis=0) < 400 * KM if great else np.zeros(len(pairs), dtype=np.bool_)
    cost = np.abs(pairs[:, 4] * 4 - BEST_KM) * 8 + away / 4 + np.where(seen, 0, 300)  # one of the great mountains on the horizon is worth a lot of sailing
    tried: set[tuple[int, ...]] = set()
    for n in np.argsort(cost, kind="stable").tolist():
        rough = tuple((pairs[n, :4] // 3).tolist())  # what lies side by side is as good or as bad
        if rough in tried:
            continue
        if len(tried) >= TRIES:
            break
        tried.add(rough)
        ends = [(int(row[pairs[n, k]]) + x, int(row[pairs[n, k + 1]]) + y) for k in (0, 2)]
        if _by_land(dry, tuple(pairs[n, :2].tolist()), tuple(pairs[n, 2:4].tolist())):
            continue
        one = _door(seed, *ends[0])
        other = _door(seed, *ends[1]) if one else None
        if one and other and _parted(seed, one, other):
            return one, other
    return None
