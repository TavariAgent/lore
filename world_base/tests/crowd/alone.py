"""What one beat of the world costs with 10 to 100,000 players in it, without a line and without a deed. Everybody stands still.

    python -m world_base.tests.crowd.alone                      in one town, which is where everybody sees everybody
    python -m world_base.tests.crowd.alone --apart              each a kilometre from the next, as homes lie

No machine here can play 100,000 clients. But the server's own work for them can be done and timed: if that alone takes longer than a beat, no line
and no faster client will help. What is too slow to be done for all is done for some of them, and the table says so.
"""

import argparse
import atexit
import os
import random
import shutil
import tempfile
import time

BEAT_MS = 62.5
ENOUGH = 20.0  # seconds to spend on one thing


def for_each(rule, numbers) -> tuple[float, bool]:
    """Seconds that this takes for all of them, and whether all of them were tried."""
    began, done = time.perf_counter(), 0
    for number in numbers:
        rule(number)
        done += 1
        if time.perf_counter() - began > ENOUGH:
            break
    return (time.perf_counter() - began) * len(numbers) / done, done == len(numbers)


def main() -> None:
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--steps", type=int, nargs="+", default=[10, 100, 1000, 10_000, 100_000])
    asked.add_argument("--apart", action="store_true")
    options = asked.parse_args()
    saves = os.environ["LORE_SAVES"] = tempfile.mkdtemp(prefix="lore-crowd-")
    atexit.register(shutil.rmtree, saves, ignore_errors=True)

    from ...host import open_host
    from ...world import net
    from ...world.body import Body
    from ...world.confirm import BANK, RULES, Guest, Person, Sight
    from ...world.cells import Removal
    from ...world.life import born
    from ...world.ring import STEPS_PER_M as M
    from .machine import mine_mb

    print("| Players | Who sees whom, ms | Packing that, ms | A step for each, ms | One hole told to all, ms | Beats a second at best, of 16 | MB | Tried for all? |\n|" + "---|" * 8)
    for many in options.steps:
        host = open_host(bind="127.0.0.1", port=0, most=1 << 20, keep=False, survival=True, homes=False)
        server, dice, before = host.server, random.Random(1), mine_mb()
        (x, y), side = server.haven[0], round(many ** 0.5) + 1
        for number in range(1, many + 1):
            at = (x + (number % side) * 1024 * M, y + (number // side) * 1024 * M) if options.apart else (x + dice.randrange(-150 * M, 150 * M), y + dice.randrange(-150 * M, 150 * M))
            z = server._ground.height(*at) if not options.apart else 100 * M
            life = born(0, (*at, z), True)
            server.guests[number] = Guest(f"p{number}", Person(Body(*at, z), server._ground, life=life, number=number), 0, BANK, 0.0, 0.0)
        numbers = list(server.guests)
        crowds = {}
        began = time.perf_counter()
        among = server._mapped()  # once for everybody, as `live` does
        mapping = time.perf_counter() - began
        seeing, all_seen = for_each(lambda n: crowds.__setitem__(n, server._crowd(n, among)) if len(crowds) < 50 else server._crowd(n, among), numbers)
        seeing += mapping
        packed = list(crowds.values())
        known = {}
        packing, all_packed = for_each(lambda n: net._body(Sight(1, (), people=packed[n % len(packed)]), known), numbers)
        for n in numbers[:300] if not options.apart else ():  # the land has to be worked out once, and that is not what we ask here
            RULES["walk"](server.guests[n].person, 0, 1024, 0, False, False, False, False)
        steps, all_stepped = for_each(lambda n: [RULES["walk"](server.guests[n].person, 0, 1024, 0, False, False, False, False) for _ in range(4)], numbers) if not options.apart else (float("nan"), True)
        hole = Removal(x, y, 0, M)
        began = time.perf_counter()
        server._tell(0, [hole])
        for guest in server.guests.values():
            net._body(guest.post[-1], known)
        telling = time.perf_counter() - began
        whole = seeing + packing + (steps if steps == steps else 0)
        print(f"| {many:,} | {seeing * 1000:,.1f} | {packing * 1000:,.1f} | {steps * 1000:,.1f} | {telling * 1000:,.1f} | {min(1 / max(whole, 1e-9), 16):.4g} | {mine_mb() - before} "
              f"| {'yes' if all_seen and all_packed and all_stepped else 'no, worked out from some'} |", flush=True)
        host.close()


if __name__ == "__main__":
    main()
