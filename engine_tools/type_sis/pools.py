# pools.py
"""
Type Sister — execution pools and bus graph coordinator.

    <I>  IdempotentPool      unpinned, dynamic workers to N; always active
    <P>  ProtocolPool        last CPU, sync→async boundary / producer; always active
    <R>  CommandPool         subprocess / curl / HTTP
    <T>  DirectTypePool      user-defined executor; inherits semaphore queue + sister types
    <S>  SerialPool          one-at-a-time serial execution
    <A>  AsyncPool           asyncio executors, lightweight loop-per-pool
    <K>  PureIOPool          async + sync storage-bound IO; sync offloaded to thread executor
    <U>  HarmonicPool        variable async/sync orchestration; routing policy swappable at runtime
    <O>  StaticPool          fixed routing table; non-variable orchestration

    R, T, S, A, K, U, O never activate without worker_limit defined.
    I always active; grows +1 worker per submit up to worker_limit.
    P always active; single fixed worker on the last CPU.

Bus graph:
    group: int          dispatch tier (1 before 2)
    order: float<1.0    task sequence within tier (0.001 before 0.002)
    Multiple tasks at the same (group, order) fire as a batch.
    Lowest band first: a task runs once nothing lower is running or held.
    BusMode.HOLD   — tasks above a running/held band wait in the held queue.
    BusMode.REJECT — those tasks raise BusSequenceError immediately.
"""

from __future__ import annotations

import asyncio
import collections
import functools
import inspect
import os
import subprocess
import threading
import time
import traceback
from abc import ABC, abstractmethod
from concurrent.futures import Future
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Callable


__all__ = [
    "BusMode", "PoolTag",
    "BusSequenceError", "PoolNotReadyError",
    "JobEntry", "SemaphoreQueue", "BusGraph",
    "IdempotentPool", "ProtocolPool", "CommandPool", "DirectTypePool",
    "SerialPool", "AsyncPool", "PureIOPool", "HarmonicPool", "StaticPool",
    "PoolRegistry",
    "PoolFault", "FAULT_KEY",
    "_pool_tag_local",
]

from .cleanup import Cleanup
from .registry import TypeRegistry, ProducerChain

# Thread-local: stores the PoolTag of the pool whose worker is currently executing
# on this thread. Set by BasePool._worker_loop and AsyncPool._run_loop.
# Read by certify.py to detect same-pool re-entry and skip double-dispatch.
_pool_tag_local: threading.local = threading.local()


# ─────────────────────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────────────────────

class BusMode(StrEnum):
    HOLD = "hold"  # out-of-sequence tasks wait in the held queue
    REJECT = "reject"  # out-of-sequence tasks raise BusSequenceError immediately


class PoolTag(StrEnum):
    I = "I"  # Idempotent
    P = "P"  # Protocol
    R = "R"  # Command
    T = "T"  # Direct Type
    S = "S"  # Serial
    A = "A"  # Async
    K = "K"  # Pure IO
    U = "U"  # Harmonic Orchestration
    O = "O"  # Static Orchestration


# ─────────────────────────────────────────────────────────────
# Exceptions
# ─────────────────────────────────────────────────────────────

class BusSequenceError(RuntimeError):
    """REJECT mode: task arrived outside the current bus coordinate."""


class PoolNotReadyError(RuntimeError):
    """Pool used without a required worker_limit, or pool not registered."""


# ─────────────────────────────────────────────────────────────
# Completions
# ─────────────────────────────────────────────────────────────
class CompletionHook:
    """
    Wraps an optional completion callback.
    Avoids nullable-callable narrowing failures in closures.
    Always a concrete object — call fire() instead of calling the hook directly.
    """
    __slots__ = ("_fn",)

    def __init__(self, fn: Callable[[], None] | None = None) -> None:
        self._fn = fn

    def set(self, fn: Callable[[], None] | None) -> None:
        self._fn = fn

    def fire(self) -> None:
        if self._fn is not None:
            self._fn()

    def is_set(self) -> bool:
        return self._fn is not None


# ─────────────────────────────────────────────────────────────
# PoolFault — any job error; the client closes when one appears
# ─────────────────────────────────────────────────────────────

