"""Building, from choosing a piece to taking its outline away again: what one looks at, what a key does to it, and the words for it.

While a piece hangs before us the key that takes things down means outlines, and nothing else. A press takes the one that is marked.
Held on, it takes all of our own near by, but only after everything that would go has been red for two seconds.
"""

from typing import Final

from ..world.body import TICKS
from ..world.confirm import Person
from ..world.crafts import FAR_PLAN, MOST_GONE, as_near_as_plans, held_up, may_build, unplan, why_not_unplan
from ..world.planet import apart
from ..world.ring import STEPS_PER_M
from ..world.works import PIECES, Work, numbered
from .hands import Place, taken
from .homes import Spot
from .hud import GOLD, INK, WARN, Line
from .joints import around, sort_of

SLIP: Final = TICKS // 2  # a key held no longer than this was only pressed
WARNS: Final = 2 * TICKS  # and so long it shows what would go, before it does
_PACE: Final = 2 * STEPS_PER_M // 5


def marked(who: Person, eye: Place, look: Place) -> Work | None:
    """The outline one looks at that one may take away, as far off as one may put them down. A look goes through those of others."""
    for far, work in around(who.ground.works, eye).outlines(eye, look):
        if (work.owner == who.mark or who.admin) and as_near_as_plans(who, work):
            long = max(1, round(sum(part * part for part in look) ** 0.5))
            hidden = any(who.ground.earth(*(at + part * off // long for at, part in zip(eye, look, strict=True))) for off in range(STEPS_PER_M, round(far), _PACE))
            return None if hidden else work
    return None


def own(who: Person) -> tuple[list[Work], int]:
    """All of our own outlines near by that would go, the nearest first, and how many more there are that would not."""
    body = who.body
    mine = [work for work in who.ground.works.near(body.x, body.y, FAR_PLAN)
            if not work.stands and not work.piece.wild and work.owner == who.mark and as_near_as_plans(who, work)]
    go = [work for work in mine if not why_not_unplan(who, work)]
    go.sort(key=lambda work: sum(part * part for part in apart(body.x, body.y, work.x, work.y)) + (work.z - body.z) ** 2)
    return go, len(mine) - len(go)


def _many(count: int) -> str:
    return f"{count} outline{'s' * (count != 1)}"


class Plans:
    def __init__(self) -> None:
        self.snap = True  # do pieces join what is there?
        self.firm = False  # has the piece been turned by hand since the last one went down?
        self.marked: Work | None = None
        self.going: tuple[int, ...] = ()  # what goes if the key is held on
        self._mine: tuple[object, int] = None, 0  # how many we have near, and as of when
        self._pressed = 0  # the outline a key was pressed for
        self._held = -1  # ticks since then, or -1
        self._gone = self._left = 0

    def see(self, who: Person, eye: Place, look: Place) -> None:
        self.marked = marked(who, eye, look)

    def stop(self) -> None:
        """Nothing hangs before us any more."""
        self.marked, self.going, self.firm = None, (), False
        self._pressed, self._held, self._gone, self._left = 0, -1, 0, 0

    def turn(self, who: Person, plan: Spot | None, turned: int) -> int:
        """A quarter turn on from how it hangs there. A door in its frame goes half round, so that it opens to the other side."""
        self.firm = True
        if plan is None:
            return (turned + 1) % 4
        framed = sort_of(plan[0]) == "leaf" and any((work.x, work.y, work.z) == plan[1:4] and sort_of(work.kind) == "wall" for work in who.ground.works.near(*plan[1:3]))
        return (plan[4] + 1 + framed) % 4

    def press(self) -> str:
        """The key went down. What to say if it was for nothing."""
        self._pressed, self._held = self.marked.number if self.marked else 0, 0
        return "" if self.marked else "You look at no outline of yours"

    def hold(self, who: Person, held: bool) -> tuple[list[Work], tuple[str, str]]:
        """A tick with a piece before us. What went in it, and what there is to say."""
        if self._pressed and who.tick >= who.ready:
            work, self._pressed = who.ground.works.all.get(self._pressed), 0
            if work is not None:
                return ([work], ("", "")) if unplan(who, work.number) else ([], (why_not_unplan(who, work) or "Not now", ""))
        if self._held < 0:
            return [], ("", "")
        if not held:
            words = self._done()
            self._held = -1
            return [], words
        self._held += 1
        if self._held == SLIP:
            here, self._left = own(who)
            self.going = tuple(work.number for work in here)
            if not here and self._left:
                return [], (f"{_many(self._left)} stay{'s' * (self._left == 1)}", "Look at one to see why.")
        if self._held < SLIP + WARNS or not self.going or who.tick < who.ready:
            return [], ("", "")
        # A few at a time, so that no packet gets too large. If those will not go, look for the one it is.
        some = tuple(number for number in self.going[:MOST_GONE] if number in who.ground.works.all)
        while some:
            works = [who.ground.works.all[number] for number in some]
            if unplan(who, *some):
                self._gone += len(some)
                self.going = tuple(number for number in self.going if number not in some)
                return works, ("", "") if self.going else self._done()
            some = some[:len(some) // 2]
        self._left += 1
        self.going = self.going[1:]
        return [], ("", "")

    def _done(self) -> tuple[str, str]:
        """No more go. What to say, if any went."""
        gone, left = self._gone, self._left + len(self.going)
        self.going, self._gone, self._left = (), 0, 0
        return (f"{_many(gone)} gone", f"{_many(left)} stayed. Look at one to see why." if left else "") if gone else ("", "")

    def _near(self, who: Person) -> int:
        """How many of our own would go. Counted again only when something was built or we have walked on."""
        now = who.ground.works.version, who.body.x >> 10, who.body.y >> 10
        if self._mine[0] != now:
            self._mine = now, len(own(who)[0])
        return self._mine[1]

    def lines(self, who: Person, plan: Spot, good: bool, lift: int) -> tuple[Line, ...]:
        """What to know with a piece before us."""
        if self.going and self._held >= SLIP:
            left = max(SLIP + WARNS - self._held, 0)
            return ((f"All {len(self.going)} of your outlines near here go" + (f" in {-(-2 * left // TICKS) / 2:.1f} s" if left else ""), 22, WARN), ("Let go of [unbuild] to keep them", 16, INK))
        kind, x, y, z, _ = plan
        raised = f", {abs(lift) / STEPS_PER_M:g} m {'higher' if lift > 0 else 'lower'}" if lift else ""
        out: list[Line] = [(PIECES[kind].name.capitalize() + raised, 18, GOLD)]
        if good:
            joins = f"  \u00b7  [snap] {'do not join' if self.snap else 'join what is there'}" if sort_of(kind) else ""
            out.append((f"[left] put it down  \u00b7  [turn] turn  \u00b7  wheel: higher or lower{joins}  \u00b7  [right] stop", 14, INK))
        else:
            why = ("There is one already" if numbered(*plan) in who.ground.works.all or taken(who, plan) else "This ground is everyone's. Build a little further out" if who.ground.shared(x, y) and not who.admin
                   else "This ground is kept for a ruin. Build a little further out" if not may_build(who, x, y) else "Something like it is here already" if held_up(who, x, y, z) else "Nothing to hold on to here")
            out.append((why, 18, WARN))
        if self.marked is not None:
            name, why = self.marked.piece.name, why_not_unplan(who, self.marked)
            many = self._near(who)
            out.append((f"{name.capitalize()}: {why[0].lower()}{why[1:]}" if why else f"[unbuild] take away the {name} you look at" + (f"  \u00b7  held: all {many} of yours near here" if many > 1 else ""), 14, WARN if why else GOLD))
        return tuple(out)
