"""
type_sis/cleanup.py

The cleanup job, passed by the executors (Tavari, 2026-11-12: "We can use weakrefs to cleanup at good rates ... a new
integration for type at the executers level so it passes the cleanup job"; "a cleanup deque that does a reference
check on all objects, sees what objects are allocated dry and pulls those out").

One deque of watched objects, swept a little at a time by whichever pool worker has a moment between jobs:

    watch(obj, release, pool, label)   the deque holds obj weakly. When obj has died the sweep takes its entry out
                                       and queues release() for that pool. With no release it is only counted.
    hold(obj, release, pool, label)    the deque holds obj itself. The sweep reads obj's reference count: when the
                                       deque is the only holder left, obj is dry (allocated, used by nothing). It is
                                       taken out and release(obj) queued for that pool, so an owner can hand a
                                       resource over instead of working out when its last user let go.
    turn(tag)                          a pool worker's pass, called by the executors after every job and when idle:
                                       the releases queued for its pool, then a slice of the sweep, inside TURN_S.
                                       A release never runs on the thread that happened to drop an object; it runs
                                       on the pool it was addressed to (the T pool for anything on the card).

The collector as one of the jobs. Python frees an object the moment its reference count reaches zero; only objects in
a ring of references wait for the cyclic collector, and a collection stops every thread while it runs. A program
that makes almost no rings need not let the collector choose its own moments:

    settle()        after loading: one collection, what is alive set aside (gc.freeze), the automatic collector off.
                    From here the cleanup job asks for collections, by rule.
    quiet(on)       the program says a pause would not be seen now (a load screen, standing still).
    the rule        a collection when the moment is quiet and QUIET_MADE objects have been made since the last one
                    QUIET_GAP_S ago; or whatever the moment once MADE_CAP have, or MAX_S has passed.
    rings           a watched object that is dead only after a collection was kept by a ring: allocated dry, where a
                    reference check alone still reads it as held. They are tallied by label, so a new ring shows up
                    as a number (line(), the game's /perf) instead of as a longer pause.

What a reference check can and cannot say, measured on the free-threaded build (3.14): sys.getrefcount is exact for
plain instances, from any thread, and never read low under churn; an object in a ring reads as held (by its ring),
which is why rings are found at a collection and not by the sweep. Functions, classes and modules count their
references another way and never read dry: hold() is for plain objects. A user that keeps only a weak reference to
a held object does not keep it from being dry.

Nothing here runs unless something is watched, held or settled: a server that never calls settle() keeps Python's
own collector, and turn() is one attribute read.
"""
from __future__ import annotations

import gc
import sys
import threading
import time
import weakref
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar

__all__ = ["Cleanup", "CleanupTally", "cleanup"]

TURN_S = 0.0002  # seconds a worker's pass may take
SWEEP_N = 256  # watched objects one pass looks at
SWEEP_GAP_S = 0.005  # seconds between passes of the sweep: about 50,000 objects a second at most
RULE_GAP_S = 0.25  # seconds between looks at the collector's rule
QUIET_MADE = 2_000  # objects made since the last collection before a quiet moment is used for one
QUIET_GAP_S = 30.0  # and seconds since it
MADE_CAP = 250_000  # objects made since the last collection that force one, quiet or not
MAX_S = 900.0  # seconds since the last collection that force one


class _Entry:
    """One watched object: held weakly (ref) or itself (obj)."""
    __slots__ = ("ref", "obj", "release", "pool", "label")

    def __init__(self, ref: weakref.ref[Any] | None, obj: Any, release: Callable[..., None] | None, pool: str | None, label: str) -> None:
        self.ref = ref
        self.obj = obj
        self.release = release
        self.pool = pool
        self.label = label


class _Probe:
    __slots__ = ()


def _dry_count() -> int:
    """What sys.getrefcount reads for an object only an entry holds, as the sweep reads it."""
    e = _Entry(None, _Probe(), None, None, "")
    return sys.getrefcount(e.obj)


@dataclass
class CleanupTally:
    """What the cleanup job has done since the start."""
    died: int = 0  # watched objects found dead by the sweep
    dry: int = 0  # held objects found dry by the sweep
    released: int = 0  # releases run
    errors: int = 0  # releases that raised (the first is printed)
    collections: int = 0
    found: int = 0  # objects the collections freed that nothing else could: what rings held
    last_ms: float = 0.0
    worst_ms: float = 0.0
    last_found: int = 0
    last_reason: str = ""
    rings: dict[str, int] = field(default_factory=lambda: dict[str, int]())  # watched objects only a collection freed, by label


