# boundary.py
"""
Type Sister — execution boundary and main event line.

EventLine    : daemon thread; fires on each @certify_class activation;
               registers all group/order coordinates into BusGraph
               and pre-warms pools referenced by certified methods.
               Handles late imports naturally — always listening.

Boundary[T]  : Generic transparent wrapper around a certified instance.
               Intercepts calls, reads the MethodRecord from TypeRegistry,
               routes through the correct pool automatically.
               Uncertified methods and pool-less methods pass through unchanged.
               Uses Boundary(obj, group, order) when given, else each
               method's own @certify(group, order).
               Async methods return coroutines; sync methods block on Future.

activate()   : Start the EventLine. Auto-called at boundary import.
               Idempotent — safe to call multiple times.
"""

from __future__ import annotations

import asyncio
import threading
from concurrent.futures import Future
from typing import Any, Generic, TypeVar


from .pools import PoolRegistry, PoolTag, JobEntry
from .registry import TypeRegistry, MethodRecord

T = TypeVar("T")

__all__ = ["EventLine", "Boundary", "activate"]


# ─────────────────────────────────────────────────────────────
# EventLine — main event line daemon
# ─────────────────────────────────────────────────────────────

class EventLine:
    """
    Daemon thread. Registers itself as an activation hook in TypeRegistry
    and processes each newly certified class as it arrives.

    Per activation:
        1. Walk the class's registered MethodRecords.
        2. Register all (group, order) coordinates with BusGraph.
        3. Pre-warm any referenced pool that isn't already running.

    Late imports are handled naturally — the hook fires regardless of
    when the module is imported relative to startup.
    """

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._running = threading.Event()
        self._queue: list[str] = []
        self._queue_lock = threading.Lock()
        self._signal = threading.Event()
        self._warmed: set[str] = set()  # pool tag strings
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._running.set()
            self._thread = threading.Thread(
                target=self._run,
                name="type-sis-event-line",
                daemon=True,
            )
            self._thread.start()

        # Register with TypeRegistry so future activations wake us
        TypeRegistry._instance()._register_activation_hook(self._enqueue)

        # Process any classes already certified before we started
        # (imported before boundary.py was imported)
        reg = TypeRegistry._instance()
        with reg._lock:
            already = set(reg.activated)
        for owner in already:
            self._process(owner)

    def stop(self) -> None:
        self._running.clear()
        self._signal.set()  # unblock the wait

    def _enqueue(self, owner: str) -> None:
        """Called by TypeRegistry hook on each @certify_class activation."""
        with self._queue_lock:
            self._queue.append(owner)
        self._signal.set()

    def _run(self) -> None:
        while self._running.is_set():
            self._signal.wait(timeout=0.1)
            self._signal.clear()

            with self._queue_lock:
                pending = list(self._queue)
                self._queue.clear()

            for owner in pending:
                self._process(owner)

    def _process(self, owner: str) -> None:
        reg = TypeRegistry._instance()
        pool_reg = PoolRegistry.instance()

        with reg.lock:
            records = [
                r for r in reg.methods.values()
                if r.owner == owner
            ]

        for record in records:
            # Register coordinate with BusGraph if group + order are both set
            if record.group is not None and record.order is not None:
                pool_reg.register_coordinate(record.group, record.order)

            # Pre-warm referenced pool if not already running
            if record.pool_tag is not None:
                self._maybe_warm(record.pool_tag, pool_reg)

    def _maybe_warm(self, tag_str: str, pool_reg: PoolRegistry) -> None:
        with self._lock:
            if tag_str in self._warmed:
                return
            try:
                tag = PoolTag(tag_str)
                pool = pool_reg.get(tag)
                if pool is not None:
                    if not pool.active.is_set():
                        pool.start()
                    self._warmed.add(tag_str)
            except ValueError:
                pass  # unknown tag — DirectTypePool or user-extended tag


# ─────────────────────────────────────────────────────────────
# Module-level singleton + activate()
# ─────────────────────────────────────────────────────────────

_event_line = EventLine()


def activate() -> None:
    """
    Start the EventLine.
    Called automatically when boundary is imported.
    Idempotent — subsequent calls are no-ops.
    """
    _event_line.start()


# Auto-start at import time
activate()


# ─────────────────────────────────────────────────────────────
# Boundary[T] — transparent generic dispatch wrapper
# ─────────────────────────────────────────────────────────────