FAULT_KEY = "pool_faults"


@dataclass(frozen=True)
class PoolFault:
    owner: str
    method: str
    pool: str
    error: str
    trace: str


def report_fault(entry: JobEntry, exc: BaseException) -> None:
    """Hand the error to the caller and publish it on the pool_faults chain."""
    if entry.future and not entry.future.done():
        entry.future.set_exception(exc)
    fault = PoolFault(
        owner=entry.owner,
        method=entry.method or getattr(entry.fn, "__qualname__", "?"),
        pool=str(entry.pool_tag),
        error=repr(exc),
        trace="".join(traceback.format_exception(exc)),
    )
    TypeRegistry._instance()._push_to_chain(FAULT_KEY, fault)


# ─────────────────────────────────────────────────────────────
# JobEntry — unit of work moving through the system
# ─────────────────────────────────────────────────────────────

@dataclass
class JobEntry:
    fn: Callable[..., Any]
    args: tuple[Any, ...] = field(default_factory=tuple)
    kwargs: dict[str, Any] = field(default_factory=dict[str, Any])
    pool_tag: PoolTag = PoolTag.I
    group: int | None = None
    order: float | None = None
    owner: str = ""
    method: str = ""
    future: Future[Any] | None = field(default=None, compare=False)
    on_complete: CompletionHook = field(default_factory=CompletionHook, compare=False)
    urgent: bool = False  # goes in the fast lane: see SemaphoreQueue
    wanted: Callable[[], bool] | None = field(default=None, compare=False)

    # wanted: asked by the worker right before the job would begin. If it says no, the job never runs and its
    # future is cancelled. A job that runs cannot be stopped from outside: no thread can. One that takes long
    # may ask the same question between its own steps.

    # on_complete: fired by the pool worker after _execute.
    # certify.py sets this to signal BusGraph completion for grouped tasks.

    @property
    def coordinate(self) -> tuple[int, float] | None:
        if self.group is not None and self.order is not None:
            return self.group, self.order
        return None


# ─────────────────────────────────────────────────────────────
# SemaphoreQueue — semaphore-pumped flat job queue
# ─────────────────────────────────────────────────────────────

FAST_RUN = 3  # urgent jobs in a row before an ordinary one has its turn


class SemaphoreQueue:
    """
    Counting semaphore guards a deque.
    Producers call put() which releases; workers call get() which acquires.
    Thread-safe under free-threading.

    Two lanes: an urgent entry is taken before the others. After FAST_RUN urgent ones in a row the next is an
    ordinary one, if any waits, so that the fast lane can never starve the slow one.
    """
    __slots__ = ("_sem", "_deque", "_fast", "_run", "_lock")

    def __init__(self) -> None:
        self._sem = threading.Semaphore(0)
        self._deque: collections.deque[JobEntry] = collections.deque()
        self._fast: collections.deque[JobEntry] = collections.deque()
        self._run = 0  # urgent ones taken in a row
        self._lock = threading.Lock()

    def put(self, entry: JobEntry) -> None:
        with self._lock:
            (self._fast if entry.urgent else self._deque).append(entry)
        self._sem.release()

    def _take(self) -> JobEntry | None:
        with self._lock:
            if self._fast and (self._run < FAST_RUN or not self._deque):
                self._run += 1
                return self._fast.popleft()
            self._run = 0
            return self._deque.popleft() if self._deque else None

    def get(self, timeout: float | None = 0.1) -> JobEntry | None:
        """Block up to timeout seconds. Returns None on timeout."""
        if self._sem.acquire(timeout=timeout):
            return self._take()
        return None

    def get_nowait(self) -> JobEntry | None:
        """Non-blocking; returns None if empty."""
        if self._sem.acquire(blocking=False):
            return self._take()
        return None

    def __len__(self) -> int:
        with self._lock:
            return len(self._deque) + len(self._fast)


# ─────────────────────────────────────────────────────────────
# BusGraph — group/order coordinate gatekeeper
# ─────────────────────────────────────────────────────────────

