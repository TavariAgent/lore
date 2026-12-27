# certify.py
"""
@certify       — method decorator: feeds TypeRegistry, wraps execution.
@certify_class — class decorator: activates the class and runs readiness pre-step.

LossMode is defined here and applied to the producer's chain after each result is pushed (_post_result).
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import threading
import time
from enum import StrEnum
from typing import Any, Callable, TypeVar, cast, overload

from .pools import PoolTag, _pool_tag_local, JobEntry, PoolRegistry
from .registry import TypeRegistry, MethodRecord, ViabilityChecker

F = TypeVar("F", bound=Callable[..., Any])

__all__ = ["LossMode", "certify", "certify_class"]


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
    """

    def _decorate(fn: F) -> F:
        _owner = fn.__qualname__.rsplit(".", 1)[0] if "." in fn.__qualname__ else "<module>"
        _sig = inspect.signature(fn)
        _is_async = inspect.iscoroutinefunction(fn)
        _registry = TypeRegistry._instance()

        record = MethodRecord(
            owner=_owner,
            name=fn.__name__,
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

        # ── Async wrapper ────────────────────────────────────
        if _is_async:
            @functools.wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                bound = _sig.bind(*args, **kwargs)
                bound.apply_defaults()
                ViabilityChecker.check(record, bound)
                _pre_call()
                start = time.perf_counter()
                _current_tag = getattr(_pool_tag_local, "value", None)
                try:
                    if pool is not None and _current_tag != pool:
                        # Not on this pool's own thread — route to pool.
                        import concurrent.futures
                        fut: concurrent.futures.Future[Any] = concurrent.futures.Future()
                        entry = JobEntry(
                            fn=fn, args=args, kwargs=kwargs,
                            pool_tag=pool, group=group, order=order,
                            owner=_owner, method=fn.__name__, future=fut,
                        )
                        PoolRegistry.instance().submit(entry)
                        result = await asyncio.wrap_future(fut)  # fix: was missing await
                    else:
                        # Already on this pool's thread (or no pool) — run inline.
                        result = await fn(*args, **kwargs)  # fix: was missing await
                finally:
                    _registry._record_timer(_owner, fn.__name__, time.perf_counter() - start)
                    _clear_static()
                _post_result(result)
                return result

            return cast(F, async_wrapper)

        # ── Sync wrapper ─────────────────────────────────────
        @functools.wraps(fn)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            bound = _sig.bind(*args, **kwargs)
            bound.apply_defaults()
            ViabilityChecker.check(record, bound)
            _pre_call()
            start = time.perf_counter()
            _current_tag = getattr(_pool_tag_local, "value", None)
            try:
                if pool is not None and _current_tag != pool:
                    # Not on this pool's own thread — route to pool.
                    import concurrent.futures
                    fut: concurrent.futures.Future[Any] = concurrent.futures.Future()
                    entry = JobEntry(
                        fn=fn, args=args, kwargs=kwargs,
                        pool_tag=pool, group=group, order=order,
                        owner=_owner, method=fn.__name__, future=fut,
                    )
                    PoolRegistry.instance().submit(entry)
                    result = fut.result()  # blocks until pool completes
                else:
                    # Already on this pool's thread (or no pool) — run inline.
                    # Prevents deadlock when Boundary routes certify wrapper to the
                    # same pool the wrapper would try to re-enter (e.g. T worker_limit=1).
                    result = fn(*args, **kwargs)
            finally:
                _registry._record_timer(_owner, fn.__name__, time.perf_counter() - start)
                _clear_static()
            _post_result(result)
            return result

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
