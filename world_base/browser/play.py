"""Where a browser begins. `site/boot.js` calls `begin`, and then `step` once for every picture the browser wants."""

import sys
import traceback
from collections.abc import Generator
from typing import Any, Final

import js  # type: ignore[import-not-found]
from pyodide.ffi import to_js  # type: ignore[import-not-found]

from . import window

sys.modules["glfw"] = window  # so that nothing that draws has to know

from ..view.__main__ import SEED, Game, open_window
from ..world import rivers, waters
from ..world.caves import Caves
from ..world.ground import Ground
from ..world.net import FROM_SERVERS, NoEntry, Pipe, entering, own_key
from ..world.runner import SisterRunner
from ..world.store import SAVES


class Line:
    """The browser's own WebSocket, as a pipe wants its wire."""

    def __init__(self) -> None:
        self._early = b""

    def send(self, data: bytes, /) -> int:
        if not js.lore.send(to_js(data)):
            raise BlockingIOError
        return len(data)

    def recv(self, _most: int, /) -> bytes:
        got = js.lore.hear()
        if got is None:
            raise BlockingIOError
        return bytes(got.to_py())

    def close(self) -> None:
        js.lore.hang_up()


def _play(name: str, password: str, place: int) -> Generator[None]:
    js.lore.say("Knocking ...")
    ground = Ground(SEED, SisterRunner("cut"), Caves(SEED, SisterRunner("caves")), SisterRunner("rock"))
    pipe = Pipe(Line(), FROM_SERVERS)
    SAVES.mkdir(parents=True, exist_ok=True)
    me, link = yield from entering(pipe, name, own_key(SAVES), ground, password, 0, place)
    js.lore.say("Looking for the rivers ...")
    yield
    for name_ in waters.near(SEED, (me.body.x, me.body.y)):
        while not rivers.held(name_):
            try:
                rivers.country(*name_)
            except RuntimeError:  # the server is still at it
                pass
            yield
    js.lore.say("Growing the land ...")
    yield
    game = Game(name=name, window=open_window(), arrived=(ground, me, link))
    try:
        js.lore.say("")
        yield from game.frames()
    finally:
        game.close()


_now: list[Generator[None]] = []


def begin(name: str, password: str, place: int) -> None:
    window.set_window_should_close(window.create_window(), False)
    _now[:] = [_play(name, password, place)]


def step() -> Any:
    """Nothing as long as it goes on, and then why it does not any more."""
    try:
        next(_now[0])
        return None
    except StopIteration:
        return "Until next time."
    except NoEntry as why:
        return str(why)
    except Exception:
        traceback.print_exc()
        return "Something broke. The browser's console has the details."


LEFT: Final = _now  # for whoever wants to look at it from the console
