"""What everyone has done, counted by the server alone: how far they went, what they made, and how they dealt with others.

Nothing follows from it yet. The sums of everybody together are on the server's web page.

**Deeds** are what a player did for others or to them, and one day they decide which gates open. So that nobody can farm them, the same deed between the same two counts
once in a day of the world's clock on the wall, and healing counts only where no player did the harm. Who has already been met today is not written down: after a restart
the day begins again.
"""

import time
from collections import Counter
from typing import Final

FOR: Final = ("healed", "defended")  # deeds: others healed, and sleepers defended
AGAINST: Final = ("struck first", "robbed", "battered", "struck asleep")  # a player who had not struck them, a fresh body or an outline, what others built, a sleeper
EVERYONE: Final = ""  # the name that all of them together go by
FRESH: Final = 600  # seconds that a blow is remembered: until then, one back is not the first
DAY: Final = 86400


class Tallies:
    def __init__(self, found: dict[str, Counter[str]] | None = None) -> None:
        self._all: dict[str, Counter[str]] = found or {}
        self._today: set[tuple[str, str, int]] = set()  # deed, by whom and to which mark
        self._day = 0
        self._blows: dict[tuple[int, int], float] = {}  # by which mark to which, and when
        self.fresh: set[str] = set()  # whose are not written down yet

    def of(self, name: str = EVERYONE) -> Counter[str]:
        return self._all.setdefault(name.lower(), Counter())

    def add(self, name: str, what: str, much: int = 1) -> None:
        if much > 0:
            for each in (name, EVERYONE):
                self.of(each)[what] += much
                self.fresh.add(each.lower())

    def deed(self, name: str, what: str, to: int) -> None:
        """Something done for somebody or to them. Once a day for each two."""
        day = int(time.time()) // DAY
        if day != self._day:
            self._day = day
            self._today.clear()
        if (what, name.lower(), to) not in self._today:
            self._today.add((what, name.lower(), to))
            self.add(name, what)

    def blow(self, by: int, to: int, now: float) -> bool:
        """A player strikes another. Is it the first, or one back?"""
        if len(self._blows) > 1000:
            self._blows = {pair: when for pair, when in self._blows.items() if now - when < FRESH}
        first = now - self._blows.get((to, by), -FRESH) >= FRESH
        self._blows[by, to] = now
        return first

    def hurt_by_somebody(self, mark: int, now: float) -> bool:
        """Has a player struck them of late?"""
        return any(to == mark and now - when < FRESH for (_, to), when in self._blows.items())

    def karma(self, name: str) -> int:
        """What they did for others, less what they did to them."""
        mine = self.of(name)
        return sum(mine[each] for each in FOR) - sum(mine[each] for each in AGAINST)
