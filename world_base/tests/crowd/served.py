"""The server of a crowd test: the real one, with a clock on each of its parts. It changes no rule, and gives newcomers a kit so that there is work to do at once.

It is begun by `python -m world_base.tests.crowd` and writes one row a second. A thread of its own does that, so there are rows also while the world hangs.
"""

import argparse
import cProfile
import gc
import json
import math
import os
import random
import sys
import threading
import time
from collections import Counter
from functools import lru_cache

from ...host import aloud, open_host
from ...world import caves, confirm, creatures, field, ground, net, things
from ...world.body import Body
from ...world.confirm import News
from ...world.ring import STEPS_PER_M
from .machine import keep_to, mine_mb

TOOLS = ((things.gear(things.SHOVEL, 5), 5), (things.gear(things.PICK, 5), 5), (things.gear(things.AXE, 5), 5))
PLANKS = ((things.PLANK, 4000),)  # so heavy that whoever has them walks at a quarter of the pace, so only builders do
BUILDS = 1  # and they are known by their species: nothing else about a newcomer says what they are


class Meter:
    """Seconds, messages and bytes since the last row. One thread adds, another reads."""

    def __init__(self) -> None:
        self.spent: Counter[str] = Counter()
        self.sent: Counter[str] = Counter()
        self.bytes: Counter[str] = Counter()
        self.lost: Counter[str] = Counter()
        self.steps: list[float] = []
        self.began = time.perf_counter()  # the step that is under way
        self.by: Counter[int] = Counter()  # seconds of everybody's time that each player took
        self.longest: dict[int, float] = {}  # and at one go
        self.pauses: list[float] = []  # when Python stood still to look for what nobody holds any more
        self._paused = 0.0
        gc.callbacks.append(self._collects)

    def _collects(self, when, _):
        if when == "start":
            self._paused = time.perf_counter()
        else:
            self.pauses.append(time.perf_counter() - self._paused)

    def each(self, rule):
        """The same, but told apart by who it was for."""
        def timed(visitor, now):
            began = time.perf_counter()
            try:
                return rule(visitor, now)
            finally:
                took = time.perf_counter() - began
                self.by[visitor.number] += took
                self.longest[visitor.number] = max(self.longest.get(visitor.number, 0.0), took)
        return timed

    def main_only(self, name, rule):
        """The same, but only what everybody has to wait for: what a pool does meanwhile is no loss."""
        timed = self.clocked(name, rule)
        return lambda *args, **more: (timed if threading.current_thread() is threading.main_thread() else rule)(*args, **more)

    def clocked(self, name, rule):
        spent, clock = self.spent, time.perf_counter

        def timed(*args, **more):
            began = clock()
            try:
                return rule(*args, **more)
            finally:
                spent[name] += clock() - began
        return timed


def fitted(host) -> Meter:
    """Put a clock on everything we want to know the price of."""
    meter, server = Meter(), host.server
    for where, names in ((host, {"_hear": "hear", "_let_in": "door", "_say_to": "say"}), (server, {"confirm_all": "confirm", "live": "live", "join": "join", "_crowd": "crowd", "_run_sleepers": "sleepers", "_read_air": "air"}),
                         (server.wild, {"step": "creatures", "near": "near"}), (host._watch, {"select": "idle"})):
        for name, called in names.items():
            try:
                setattr(where, name, meter.clocked(called, getattr(where, name)))
            except AttributeError:
                setattr(type(where), name, meter.clocked(called, getattr(type(where), name)))  # it has slots, so it has to be done to its kind
    for where, name, called in ((caves.Caves, "_patch", "new caves"), (ground.Ground, "_read", "new land"), (ground, "plot", "new plants"), (creatures.Wild, "_settle", "newcomers"), (creatures, "survey", "new nests")):
        setattr(where, name, meter.main_only(called, getattr(where, name)))
    for name in ("dig", "build", "take", "leave", "settle", "lock"):
        setattr(host._store, name, meter.clocked("save", getattr(host._store, name)))
    field.carve = lru_cache(maxsize=2048)(meter.clocked("carve", field.carve.__wrapped__))  # only what is not remembered already
    pack, shut, drop = net._body, net.Pipe.send_body, host._drop
    host._hear = meter.each(host._hear)

    def body(what, *more):
        began = time.perf_counter()
        made = pack(what, *more)
        meter.spent["pack"] += time.perf_counter() - began
        kind = type(what.what if isinstance(what, News) else what).__name__
        meter.sent[kind] += 1
        meter.bytes[kind] += len(made) + 25  # as much as the length, the lock and a WebSocket put round it
        return made

    def dropped(each, why):
        if each in host.visitors:
            meter.lost[("player: " if each.number else "at the door: ") + (why or "made room")] += 1
        drop(each, why)

    net._body, net.Pipe.send_body, net.Pipe.flush = body, meter.clocked("lock", shut), meter.clocked("wire", net.Pipe.flush)
    host._drop = dropped
    return meter


