"""The page that is shown while the rivers find their way."""

import math
import time
from collections.abc import Iterable
from threading import Thread
from typing import Any, Final

import glfw

from ..world import waters
from ..world.rivers import Name
from . import gl
from .board import Board, Column, Entry
from .hud import FAINT, GOLD, Hud
from .kit import Kit

AT_ONCE: Final = 0.25  # seconds. What takes no longer shows no page


def page(done: int, many: int) -> tuple[Column, ...]:
    if not done:
        about = "Nobody has been here in this version yet, so the rivers look for their way down from the mountains. After a new release the game also compiles itself, which takes half a minute."
    else:
        about = "Each country is 1,856 km across. They are kept, so this is the only time."
    return (Column("The rivers run", 1.0, (
        Entry(f"{done} of {many} {'country' if many == 1 else 'countries'}", ink=GOLD, size=22, part=done / many),
        Entry(about, ink=FAINT, size=14))),)


def wait(window: Any, ctx: gl.Context, kit: Kit, names: Iterable[Name]) -> None:
    """Have these countries, and show how far that is. Comes back at once if somebody closes the window."""
    told, wrong = [0, 1], list[BaseException]()

    def work() -> None:
        try:
            waters.prepare(names, lambda done, many: told.__setitem__(slice(None), (done, many)))
        except BaseException as why:
            wrong.append(why)

    at_it = Thread(target=work, daemon=True, name="loading")
    at_it.start()
    at_it.join(AT_ONCE)
    if at_it.is_alive():
        hud, board = Hud(ctx, kit), Board(kit)
        while at_it.is_alive() and not glfw.window_should_close(window):
            glfw.poll_events()
            size = glfw.get_framebuffer_size(window)
            if min(size) > 0:
                target = ctx.begin(size)
                dusk = 0.5 + 0.5 * math.sin(time.perf_counter() * 0.8)
                target.clear(0.04, 0.08 + 0.03 * dusk, 0.13 + 0.05 * dusk)
                board.paint((), page(*told), "", (-1.0, -1.0), max(size[1] / 900, 0.3))
                hud.board(target, board)
                ctx.end()
            glfw.swap_buffers(window)
            at_it.join(0.01)
    if wrong:
        raise wrong[0]
