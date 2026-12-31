"""What it costs a server to judge what players do, and nothing else: no line, no creatures, no pictures.

    python -m world_base.tests.crowd.judged --write moves.bin --players 35 --seconds 12     the bots play, and every packet of theirs is kept
    python -m world_base.tests.crowd.judged --read moves.bin                                a new server judges the very same packets

The second says how long that took, and gives one number for all that came of it. Two versions of the game that give the same number have judged alike.
"""

import argparse
import atexit
import hashlib
import math
import os
import pickle
import random
import shutil
import tempfile
import time

STEP = 1 / 64  # seconds between two looks at the line


class Kept:
    """The line of a bot whose server is right here. It notes what is sent, and hands over what is said."""

    def __init__(self, server, number, notes) -> None:
        self.server, self.number, self.notes = server, number, notes

    def send(self, packet) -> None:
        self.notes.append(packet)

    def tell(self, what) -> None:
        """Where somebody looks changes nothing that is judged."""

    def collect(self):
        post = self.server.guests[self.number].post
        said = list(post)
        post.clear()
        return said


def world(homes: bool, clock):
    """A server with nothing alive in it, whose time is ours."""
    from ...host import open_host
    from ...world import confirm, things
    from .served import BUILDS, PLANKS, TOOLS
    born = confirm.born

    def with_kit(species, *args):
        life = born(species, *args)
        for thing, many in TOOLS + PLANKS * (species == BUILDS):
            life.bag = things.with_more(life.bag, thing, many) or life.bag
        return life

    host = open_host(bind="127.0.0.1", port=0, most=1 << 20, keep=False, survival=True, homes=homes)
    confirm.born, host.server.wild, host.server._clock = with_kit, None, clock
    host.server._began = host.server._grown = host.server._minute = host.server._swept = clock()
    return host, lambda: setattr(confirm, "born", born)


def places(server, many: int, homes: bool):
    from ...world.body import Body
    from ...world.ring import STEPS_PER_M as M
    land, dice, (x, y) = server._ground, random.Random(3), server.haven[0]
    found = []
    while len(found) < many:
        way, far = dice.random() * math.tau, M * (0 if homes else 60 + 90 * dice.random() ** 0.5)
        at = x + round(math.sin(way) * far), y + round(math.cos(way) * far)
        if homes or land.water(*at) < land.height(*at):
            found.append(Body(*at, land.height(*at)))
    return found


def write(where: str, many: int, seconds: float, homes: bool, only: str) -> None:
    from ...world.confirm import Link, arrive
    from ...world.ground import Ground
    from .bots import ROLES, Bot
    now, land = [0.0], Ground(2026)
    host, _ = world(homes, lambda: now[0])
    server, notes, steps, bots, joins = host.server, [], [], [], []
    for n, body in enumerate(places(server, many, homes)):
        role = only or ROLES[(n * 7) % 10 % 3 if (n * 7) % 10 < 9 else 0]
        joins.append((f"b{n}", (body.x, body.y, body.z), int(role == "builder")))
        welcome = server.join(f"b{n}", body, joins[-1][2])
        who = arrive(welcome, land.twin())
        bot = Bot(f"b{n}", role, random.Random(n), (0, 150) if homes else (50, 150))
        bot.begin(who, Link(welcome.number, who, Kept(server, welcome.number, notes), welcome.seal, welcome.clock))
        bot.last, bot.next = 0.0, n / many / 10
        bots.append(bot)
    refused = 0
    for step in range(round(seconds / STEP)):
        now[0] = step * STEP
        for bot in bots:
            if bot.next <= now[0]:
                bot.turn(now[0])
        steps.append((now[0], tuple(notes)))
        refused += sum(not server.confirm(packet) for packet in notes)
        notes.clear()
    with open(where, "wb") as out:
        pickle.dump((homes, joins, steps), out)
    print(f"{sum(len(packets) for _, packets in steps)} packets of {many} players in {seconds} s, {refused} refused")


def read(where: str, times: int, late: int) -> None:
    from ...world import field
    from ...world.body import Body
    with open(where, "rb") as kept:
        homes, joins, steps = pickle.load(kept)  # ours: we wrote it ourselves
    if late > 1:  # then it has more to look at each time
        steps = [(steps[min(n + late, len(steps)) - 1][0], tuple(packet for _, packets in steps[n : n + late] for packet in packets)) for n in range(0, len(steps), late)]
    for _ in range(times):  # the land is worked out the first time, and that is not what we ask about
        field.carve.cache_clear()
        now = [0.0]
        host, undo = world(homes, lambda: now[0])
        server, told, took, longest, judged = host.server, hashlib.sha256(), 0.0, 0.0, 0
        for name, at, species in joins:
            server.join(name, Body(*at), species)
        together = getattr(server, "confirm_all", lambda packets: [server.confirm(packet) for packet in packets])
        for now[0], packets in steps:
            began = time.perf_counter()
            fine = together(packets)
            spent = time.perf_counter() - began
            took, longest, judged = took + spent, max(longest, spent), judged + len(packets)
            told.update(repr(fine).encode())
        for number, guest in server.guests.items():
            told.update(repr((number, guest.last, guest.person.state(), guest.flags)).encode())
        ground = server._ground
        told.update(repr((sorted((hole.x, hole.y, hole.z, hole.radius) for hole in server.news), sorted(ground.taken), sorted(ground.works.all.items()), ground.changes)).encode())
        print(f"{judged} packets, {took / judged * 1e6:.0f} us each, {took / steps[-1][0]:.1%} of the time there is, longest step {longest * 1e3:.1f} ms, came to {told.hexdigest()[:16]}", flush=True)
        undo()


def main() -> None:
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--write", default="")
    asked.add_argument("--read", default="")
    asked.add_argument("--players", type=int, default=35)
    asked.add_argument("--seconds", type=float, default=12.0)
    asked.add_argument("--town", action="store_true")
    asked.add_argument("--role", default="")
    asked.add_argument("--late", type=int, default=1, help="look at the line only every so many times, like a server that has much to do")
    asked.add_argument("--times", type=int, default=3)
    options = asked.parse_args()
    saves = os.environ["LORE_SAVES"] = tempfile.mkdtemp(prefix="lore-crowd-")
    atexit.register(shutil.rmtree, saves, ignore_errors=True)
    if options.write:
        write(options.write, options.players, options.seconds, not options.town, options.role)
    if options.read:
        read(options.read, options.times, options.late)


if __name__ == "__main__":
    main()
