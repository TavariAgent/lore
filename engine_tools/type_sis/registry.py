# registry.py
"""
Type Sister registry — TypeRegistry, TypeVariable, ProducerChain and the
consumer portal. Framework modules (pools, certify, boundary) import from
here; clients import from type_sis, which re-exports everything.

Python 3.14 GIL-free:
    python -X gil=0 your_app.py
    PYTHON_GIL=0 python your_app.py
"""

from __future__ import annotations

import sys as _sys
import sysconfig as _sysconfig
from collections.abc import Callable


def _check_free_threading() -> None:
    gil_disabled_build = bool(_sysconfig.get_config_var("Py_GIL_DISABLED"))

    if not gil_disabled_build:
        print(
            "[type_sis] WARNING: Not running on a free-threaded CPython build.\n"
            "           Thread pools will GIL-serialize and won't run truly in parallel.\n"
            "           Install the free-threaded build: python.org → 'with experimental free-threading'."
        )
        return

    # Build is capable — check if it's actually active
    if hasattr(_sys, "_is_gil_enabled") and _sys._is_gil_enabled():
        print(
            "[type_sis] WARNING: Free-threaded build detected but GIL is still active.\n"
            "           Launch with: PYTHON_GIL=0 python app.py  or  python -X gil=0 app.py"
        )


_check_free_threading()

import inspect
import math
import threading
import time
from array import array
from collections import deque
import types
import typing
from dataclasses import dataclass, field
from typing import Any, ClassVar

__all__ = [
    "TypeVariable",
    "TypeRegistry",
    "MethodRecord",
    "JobTimer",
    "ViabilityError",
    "ViabilityChecker",
    "consumer_portal",
    "ProducerChain",
    "peek",
    "peek_version",
    "gc",
    "timers",
    "timer_tallies",
    "TimerTally",
    "add_timer_listener",
]


# ─────────────────────────────────────────────────────────────
# Exceptions
# ─────────────────────────────────────────────────────────────

class ViabilityError(TypeError):
    """Raised when certified type coexistence rules are violated at call time."""


# ─────────────────────────────────────────────────────────────
# ChainEntry
# ─────────────────────────────────────────────────────────────

@dataclass(slots=True)
class ChainEntry:
    value: Any
    timestamp: float = field(default_factory=time.monotonic)
    version: int | None = None  # the value's own version when it carries one (_version_of), read once at push


def _version_of(value: Any) -> int | None:
    """
    A value's version when it carries one: an attribute named `version` holding an int (a packet's publish count).
    Anything else is no version (no such attribute, None, a bool, a float, a string, a numpy integer), and the value
    is a plain one, compared with ==.
    """
    version = getattr(value, "version", None)
    return version if type(version) is int else None


# ─────────────────────────────────────────────────────────────
# ProducerChain
# ─────────────────────────────────────────────────────────────

