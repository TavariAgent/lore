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
        self._hums: dict[str, float] = {}
        for name, all_ in waves.items():
            for turn, wave in enumerate(all_):
                self._page.learn(f"{name} {turn}", to_js(wave))

    def play(self, name: str, turn: int, left: float, right: float, pace: float) -> None:
        self._page.play(f"{name} {turn}", left, right, pace)

    def hum(self, name: str, loud: float) -> None:
        """It is told in every frame, and says it on only if something has changed."""
        if abs(self._hums.get(name, 0.0) - loud) > 0.002 or (loud == 0.0) != (self._hums.get(name, 0.0) == 0.0):
            self._hums[name] = loud
            self._page.hum(f"{name} 0", loud)

    def close(self) -> None:
        self._hums.clear()
        self._page.hush()
