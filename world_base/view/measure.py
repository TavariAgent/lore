"""Finds out what each thing in the picture takes on this computer, by leaving out one after another.

So it stands still, draws everything for three seconds, then everything but the ground, and so on. What a picture gets faster by is what was left out.

It asks no timers of the graphics card, since not every browser has them. For half of the time it plays as always, and looks how often a picture comes. But a browser gives out
pictures only as often as the screen wants one, and so do some drivers. What a fast computer has to spare does not show there, and `told` says so. So for the other half it waits
after each picture until the card is done with it, and looks how long both of them took: Python and the card.

The worst weather is drawn all the while, on this screen only, since what is slow may be the rain. Nothing of this leaves the computer. It is shown, and can be copied.
"""

import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import glfw

from ..release import called
from ..world.runner import BROWSER
from ..world.weather import Sky
from . import gl
from .heaven import Heaven

SETTLES_S: Final = 0.5  # after a change, until it counts: pictures already under way are not from after it
LASTS_S: Final = 1.5  # each of the two halves
FEWEST: Final = 6  # pictures in each, however long they take
WAITS_S: Final = 25.0  # at most, for land that is still being made
SLOWEST: Final = 35.0  # milliseconds between two pictures. No screen is slower than that
STORM: Final = Sky(256, 256, 0)
CLEAR: Final = Sky(0, 0, 0)


@dataclass(frozen=True, slots=True)
class Trial:
    name: str
    how: gl.How = gl.How()
    part: str = ""  # what is left out, by the name it is drawn under
    dry: bool = False  # no rain, no clouds, no fog


def _without(name: str, part: str) -> Trial:
    return Trial(name, gl.How(frozenset((part,))), part)


PARTS: Final = (_without("Ground", "ground"), _without("Cave pieces", "caves"), _without("Trees and plants", "trees"), _without("Grass", "grass"), _without("Buildings", "built"),
                _without("Bodies and sparks", "bodies"), _without("Water", "water"), _without("Rain", "rain"), _without("Fog and steam", "mist"), _without("The writing", "writing"),
                _without("The sky", "sky"))
ALL: Final = Trial("Nothing left out")
EMPTY: Final = Trial("All of these", gl.How(frozenset(each.part for each in PARTS)))
AGAIN: Final = Trial("Nothing, once more")
TRIALS: Final = (ALL, *PARTS, Trial("Bad weather as a whole", dry=True), Trial("Relief", gl.How(frozenset(("relief",)))), Trial("Multisampling", gl.How(samples=False)),
                 Trial("Half as wide and high", gl.How(half=True)), EMPTY, AGAIN)


@dataclass(frozen=True, slots=True)
class Row:
    """What came of one of them."""

    name: str
    every: float = 0.0  # milliseconds from one picture to the next. 0 if there was none of it here
    done: float = 0.0  # from when one is begun until the card is done with it
    python: float = 0.0  # and in how many of them Python was at work
    draws: int = 0  # how often the card is told to draw it
    triangles: int = 0


def middle(all_of: Sequence[float]) -> float:
    """The average, without the lowest and the highest tenth: a hitch is not what anybody asks about."""
    cut = len(all_of) // 10
    kept = sorted(all_of)[cut : len(all_of) - cut]
    return sum(kept) / len(kept)


def saved(rows: Sequence[Row], row: Row) -> float:
    """By how many milliseconds a picture was done sooner."""
    return (rows[0].done + rows[-1].done) / 2 - row.done