class ProducerChain:
    """
    Growing chain of unique results keyed by consumer_key.

    - Head     : latest accepted value.
    - Previous : value before head — always retained.
    - Duplicate: discarded on push (checked against head only).
                 Versioned values (an int `version` attribute, see _version_of) are duplicates when their versions
                 are equal, and nothing else about them is compared: a packet carrying arrays is never walked, and
                 its own __eq__ is never called. Plain values are duplicates when head == value. A versioned value
                 after a plain head, or a plain one after a versioned head, is never a duplicate.
    - GC       : flush() clears all; flush_down_to(n) keeps latest n.

    Thread-safe: owns a per-chain Lock.
    """

    __slots__ = ("key", "_entries", "_lock")

    def __init__(self, key: str) -> None:
        self.key = key
        self._entries: list[ChainEntry] = []
        self._lock = threading.Lock()

    # ── Write ────────────────────────────────────────────────

    def push(self, value: Any) -> bool:
        """Append if unique against head (by version when both carry one, by == when neither does).
        True = accepted, False = discarded."""
        version = _version_of(value)
        with self._lock:
            if self._entries:
                head = self._entries[-1]
                if version is not None and head.version is not None:
                    if head.version == version:
                        return False
                elif version is None and head.version is None and head.value == value:
                    return False
            self._entries.append(ChainEntry(value=value, version=version))
            return True

    # ── Read ─────────────────────────────────────────────────

    def head(self) -> Any:
        with self._lock:
            return self._entries[-1].value if self._entries else None

    def head_version(self) -> int | None:
        """The head's version, or None: nothing on the chain, or its head is a plain value."""
        with self._lock:
            return self._entries[-1].version if self._entries else None

    def previous(self) -> Any:
        with self._lock:
            return self._entries[-2].value if len(self._entries) >= 2 else None

    def snapshot(self) -> list[Any]:
        """Full chain as plain values — safe copy."""
        with self._lock:
            return [e.value for e in self._entries]

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    # ── GC ───────────────────────────────────────────────────

    def flush(self) -> None:
        with self._lock:
            self._entries.clear()

    def flush_down_to(self, retain: int) -> None:
        """Keep the latest `retain` entries, drop the rest."""
        with self._lock:
            if len(self._entries) > retain:
                self._entries = self._entries[-retain:]


# ─────────────────────────────────────────────────────────────
# TypeVariable  — certified class-level descriptor
# ─────────────────────────────────────────────────────────────

class TypeVariable:
    """
    Descriptor for certified class attributes.

    Stable (default):
        Mirrors each assignment into the TypeRegistry's class mirror so
        type_sis always holds the current value alongside the live instance.

    Mutable (mutable=True, producer_key="..."):
        Routes each assignment into a ProducerChain under producer_key,
        making the full mutation history queryable from type_sis.

    Registered into TypeRegistry at class-definition time via __set_name__,
    before any instance is ever created.
    """

    def __init__(
            self,
            *,
            mutable: bool = False,
            producer_key: str | None = None,
            default: Any = None,
    ) -> None:
        self.mutable = mutable
        self.producer_key = producer_key
        self.default = default
        self._attr_name: str = ""
        self._storage_key: str = ""  # mangled key in instance __dict__
        self._class_mirror: dict[type, Any] = {}
        self._mirror_lock = threading.Lock()

    def __set_name__(self, owner: type, name: str) -> None:
        self._attr_name = name
        self._storage_key = f"_typesis_{name}"
        TypeRegistry._instance()._register_var(owner.__qualname__, name, self)

    def __get__(self, obj: Any, objtype: type | None = None) -> Any:
        if obj is None:
            if objtype is None:
                return self.default
            with self._mirror_lock:
                return self._class_mirror.get(objtype, self.default)
        return obj.__dict__.get(self._storage_key, self.default)

    def __set__(self, obj: Any, value: Any) -> None:
        obj.__dict__[self._storage_key] = value
        if self.mutable and self.producer_key:
            TypeRegistry._instance()._push_to_chain(self.producer_key, value)
        else:
            with self._mirror_lock:
                self._class_mirror[type(obj)] = value


# ─────────────────────────────────────────────────────────────
# Records
# ─────────────────────────────────────────────────────────────

@dataclass
class MethodRecord:
    """Everything @certify knows about a method at registration time."""
    owner: str
    name: str
    group: int | None
    order: float | int | None
    producer: bool
    consumer_key: str | None
    seed: Any
    return_annotation: Any
    param_annotations: dict[str, Any]
    is_async: bool
    readiness: str = "pending"  # pending | ready | no_annotation
    pool_tag: str | None = None


@dataclass(slots=True)
class JobTimer:
    """Fractional-second duration record for one completed job."""
    key: str  # "Owner.method_name"
    duration: float  # perf_counter() delta in seconds
    timestamp: float = field(default_factory=time.monotonic)


