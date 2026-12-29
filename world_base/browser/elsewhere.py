"""Work for somebody else: what the thread pool is on a desktop.

A page has no threads that share what they know. It has workers, each with a Python of its own that has read the same rules (`site/worker.js`). A job is a function and what it
is called with, so it can be written down and sent to one, and what comes out of it sent back. Growing land and cutting holes are such jobs, and most of the work there is.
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

SENT: Final = frozenset(("generate", "cut", "fog"))
SPARES: Final = 0.004  # seconds in each frame, for each kind of work


class Elsewhere[T]:
    _number = 0

    def __init__(self, name: str) -> None:
        Elsewhere._number += 1
        self._me = Elsewhere._number
        self._sent = name in SENT and bool(js.lore.hands)
        self.room = 2 * int(js.lore.hands) if self._sent else 2
        self._here: deque[tuple[Callable[[], T], Callable[[], bool] | None]] = deque()

    def submit(self, job: Callable[[], T], wanted: Callable[[], bool] | None = None) -> None:
        if self._sent:
            js.lore.give(self._me, to_js(pickle.dumps(job, protocol=5)))
        else:
            self._here.append((job, wanted))

    def drain(self) -> list[T]:
        out: list[T] = []
        if self._sent:
            for data in js.lore.done(self._me).to_py():
                good, what = pickle.loads(data)
                if not good:
                    raise RuntimeError(what)
                out.append(what)
            if not out and (job := js.lore.spare(self._me)) is not None:
                out.append(pickle.loads(job.to_py())())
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