def told(rows: Sequence[Row], browser: bool, whole: bool = True) -> tuple[str, ...]:
    """What the numbers say, and what they cannot."""
    empty, first, last = next(row for row in rows if row.name == EMPTY.name), rows[0], rows[-1]
    every, done, python = (first.every + last.every) / 2, (first.done + last.done) / 2, (first.python + last.python) / 2
    pace, where = empty.every, "browser" if browser else "driver"
    out: list[str] = []
    if pace > SLOWEST and empty.done < pace * 0.5:
        out.append(f"Even with nothing in it, a picture comes only every {pace:.1f} ms, though it is done in {empty.done:.1f}. No screen is that slow, and it is not what is drawn: the {where} holds them back. "
                   "Is the window covered or on another desktop, is the battery being saved, or is something else keeping the card busy?")
    elif every < pace * 1.1 + 0.5:
        if empty.done < pace * 0.8:
            out.append(f"The screen wants a picture every {pace:.1f} ms and gets it, since one is done in {done:.1f}. So nothing left out can make them come more often: look at what they are done in.")
    elif every > done + pace * 1.5:
        out.append(f"A picture is done in {done:.1f} ms, and yet one comes only every {every:.1f}. The rest goes neither to Python nor to drawing, but to the {where} or to something else that is at work.")
    if python > 0.7 * done:
        out.append(f"Python takes most of it: {python:.1f} of {done:.1f} ms. So a better card would change little.")
    best = max((row for row in rows if row.done and row.name not in (ALL.name, EMPTY.name, AGAIN.name)), key=lambda row: saved(rows, row))
    if saved(rows, best) > max(abs(first.done - last.done), done * 0.05):
        out.append(f"It helped most to leave this out: {best.name}. {saved(rows, best):.1f} of {done:.1f} ms.")
    else:
        out.append("Nothing stands out.")
    if abs(first.done - last.done) > 0.15 * done:
        out.append(f"One was done in {first.done:.1f} ms at the beginning and in {last.done:.1f} at the end. Something else was at work too, or somebody came near, so measure again.")
    if not whole:
        out.append("Land was still being made, and that takes time as well. Wait a little, and measure again.")
    return tuple(out)