class BusGraph:
    """
    Gates task dispatch by (group: int, order: float) coordinate.

    Lowest band first:
        A grouped task runs as soon as no task with a lower coordinate is
        running or held. Only tasks that have actually been submitted count,
        so registered coordinates nobody calls never block anything, and
        callers can submit in any order.

        Coordinates compare as (group, order), so every group-1 task comes
        before any group-2 task (groups are bands, orders space tasks inside
        a band). Tasks at the same coordinate run together as a batch.

    Never block on a higher coordinate from inside a lower one: the inner
    task waits for the outer one to finish, and the outer one waits for it.

    Ungrouped tasks (coordinate is None) bypass BusGraph entirely.
    """

    def __init__(self, mode: BusMode = BusMode.HOLD) -> None:
        self.mode = mode
        # registered[group] = sorted orders; informational (EventLine fills it)
        self._registered: dict[int, list[float]] = {}
        # In-flight: (group, order) → active job count (batch support)
        self._inflight: dict[tuple[int, float], int] = {}
        # Held queue — sorted by (group, order), lowest band at the head
        self._held: list[JobEntry] = []
        self._lock = threading.Lock()

    # ── Registration ──────────────────────────────────────────

    def register(self, group: int, order: float) -> None:
        """Record a coordinate. Called at @certify time before any runtime."""
        with self._lock:
            bucket = self._registered.setdefault(group, [])
            if order not in bucket:
                bucket.append(order)
                bucket.sort()

    # ── Submit ────────────────────────────────────────────────

    def submit(
            self,
            entry: JobEntry,
            dispatch_fn: Callable[[JobEntry], None],
    ) -> str:
        """
        Gate entry through the bus.
        Calls dispatch_fn immediately if eligible.
        Returns: "dispatched" | "held" | "rejected"
        """
        with self._lock:
            coord = entry.coordinate
            if coord is None:
                dispatch_fn(entry)
                return "dispatched"

            if self._is_eligible(coord):
                self._inflight[coord] = self._inflight.get(coord, 0) + 1
                dispatch_fn(entry)
                return "dispatched"

            if self.mode == BusMode.REJECT:
                group, order = coord
                raise BusSequenceError(
                    f"Task ({group}, {order:.4f}) rejected — "
                    f"a lower band is still running or waiting. "
                    f"Switch to BusMode.HOLD to queue it instead."
                )

            self._held.append(entry)
            self._held.sort(key=lambda e: (e.group, e.order))
            return "held"

    # ── Completion ────────────────────────────────────────────

    def complete(
            self,
            group: int,
            order: float,
            dispatch_fn: Callable[[JobEntry], None],
    ) -> None:
        """Signal that a job at (group, order) is done. May release the next band."""
        with self._lock:
            key = (group, order)
            count = self._inflight.get(key, 1) - 1
            if count <= 0:
                self._inflight.pop(key, None)
            else:
                self._inflight[key] = count
            self._dispatch_held(dispatch_fn)

    # ── Internal helpers ──────────────────────────────────────

    def _lowest_active(self) -> tuple[int, float] | None:
        """Lowest coordinate that is running or held."""
        low = min(self._inflight) if self._inflight else None
        if self._held:
            head = self._held[0].coordinate
            if head is not None and (low is None or head < low):
                low = head
        return low

    def _is_eligible(self, coord: tuple[int, float]) -> bool:
        low = self._lowest_active()
        return low is None or coord <= low

    def _dispatch_held(self, dispatch_fn: Callable[[JobEntry], None]) -> None:
        """
        Release the lowest held band if nothing lower is still running.
        Batch: every held task at that coordinate fires together.
        Runs inside self._lock.
        """
        if not self._held:
            return
        band = self._held[0].coordinate
        if band is None:
            return
        if self._inflight and min(self._inflight) < band:
            return
        still_held: list[JobEntry] = []
        for entry in self._held:
            if entry.coordinate == band:
                self._inflight[band] = self._inflight.get(band, 0) + 1
                dispatch_fn(entry)
            else:
                still_held.append(entry)
        self._held = still_held


# ─────────────────────────────────────────────────────────────
# BasePool — abstract execution pool
# ─────────────────────────────────────────────────────────────