TIMERS_KEPT = 4096  # the newest job records kept as objects (timers()). Every job is counted in its method's tally
# (timer_tallies()) whatever its age: a record a job, kept for good, was a third of what the collector walked after
# a few minutes and grew for as long as the program ran, and the collector's pause grows with what it walks.
CHAIN_TIMERS_KEPT = 512  # and the newest kept on each pool's timer chain (it is cut back to this at twice it)
_TALLY_PER_DECADE = 16  # a tally's buckets: 16 a decade (each 15% wide) from a microsecond to a hundred seconds
_TALLY_BUCKETS = 8 * _TALLY_PER_DECADE


class TimerTally:
    """Every job of one method, in a fixed size: how many, their total and longest, and a histogram for quantiles."""

    __slots__ = ("count", "total", "worst", "_hist")

    def __init__(self) -> None:
        self.count = 0
        self.total = 0.0
        self.worst = 0.0
        self._hist = array("q", bytes(8 * _TALLY_BUCKETS))

    def add(self, duration: float) -> None:
        self.count += 1
        self.total += duration
        self.worst = max(self.worst, duration)
        b = int((math.log10(max(duration, 1.0e-6)) + 6.0) * _TALLY_PER_DECADE)
        self._hist[min(max(b, 0), _TALLY_BUCKETS - 1)] += 1

    def quantile(self, q: float) -> float:
        """Seconds under which the fraction q of the jobs ran: the middle of its bucket, so within 8%; never over the longest."""
        want = q * self.count
        seen = 0
        for b, n in enumerate(self._hist):
            seen += n
            if n and seen >= want:
                return min(self.worst, 10.0 ** ((b + 0.5) / _TALLY_PER_DECADE - 6.0))
        return self.worst


# ─────────────────────────────────────────────────────────────
# ViabilityChecker  — runtime coexistence guard
# ─────────────────────────────────────────────────────────────

class ViabilityChecker:
    """
    Called by @certify at invocation time before the method runs.

    Stage 1 (now):  corrupt Var detection — None where annotation forbids it.
    Stage 2+ (next): full type coexistence rules between Vars.
    """

    @staticmethod
    def _allows_none(annotation: Any) -> bool:
        """True if the annotation legally permits a None value."""
        if annotation is None or annotation is type(None) or annotation is Any or annotation is object:
            return True
        if isinstance(annotation, str):  # never evaluated (from __future__ import annotations): read, not judged
            return any(word in annotation for word in ("None", "Optional", "Any", "object"))
        if isinstance(annotation, typing.TypeAliasType):
            return ViabilityChecker._allows_none(annotation.__value__)
        origin = getattr(annotation, "__origin__", None)
        ann_args = getattr(annotation, "__args__", ())
        # typing.Optional[X] / typing.Union[X, None]
        if origin is typing.Union and type(None) in ann_args:
            return True
        # PEP 604: X | None  (types.UnionType, Python 3.10+)
        if isinstance(annotation, types.UnionType) and type(None) in ann_args:
            return True
        return False

    @staticmethod
    def check(record: MethodRecord, bound: inspect.BoundArguments) -> None:
        for name, annotation in record.param_annotations.items():
            if annotation is inspect.Parameter.empty:
                continue
            value = bound.arguments.get(name, inspect.Parameter.empty)
            if value is inspect.Parameter.empty or value is not None:
                continue
            # value is None — verify the annotation allows it
            if not ViabilityChecker._allows_none(annotation):
                raise ViabilityError(
                    f"{record.owner}.{record.name}: parameter '{name}' "
                    f"received None but {annotation!r} does not permit it."
                )


# ─────────────────────────────────────────────────────────────
# TypeRegistry  — singleton absorption surface
# ─────────────────────────────────────────────────────────────