class Boundary(Generic[T]):
    """
    Transparent wrapper around a certified class instance.

    Attribute access passes through to the underlying object for
    non-callable attributes and for methods with no pool assigned.

    For methods with a pool_tag in their MethodRecord:
        Sync  → routes through pool, blocks on Future, returns result.
        Async → routes through pool, returns awaitable coroutine.

    The type interface is the only surface the client touches.
    No pool selection, no Future management, no mode flags on their side.

    Usage:
        pipeline = Boundary(Pipeline())
        result   = pipeline.process("hello")    # routed through pool
        pipeline.log("done")                    # pass-through (no pool)

        # Async:
        result = await pipeline.fetch(url)
    """

    __slots__ = ("_obj", "_owner", "_reg", "_pool_reg", "_cache", "_cache_lock", "_group", "_order")

    def __init__(self,
                 obj: T,
                 group: int | None = None,
                 order: float | int | None = None,
                 ) -> None:
        object.__setattr__(self, "_obj", obj)
        object.__setattr__(self, "_owner", type(obj).__qualname__)
        object.__setattr__(self, "_reg", TypeRegistry._instance())
        object.__setattr__(self, "_pool_reg", PoolRegistry.instance())
        object.__setattr__(self, "_cache", {})
        object.__setattr__(self, "_cache_lock", threading.Lock())
        object.__setattr__(self, "_group", group)
        object.__setattr__(self, "_order", order)

    def __getattr__(self, name: str) -> Any:
        group = object.__getattribute__(self, "_group")
        order = object.__getattribute__(self, "_order")
        cache = object.__getattribute__(self, "_cache")
        cache_lock = object.__getattribute__(self, "_cache_lock")

        # ── Cache hit ─────────────────────────────────────────
        with cache_lock:
            if name in cache:
                return cache[name]

        obj = object.__getattribute__(self, "_obj")
        owner = object.__getattribute__(self, "_owner")
        reg = object.__getattribute__(self, "_reg")
        pool_reg = object.__getattribute__(self, "_pool_reg")

        attr = getattr(obj, name)

        # Non-callables never cache — they can mutate on the instance
        if not callable(attr):
            return attr

        key = f"{owner}.{name}"
        record: MethodRecord | None = reg._methods.get(key)

        # No record or no pool — cache the bound method as-is
        if record is None or record.pool_tag is None:
            with cache_lock:
                cache[name] = attr
            return attr

        try:
            tag = PoolTag(record.pool_tag)
        except ValueError:
            with cache_lock:
                cache[name] = attr
            return attr

        # Instance coordinate wins; without one, use the method's own @certify(group, order)
        if group is None:
            group, order = record.group, record.order

        # ── Build dispatch wrapper then cache it ──────────────

        if record.is_async:
            async def _async_dispatch(*args: Any, **kwargs: Any) -> Any:
                fut: Future[Any] = Future()
                entry = JobEntry(
                    fn=attr,
                    args=args,
                    kwargs=kwargs,
                    pool_tag=tag,
                    group=group,
                    order=order,
                    owner=owner,
                    method=name,
                    future=fut,
                )
                pool_reg.submit(entry)
                return await asyncio.wrap_future(fut)

            with cache_lock:
                cache[name] = _async_dispatch
            return _async_dispatch

        def _sync_dispatch(*args: Any, **kwargs: Any) -> Any:
            fut: Future[Any] = Future()
            entry = JobEntry(
                fn=attr,
                args=args,
                kwargs=kwargs,
                pool_tag=tag,
                group=group,
                order=order,
                owner=owner,
                method=name,
                future=fut,
            )
            pool_reg.submit(entry)
            return fut.result()

        with cache_lock:
            cache[name] = _sync_dispatch
        return _sync_dispatch

    def __setattr__(self, name: str, value: Any) -> None:
        obj = object.__getattribute__(self, "_obj")
        setattr(obj, name, value)

    def cache_clear(self, name: str | None = None) -> None:
        """
        Public invalidation. Pass a method name to drop one entry,
        or None to flush the whole cache.
        Useful when a TypeVariable mutation changes dispatch behavior
        and the client wants to force a fresh lookup.
        """
        cache = object.__getattribute__(self, "_cache")
        cache_lock = object.__getattribute__(self, "_cache_lock")
        with cache_lock:
            if name is None:
                cache.clear()
            else:
                cache.pop(name, None)

    def __repr__(self) -> str:
        obj = object.__getattribute__(self, "_obj")
        cache = object.__getattribute__(self, "_cache")
        return f"Boundary({obj!r}, cached={list(cache.keys())})"
