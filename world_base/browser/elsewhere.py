"""Work for somebody else: what the thread pool is on a desktop.

A page has no threads that share what they know. It has workers, each with a Python of its own that has read the same rules (`site/worker.js`). A job is a function and what it
is called with, so it can be written down and sent to one, and what comes out of it sent back. Growing land, cutting holes, finding caves and what stands on a plot are such jobs, and
most of the work there is. What is not wanted any more is taken back, as long as nobody has begun it.
The page keeps each job until it is done, gives it only to a worker that has said it is ready, and to another one if that breaks. While there is none at all, we do them here (`spare`).

A job that hangs on something we hold in our hands cannot be sent. Those are done here, one or two in each frame (`SPARES`).
"""

import pickle
import time
from collections import deque
from collections.abc import Callable
from typing import Any, Final

import js  # type: ignore[import-not-found]
from pyodide.ffi import to_js  # type: ignore[import-not-found]

SENT: Final = frozenset(("generate", "cut", "fog", "caves", "grow"))
SPARES: Final = 0.004  # seconds in each frame, for each kind of work


class Elsewhere[T]:
    _number = 0
    _given = 0  # jobs sent so far, of every kind: that is what the page calls them by

    def __init__(self, name: str) -> None:
        Elsewhere._number += 1
        self._me = Elsewhere._number
        self._sent = name in SENT and bool(js.lore.hands)
        self.room = 2 * int(js.lore.hands) if self._sent else 2
        self._here: deque[tuple[Callable[[], T], Callable[[], bool] | None]] = deque()
        self._doubtful: dict[int, Callable[[], bool]] = {}  # jobs that are away, and how to tell whether they are still wanted

    def submit(self, job: Callable[[], T], wanted: Callable[[], bool] | None = None) -> None:
        if self._sent:
            Elsewhere._given += 1
            if wanted is not None:
                self._doubtful[Elsewhere._given] = wanted
            js.lore.give(self._me, Elsewhere._given, to_js(pickle.dumps(job, protocol=5)))
        else:
            self._here.append((job, wanted))

    def drain(self) -> list[T]:
        out: list[T] = []
        if self._sent:
            for number, data in js.lore.done(self._me).to_py():
                self._doubtful.pop(number, None)
                good, what = pickle.loads(data)
                if not good:
                    raise RuntimeError(what)
                out.append(what)
            for number in [number for number, wanted in self._doubtful.items() if not wanted()]:
                del self._doubtful[number]
                js.lore.waive(number)
            if not out and (spare := js.lore.spare(self._me)) is not None:
                number, job = spare.to_py()
                self._doubtful.pop(number, None)
                out.append(pickle.loads(job)())
        until = time.perf_counter() + SPARES
        while self._here and time.perf_counter() < until:
            job, wanted = self._here.popleft()
            if wanted is None or wanted():
                out.append(job())
        return out


def aside() -> bool:
    """Is the page done with compiling what it does on the side?"""
    return bool(js.lore.aside)


def work(data: Any) -> bytes:
    """What a worker does with one."""
    try:
        return pickle.dumps((True, pickle.loads(data)()), protocol=5)
    except Exception as why:  # whoever asked should hear of it
        return pickle.dumps((False, f"{type(why).__name__}: {why}"), protocol=5)