class TypeRegistry:
    """
    Singleton. Absorbs all certified method signatures and TypeVariables.
    Owns every ProducerChain and JobTimer.
    Thread-safe under Python 3.14 free-threading.
    """

    _inst: ClassVar[TypeRegistry | None] = None
    _boot_lock: ClassVar[threading.Lock] = threading.Lock()

    def __init__(self) -> None:
        self._methods: dict[str, MethodRecord] = {}
        self._base: dict[str, Any] = {}  # the base table: "Owner.method_name" -> certify.Passage, written once
        self._vars: dict[str, list[str]] = {}
        self._chains: dict[str, ProducerChain] = {}
        self._timers: deque[tuple[str, float, float]] = deque(maxlen=TIMERS_KEPT)  # the newest: key, seconds, when
        self._tallies: dict[str, TimerTally] = {}  # every job, by "Owner.method_name"
        self._activated: set[str] = set()  # class qualnames
        self._activation_hooks: list[Callable[[str], None]] = []
        self._lock = threading.Lock()
        self._timer_chains: dict[str, ProducerChain] = {}
        # Timer listeners: called on every recorded job time with (owner, method, seconds, pool tag or None), on the
        # thread that ran the job. A running profiler (core/profiler.py) hangs off this; the list is read without the
        # lock, so add listeners at start and never remove them while jobs run.
        self._timer_listeners: list[Callable[[str, str, float, str | None], None]] = []

    @classmethod
    def _instance(cls) -> TypeRegistry:
        if cls._inst is None:
            with cls._boot_lock:
                if cls._inst is None:
                    cls._inst = cls()

        assert cls._inst is not None
        return cls._inst

    # ── Registration ──────────────────────────────────────────

    def _register_method(self, record: MethodRecord) -> None:
        key = f"{record.owner}.{record.name}"
        with self._lock:
            self._methods[key] = record
            if record.producer and record.consumer_key:
                if record.consumer_key not in self._chains:
                    self._chains[record.consumer_key] = ProducerChain(record.consumer_key)

    def _register_var(
            self, owner_qualname: str, var_name: str, _descriptor: TypeVariable
    ) -> None:
        with self._lock:
            self._vars.setdefault(owner_qualname, []).append(var_name)

    def _register_activation_hook(self, hook: Callable[[str], None]) -> None:
        with self._lock:
            self._activation_hooks.append(hook)

    def _activate_class(self, owner_qualname: str) -> None:
        with self._lock:
            self._activated.add(owner_qualname)
            hooks = list(self._activation_hooks)
        for hook in hooks:
            hook(owner_qualname)

    # ── Chain ops ─────────────────────────────────────────────

    def _push_to_chain(self, key: str, value: Any) -> bool:
        with self._lock:
            if key not in self._chains:
                self._chains[key] = ProducerChain(key)
            chain = self._chains[key]
        return chain.push(value)  # chain has its own lock

    def _get_chain(self, key: str) -> ProducerChain | None:
        with self._lock:
            return self._chains.get(key)

    # ── Job timers ────────────────────────────────────────────

    def _record_timer(
            self,
            owner: str,
            method: str,
            duration: float,
            pool_tag: str | None = None,
    ) -> None:
        key, at = f"{owner}.{method}", time.monotonic()
        with self._lock:
            self._timers.append((key, duration, at))  # made into a JobTimer when somebody reads it
            tally = self._tallies.get(key)
            if tally is None:
                tally = self._tallies[key] = TimerTally()
            tally.add(duration)
        for listen in self._timer_listeners:
            listen(owner, method, duration, pool_tag)
        if pool_tag is not None:
            # lazy import — PoolRegistry is a singleton already alive by the time
            # any timer fires, so there's no circular init risk here
            from .pools import PoolRegistry
            reg = PoolRegistry.instance()
            ck = f"timers.{pool_tag}"
            if ck not in reg.timer_chains:
                reg.timer_chains[ck] = ProducerChain(ck)
            chain = reg.timer_chains[ck]
            chain.push(JobTimer(key, duration, at))
            if len(chain) > 2 * CHAIN_TIMERS_KEPT:  # a pool's chain of timers is a window too, not the whole session
                chain.flush_down_to(CHAIN_TIMERS_KEPT)

    def timers(self, key: str | None = None) -> list[JobTimer]:
        """The newest TIMERS_KEPT timers, or those of them with this 'Owner.method_name' key. For every job since
        the start, by method, see timer_tallies()."""
        with self._lock:
            kept = list(self._timers)
        return [JobTimer(*each) for each in kept if key is None or each[0] == key]

    def timer_tallies(self) -> dict[str, TimerTally]:
        """Every job since the start, tallied by 'Owner.method_name': count, total, worst, quantile(q)."""
        with self._lock:
            return dict(self._tallies)

    def add_timer_listener(self, listen: Callable[[str, str, float, str | None], None]) -> None:
        """Hear every job time as it is recorded: (owner, method, seconds, pool tag or None for a certified call)."""
        with self._lock:
            self._timer_listeners = [*self._timer_listeners, listen]  # a new list: readers never see it half-built

    # ── GC ────────────────────────────────────────────────────

    def gc_instant(self, key: str) -> None:
        chain = self._get_chain(key)
        if chain:
            chain.flush()

    def gc_batch(self, key: str, retain: int = 1) -> None:
        chain = self._get_chain(key)
        if chain:
            chain.flush_down_to(retain)

    # ── Readiness pre-step ────────────────────────────────────

    def run_readiness(self, owner: str | None = None) -> dict[str, str]:
        """
        Static annotation scan across registered methods.
        Pass owner qualname to scope to one class, or None for all.
        """
        with self._lock:
            snapshot = dict(self._methods)

        if owner:
            snapshot = {k: v for k, v in snapshot.items() if k.startswith(f"{owner}.")}

        for record in snapshot.values():
            if record.return_annotation is inspect.Parameter.empty:
                record.readiness = "no_annotation"
            else:
                record.readiness = "ready"

        return {k: v.readiness for k, v in snapshot.items()}

    @property
    def methods(self):
        return self._methods

    @property
    def lock(self):
        return self._lock

    @property
    def activated(self):
        return self._activated


