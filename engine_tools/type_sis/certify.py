# certify.py
"""
@certify       — method decorator: feeds TypeRegistry, wraps execution.
@certify_class — class decorator: activates the class and runs readiness pre-step.
base_table()   — what certifying found out about every method, written once and only read from then on.
fire()         — a certified method as a job that nobody waits for: straight into its pool, by its row in the table.

LossMode is defined here and applied to the producer's chain after each result is pushed (_post_result).
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import threading
import time
from collections.abc import Mapping
from concurrent.futures import Future
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Callable, ParamSpec, TypeVar, cast, overload

from .pools import PoolTag, _pool_tag_local, JobEntry, PoolRegistry
from .registry import TypeRegistry, MethodRecord, ViabilityChecker

F = TypeVar("F", bound=Callable[..., Any])
P = ParamSpec("P")
R = TypeVar("R")

__all__ = ["LossMode", "Passage", "base_table", "certify", "certify_class", "fire", "fire_while"]


# ─────────────────────────────────────────────────────────────
# Loss Modes — named, mechanics wired next stage
# ─────────────────────────────────────────────────────────────

class LossMode(StrEnum):
    PROVISIONAL = "provisional"
    # Batch collector: chain trimmed to loss_limit after each push.
    # "Remembers only so much of an operation, then cleans the rest."

    STATIC = "static"
    # Latest-wins: after each result is pushed the chain is cut to that one entry, so a STATIC chain never
    # grows, its head is always the newest result, and it has no previous().
    # It is also cleared before an op when the method is re-entered on a thread whose earlier call of it is
    # still running.
    # "Grabs a task, registers it — if called again before next
    #  same-signature op, clears before that operation."


# ─────────────────────────────────────────────────────────────
# The base table — certified once, passed ever after
# ─────────────────────────────────────────────────────────────

@dataclass(frozen=True, slots=True)
class Passage:
    """One row of the base table: everything about a certified method that never changes from call to call."""
    key: str  # "Owner.method_name", as in the timers
    owner: str
    name: str
    fn: Callable[..., Any]  # as it was written
    run: Callable[..., Any]  # what a fired job runs: fn, and what a producer's chain wants after it
    pool: PoolTag | None
    group: int | None
    order: float | None
    urgent: bool
    strict: frozenset[str]  # the parameters that may not be None
    is_async: bool

    def entry(self, args: tuple[Any, ...], kwargs: dict[str, Any], *, fn: Callable[..., Any] | None = None, wanted: Callable[[], bool] | None = None,
              pool: PoolTag | None = None, owner: str = "", method: str = "") -> JobEntry:
        """A job as its pool wants it. Nothing is checked: that was done when the row was written."""
        return JobEntry(
            fn=fn or self.run, args=args, kwargs=kwargs, pool_tag=pool or self.pool or PoolTag.I, group=self.group, order=self.order,
            owner=owner or self.owner, method=method or self.name, future=Future(), urgent=self.urgent, wanted=wanted,
        )


def base_table() -> Mapping[str, Passage]:
    """Every certified method, by "Owner.method_name". To be read, not written."""
    registry = TypeRegistry._instance()
    with registry.lock:
        return MappingProxyType(dict(registry._base))


def passage_of(job: Callable[..., Any]) -> Passage | None:
    """The row of a certified function, or of a method of an object. None if it was never certified."""
    return cast("Passage | None", getattr(job, "__passage__", None))


def entry_for(job: Callable[..., Any], args: tuple[Any, ...] = (), kwargs: dict[str, Any] | None = None, *, wanted: Callable[[], bool] | None = None,
              pool: PoolTag | None = None, owner: str = "", method: str = "") -> JobEntry:
    """The job for a call: by its row if it is certified, given bare or in a `partial`, and as it stands if it is not."""
    what: Callable[..., Any] = job
    given, named = args, kwargs or {}
    if isinstance(job, functools.partial):
        bound = cast("functools.partial[Any]", job)
        what, given, named = bound.func, (*bound.args, *args), {**bound.keywords, **named}
    row = passage_of(what)
    if row is None:
        return JobEntry(fn=what, args=given, kwargs=named, pool_tag=pool or PoolTag.I, owner=owner, method=method, future=Future(), wanted=wanted)
    if row.is_async:
        raise TypeError(f"{row.key} is async: await it")
    me = getattr(what, "__self__", None)
    return row.entry(given if me is None else (me, *given), named, wanted=wanted, pool=pool, owner=owner, method=method)


def _certified(job: Callable[..., Any]) -> None:
    if passage_of(job.func if isinstance(job, functools.partial) else job) is None:
        raise TypeError(f"{job!r} is not certified, so there is no passage for it")


def fire(job: Callable[P, R], /, *args: P.args, **kwargs: P.kwargs) -> Future[R]:
    """Send a certified method to its pool (I if it names none) and go on at once. Its future has the answer when there
    is one. For whoever may not wait, like the thread that draws: calling the method itself waits."""
    _certified(job)
    entry = entry_for(job, args, kwargs)
    PoolRegistry.instance().submit(entry)
    return cast("Future[R]", entry.future)


def fire_while(wanted: Callable[[], bool], job: Callable[P, R], /, *args: P.args, **kwargs: P.kwargs) -> Future[R]:
    """The same, but the worker asks `wanted` before it begins. If nobody wants it any more the job never runs, and its
    future is cancelled. `wanted` is asked on the worker's thread, so it should only look."""
    _certified(job)
    entry = entry_for(job, args, kwargs, wanted=wanted)
    PoolRegistry.instance().submit(entry)
    return cast("Future[R]", entry.future)