class BasePool(ABC):
    """
    Shared mechanics for all pools.

    Spinner:
        Each worker spins spin_cycles times on get_nowait() before
        falling back to a blocking get(timeout). Workers stay warm during
        bursts without sleeping on the OS scheduler between tasks.
        spin_cycles=0 disables spinning (pure blocking).

    Core pinning:
        Workers call _pin_core() at thread start.
        No-op on platforms without os.sched_setaffinity (macOS, Windows).

    Activation gate:
        _requires_worker_limit=True (default): pool raises PoolNotReadyError
        at construction if worker_limit is None. I overrides because it
        always needs a cap. P overrides because it's always single-worker.
    """

    _requires_worker_limit: bool = True
    tag: PoolTag = PoolTag.I  # overridden per subclass

    def __init__(
            self,
            *,
            core_pins: list[int] | None = None,
            worker_limit: int | None = None,
            spin_cycles: int = 500,
    ) -> None:
        if self._requires_worker_limit and worker_limit is None:
            raise PoolNotReadyError(
                f"Pool <{self.tag}> requires worker_limit before activation."
            )
        self._core_pins = core_pins or []
        self._worker_limit = worker_limit
        self._spin_cycles = spin_cycles
        self._queue = SemaphoreQueue()
        self._workers: list[threading.Thread] = []
        self._active = threading.Event()
        self._registry = TypeRegistry._instance()
        self.let_go = 0  # jobs nobody wanted any more when their turn came
        self._cleanup = Cleanup.instance()  # every worker passes the cleanup job between its own (type_sis/cleanup.py)

    # ── Core pinning ──────────────────────────────────────────

    @staticmethod
    def _pin_core(core_id: int) -> None:
        try:
            os.sched_setaffinity(0, {core_id})  # 0 = calling thread (Linux)
        except (AttributeError, OSError, PermissionError):
            pass  # macOS / Windows / permission denied: continue unpinned

    # ── Worker loop ───────────────────────────────────────────

    def _worker_loop(self, core_id: int | None = None) -> None:
        if core_id is not None:
            self._pin_core(core_id)

        while self._active.is_set():
            job: JobEntry | None = None

            # Spin phase: try without blocking for spin_cycles iterations
            for _ in range(self._spin_cycles):
                job = self._queue.get_nowait()
                if job is not None:
                    break

            # Park phase: block until work arrives or 100ms timeout
            # (timeout allows re-checking _active.is_set() for clean shutdown)
            if job is None:
                job = self._queue.get()

            if job is not None:
                try:
                    _pool_tag_local.value = self.tag  # mark: this thread belongs to <tag>
                    if self._let_go(job):
                        self.let_go += 1  # a count to look at: two workers at once may miss one
                    else:
                        self._execute(job)
                except Exception as exc:
                    # Hand the error to the caller and keep this worker alive.
                    report_fault(job, exc)
                finally:
                    _pool_tag_local.value = None
                    job.on_complete.fire()
            # The cleanup job's turn on this worker, after a job or an idle wait: the releases addressed to this
            # pool, then a slice of the sweep, inside a fraction of a millisecond (nothing at all until something
            # is watched, held or settled)
            self._cleanup.turn(self.tag)

    # ── Execution hooks ───────────────────────────────────────

    @staticmethod
    def _let_go(entry: JobEntry) -> bool:
        """Whether nobody wants this job any more: then it does not begin, and its future says so."""
        if entry.future is not None and entry.future.cancelled():
            return True
        if entry.wanted is None or entry.wanted():
            return False
        if entry.future is not None:
            entry.future.cancel()
        return True

    @abstractmethod
    def _execute(self, entry: JobEntry) -> None:
        ...

    def _run_timed(self, entry: JobEntry) -> Any:
        start = time.perf_counter()
        try:
            result = entry.fn(*entry.args, **entry.kwargs)
        finally:
            if entry.owner:
                self._registry._record_timer(
                    entry.owner, entry.method,
                    time.perf_counter() - start,
                    pool_tag=entry.pool_tag,
                )
        return result

    # ── Lifecycle ─────────────────────────────────────────────

    def _spawn(self, core_id: int | None, name: str) -> threading.Thread:
        t = threading.Thread(
            target=self._worker_loop,
            args=(core_id,),
            name=name,
            daemon=True,
        )
        t.start()
        return t

    @abstractmethod
    def start(self) -> None:
        ...

    def stop(self) -> None:
        self._active.clear()

    def submit(self, entry: JobEntry) -> None:
        self._queue.put(entry)

    @property
    def active(self):
        return self._active


