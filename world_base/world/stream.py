"""Keeps the land around one player alive: plan -> generate -> agree -> prop."""

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial
from typing import Final

import numpy as np
import numpy.typing as npt

from .planet import face_of, seen_all
from .ring import FACE_STEPS, I64, QUAD_BITS, QUAD_M, STEPS_PER_M
from .runner import Runner, job
from .segments import COUNT, SLACK, STRIDES, WIDTH_M, Band, Landmark, band, finest_level, horizon_m, plan
from .surface import I32, U64, Patch, agree, generate
from .terrain import HIGHEST_M, giants

type Key = tuple[int, int, int]  # level, x, y
type Oracle = Callable[[I64], U64]  # addresses -> the server's signatures

BATCH: Final = 8
LEAD_S: Final = 0.5  # land that would be passed sooner than this is not worth making fine
HAZED_M: Final = 1_800_000.0  # from this far the air has swallowed even the tallest


@dataclass(frozen=True, slots=True)
class Prop:
    """One segment ready for the GPU."""

    key: Key
    heights: I32  # (34, 34)
    climate: I32  # (34, 34)
    water: I32  # (34, 34) how high it stands


@dataclass(frozen=True, slots=True)
class Change:
    props: list[Prop]  # upload these, already in far-to-near order
    retired: list[Key]  # then drop these
    refused: list[Key]  # signatures disagreed; never shown


def _over(key: Key) -> Iterator[Key]:
    """Every larger segment that a segment lies in."""
    level, x, y = key
    for above in range(level + 1, len(STRIDES)):
        ratio = STRIDES[above] // STRIDES[level]
        yield above, x // ratio, y // ratio


@job()
def _made(seed: int, address: I64, server: Oracle | None) -> tuple[Patch, U64]:
    """A job, for anyone who has the time."""
    patch = generate(seed, address)
    return patch, server(address) if server else patch.signature


