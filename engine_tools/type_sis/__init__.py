# type_sis/__init__.py
"""
Type Sister — sister container and sole public import surface.

All certified signatures, TypeVariables, producer chains, job timers,
and the consumer portal are re-exported here. Clients import from type_sis
instead of each other to get the hoisted view of everything certified.

Import order matters: registry first, boundary last (after pools).

Python 3.14 GIL-free:
    python -X gil=0 your_app.py
    PYTHON_GIL=0 python your_app.py
"""

from .registry import (
    TypeVariable, TypeRegistry, MethodRecord, JobTimer,
    ViabilityError, ViabilityChecker,
    consumer_portal, peek, peek_version, gc, timers, timer_tallies, TimerTally,
)
from .pools import (
    BusMode, PoolTag,
    BusSequenceError, PoolNotReadyError,
    JobEntry, SemaphoreQueue, BusGraph,
    IdempotentPool, ProtocolPool, CommandPool, DirectTypePool,
    SerialPool, AsyncPool, PureIOPool, HarmonicPool, StaticPool,
    PoolRegistry, PoolFault, FAULT_KEY,
)
from .certify import LossMode, Passage, base_table, certify, certify_class, fire, fire_while
from .cleanup import Cleanup, CleanupTally, cleanup
from .boundary import EventLine, Boundary, activate

__all__ = [
    # registry
    "TypeVariable", "TypeRegistry", "MethodRecord", "JobTimer",
    "ViabilityError", "ViabilityChecker",
    "consumer_portal", "peek", "peek_version", "gc", "timers", "timer_tallies", "TimerTally",
    # cleanup
    "Cleanup", "CleanupTally", "cleanup",
    # pools
    "BusMode", "PoolTag",
    "BusSequenceError", "PoolNotReadyError",
    "JobEntry", "SemaphoreQueue", "BusGraph",
    "IdempotentPool", "ProtocolPool", "CommandPool", "DirectTypePool",
    "SerialPool", "AsyncPool", "PureIOPool", "HarmonicPool", "StaticPool",
    "PoolRegistry", "PoolFault", "FAULT_KEY",
    # certify
    "LossMode", "Passage", "base_table", "certify", "certify_class", "fire", "fire_while",
    # boundary
    "EventLine", "Boundary", "activate",
]