# ─────────────────────────────────────────────────────────────
# <I> IdempotentPool
# ─────────────────────────────────────────────────────────────

class IdempotentPool(BasePool):
    """
    Starts with 1 worker; adds +1 per submitted task up to worker_limit.
    Workers are unpinned: pinned to one core, 8 workers would take turns on it. Always active.

    Idempotent contract: work submitted here must be safe to re-run.
    The pool makes no guarantees about non-reentrant side effects.
    """
    _requires_worker_limit = True
    tag = PoolTag.I

    def __init__(self, *, worker_limit: int, spin_cycles: int = 500) -> None:
        super().__init__(worker_limit=worker_limit, spin_cycles=spin_cycles)
        self._growth_lock = threading.Lock()

    def start(self) -> None:
        self._active.set()
        self._workers.append(self._spawn(None, "I-worker-0"))

    def submit(self, entry: JobEntry) -> None:
        super().submit(entry)
        with self._growth_lock:
            if len(self._workers) < self._worker_limit:  # type: ignore[operator]
                idx = len(self._workers)
                self._workers.append(self._spawn(None, f"I-worker-{idx}"))

    def _execute(self, entry: JobEntry) -> None:
        result = self._run_timed(entry)
        if entry.future and not entry.future.done():
            entry.future.set_result(result)


# ─────────────────────────────────────────────────────────────
# <P> ProtocolPool
# ─────────────────────────────────────────────────────────────

class ProtocolPool(BasePool):
    """
    Last CPU in the system. Single fixed worker. Always active.

    Handles:
        — sync → async boundary operations
        — specialized producers (work that always emits a sister chain value)
        — ops that always produce variables

    Sync callables run directly. Async callables get a fresh event loop
    (no shared loop — protocol work is isolated by design).
    """
    _requires_worker_limit = False
    tag = PoolTag.P

    def __init__(self, *, spin_cycles: int = 500) -> None:
        last_core = (os.cpu_count() or 1) - 1
        super().__init__(core_pins=[last_core], worker_limit=1, spin_cycles=spin_cycles)
        self._last_core = last_core

    def start(self) -> None:
        self._active.set()
        self._workers.append(self._spawn(self._last_core, "P-worker-0"))

    def _execute(self, entry: JobEntry) -> None:
        start = time.perf_counter()
        try:
            if inspect.iscoroutinefunction(entry.fn):
                loop = asyncio.new_event_loop()
                try:
                    result = loop.run_until_complete(
                        entry.fn(*entry.args, **entry.kwargs)
                    )
                finally:
                    loop.close()
            else:
                result = entry.fn(*entry.args, **entry.kwargs)
        finally:
            if entry.owner:
                self._registry._record_timer(
                    entry.owner, entry.method,
                    time.perf_counter() - start,
                    pool_tag=entry.pool_tag,
                )
        if entry.future and not entry.future.done():
            entry.future.set_result(result)


# ─────────────────────────────────────────────────────────────
# <R> CommandPool
# ─────────────────────────────────────────────────────────────

class CommandPool(BasePool):
    """
    Raw subprocess / curl / HTTP command execution.

    entry.fn(*args, **kwargs) must return a command string or arg list.
    CommandPool runs it via subprocess.run and delivers stdout as result.
    User-defined cores and worker_limit required.
    """
    tag = PoolTag.R

    def start(self) -> None:
        self._active.set()
        pins = self._core_pins
        for i in range(self._worker_limit):  # type: ignore[arg-type]
            core = pins[i] if i < len(pins) else None
            self._workers.append(self._spawn(core, f"R-worker-{i}"))

    def _execute(self, entry: JobEntry) -> None:
        cmd = entry.fn(*entry.args, **entry.kwargs)
        start = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                shell=isinstance(cmd, str),
            )
            result = proc.stdout
        finally:
            if entry.owner:
                self._registry._record_timer(
                    entry.owner, entry.method,
                    time.perf_counter() - start,
                    pool_tag=entry.pool_tag,
                )
        if entry.future and not entry.future.done():
            entry.future.set_result(result)


