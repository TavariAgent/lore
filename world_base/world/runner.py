"""The threading seam. The world hands out pure jobs; anything may run them.

Jobs share no state and never touch the streamer. `SisterRunner` runs them on
Type Sister's <I> pool; `InlineRunner` runs them on the spot. In a browser, which has no threads, browser/elsewhere.py stands in for the first.

A function that is run as a job says so with `@job()`. That certifies it, once, and from then on it goes straight into the pool.
"""

import os
import sys
from collections import deque
from collections.abc import Callable, Sequence
from concurrent.futures import Future
from threading import Event
from typing import TYPE_CHECKING, Final, Protocol, cast

BROWSER: Final = sys.platform == "emscripten"
if TYPE_CHECKING or not BROWSER:
    from engine_tools.type_sis import DirectTypePool, IdempotentPool, PoolRegistry, PoolTag, certify
    from engine_tools.type_sis.certify import entry_for

OWNER: Final = "World"  # the name these jobs carry in Type Sister's timers


def job[**P, T](urgent: bool = False) -> Callable[[Callable[P, T]], Callable[P, T]]:
    """Something a pool may run: pure, and safe to run twice. What is `urgent` goes ahead of what is not. In a browser there is no pool, and it stays as it is."""
    if not TYPE_CHECKING and BROWSER:
        return lambda rule: rule
    return certify(urgent=urgent)


class Runner[T](Protocol):
    @property
    def room(self) -> int:
        """How many jobs it is worth having under way at once. More would only wait in line,
        and whoever waits in line cannot change their mind."""
        ...

    def submit(self, job: Callable[[], T], wanted: Callable[[], bool] | None = None) -> None:
        """Queue a job. Must not block the caller. If `wanted` says no by the time its turn comes, it is never run, and nothing comes of it."""
        ...

    def drain(self) -> list[T]:
        """Take every finished result. Must re-raise a failed job's error."""
        ...


class InlineRunner[T]:
    """Runs on the calling thread. For tests and for debugging."""

    def __init__(self) -> None:
        self._done: list[T] = []
        self.room = 1 << 30  # a job is over before the next is thought of

    def submit(self, job: Callable[[], T], wanted: Callable[[], bool] | None = None) -> None:
        self._done.append(job())

    def drain(self) -> list[T]:
        done, self._done = self._done, []
        return done


def ensure_pool(workers: int | None = None) -> None:
    """Start Type Sister's <I> pool unless the game already registered one.

    By default one core is left free for the main thread.
    """
    registry = PoolRegistry.instance()
    if registry.get(PoolTag.I) is None:
        pool = IdempotentPool(worker_limit=workers or max(1, (os.cpu_count() or 2) - 1))
        pool.start()
        registry.register_pool(pool)


class SisterRunner[T]:
    """Runs jobs on Type Sister's <I> pool, whose contract is ours: safe to re-run.

    Entries are submitted directly, not through @certify(pool=...) or Boundary:
    those wait for the result, and the frame must never wait for land. A certified
    job goes by its row in the base table, as `fire` would send it. They carry no
    group or order, so they pass the BusGraph without being held.
    """

    def __init__(self, name: str) -> None:
        ensure_pool()
        self._name = name
        self._futures: list[Future[T]] = []
        self.room = max(8, 2 * (os.cpu_count() or 2))

    def submit(self, job: Callable[[], T], wanted: Callable[[], bool] | None = None) -> None:
        entry = entry_for(job, wanted=wanted, pool=PoolTag.I, owner=OWNER, method=self._name)
        self._futures.append(cast("Future[T]", entry.future))
        PoolRegistry.instance().submit(entry)

    def drain(self) -> list[T]:
        done: list[Future[T]] = []
        waiting: list[Future[T]] = []
        for future in self._futures:
            (done if future.done() else waiting).append(future)
        self._futures = waiting
        return [future.result() for future in done if not future.cancelled()]


class Crew:
    """More hands for work the caller has to wait for, on Type Sister's <T> pool. That one is for nothing else, so they never stand in line behind a cave.

    The caller works too. Whatever nobody has begun yet it does itself, so a pool that is late costs no more than doing without.
    """

    def __init__(self, hands: int) -> None:
        self.hands = hands
        self._pool: DirectTypePool | None = None  # until there is something to do

    def each[X, Y](self, work: Callable[[X], Y], things: Sequence[X]) -> list[Y]:
        """What `work` makes of each of them, in their order. If any of it breaks, the first of those errors is raised, once all are done."""
        if len(things) < 2 or not self.hands:
            return [work(thing) for thing in things]
        todo, over = deque(enumerate(things)), Event()
        made: list[Y | None] = [None] * len(things)
        broke: dict[int, BaseException] = {}
        done: deque[None] = deque()  # one for each that is finished

        def lend_a_hand() -> None:
            while True:
                try:
                    at, thing = todo.popleft()
                except IndexError:
                    return
                try:
                    made[at] = work(thing)
                except BaseException as why:
                    broke[at] = why
                done.append(None)
                if len(done) == len(things):
                    over.set()

        pool = self._pool or self._begin()
        for _ in range(min(self.hands, len(things) - 1)):
            pool.submit(entry_for(lend_a_hand, pool=PoolTag.T, owner=OWNER, method="crew"))
        lend_a_hand()
        over.wait()
        if broke:
            raise broke[min(broke)]
        return cast("list[Y]", made)

    def _begin(self) -> "DirectTypePool":
        self._pool = pool = DirectTypePool(executor_factory=object, worker_limit=self.hands)
        pool.start()
        registry = PoolRegistry.instance()
        if registry.get(PoolTag.T) is None:
            registry.register_pool(pool)
        return pool


_CREW: Final[list[Crew]] = []


def crew() -> Crew:
    """The one of this process. Half the processors are left alone: often somebody plays on the same machine."""
    if not _CREW:
        _CREW.append(Crew(0 if BROWSER else min(int(os.environ.get("LORE_HANDS", (os.cpu_count() or 2) // 2 - 1)), 16)))
    return _CREW[0]


def aside() -> bool:
    """Is the page done with the shader it compiles on the side (site/boot.js)? Elsewhere nobody has to wait for one."""
    return True


if not TYPE_CHECKING and BROWSER:
    from ..browser.elsewhere import Elsewhere as SisterRunner, aside  # noqa: F811
