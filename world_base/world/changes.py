"""What changed in the world lately, and where: so that whoever only draws what is round them does not begin again for something at the other end of the planet."""

from collections import deque
from typing import Final

from .planet import apart

KEPT: Final = 1024  # places. Whoever has not looked for longer than that looks at everything again


class Changes:
    def __init__(self) -> None:
        self.count = 0
        self._where: deque[tuple[int, int] | None] = deque(maxlen=KEPT)

    def note(self, *where: tuple[int, int]) -> None:
        """One change, at each of these places. With none, it may be anywhere."""
        self._where.extend(where or (None,))
        self.count += max(len(where), 1)

    def since(self, was: int) -> list[tuple[int, int]] | None:
        """Where, since the count was that. Nothing at all to go by if it could be anywhere."""
        new = self.count - was
        lately = list(self._where)
        if was < 0 or new < 0 or new > len(lately):
            return None
        places = lately[len(lately) - new:]
        found = [each for each in places if each is not None]
        return found if len(found) == len(places) else None


class Watch:
    """Somebody who wants to know when something near them has changed."""

    def __init__(self, log: Changes) -> None:
        self._log, self._was = log, -1
        self.turns = 0  # goes up each time that it has

    def look(self, x: int, y: int, far: int) -> int:
        if self._was != self._log.count:
            now = self._log.count
            places = self._log.since(self._was)
            self._was = now
            if places is None or any(max(map(abs, apart(x, y, *each))) <= far for each in places):
                self.turns += 1
        return self.turns