class Cleanup:
    """The cleanup deque, its releases by pool, and the collector's rule. One instance a process: Cleanup.instance()."""

    _inst: ClassVar[Cleanup | None] = None
    _boot: ClassVar[threading.Lock] = threading.Lock()

    def __init__(self) -> None:
        self._watched: deque[_Entry] = deque()
        self._due: dict[str | None, deque[tuple[Callable[..., None], Any, str]]] = {None: deque()}  # pool → releases waiting
        self._lock = threading.Lock()  # one sweeper at a time; the others pass by
        self._active = False  # anything watched, held or settled yet
        self._dry = _dry_count()
        self._sweep_at = 0.0
        self._rule_at = 0.0
        self._collected_at = time.monotonic()
        self._quiet = False
        self.managed = False  # settle() was called: the collector runs only when this asks
        self.collector_pool = "I"  # the pool whose workers look at the collector's rule
        self.quiet_made, self.quiet_gap_s, self.made_cap, self.max_s = QUIET_MADE, QUIET_GAP_S, MADE_CAP, MAX_S
        self.tally = CleanupTally()

    @classmethod
    def instance(cls) -> Cleanup:
        if cls._inst is None:
            with cls._boot:
                if cls._inst is None:
                    cls._inst = cls()
        assert cls._inst is not None
        return cls._inst

    # ── Any thread ──────────────────────────────────────────────────────────

    def watch(self, obj: Any, release: Callable[[], None] | None = None, *, pool: str | None = None, label: str = "") -> None:
        """Watch obj without keeping it alive. Once it has died, release() is run on `pool` (None: whichever pool
        gets to it). release must not hold obj, or obj never dies. A slots class needs a `__weakref__` slot."""
        self._due.setdefault(pool, deque())
        self._watched.append(_Entry(weakref.ref(obj), None, release, pool, label))
        self._active = True

    def hold(self, obj: Any, release: Callable[[Any], None], *, pool: str | None = None, label: str = "") -> None:
        """Hand obj over: the deque keeps it, and once nothing else holds it (it is dry) release(obj) is run on
        `pool`. For plain objects whose users hold them strongly (see the module's note on reference checks)."""
        self._due.setdefault(pool, deque())
        self._watched.append(_Entry(None, obj, release, pool, label))
        self._active = True

    def quiet(self, on: bool) -> None:
        """The program's word on whether a pause would be seen now."""
        self._quiet = on

    def settle(self) -> None:
        """After loading: collect once, set what is alive aside from the collector, and take its timing over."""
        with self._lock:
            gc.collect()
            gc.freeze()
            gc.disable()
            self.managed = True
            self._collected_at = time.monotonic()
        self._active = True

    def unsettle(self) -> None:
        """Hand the collector back to Python (a test, or a program shutting the rule off)."""
        with self._lock:
            self.managed = False
            gc.unfreeze()
            gc.enable()

    def collect(self, reason: str = "asked") -> int:
        """A collection now, counted like the rule's: the objects it freed that nothing else could."""
        with self._lock:
            return self._collect(reason)

    def turn(self, tag: str | None, budget_s: float = TURN_S) -> None:
        """A pool worker's pass (the executors call it after every job and when idle): this pool's releases, the
        unaddressed ones, then a slice of the sweep and, on the collector's pool, a look at its rule."""
        if not self._active:
            return
        now = time.perf_counter()
        deadline = now + budget_s
        for due in (self._due.get(tag), self._due[None]):
            while due:
                try:
                    release, obj, label = due.popleft()
                except IndexError:  # another worker of this pool took the last
                    break
                self._run(release, obj, label)
                if time.perf_counter() >= deadline:
                    return
        if now < self._sweep_at or not self._lock.acquire(blocking=False):
            return
        try:
            self._sweep_at = now + SWEEP_GAP_S
            self._sweep(SWEEP_N, deadline)
            if self.managed and tag == self.collector_pool and now >= self._rule_at:
                self._rule_at = now + RULE_GAP_S
                why = self._due_collection(time.monotonic())
                if why:
                    self._collect(why)
        finally:
            self._lock.release()

    def drain(self, tag: str | None = None, limit_s: float = 1.0) -> None:
        """Everything now: the whole deque swept and this pool's releases run (a test, or a pool shutting down)."""
        with self._lock:
            self._sweep(len(self._watched), time.perf_counter() + limit_s)
        self.turn(tag, limit_s)

    # ── Reading ─────────────────────────────────────────────────────────────

    def counts(self) -> tuple[int, int, int]:
        """(watched weakly, held, releases waiting) now. The deque is copied under the sweep's lock; a watch() or
        hold() from another thread can still land mid-copy, so the copy is tried again."""
        entries: list[_Entry] = []
        for _ in range(16):
            try:
                with self._lock:
                    entries = list(self._watched)
                break
            except RuntimeError:  # the deque grew while it was read
                continue
        held = sum(1 for e in entries if e.obj is not None)
        return len(entries) - held, held, sum(len(d) for d in list(self._due.values()))

    def line(self) -> str:
        """One line for a status report."""
        t = self.tally
        watched, held, waiting = self.counts()
        made = gc.get_count()[0]
        if self.managed:
            col = (f"collector on the cleanup job: {t.collections} collections, the last {t.last_ms:.0f} ms ({t.last_reason or 'none yet'}) "
                   f"freeing {t.last_found:,}, the worst {t.worst_ms:.0f} ms, {t.found:,} freed in all; {made:,} objects made since")
        else:
            col = "collector on its own"
        rings = ", ".join(f"{k} {n:,}" for k, n in sorted(t.rings.items())) or "none"
        return (f"cleanup: {watched:,} watched, {held:,} held; {t.died:,} died, {t.dry:,} went dry, {t.released:,} released, {waiting:,} waiting"
                f"{f', {t.errors} errors' if t.errors else ''} | {col} | watched objects only a collection freed: {rings}")

    # ── Under the lock ──────────────────────────────────────────────────────

    def _sweep(self, limit: int, deadline: float) -> None:
        """Look at up to `limit` watched objects from the deque's head; the live ones go back on its tail."""
        q, dry = self._watched, self._dry
        for i in range(min(limit, len(q))):
            try:
                e = q.popleft()
            except IndexError:
                return
            if e.obj is not None:
                if sys.getrefcount(e.obj) <= dry:  # the entry and this call: nothing else holds it
                    self.tally.dry += 1
                    self._retire(e, e.obj)
                else:
                    q.append(e)
            elif e.ref is not None and e.ref() is not None:
                q.append(e)
            else:
                self.tally.died += 1
                self._retire(e, None)
            if i & 31 == 31 and time.perf_counter() >= deadline:
                return

    def _retire(self, e: _Entry, obj: Any) -> None:
        if e.release is not None:
            self._due[e.pool].append((e.release, obj, e.label))
        e.obj = None

    def _run(self, release: Callable[..., None], obj: Any, label: str) -> None:
        try:
            if obj is None:
                release()
            else:
                release(obj)
            self.tally.released += 1
        except Exception as exc:  # a release must never take a worker down
            self.tally.errors += 1
            if self.tally.errors == 1:
                print(f"[cleanup] a release failed ({label or 'unlabelled'}): {exc!r}", file=sys.stderr)

    def _due_collection(self, now: float) -> str:
        """Why a collection is due now, or ''."""
        made = gc.get_count()[0]
        since = now - self._collected_at
        if made >= self.made_cap:
            return "many made"
        if since >= self.max_s:
            return "long since"
        if self._quiet and made >= self.quiet_made and since >= self.quiet_gap_s:
            return "quiet"
        return ""

    def _collect(self, reason: str) -> int:
        """One collection. The deque is swept before it (what died by its count is out), and after it: a watched
        object dead only now was kept by a ring."""
        t = self.tally
        self._sweep(len(self._watched), time.perf_counter() + 1.0)
        start = time.perf_counter()
        found = gc.collect()
        ms = (time.perf_counter() - start) * 1000.0
        q = self._watched
        for _ in range(len(q)):
            e = q.popleft()
            if e.obj is None and e.ref is not None and e.ref() is None:
                t.rings[e.label or "unlabelled"] = t.rings.get(e.label or "unlabelled", 0) + 1
                t.died += 1
                self._retire(e, None)
            else:
                q.append(e)
        t.collections += 1
        t.found += found
        t.last_found, t.last_ms, t.last_reason = found, ms, reason
        t.worst_ms = max(t.worst_ms, ms)
        self._collected_at = time.monotonic()
        return found


def cleanup() -> Cleanup:
    """The process's cleanup job."""
    return Cleanup.instance()