# ─────────────────────────────────────────────────────────────
# Public surface  — what client code imports from type_sis
# ─────────────────────────────────────────────────────────────

async def consumer_portal(key: str, *, previous: bool = False) -> Any:
    """
    Async direct line into a producer chain. No marking on the consuming side.

    key      — consumer_key the producer registered under
    previous — True to get the result before the latest
    """
    chain = TypeRegistry._instance()._get_chain(key)
    if chain is None:
        return None
    return chain.previous() if previous else chain.head()


def peek(key: str, *, previous: bool = False) -> Any:
    """Sync equivalent of consumer_portal for non-async contexts."""
    chain = TypeRegistry._instance()._get_chain(key)
    if chain is None:
        return None
    return chain.previous() if previous else chain.head()


def peek_version(key: str) -> int | None:
    """
    The version of the chain's head, without taking the head: "has it moved since the version I hold?"
    None when there is no such chain, nothing is on it, or its head is a plain value (one with no int `version`).
    """
    chain = TypeRegistry._instance()._get_chain(key)
    return chain.head_version() if chain is not None else None


def gc(key: str, *, mode: str = "instant", retain: int = 1) -> None:
    """
    Public GC call.
    mode='instant' — flush chain entirely
    mode='batch'   — keep latest `retain` entries
    """
    reg = TypeRegistry._instance()
    match mode:
        case "instant":
            reg.gc_instant(key)
        case "batch":
            reg.gc_batch(key, retain=retain)
        case _:
            raise ValueError(f"Unknown GC mode {mode!r}. Use 'instant' or 'batch'.")


def timers(key: str | None = None) -> list[JobTimer]:
    """Query the newest job timers (TIMERS_KEPT of them). Returns all of those if key is None."""
    return TypeRegistry._instance().timers(key)


def timer_tallies() -> dict[str, TimerTally]:
    """Every job since the start, tallied by 'Owner.method_name'."""
    return TypeRegistry._instance().timer_tallies()


def add_timer_listener(listen: Callable[[str, str, float, str | None], None]) -> None:
    """Hear every job time as it is recorded (TypeRegistry.add_timer_listener)."""
    TypeRegistry._instance().add_timer_listener(listen)
