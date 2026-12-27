"""python -m world_base.review : who touched the wrong spirits so often that a legend turned away.

    python -m world_base.review                      # everyone waiting to be looked at
    python -m world_base.review --pardon joe Ember   # a person after all: their range begins at 1 again

Something that sees only colours is fooled by about half of the masks. Someone who clicks anything
crosses a fifth of the time. People do neither for long. Close the game first: it holds the world open.
"""

import argparse
import time
from pathlib import Path

from .world.kinds import KINDS
from .world.store import SAVES, Review, Store

SEED = 2026


def told(each: Review) -> str:
    fooled = f"{100 * each.fooled / each.masks:.0f}% of {each.masks:,} masks" if each.masks else "no masks met"
    return (f"{each.name}: {KINDS[each.kind].name}, {time.strftime('%Y-%m-%d %H:%M', time.localtime(each.at))}\n"
            f"    {each.touches:,} spirits touched, {100 * each.crossed / max(each.touches, 1):.1f}% of them the wrong one, fooled by {fooled}\n"
            f"    best chain {each.best:,}, {each.lived / 3600:.1f} hours lived")


def main(words: list[str] | None = None, folder: Path = SAVES) -> None:
    asked = argparse.ArgumentParser(prog="python -m world_base.review")
    asked.add_argument("--pardon", nargs=2, metavar=("NAME", "KIND"))
    options = asked.parse_args(words)
    store = Store(SEED, folder)
    try:
        if options.pardon:
            name, kind = options.pardon
            which = next((i for i, each in enumerate(KINDS) if each.name.lower() == kind.lower()), -1)
            print(f"{name} may meet the legend of {kind} again." if which >= 0 and store.pardon(name, which)
                  else f"Nobody called {name} is waiting over {kind}.")
            return
        waiting = store.reviews()
        print("\n".join(told(each) for each in waiting) if waiting else "Nobody is waiting to be looked at.")
    finally:
        store.close()


if __name__ == "__main__":
    main()