# ─────────────────────────────────────────────────────────────
# <T> DirectTypePool
# ─────────────────────────────────────────────────────────────

class DirectTypePool(BasePool):
    """
    User-defined pool type. Client supplies an executor_factory —
    called once per worker — whose instance is available to the worker
    thread but not used directly by the pool (the pool still routes through
    its own SemaphoreQueue and sister types).

    The client's T arrives, gets timed, gets chain-pushed if producer=True,
    and runs as-is. The factory provides the client's own context per worker.
    User-defined cores and worker_limit required.
    """
    tag = PoolTag.T

    def __init__(
            self,
            *,
            executor_factory: Callable[[], Any],
            core_pins: list[int] | None = None,
            worker_limit: int,
            spin_cycles: int = 500,
    ) -> None:
        super().__init__(
            core_pins=core_pins,
            worker_limit=worker_limit,
            spin_cycles=spin_cycles,
        )
        self._factory = executor_factory
        # Executors are thread-local — each worker gets its own instance
        self._local = threading.local()

    def _worker_loop(self, core_id: int | None = None) -> None:
        self._local.executor = self._factory()  # one instance per thread
        super()._worker_loop(core_id)

    def start(self) -> None:
        self._active.set()
        pins = self._core_pins
        for i in range(self._worker_limit):  # type: ignore[arg-type]
            core = pins[i] if i < len(pins) else None
            self._workers.append(self._spawn(core, f"T-worker-{i}"))

    def _execute(self, entry: JobEntry) -> None:
        result = self._run_timed(entry)
        if entry.future and not entry.future.done():
            entry.future.set_result(result)


# ─────────────────────────────────────────────────────────────
# <S> SerialPool
# ─────────────────────────────────────────────────────────────

class SerialPool(BasePool):
    """
    Strict serial execution — one task at a time.
    Single worker always. worker_limit validates that the client
    acknowledged configuration; its value beyond 0 is ignored.
    User-defined core and worker_limit required.
    """
    tag = PoolTag.S

    def start(self) -> None:
        self._active.set()
        core = self._core_pins[0] if self._core_pins else None
        self._workers.append(self._spawn(core, "S-worker-0"))

    def _execute(self, entry: JobEntry) -> None:
        result = self._run_timed(entry)
        if entry.future and not entry.future.done():
            entry.future.set_result(result)


# ─────────────────────────────────────────────────────────────
# <A> AsyncPool
# ─────────────────────────────────────────────────────────────

class AsyncPool(BasePool):
    """
    One asyncio event loop per pool, running in a dedicated thread.
    Worker threads pull from the semaphore queue and submit coroutines
    to the loop via run_coroutine_threadsafe. Many coroutines run
    concurrently on a single loop.
    Sync callables run inline on the puller thread.
    User-defined cores and worker_limit required.
    """
    tag = PoolTag.A

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_thread: threading.Thread | None = None

    def _run_loop(self, core_id: int | None) -> None:
        if core_id is not None:
            self._pin_core(core_id)
        _pool_tag_local.value = self.tag  # mark: this is the A/K-pool event loop thread
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def start(self) -> None:
        self._active.set()
        pins = self._core_pins
        loop_core = pins[0] if pins else None
        self._loop_thread = threading.Thread(
            target=self._run_loop,
            args=(loop_core,),
            name=f"{self.tag}-loop",
            daemon=True,
        )
        self._loop_thread.start()
        # Wait for loop to be ready before spawning pullers
        while self._loop is None:
            time.sleep(0.001)
        for i in range(self._worker_limit):  # type: ignore[arg-type]
            core = pins[i + 1] if (i + 1) < len(pins) else None
            self._workers.append(self._spawn(core, f"{self.tag}-worker-{i}"))

    def _execute(self, entry: JobEntry) -> None:
        if self._loop is None:
            return
        if inspect.iscoroutinefunction(entry.fn):
            cf = asyncio.run_coroutine_threadsafe(
                self._run_async(entry), self._loop
            )
            try:
                result = cf.result()  # puller thread waits for coro
            except Exception as exc:
                report_fault(entry, exc)
                return
        else:
            result = self._run_timed(entry)

        if entry.future and not entry.future.done():
            entry.future.set_result(result)

    async def _run_async(self, entry: JobEntry) -> Any:
        start = time.perf_counter()
        try:
            result = await entry.fn(*entry.args, **entry.kwargs)
        finally:
            if entry.owner:
                self._registry._record_timer(
                    entry.owner, entry.method,
                    time.perf_counter() - start,
                    pool_tag=entry.pool_tag,
                )
        return result

    def stop(self) -> None:
        super().stop()
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)