class Measure:
    def __init__(self, ctx: gl.Context, heaven: Heaven) -> None:
        self._ctx, self._heaven = ctx, heaven
        self.going = False
        self.rows: tuple[Row, ...] = ()  # of the last time it came to an end
        self.about: tuple[str, ...] = ()  # and on what
        self.told: tuple[str, ...] = ()
        self._found: list[Row] = []
        self._at = -1  # which of `TRIALS` it is. Before the first, it waits for the land
        self._since, self._last = 0.0, -1.0
        self._waits = False  # for the card, after every picture
        self._every: list[float] = []  # of the first half, and of the second what they were done in, and Python's part of all
        self._done: list[float] = []
        self._python: list[float] = []
        self._here: dict[str, tuple[int, int]] = {}  # what is drawn, with nothing left out
        self._whole, self._size = True, (0, 0)
        self._laid = 0.0, 0.0

    def begin(self, now: float) -> None:
        self.going, self._found, self._at, self._since, self._last, self._waits = True, [], -1, now, -1.0, False
        self._laid = self._heaven.wet, self._heaven.snow
        glfw.swap_interval(0)

    def stop(self) -> None:
        """Everything as it was, whether or not it came to an end."""
        if self.going:
            self.going, self._waits, self._ctx.how = False, False, gl.How()
            self._heaven.wet, self._heaven.snow = self._laid
            glfw.swap_interval(1)

    @property
    def weather(self) -> Sky | None:
        """What to draw in place of the weather there is."""
        return None if not self.going else CLEAR if self._at >= 0 and TRIALS[self._at].dry else STORM

    @property
    def says(self) -> tuple[str, str]:
        """What to show meanwhile."""
        if self._at < 0:
            return "Measuring: waiting for the land", "Stay where you are. This takes about a minute. Esc breaks it off"
        name = TRIALS[self._at].name
        return f"Measuring, {self._at + 1} of {len(TRIALS)}: {'without ' * bool(TRIALS[self._at].part)}{name[0].lower()}{name[1:]}", "Esc breaks it off"

    def drawn(self, began: float) -> bool:
        """A picture is drawn that was begun then. Whether it is to be shown: while we wait for the card, the one in the window will do, or some drivers would wait for the screen too."""
        if not self.going or self._at < 0:
            return True
        now = time.perf_counter()
        if now - self._since > SETTLES_S:
            self._python.append((now - began) * 1000)
        if self._waits:
            self._ctx.finish()
            self._done.append((time.perf_counter() - began) * 1000)
        return not self._waits

    def frame(self, began: float, settled: bool) -> bool:
        """Another picture begins. True once all of it is done."""
        since, self._last = began - self._last if self._last >= 0 else 0.0, began
        passed = began - self._since
        if self._at < 0:
            if passed > SETTLES_S * 4 and settled or passed > WAITS_S:
                self._whole = settled
                self._next(began)
            return False
        if passed - since < SETTLES_S:  # that one was begun too early
            return False
        if not self._waits:
            self._every.append(since * 1000)
            self._waits = passed >= SETTLES_S + LASTS_S and len(self._every) >= FEWEST
            return False
        if passed < SETTLES_S + 2 * LASTS_S or len(self._done) <= FEWEST:
            return False
        self._note()
        return self._next(began)

    def _note(self) -> None:
        trial = TRIALS[self._at]
        if trial is ALL:
            self._here, self._size = dict(self._ctx.sent), self._ctx.size
        draws, triangles = self._here.get(trial.part, (0, 0))
        if trial in (ALL, AGAIN):
            draws, triangles = (sum(each[n] for each in self._ctx.sent.values()) for n in (0, 1))
        self._found.append(Row(trial.name, middle(self._every), middle(self._done[1:]), middle(self._python), draws, triangles))  # the first had others before it to wait for

    def _next(self, now: float) -> bool:
        self._at += 1
        while self._at < len(TRIALS) and TRIALS[self._at].part and TRIALS[self._at].part not in self._here:
            self._found.append(Row(TRIALS[self._at].name))  # there is none of it here
            self._at += 1
        if self._at == len(TRIALS):
            self.rows = tuple(self._found)
            self.about = _card(self._ctx), f"{'In ' + _browser() if BROWSER else 'In a window of its own'}, {self._size[0]} x {self._size[1]}, lore {called()}"
            self.told = told(self.rows, BROWSER, self._whole)
            self.stop()
            return True
        self._since, self._waits, self._every, self._done, self._python, self._ctx.how = now, False, [], [], [], TRIALS[self._at].how
        return False

    def cells(self) -> list[tuple[str, ...]]:
        """The table, a row at a time, as `HEADS` says."""
        out: list[tuple[str, ...]] = []
        for row in self.rows:
            if not row.done:
                out.append((row.name, "none here", "", "", "", "", ""))
                continue
            much = "" if row.name in (ALL.name, AGAIN.name) else f"{saved(self.rows, row):+.1f}"
            out.append((row.name, f"{row.every:.1f}", f"{row.done:.1f}", f"{row.python:.1f}", much, f"{row.draws:,}" if row.draws else "", f"{row.triangles:,}" if row.draws else ""))
        return out

    def text(self) -> str:
        """All of it, to be pasted somewhere."""
        lines = [HEADS, *self.cells()]
        wide = [max(len(line[n]) for line in lines) for n in range(len(HEADS))]
        table = ["  ".join(cell.ljust(wide[n]) if n == 0 else cell.rjust(wide[n]) for n, cell in enumerate(line)).rstrip() for line in lines]
        return "\n".join((*self.about, "Rain and fog as hard as they get", "", *table, "", *EXPLAINS, "", *self.told, ""))


HEADS: Final = ("Left out", "Every, ms", "Done in, ms", "Python, ms", "Saves, ms", "Draws", "Triangles")


EXPLAINS: Final = ("Every: how often a picture comes.", "Done in: how long Python and the card take for one. That is what counts, and what is saved is saved of that.")


def _card(ctx: gl.Context) -> str:
    if BROWSER:  # which does not tell just anybody
        from ..browser import window
        return window.card() or ctx.card
    return ctx.card


def _browser() -> str:
    from ..browser import window
    return window.browser()