def rows(host, meter: Meter, where: str) -> None:
    server, last = host.server, time.perf_counter()
    beat, cpu, before = server.beat, time.process_time(), Counter()
    with open(where, "w", encoding="utf-8", buffering=1) as out:
        while True:
            time.sleep(1)
            now, busy = time.perf_counter(), time.process_time()
            steps, meter.steps = meter.steps, []
            pauses, meter.pauses = meter.pauses, []
            by, meter.by, longest, meter.longest = meter.by, Counter(), meter.longest, {}
            total = Counter({f"{part} {name}": much for part, book in (("s", meter.spent), ("n", meter.sent), ("b", meter.bytes)) for name, much in list(book.items())})
            try:
                visitors, guests = list(host.visitors), list(server.guests.values())
            except RuntimeError:  # it changed while we looked
                continue
            waits = [len(each.pipe.out) for each in visitors]
            out.write(json.dumps({
                "at": now, "over": now - last, "players": len(guests), "lines": len(visitors), "beats": (server.beat - beat) / (now - last), "behind": (now - server._began) * 16 - server.beat,
                "stuck": now - meter.began, "steps": [round(step, 4) for step in sorted(steps)[-400:]], "cpu": (busy - cpu) / (now - last), "mb": mine_mb(),
                "pauses": [round(pause, 4) for pause in pauses], "by": {number: [round(took, 4), round(longest.get(number, 0.0), 4)] for number, took in by.items() if number},
                "names": {number: each.name for number, each in list(server.guests.items())},
                "held": sum(waits), "held_most": max(waits, default=0), "refused": sum(each.refused for each in guests), "flags": dict(Counter(flag for each in guests for flag in set(each.flags))),
                "told": sum(len(each.told) for each in guests), "holes": len(server.news), "taken": len(server._ground.taken), "pieces": len(server._ground.works.all), "homes": len(server._ground.lots.all),
                "creatures": len(server.wild.creatures), "lost": dict(meter.lost), **{name: round(much - before[name], 6) for name, much in total.items() if much != before[name]}}) + "\n")
            last, beat, cpu, before = now, server.beat, busy, total


def main() -> None:
    aloud()
    asked = argparse.ArgumentParser()
    asked.add_argument("--rows", required=True)
    asked.add_argument("--port", type=int, default=0)
    asked.add_argument("--homes", action="store_true")
    asked.add_argument("--cores", type=int, nargs=2, default=(0, 4))
    asked.add_argument("--admin", default="")
    asked.add_argument("--profile", default="", help="write down where the time goes, function by function. It makes everything about twice as slow")
    asked.add_argument("--wide", type=int, default=150, help="metres round the first start over which newcomers of a town are spread")
    asked.add_argument("--no-pauses", action="store_true", help="Python never stops to look for what nobody holds any more")
    options = asked.parse_args()
    if "LORE_SAVES" not in os.environ:
        sys.exit("Say in LORE_SAVES where this world may be kept. It must not be anybody's real one")
    keep_to(range(*options.cores), politely=False)
    born = confirm.born

    def with_kit(species, *args):
        life = born(species, *args)
        for thing, many in TOOLS + PLANKS * (species == BUILDS):
            life.bag = things.with_more(life.bag, thing, many) or life.bag
        return life

    confirm.born = with_kit
    host = open_host(bind="127.0.0.1", port=options.port, admins=(options.admin,) if options.admin else (), most=1 << 20, survival=True, homes=options.homes)
    host.per_place = 0  # they all come from here
    if not options.homes:
        land, dice, (x, y) = host.server._ground, random.Random(3), host.server.haven[0]

        def somewhere(_place: int) -> Body:
            """In the town, dry, and where one may dig."""
            while True:
                way, far = dice.random() * math.tau, STEPS_PER_M * (60 + (options.wide - 60) * dice.random() ** 0.5)
                at = x + round(math.sin(way) * far), y + round(math.cos(way) * far)
                if land.water(*at) < land.height(*at):
                    return Body(*at, land.height(*at))

        host._start = somewhere
    meter = fitted(host)
    if options.no_pauses:
        gc.collect()
        gc.freeze()
        gc.disable()
    over = threading.Event()

    def ears() -> None:
        sys.stdin.read()  # until whoever began us lets go
        over.set()
        time.sleep(20)  # writing it all down may take longer than anybody wants to wait
        os._exit(0)

    threading.Thread(target=ears, daemon=True).start()
    print(json.dumps({"port": host.port, "began": host.server._began, "starts": [[x, y] for x, y in host.server.haven]}), flush=True)
    threading.Thread(target=rows, args=(host, meter, options.rows), daemon=True).start()
    watch = cProfile.Profile() if options.profile else None
    while not over.is_set():
        meter.began = time.perf_counter()
        idle = meter.spent["idle"]
        if watch:
            watch.runcall(host.step)
        else:
            host.step()
        meter.steps.append(time.perf_counter() - meter.began - (meter.spent["idle"] - idle))
    if watch:
        watch.dump_stats(options.profile)
    host.close()
    host.server.close()


if __name__ == "__main__":
    main()
