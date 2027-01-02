"""Have the rivers ready before anybody gets there.

A country of them (rivers.py) takes about a second to find, and then it lies on disk. Nobody should stand still for that second, so the countries round whoever plays are
asked for while they are still 200 km away. At the start of a game or a server those that are needed at once are found together, behind a loading screen.
A browser has nothing to compile with and would take minutes. It gets them from its server, which needs the same ones."""

import io
import re
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from queue import SimpleQueue
from threading import Lock, Thread
from typing import Final

from . import bluffs, planet, rivers
from .planet import FACES
from .ring import FACE_QUADS, FACE_STEPS, QUAD_BITS, STEPS_PER_M
from .rivers import COUNTRY, Name

AHEAD: Final = 200_000 * STEPS_PER_M
MOST_SOUGHT: Final = 50  # that wait their turn, before a browser's wish is turned down
HANDS: Final = 4  # so many at once: each needs some 200 MB while it is at it
_NAME: Final = re.compile(r"([0-9a-f]{12})_(\d{1,20})_(\d)_(\d{1,2})_(\d{1,2})\.npz")


def near(seed: int, *places: tuple[int, int]) -> list[Name]:
    """The countries that somebody at one of these places, in steps, may soon see something of."""
    found: dict[Name, None] = {}
    for x, y in places:
        for dx in (0, -AHEAD, AHEAD):
            for dy in (0, -AHEAD, AHEAD):
                if not planet.past_a_corner(x + dx, y + dy, FACE_STEPS):
                    there, up, _ = planet.home(x + dx, y + dy)
                    face = planet.face_of(there)
                    found[seed, face, (there - 2 * FACE_STEPS * face >> QUAD_BITS) // COUNTRY, (up >> QUAD_BITS) // COUNTRY] = None
    return list(found)


def prepare(names: Iterable[Name], tell: Callable[[int, int], object] = lambda _done, _all: None) -> None:
    """Have all of these, and come back then. `tell`: how many there are already, and how many there will be. While the kernels are compiled it is told of none."""
    missing = [name for name in names if not rivers.held(name)]
    if not missing:
        return
    tell(0, len(missing))
    if not all(rivers.on_disk(name) for name in missing) and (compiles := bluffs.ready()):
        compiles.join()  # without them it would take far longer than this does
    with ThreadPoolExecutor(HANDS, "rivers") as hands:
        for n, each in enumerate(as_completed([hands.submit(rivers.country, *name) for name in missing])):
            each.result()
            tell(n + 1, len(missing))


_ASKED: Final[SimpleQueue[Name]] = SimpleQueue()
_WAITING: Final[set[Name]] = set()
_BEGUN: Final[list[Thread]] = []
_LOCK: Final = Lock()


def _one_by_one() -> None:
    while True:
        name = _ASKED.get()
        try:
            rivers.country(*name)
        except Exception as why:  # whoever needs it asks again, and hears it then
            print(f"[lore] No rivers for {name}: {type(why).__name__}: {why}")
        _WAITING.discard(name)


def ahead(seed: int, x: int, y: int) -> None:
    """Somebody is here, in steps. Find what they will need, to one side. Costs nothing when it is there."""
    for name in near(seed, (x, y)):
        _seek(name)


def _seek(name: Name) -> None:
    with _LOCK:
        if rivers.held(name) or name in _WAITING:
            return
        if not _BEGUN:
            _BEGUN.append(Thread(target=_one_by_one, daemon=True, name="rivers"))
            _BEGUN[0].start()
        _WAITING.add(name)
        _ASKED.put(name)


def handed(seed: int, file: str, plays: bool = False) -> bytes | None:
    """One of them as a file, for a browser. Nothing at all for what is no such name, and no bytes while it is looked for. That we do only for somebody who `plays`, one
    after another, and they could have us do it by going there. Nobody else makes us work by asking."""
    said = _NAME.fullmatch(file)
    if said is None or said[1] != rivers.edition() or int(said[2]) != seed:
        return None
    name = seed, int(said[3]), int(said[4]), int(said[5])
    had = rivers.held(name)
    if had is None:
        if not plays or name[1] >= FACES or max(name[2:]) > FACE_QUADS // COUNTRY or name not in _WAITING and len(_WAITING) >= MOST_SOUGHT:
            return None
        _seek(name)
        return b""
    out = io.BytesIO()
    rivers.written(out, had)
    return out.getvalue()
