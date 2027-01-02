"""What miniaudio is on a desktop, for a page. The browser gets every sound once, at the start, and after that only hears which one, how loud and how fast.

So mixing costs our Python nothing, and nothing stutters when a frame takes long. The other half is `site/sound.js`.
"""

from collections.abc import Mapping
from typing import Any

import js  # type: ignore[import-not-found]
import numpy as np
import numpy.typing as npt
from pyodide.ffi import to_js  # type: ignore[import-not-found]


class Speaker:
    def __init__(self, waves: Mapping[str, list[npt.NDArray[np.float32]]]) -> None:
        self._page: Any = js.lore.sound
        self._hums: dict[str, tuple[float, int]] = {}
        for name, all_ in waves.items():
            for turn, wave in enumerate(all_):
                self._page.learn(f"{name} {turn}", to_js(wave))

    def ways(self) -> int:
        """How many speakers. Before the first click nobody knows, and it says 2."""
        return int(self._page.ways())

    def play(self, name: str, turn: int, each: list[float], pace: float, most: float, wait: float, boom: float) -> None:
        """`each`: how loud in every speaker. `most`: waves a second that still come through, or 0. `wait` in seconds, and `boom` for the deep speaker."""
        self._page.play(f"{name} {turn}", to_js(each), pace, most, wait, boom)

    def hum(self, name: str, loud: float, ways: int) -> None:
        """It is told in every frame, and says it on only if something has changed."""
        was, by = self._hums.get(name, (0.0, ways))
        if abs(was - loud) > 0.002 or (loud == 0.0) != (was == 0.0) or by != ways:
            self._hums[name] = loud, ways
            self._page.hum(f"{name} 0", loud, ways)

    def close(self) -> None:
        self._hums.clear()
        self._page.hush()