class Streamer:
    """Owned by one thread. Only the jobs it submits run elsewhere.

    Few jobs are ever under way at once, and each is chosen when there is room for it. So
    when the player is somewhere else by then, the land that was wanted there is simply never
    begun, and the work starts again from the middle of where they are now.
    """

    def __init__(self, seed: int, runner: Runner[tuple[Patch, U64]],
                 server: Oracle | None) -> None:
        """With no server the world is our own, and there is nobody to agree with."""
        self._seed = seed
        self._runner = runner
        self._server = server
        self._rank: dict[Key, int] = {}  # wanted now -> place in the plan
        self._queue: list[Key] = []  # wanted and not begun, the most urgent last
        self._pending: set[Key] = set()  # under way
        self._batches = 0
        self._ready: dict[Key, Prop] = {}
        self._refused: set[Key] = set()
        self._at: tuple[int, int] | None = None
        self._bands: tuple[Band, Band] | None = None  # of the height above the sea, and above the ground
        self._stale = False  # something may stand that is not needed
        self.live: set[Key] = set()

    @property
    def settled(self) -> bool:
        """True when the land that stands is exactly the land in the plan."""
        return self.live == self._rank.keys() - self._refused

    def update(self, x: int, y: int, altitude_m: float, clearance_m: float | None = None,
               peak_m: float = 0.0, speed_m: float = 0.0) -> bool:
        """Re-plan if the player has gone far enough to matter. True if it did.

        Altitude is above sea level and sets the horizon. Clearance is above the
        ground and sets the detail; it defaults to the altitude. Whoever is fast, in
        metres a second, is shown what they will still be near to by the time it stands.
        """
        above = max(altitude_m if clearance_m is None else clearance_m, speed_m * LEAD_S)
        was = self._bands or (None, None)
        bands = high, near = band(altitude_m, was[0]), band(above, was[1])
        low = near[0] if near[0] > 16.0 else 0.0
        cell_m = WIDTH_M[finest_level(low)]
        cell = cell_m * STEPS_PER_M
        if bands == self._bands and self._at and max(abs(x - self._at[0]), abs(y - self._at[1])) < cell:
            return False
        self._at, self._bands = (x, y), bands
        # A segment of margin: the player roams a whole cell before the next plan.
        top = high[1] * SLACK
        reach = horizon_m(top, peak_m) + 1.5 * cell_m
        wanted = plan(x, y, reach, low, landmarks=self._landmarks(x, y, top, reach)).address
        self._rank = {(a, b, c): i for i, (a, b, c) in enumerate(wanted.tolist())}
        self._ready = {k: p for k, p in self._ready.items() if k in self._rank}
        self._queue = self._urgent_last()
        self._stale = True
        self._begin()
        return True

    def _urgent_last(self) -> list[Key]:
        """What is still to be made. First wherever nothing stands at all, then outwards from the
        middle, at every size at once: were the small ones all to come first, a player who never
        stops would never see the rest."""
        above = {up for key in self.live for up in _over(key)}
        turns = [0] * len(STRIDES)
        order: list[tuple[bool, int, Key]] = []
        for key in self._rank:
            if key in self.live or key in self._pending or key in self._ready or key in self._refused:
                continue
            covered = key in above or any(up in self.live for up in _over(key))
            order.append((covered, turns[key[0]], key))
            turns[key[0]] += 1
        order.sort(reverse=True)
        return [key for _, _, key in order]

    def _begin(self) -> None:
        """Hand out as much as there is room for."""
        while self._queue and self._batches < self._runner.room:
            batch = self._queue[-BATCH:]
            del self._queue[-BATCH:]
            self._pending.update(batch)
            self._batches += 1
            self._runner.submit(partial(_made, self._seed, np.array(batch[::-1], dtype=np.int64), self._server))

    def _landmarks(self, x: int, y: int, altitude_m: float, reach: float) -> list[Landmark]:
        """The giants whose tops stand over the horizon from here, though their feet are beyond the plan."""
        most = horizon_m(altitude_m, HIGHEST_M)
        px, py = x / STEPS_PER_M, y / STEPS_PER_M
        tops: list[Landmark] = []
        for each in giants(self._seed, x >> QUAD_BITS, y >> QUAD_BITS, int(most)):
            away = math.hypot(each.x * QUAD_M - px, each.y * QUAD_M - py)
            if reach < away + each.wide * QUAD_M and away < min(horizon_m(altitude_m, each.tall), HAZED_M):
                tops.append((each.x * QUAD_M, each.y * QUAD_M, each.wide * QUAD_M))
        return tops

    def pump(self, limit: int | None = None) -> Change:
        """Call once per frame. `limit` caps the uploads this frame."""
        refused: list[Key] = []
        for patch, server in self._runner.drain():
            self._batches -= 1
            matches = agree(patch.signature, server)
            for i, (a, b, c) in enumerate(patch.address.tolist()):
                key = (a, b, c)
                self._pending.discard(key)
                if not matches[i]:
                    refused.append(key)
                elif key in self._rank:
                    self._ready[key] = Prop(key, patch.heights[i], patch.climate[i], patch.water[i])
        self._refused.update(refused)
        self._begin()

        far_first = sorted(self._ready, key=self._rank.__getitem__, reverse=True)[:limit]
        props = [self._ready.pop(key) for key in far_first]
        self.live.update(far_first)
        retired: list[Key] = []
        if self._stale or far_first or refused:
            retired = self._spent()
            self.live.difference_update(retired)
            self._stale = False
        return Change(props, retired, refused)

    def _spent(self) -> list[Key]:
        """What stands and need not. Old land goes as soon as all that takes its place stands, and
        not before: overlap, never holes. Where nothing is to take its place, it goes at once."""
        old = [key for key in self.live if key not in self._rank]
        if not old:
            return old
        missing = self._rank.keys() - self.live - self._refused
        above = {up for key in missing for up in _over(key)}
        return [key for key in old if key not in above and not any(up in missing for up in _over(key))]


def camera_offsets(address: I64, x: int, y: int) -> tuple[npt.NDArray[np.float32], I64]:
    """Where segments stand for a camera, in its own grain.

    (n, 3): metres east and north to the nearest corner by the grain, quad width in metres.
    (n,): quarter turns from the segment's grain to the camera's, or -1 if out of sight.

    The subtraction happens in integers and only the small answer becomes a float.
    """
    level = address[:, 0]
    width = np.array(WIDTH_M, dtype=np.int64)[level] * STEPS_PER_M
    sx, sy, turn = seen_all(face_of(x), address[:, 1], address[:, 2], np.array(COUNT, dtype=np.int64)[level])
    out = np.empty((len(address), 3), dtype=np.float32)
    out[:, 0] = (sx * width - x) / STEPS_PER_M
    out[:, 1] = (sy * width - y) / STEPS_PER_M
    out[:, 2] = np.array(STRIDES, dtype=np.int64)[level] * QUAD_M
    return out, turn


def local_server(seed: int) -> Oracle:
    """A server living in this process, until there is a network one."""
    return lambda address: generate(seed, address).signature


assert all(count * width == FACE_STEPS // STEPS_PER_M for count, width in zip(COUNT, WIDTH_M, strict=True))