def _has_none(args: tuple[Any, ...], kwargs: dict[str, Any]) -> bool:
    """By identity, never by ==, which an array answers with an array."""
    for each in args:
        if each is None:
            return True
    for each in kwargs.values():
        if each is None:
            return True
    return False


# ─────────────────────────────────────────────────────────────
# @certify — method decorator
# ─────────────────────────────────────────────────────────────

@overload
def certify(fn: F, /) -> F: ...  # bare: @certify


@overload
def certify(
        fn: None = None,
        *,
        group: int | None = None,
        order: float | None = None,
        producer: bool = False,
        consumer_key: str | None = None,
        seed: Any = None,
        loss: LossMode | None = None,
        loss_limit: int | None = None,
        pool: PoolTag | None = None,
        urgent: bool = False,
) -> Callable[[F], F]: ...  # with args: @certify(group=1)


def certify(
        fn: Callable[..., Any] | None = None,
        *,
        group: int | None = None,
        order: float | None = None,
        producer: bool = False,
        consumer_key: str | None = None,
        seed: Any = None,
        loss: LossMode | None = None,
        loss_limit: int | None = None,
        pool: PoolTag | None = None,
        urgent: bool = False,
) -> Callable[..., Any]:
    """
    Certify a method for the Type Sister interface.
    Supports bare @certify and parameterised @certify(...).
    (The overloads above are the typed contract callers see; this signature is deliberately broad, as an
    implementation's must accept every overload's arguments, and a TypeVar can't be unified across the two.)

    group        : optional group label for ordered dispatch
    order        : optional position within group
    producer     : True → return value pushed to consumer chain
    consumer_key : chain key (required when producer=True)
    seed         : retention seed passed at chain creation
    loss         : LossMode — PROVISIONAL (the newest loss_limit results are kept) | STATIC (the newest only);
                   with none given the chain keeps every result until gc() is called on it
    loss_limit   : max retained entries for PROVISIONAL mode
    pool         : the pool its calls go to. The caller waits for the answer; fire() is the way that does not
    urgent       : in that pool it goes in the fast lane, ahead of what is not (see pools.SemaphoreQueue)

    All there is to find out about a method is found out here, once, and written into the base table as its Passage.
    A call only looks whether anything it was given is None; a fired job does not even look.
    """

    def _decorate(fn: F) -> F:
        known: Passage | None = getattr(fn, "__passage__", None)
        if known is not None:  # certified before: what it was written as is certified anew, never the wrapper of a wrapper
            fn = cast(F, known.fn)
        _owner = fn.__qualname__.rsplit(".", 1)[0] if "." in fn.__qualname__ else "<module>"
        _name = fn.__name__
        _sig = inspect.signature(fn)
        _is_async = inspect.iscoroutinefunction(fn)
        _registry = TypeRegistry._instance()

        record = MethodRecord(
            owner=_owner,
            name=_name,
            group=group,
            order=order,
            producer=producer,
            consumer_key=consumer_key,
            seed=seed,
            pool_tag=str(pool) if pool is not None else None,
            return_annotation=_sig.return_annotation,
            param_annotations={
                name: param.annotation
                for name, param in _sig.parameters.items()
                if name != "self"
            },
            is_async=_is_async,
        )
        _registry._register_method(record)

        # Worked out here, once, and never on a call: which parameters may not be None, and whether one of them has
        # None for its default all the same (then even a call that gives nothing has to be looked at).
        strict = frozenset(
            name for name, annotation in record.param_annotations.items()
            if annotation is not inspect.Parameter.empty and not ViabilityChecker._allows_none(annotation)
        )
        lapse = any(_sig.parameters[name].default is None for name in strict)

        def _look(args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
            """Something is None. Find out whether it may be."""
            bound = _sig.bind(*args, **kwargs)
            bound.apply_defaults()
            ViabilityChecker.check(record, bound)

        # Per-function static-loss state — threading.local so each thread
        # tracks its own pending flag independently
        _static_local = threading.local()

        def _pre_call() -> None:
            """Loss pre-call hook. STATIC clears chain if re-entered while pending."""
            if loss == LossMode.STATIC:
                if getattr(_static_local, "pending", False) and consumer_key:
                    _registry.gc_instant(consumer_key)
                _static_local.pending = True

        def _clear_static() -> None:
            if loss == LossMode.STATIC:
                _static_local.pending = False

        def _post_result(result: Any) -> None:
            """Push to producer chain and apply post-call loss trimming."""
            if producer and consumer_key is not None:
                _registry._push_to_chain(consumer_key, result)
                if loss == LossMode.PROVISIONAL and loss_limit is not None:
                    _registry.gc_batch(consumer_key, retain=loss_limit)
                elif loss == LossMode.STATIC:
                    _registry.gc_batch(consumer_key, retain=1)  # latest-wins: the chain is its newest result

        def _whole(*args: Any, **kwargs: Any) -> Any:
            """The method and what its chain wants of it, for a job that nobody waits for."""
            _pre_call()
            try:
                result = fn(*args, **kwargs)
            finally:
                _clear_static()
            _post_result(result)
            return result

        passage = Passage(
            key=f"{_owner}.{_name}", owner=_owner, name=_name, fn=fn, run=_whole if producer or loss is not None else fn,
            pool=pool, group=group, order=order, urgent=urgent, strict=strict, is_async=_is_async,
        )
        with _registry.lock:
            _registry._base[passage.key] = passage

        # ── Async wrapper ────────────────────────────────────
        if _is_async:
            @functools.wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                if strict and (lapse or _has_none(args, kwargs)):
                    _look(args, kwargs)
                _pre_call()
                start = time.perf_counter()
                _current_tag = getattr(_pool_tag_local, "value", None)
                try:
                    if pool is not None and _current_tag != pool:
                        # Not on this pool's own thread — route to pool.
                        entry = passage.entry(args, kwargs, fn=fn)
                        PoolRegistry.instance().submit(entry)
                        result = await asyncio.wrap_future(cast("Future[Any]", entry.future))  # fix: was missing await
                    else:
                        # Already on this pool's thread (or no pool) — run inline.
                        result = await fn(*args, **kwargs)  # fix: was missing await
                finally:
                    _registry._record_timer(_owner, _name, time.perf_counter() - start)
                    _clear_static()
                _post_result(result)
                return result

            setattr(async_wrapper, "__passage__", passage)
            return cast(F, async_wrapper)

        # ── Sync wrapper ─────────────────────────────────────
        @functools.wraps(fn)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            if strict and (lapse or _has_none(args, kwargs)):
                _look(args, kwargs)
            _pre_call()
            start = time.perf_counter()
            try:
                if pool is not None and getattr(_pool_tag_local, "value", None) != pool:
                    # Not on this pool's own thread — route to pool.
                    entry = passage.entry(args, kwargs, fn=fn)
                    PoolRegistry.instance().submit(entry)
                    result = cast("Future[Any]", entry.future).result()  # blocks until pool completes
                else:
                    # Already on this pool's thread (or no pool) — run inline.
                    # Prevents deadlock when Boundary routes certify wrapper to the
                    # same pool the wrapper would try to re-enter (e.g. T worker_limit=1).
                    result = fn(*args, **kwargs)
            finally:
                _registry._record_timer(_owner, _name, time.perf_counter() - start)
                _clear_static()
            _post_result(result)
            return result

        setattr(sync_wrapper, "__passage__", passage)
        return cast(F, sync_wrapper)

    if fn is not None:
        return _decorate(fn)
    return _decorate


# ─────────────────────────────────────────────────────────────
# @certify_class — class activation + readiness pre-step
# ─────────────────────────────────────────────────────────────

_C = TypeVar('_C', bound=type)


def certify_class(cls: _C) -> _C:
    """
    Class decorator. Activates the class in TypeRegistry and runs
    the static readiness pre-step across all its @certify methods
    at import time. Methods without a return annotation are flagged.
    """
    reg = TypeRegistry._instance()
    owner = cls.__qualname__

    reg._activate_class(owner)
    results = reg.run_readiness(owner=owner)

    for key, state in results.items():
        if state != "ready":
            print(f"[type_sis] READINESS — {key}: {state}")

    return cls
