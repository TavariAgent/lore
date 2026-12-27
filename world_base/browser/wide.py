"""Whole numbers as wide as anywhere else.

A browser's Python counts places in memory with 32 bits, and NumPy takes that for the size of a whole number that nobody gave a size. Everywhere else it is 64. The land
would still grow, and be another one. So, before anything of the world is read, whatever makes an array out of nothing here makes it 64 wide.
"""

import threading
from typing import Any

import numpy as np

_MAKERS = ("array", "asarray", "arange", "full", "indices", "nonzero", "flatnonzero", "argwhere", "argsort", "argmin", "argmax", "searchsorted", "bincount", "cumsum", "sum", "prod",
           "count_nonzero", "unique", "where", "ravel_multi_index", "unravel_index", "lexsort", "digitize", "diff")


_TAKERS = {"choose": 0, "take": 1, "repeat": 1, "bincount": 0, "unravel_index": 0}  # and these want places no wider than their own, in this argument


def _widened(made: Any, given: tuple[Any, ...]) -> Any:
    if type(made) is tuple:
        return tuple(_widened(each, given) for each in made)
    if isinstance(made, (np.ndarray, np.int32)) and made.dtype == np.intc and not any(isinstance(each, (np.ndarray, np.generic)) and each.dtype == np.int32 for each in given):
        return made.astype(np.int64)
    return made


def _wider(old: Any) -> Any:
    def new(*given: Any, **named: Any) -> Any:
        made = old(*given, **named)
        return made if named.get("dtype") is not None or any(isinstance(each, (type, np.dtype)) for each in given) else _widened(made, given)
    new.__name__ = getattr(old, "__name__", "made")
    return new


def _narrower(old: Any, which: int) -> Any:
    def new(*given: Any, **named: Any) -> Any:
        if len(given) > which and isinstance(given[which], np.ndarray) and given[which].dtype == np.int64:
            given = (*given[:which], given[which].astype(np.intp), *given[which + 1 :])
        return old(*given, **named)
    new.__name__ = getattr(old, "__name__", "taken")
    return new


def widen() -> None:
    """Once, first of all."""
    if np.array([1]).dtype != np.int64:
        for name, which in _TAKERS.items():
            setattr(np, name, _narrower(getattr(np, name), which))
        for name in _MAKERS:
            setattr(np, name, _wider(getattr(np, name)))
    try:
        threading.Thread(target=lambda: None).start()
    except RuntimeError:  # there are no threads here, and those that only tidy up are not missed
        threading.Thread.start = lambda self: None  # type: ignore[method-assign]
