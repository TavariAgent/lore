# Type Sister — Claude Reference

## What it is
Python 3.14 GIL-free threading model. Run with `python3.14t`.
Separate from tg-guard — tuned specifically for 3.14 free-threading semantics.

---

## File map

```
type_sister/
├── type_sis.py      ← sister container; sole public import surface
├── certify.py       ← @certify decorator + @certify_class
├── pools.py         ← all pool types + BusGraph + PoolRegistry
├── cleanup.py       ← the cleanup job the pool workers pass: releases by pool, the reference check, the collector's rule
└── boundary.py      ← EventLine + Boundary[T] + activate()
```

---

## type_sis.py

**Key classes:**

`TypeVariable` — descriptor for certified class attributes.
- `mutable=False` (default): stable; mirrors each assignment into `TypeRegistry`
- `mutable=True, producer_key="key"`: routes each assignment into a `ProducerChain`
- Registered into `TypeRegistry` at class-definition time via `__set_name__`

`ProducerChain` — growing chain of unique results per `consumer_key`.
- Deduplicates against head on push: by version when both the value and the head carry one (an int `version`
  attribute, a packet's publish count; nothing else about them is compared), by `==` when neither does; one of
  each is never a duplicate
- `head()` / `head_version()` / `previous()` / `snapshot()`
- `flush()` / `flush_down_to(retain)`
- Thread-safe, per-chain lock

`TypeRegistry` — singleton absorption surface.
- Absorbs all certified method signatures and TypeVariables
- Owns every ProducerChain and JobTimer
- `_register_method(record)` / `_register_var(owner, name, descriptor)`
- `_activate_class(owner)` — fires activation hooks (EventLine listens here)
- `_push_to_chain(key, value)` / `_get_chain(key)`
- `_record_timer(owner, method, duration)`
- `run_readiness(owner)` — static annotation scan; flags missing return annotations

`ViabilityChecker` — runtime coexistence guard.
- Checks None against non-nullable annotations before method runs
- Raises `ViabilityError` on corrupt var

`MethodRecord` — everything @certify knows at decoration time.
- Fields: `owner, name, group, order, producer, consumer_key, seed,
  pool_tag, return_annotation, param_annotations, is_async, readiness`
- `pool_tag` stored as `str | None` to avoid circular import with pools.py

**Public surface (what clients import):**
```python
from type_sis import (
    TypeVariable, TypeRegistry,
    consumer_portal,   # async direct line into producer chain
    peek,              # sync equivalent
    peek_version,      # the head's version without taking the head; None for no chain, an empty one or a plain head
    gc,                # mode='instant' | 'batch', retain=N
    timers,            # query the newest job timers (TIMERS_KEPT); filter by "Owner.method" key
    timer_tallies,     # every job since the start, by "Owner.method": count, total, worst, quantile(q)
    ViabilityError,
)
```

---

## certify.py

**`@certify` — method decorator**

```python
@certify(
    group        = 1,           # int | None  — bus graph tier
    order        = 0.001,       # float | None — position within tier (<1.0)
    producer     = True,        # push return value to consumer chain
    consumer_key = "my_chain",  # chain key (required when producer=True)
    seed         = None,        # retention seed
    loss         = LossMode.PROVISIONAL,
    loss_limit   = 3,           # max retained entries for PROVISIONAL
    pool         = PoolTag.I,   # route through this pool
    urgent       = False,       # in that pool, the fast lane
)
def my_method(self, x: int) -> str: ...
```

- Bare `@certify` also works (no parens)
- Registers `MethodRecord` into `TypeRegistry` at decoration time
- Wraps sync and async methods separately
- Works out once which parameters may not be `None`. A call only looks for a `None` by identity, and binds its arguments for
  `ViabilityChecker` when it finds one (or when such a parameter has `None` for its default)
- A certified function certified again is certified as it was written, never as the wrapper of a wrapper
- Records fractional `JobTimer` per completion
- Applies `LossMode` mechanics post-result

**The base table** — `base_table()["Owner.method"]` is a `Passage`: everything about a certified method that never changes from
call to call, written at decoration and only read from then on. It seals the signature, not the values: any call may still bring a `None`.

**`fire(method, *args)`, `fire_while(wanted, method, *args)`** — the free passage. The job goes into its pool by its row (I if it names
none), nothing is checked, nobody waits, and the `Future` comes back at once. `@certify(pool=...)` by itself waits for the answer.
With `fire_while` the worker asks `wanted()` before it begins; a job nobody wants never runs, and its future is cancelled.
`entry_for(job, ...)` makes the `JobEntry` without sending it (the game's `SisterRunner` does so).

**`LossMode`**
- `PROVISIONAL` — chain trimmed to `loss_limit` after each push
- `STATIC` — latest-wins: the chain is cut to its newest result after each push (so no `previous()`); also
  clears chain before next op if method re-invoked while pending
  (mechanics use `threading.local` per function, thread-isolated)
- none given — the chain keeps every result until `gc()` is called on it. There is no default mode: what a chain
  keeps is a memory decision, so the mode is written at the producer (`loss=LossMode.STATIC`)

**`@certify_class` — class decorator**
- Activates the class in `TypeRegistry`
- Runs static readiness pre-step — flags methods missing return annotation
- Notifies `EventLine` via activation hook

**Pool routing in wrappers:**
- `pool=None` → inline execution (default)
- `pool=PoolTag.X` → creates `JobEntry`, submits to `PoolRegistry`, blocks on `Future`
- Async path uses `await asyncio.wrap_future(fut)`
- Timer records the full round-trip including pool wait

---

## pools.py

### BusGraph — coordinate gatekeeper

```
group: int        dispatch tier    (1 before 2, gaps skipped)
order: float<1.0  within tier      (0.001 before 0.002)
```

- `large_reset_counter` owns group axis
- `small_reset_counter` owns order axis within active group
- Strictly ascending only; `len` of dispatched tasks acts as cursor
- Same `(group, order)` = batch; all fire together
- Cyclic: when no forward coordinates remain, wraps to lowest registered group instantly — never waits

**`BusMode`**
- `HOLD` — out-of-sequence tasks wait in held queue (default)
- `REJECT` — raises `BusSequenceError` immediately; use to find sequence breaks

**`PoolRegistry.submit(entry)`** auto-wires `on_complete` for grouped tasks so `BusGraph.complete()` fires after each job and advances the bus.

### Pool table

| Tag | Class | Pins | Always active | Notes |
|-----|-------|------|--------------|-------|
| `I` | `IdempotentPool` | core 0 | ✓ | +1 worker per submit up to `worker_limit` |
| `P` | `ProtocolPool` | last CPU | ✓ | 1 worker; sync→async boundary, specialized producers |
| `R` | `CommandPool` | user cores | ✗ | subprocess / curl / HTTP |
| `T` | `DirectTypePool` | user cores | ✗ | user executor_factory; inherits semaphore queue |
| `S` | `SerialPool` | user core | ✗ | strict one-at-a-time |
| `A` | `AsyncPool` | user cores | ✗ | one event loop per pool |
| `K` | `PureIOPool` | user cores | ✗ | async+sync IO; sync offloaded to thread executor |
| `U` | `HarmonicPool` | user cores | ✗ | variable routing; `set_policy()` at runtime |
| `O` | `StaticPool` | user cores | ✗ | fixed route table; `default_tag` fallback |

R, T, S, A, K, U, O: **never activate without `worker_limit` defined.**

**Spinner:** workers spin `spin_cycles` times on `get_nowait()` before parking on blocking `get(timeout=0.1)`. Keeps workers warm during bursts. `spin_cycles=0` disables.

**`CompletionHook`** — wraps optional completion callback. Avoids nullable-callable narrowing failures in closures. Always call `.fire()`, never call the hook directly.

**`JobEntry` fields:**
```python
fn, args, kwargs, pool_tag, group, order,
owner, method, future, on_complete: CompletionHook,
urgent: bool, wanted: Callable[[], bool] | None
```

**`SemaphoreQueue`** — counting semaphore guards two deques. `put()` releases, `get(timeout)` acquires. Thread-safe under free-threading.
`urgent` entries go first, but after `FAST_RUN` of them in a row an ordinary one has its turn if any waits.

**Letting go** — before a job begins, the worker drops it if its future was cancelled or its `wanted()` says no (`pool.let_go` counts
them). `on_complete` fires all the same, so the bus goes on. A job that runs cannot be stopped: a long one asks again between its steps.
This holds for pools that use `BasePool`'s own loop; `AsyncPool` has another and does not look.

---

## boundary.py

**`EventLine`** — daemon thread.
- Registers as activation hook in `TypeRegistry`
- On each `@certify_class` activation:
  1. Registers all `(group, order)` coordinates with `BusGraph`
  2. Pre-warms referenced pools that aren't running
- Handles late imports naturally — always listening
- Processes classes already certified before `boundary.py` was imported

**`activate()`** — starts `EventLine`. Called automatically at import. Idempotent.

**`Boundary[T]`** — transparent generic dispatch wrapper.
```python
worker   = PrimeWorker()
b        = Boundary(worker)
result   = b.compute(100)        # routed through pool automatically
b.status = "active"              # __setattr__ passes through to instance
```
- Non-callables pass through unchanged (never cached — can mutate)
- Methods with no `pool_tag` pass through as bound methods
- Methods with `pool_tag`: sync blocks on `Future`, async returns awaitable
- Built-in **dispatch cache** — first call builds closure and caches under lock;
  subsequent calls hit cache directly — no lookup, no closure rebuild
- `cache_clear(name=None)` — flush one entry or entire cache
- `__repr__` shows cached method names

**Import order matters:**
```python
# boundary.py must be imported after pools are registered
from boundary import Boundary, activate
```

---

## Wiring — end to end

```
@certify          → MethodRecord into TypeRegistry
@certify_class    → readiness check + activation hook fires
EventLine         → coordinates registered + pools pre-warmed
Boundary(obj)     → transparent wrapper with dispatch cache
b.method(args)    → cache hit → JobEntry → PoolRegistry.submit()
                  → BusGraph gates by coordinate (hold/reject/pass)
                  → pool.submit() → SemaphoreQueue.put()
                  → worker spins/parks → _execute() → fut.set_result()
                  → on_complete.fire() → BusGraph.complete()
                  → bus advances or wraps
                  → fut.result() / await asyncio.wrap_future(fut)
```

---

## Key design decisions

**Certify by existence, not position** — structural typing at runtime.
Viability validates coexistence of types, not strict type matching.

**Sister container eliminates circular imports** — modules push signatures
in via `@certify`; everything else imports from `type_sis` as the flat surface.

**Groups are bubbles** — all orders within a group must complete before
the bus advances. Gap skipping is natural: group {1,3,7} jumps 1→3→7.

**DirectTypePool (`T`) for inner chain work** — use when a pool method
needs to dispatch to another pool. Avoids deadlock: I workers can block
on T futures without starving T workers. Separate pools = separate queues.

**Intra-chain threading** — `@certify(pool=...)` at any depth in a call
chain, not just entry points. The slowest unthreaded step sets the ceiling
for the whole chain (Amdahl's Law). Thread where it's slow, not just where
it's called.

**Warmup matters** — spin-up cost is front-loaded (worker spawning,
EventLine activation, Boundary cache cold-start, Future creation).
With few tasks, overhead dominates. Use a warmup pass before benchmarking
and enough tasks (200+) to reach steady-state.

---

## cleanup.py

The cleanup job, passed by the executors (Tavari, 2026-11-12). Every pool worker calls `Cleanup.turn(tag)` after each
job and after an idle wait: a pass of a fraction of a millisecond (`TURN_S`), and nothing at all until something is
watched, held or settled.

```python
from type_sis import cleanup

tidy = cleanup()                                   # the process's one Cleanup
tidy.watch(obj, release, pool=PoolTag.T, label="") # held weakly; once obj has died, release() runs on that pool
tidy.hold(obj, release, pool=None, label="")       # held by the deque; once nothing else holds it (dry), release(obj)
tidy.settle()                                      # after loading: collect, gc.freeze(), automatic collector off
tidy.quiet(True)                                   # a pause would not be seen now
tidy.line()                                        # one status line (the game's /perf prints it)
```

- **One deque** of watched objects, swept `SWEEP_N` at a time. A weak entry whose object died comes off; a held
  entry comes off when `sys.getrefcount` reads only the deque's own reference. The release is queued for the pool it
  was addressed to and run by that pool's next pass: never on the thread that dropped the object.
- **The reference check** is exact on the free-threaded build for plain instances, from any thread. An object in a
  ring of references reads as held by its ring. Functions, classes and modules never read dry.
- **The collector is one of the jobs.** After `settle()` Python's cyclic collector runs only when the rule says:
  at a quiet moment once `QUIET_MADE` objects have been made and `QUIET_GAP_S` have passed, or whatever the moment
  at `MADE_CAP` objects or `MAX_S` seconds. Only the workers of `collector_pool` (I) look at the rule.
- **Rings are tallied.** The deque is swept before a collection and again after it: a watched object dead only
  after it was kept by a ring, and is counted under its label (`tally.rings`).
- A program that never calls `settle()` keeps Python's own collector (the dedicated server does).

---

## Python 3.14 free-threading

Binary: `python3.14t` (the `t` suffix = free-threaded build).
GIL is off by default on the `t` binary — no flags needed on Windows.

Verify:
```python
import sys
print(sys._is_gil_enabled())   # False = GIL off, good

import sysconfig
print(sysconfig.get_config_var("Py_GIL_DISABLED"))  # 1 = free-threaded build
```

`_check_free_threading()` in `type_sis.py` prints warnings at startup
if running on a standard build or if GIL is still active.

---

## Known gaps / next work

- `boundary.py` full round-trip test (end-to-end through BusGraph + pool + completion)
- `LossMode.STATIC` concurrent validation (two threads, same method simultaneously)
- `DirectTypePool`, `HarmonicPool`, `StaticPool` test coverage
- BusGraph cyclic wrap test (no forward groups → reset to lowest)
- Pipeline demo: group-ordered stages (fetch → transform → store)
- Producer/consumer demo with provisional loss active
- REJECT mode demo showing `BusSequenceError` in a real sequence break
- Chunked parallelism: split work across multiple T pool jobs per task
  so inner work overlaps and I workers only block once at the end