# ─────────────────────────────────────────────────────────────
# <K> PureIOPool
# ─────────────────────────────────────────────────────────────

class PureIOPool(AsyncPool):
    """
    Async + sync storage-bound IO.
    Async IO runs directly on the event loop.
    Sync IO is offloaded to the loop's default thread executor so the
    loop thread is never blocked by a synchronous read/write.
    User-defined cores and worker_limit required.
    """
    tag = PoolTag.K

    async def _run_async(self, entry: JobEntry) -> Any:
        start = time.perf_counter()
        loop = asyncio.get_running_loop()
        try:
            if inspect.iscoroutinefunction(entry.fn):
                result = await entry.fn(*entry.args, **entry.kwargs)
            else:
                # Sync IO: push to thread executor, loop stays unblocked
                result = await loop.run_in_executor(
                    None,
                    functools.partial(entry.fn, *entry.args, **entry.kwargs),
                )
        finally:
            if entry.owner:
                self._registry._record_timer(
                    entry.owner, entry.method, time.perf_counter() - start
                )
        return result


# ─────────────────────────────────────────────────────────────
# <U> HarmonicPool — variable async/sync orchestration
# ─────────────────────────────────────────────────────────────

class HarmonicPool(BasePool):
    """
    Variable orchestration. Inspects each job and routes it to another
    pool according to a routing_policy the client can swap at runtime.

    routing_policy: Callable[[JobEntry], PoolTag]
        Called per job. Returns the tag of the pool that should handle it.
        Swap via set_policy() while the pool is running.

    Falls back to inline execution if the target pool is not registered.
    User-defined cores and worker_limit required.
    """
    tag = PoolTag.U

    def __init__(
            self,
            *,
            routing_policy: Callable[[JobEntry], PoolTag],
            pool_registry: "PoolRegistry",
            **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._policy = routing_policy
        self._pool_reg = pool_registry
        self._policy_lock = threading.Lock()

    def set_policy(self, policy: Callable[[JobEntry], PoolTag]) -> None:
        with self._policy_lock:
            self._policy = policy

    def start(self) -> None:
        self._active.set()
        pins = self._core_pins
        for i in range(self._worker_limit):  # type: ignore[arg-type]
            core = pins[i] if i < len(pins) else None
            self._workers.append(self._spawn(core, f"U-worker-{i}"))

    def _execute(self, entry: JobEntry) -> None:
        with self._policy_lock:
            target_tag = self._policy(entry)
        target = self._pool_reg.get(target_tag)
        if target:
            target.submit(entry)
        else:
            result = self._run_timed(entry)
            if entry.future and not entry.future.done():
                entry.future.set_result(result)


# ─────────────────────────────────────────────────────────────
# <O> StaticPool — fixed async/sync orchestration
# ─────────────────────────────────────────────────────────────

class StaticPool(BasePool):
    """
    Non-variable orchestration. Fixed routing table set at construction;
    cannot change at runtime.

    route_table: dict[str, PoolTag]
        Maps entry.method to a PoolTag. Falls back to default_tag.

    Falls back to inline execution if the target pool is not registered.
    User-defined cores and worker_limit required.
    """
    tag = PoolTag.O

    def __init__(
            self,
            *,
            route_table: dict[str, PoolTag],
            default_tag: PoolTag,
            pool_registry: "PoolRegistry",
            **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._table = route_table
        self._default = default_tag
        self._pool_reg = pool_registry

    def start(self) -> None:
        self._active.set()
        pins = self._core_pins
        for i in range(self._worker_limit):  # type: ignore[arg-type]
            core = pins[i] if i < len(pins) else None
            self._workers.append(self._spawn(core, f"O-worker-{i}"))

    def _execute(self, entry: JobEntry) -> None:
        target_tag = self._table.get(entry.method, self._default)
        target = self._pool_reg.get(target_tag)
        if target:
            target.submit(entry)
        else:
            result = self._run_timed(entry)
            if entry.future and not entry.future.done():
                entry.future.set_result(result)


# ─────────────────────────────────────────────────────────────
# PoolRegistry — singleton routing surface
# ─────────────────────────────────────────────────────────────

class PoolRegistry:
    """
    Singleton. Holds all active pools, owns the BusGraph, routes jobs.

    Flow:
        submit(entry)
            → BusGraph.submit() gates by coordinate (hold/reject/dispatch)
            → _route(entry) pushes to the correct pool's SemaphoreQueue
            → pool worker executes
            → entry.on_complete() fires
            → BusGraph.complete() advances the bus if grouped

    entry.on_complete is set by this registry automatically on submit
    for any grouped task — clients don't need to manage it.
    """

    _inst: PoolRegistry | None = None
    _boot_lock: threading.Lock = threading.Lock()

    def __init__(self, bus_mode: BusMode = BusMode.HOLD) -> None:
        self._pools: dict[PoolTag, BasePool] = {}
        self._bus = BusGraph(mode=bus_mode)
        self._lock = threading.Lock()
        self._timer_chains: dict[str, ProducerChain] = {}

    @classmethod
    def instance(cls, bus_mode: BusMode = BusMode.HOLD) -> "PoolRegistry":
        if cls._inst is None:
            with cls._boot_lock:
                if cls._inst is None:
                    cls._inst = cls(bus_mode=bus_mode)
        assert cls._inst is not None
        return cls._inst

    def timer_chain(self, tag_name: str) -> ProducerChain | None:
        return self._timer_chains.get(f"timers.{tag_name}")

    # ── Pool management ───────────────────────────────────────

    def register_pool(self, pool: BasePool) -> None:
        with self._lock:
            self._pools[pool.tag] = pool

    def get(self, tag: PoolTag) -> BasePool | None:
        with self._lock:
            return self._pools.get(tag)

    # ── Coordinate registration ───────────────────────────────

    def register_coordinate(self, group: int, order: float) -> None:
        """Called at @certify time for any method with group+order set."""
        self._bus.register(group, order)

    # ── Job submission ────────────────────────────────────────

    def submit(self, entry: JobEntry) -> str:
        """
        Gate through BusGraph, auto-wire on_complete for grouped tasks,
        then route to the correct pool.
        """
        coord = entry.coordinate
        if coord is not None:
            _coord: tuple[int, float] = coord
            original_hook = entry.on_complete  # always a CompletionHook, never None

            def _complete() -> None:
                self._bus.complete(*_coord, dispatch_fn=self._route)
                original_hook.fire()

            entry.on_complete = CompletionHook(_complete)

        return self._bus.submit(entry, self._route)

    def _route(self, entry: JobEntry) -> None:
        pool = self._pools.get(entry.pool_tag)
        if pool is None:
            raise PoolNotReadyError(
                f"Pool <{entry.pool_tag}> is not registered. "
                f"Call register_pool() before submitting."
            )
        pool.submit(entry)

    # ── Lifecycle ─────────────────────────────────────────────

    def start_all(self) -> None:
        with self._lock:
            for pool in self._pools.values():
                pool.start()

    def stop_all(self) -> None:
        with self._lock:
            for pool in self._pools.values():
                pool.stop()

    @property
    def timer_chains(self):
        return self._timer_chains
