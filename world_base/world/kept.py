"""What was worked out once and is remembered: the last so many, of something that comes out the same whoever works it out.

`lru_cache` does that too, but two threads that ask for the same at once both work it out there. Here the second waits for what the first finds,
and what was found elsewhere, by a worker in a browser say, can be handed in.
"""

from collections.abc import Callable, Iterable
from threading import Lock


class Kept[K, V]:
    """Safe from any thread. `make` may ask for others of its own kind, but never in a circle."""

    def __init__(self, make: Callable[[K], V], most: int) -> None:
        self._make, self._most = make, most
        self._held: dict[K, V] = {}  # the last one asked for comes last
        self._making: dict[K, Lock] = {}  # held by whoever is working one out
        self._lock = Lock()  # over both of these, and never for long

    def __call__(self, key: K) -> V:
        """This one, at once. If somebody is at it already we wait for theirs, which comes sooner than one of our own."""
        with self._lock:
            if key in self._held:
                self._held[key] = self._held.pop(key)
                return self._held[key]
            making = self._making.setdefault(key, Lock())
        with making:
            with self._lock:
                if key in self._held:
                    return self._held[key]
            found = self._make(key)
            self.put(key, found)
            return found

    def __len__(self) -> int:
        return len(self._held)

    def put(self, key: K, found: V) -> None:
        """Somebody has found it."""
        with self._lock:
            self._held.pop(key, None)
            self._held[key] = found
            self._making.pop(key, None)
            while len(self._held) > self._most:
                del self._held[next(iter(self._held))]

    def lacking(self, keys: Iterable[K]) -> list[K]:
        """Which of these would have to be worked out. The others are still of use, so different ones are forgotten first."""
        missing: list[K] = []
        with self._lock:
            for key in keys:
                if key in self._held:
                    self._held[key] = self._held.pop(key)
                else:
                    missing.append(key)
        return missing
