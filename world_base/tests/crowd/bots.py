"""Players without a window, who never rest. Each is a whole client: its own copy of the world, the real rules, real seals, a real locked line.

    digger      digs as fast as a shovel or a pick lets it, and walks on into the hole
    gatherer    goes from plant to plant and takes each, and mows whatever grass is on the way
    builder     puts down one block after another and brings it what it needs
    walker      only walks, with a look round 60 times a second like the game itself. These few say how it feels to play

`--silent` ones only hold a line and look about. They do less than any real player, so where they are too many, everybody is.
"""

import argparse
import json
import math
import random
import socket
import sys
import threading
import time
from collections import Counter, deque
from types import SimpleNamespace

from ...world import grass, net
from ...world.actions import dig, walk
from ...world.blade import LOOK
from ...world.body import TICKS, UNIT
from ...world.confirm import Facing, Sight, Verdict
from ...world.crafts import bring, force, gather, mow, outline
from ...world.ground import Ground
from ...world.net import NoEntry, Pipe, Pulse, entering
from ...world.planet import apart
from ...world.ring import STEPS_PER_M as M
from ...world.works import BY_NAME, numbered, settled
from .machine import keep_to

ROLES = ("digger", "gatherer", "builder")
BLOCK = BY_NAME["block"]
OUT = 10  # times a second that a busy one looks at its line
LOOKS = 60  # and a walker


class Bot:
    def __init__(self, name: str, role: str, dice: random.Random, wide: tuple[int, int]) -> None:
        self.name, self.role, self.dice = name, role, dice
        self.who = self.link = None
        self.way = dice.random() * math.tau
        self.near, self.far = wide  # metres from the middle, between which they work
        self.owed = 0.0
        self.last = self.faced = self.next = time.perf_counter()
        self.stood, self.stuck, self.task, self.idle = (0, 0), 0, None, 0
        self.did: Counter[str] = Counter()

    def begin(self, who, link) -> None:
        self.who, self.link = who, link
        self.home = who.body.x, who.body.y
        if self.near:  # a town has its start in the middle
            self.home = min(who.ground.commons, key=lambda each: max(map(abs, apart(*each, *self.home))))
        self.last = time.perf_counter()

    # What they do in one tick

    def tick(self) -> None:
        who, body = self.who, self.who.body
        out = apart(*self.home, body.x, body.y)
        gone = math.hypot(*out) / M
        if gone > self.far and who.tick % 16 == 0:
            self.way = math.atan2(-out[0], -out[1]) + self.dice.uniform(-0.5, 0.5)
            self.task = None
        elif gone < self.near and self.role != "walker" and who.tick % 16 == 0:
            self.way = math.atan2(*out)
        settling = gone < self.near and self.role != "walker"  # nobody may dig or build where newcomers arrive
        pace = 1.0
        if not settling and not who.life.down:
            pace = getattr(self, self.role)()
        if who.tick % 32 == 0:
            moved = max(abs(body.x - self.stood[0]), abs(body.y - self.stood[1]))
            self.stuck = self.stuck + 1 if pace and moved < M // 8 else 0
            self.stood = body.x, body.y
            if self.stuck > 3:
                self.way, self.task, self.stuck = self.dice.random() * math.tau, None, 0
        walk(who, round(math.sin(self.way) * UNIT * pace), round(math.cos(self.way) * UNIT * pace), 0, self.stuck > 0, settling, False, False)

    def look(self, down: float) -> tuple[int, int, int]:
        flat = math.cos(down) * LOOK
        return round(math.sin(self.way) * flat), round(math.cos(self.way) * flat), round(-math.sin(down) * LOOK)

    def digger(self) -> float:
        who = self.who
        if who.tick >= who.ready:
            if dig(who, *self.look(self.dice.uniform(0.3, 0.9))):
                self.did["dug"] += 1
                self.idle = 0
            else:
                self.idle += 1
                if self.idle > 40:
                    self.way, self.idle = self.dice.random() * math.tau, 0
        return 0.25

    def gatherer(self) -> float:
        who, body, ground = self.who, self.who.body, self.who.ground
        if self.task is None and who.tick % 16 == 0:
            able = [plant for plant in ground.plants_near(body.x, body.y, 24 * M) if force(who.life, plant)]
            self.task = min(able, key=lambda plant: max(abs(plant.x - body.x), abs(plant.y - body.y)), default=None)
        plant = self.task
        if plant is not None:
            east, north = apart(body.x, body.y, plant.x, plant.y)
            self.way = math.atan2(east, north)
            if max(abs(east), abs(north)) < 3 * M:
                if who.tick >= who.ready:
                    if gather(who, *plant.name):
                        self.did["gathered"] += 1
                    else:
                        self.task = None
                if not ground.stands(plant):
                    self.task = None
                return 0.0
        if who.tick >= who.ready:
            for _ in range(3):
                x, y = (at + self.dice.randrange(-3 * M, 3 * M) for at in (body.x, body.y))
                if ground.grass(x >> grass.BITS, y >> grass.BITS) >= grass.WAIST and mow(who, x >> grass.BITS, y >> grass.BITS):
                    self.did["mown"] += 1
                    break
        return 0.6

    def builder(self) -> float:
        who, body, ground = self.who, self.who.body, self.who.ground
        if who.tick < who.ready:
            return 0.25
        if self.task is not None:
            if bring(who, self.task):
                self.did["built"] += 1
            self.task = None
            return 0.25
        side = self.dice.choice((-1, 1)) * math.pi / 2
        for ahead in (2.0, 2.5, 3.0):
            x, y = body.x + round(math.sin(self.way + side) * ahead * M), body.y + round(math.cos(self.way + side) * ahead * M)
            x, y, z = settled(x, y, ground.height(x, y) + M // 4)
            if outline(who, BLOCK, x, y, z, 0):
                self.task = numbered(BLOCK, x, y, z, 0)
                self.did["planned"] += 1
                break
        return 0.25

    def walker(self) -> float:
        if self.dice.random() < 1 / 128:
            self.way += self.dice.uniform(-1, 1)
        return 1.0

    # And in one look at the line

    def turn(self, now: float) -> int:
        """Live up to now, as the game's own loop does: after a hitch, drop time."""
        self.owed = min(self.owed + (now - self.last) * TICKS, TICKS / 4)
        self.last = now
        ticks = int(self.owed)
        self.owed -= ticks
        for _ in range(ticks):
            self.tick()
        self.link.listen()
        self.link.bursts.clear(), self.link.keen.clear(), self.link.said.clear(), self.link.battered.clear(), self.link.poured.clear()
        self.who.felt.clear(), self.who.lit.clear()
        if now - self.faced > 0.12:
            self.faced = now
            self.link.tell(Facing(round(self.way / math.tau * 65536) % 65536, 0))
        self.next = now + 1 / (LOOKS if self.role == "walker" else OUT)
        return ticks


class Timed:
    """The line of a walker, with a note of how long each answer took and how old each sight was."""

    def __init__(self, post) -> None:
        self.post, self.sent = post, deque()
        self.answers: list[float] = []
        self.sights: list[float] = []

    def send(self, packet) -> None:
        self.sent.append(time.perf_counter())
        self.post.send(packet)

    def tell(self, what) -> None:
        self.post.tell(what)

    def collect(self):
        said, now = self.post.collect(), time.perf_counter()
        for what in said:
            if isinstance(what, Verdict) and self.sent:
                self.answers.append(now - self.sent.popleft())
                if not what.true:
                    self.sent.clear()  # those are never answered
            elif isinstance(what, Sight):
                self.sights.append(now - what.beat / 16)  # less when the server's world began, that is its age
        return said


class Silent:
    """Holds a line, looks about eight times a second, and throws away what it is told."""

    role = "silent"

    def __init__(self, name: str) -> None:
        self.name, self.link, self.faced, self.beat, self.next = name, None, 0.0, 0.0, 0.0
        self.did: Counter[str] = Counter()

    def begin(self, who, link) -> None:
        self.link, self.pipe = link, link._post.pipe

    def turn(self, now: float) -> int:
        try:
            while len(data := self.pipe.wire.recv(1 << 18)) == 1 << 18:
                pass
            if not data:
                raise NoEntry("The server is gone")
        except BlockingIOError:
            pass
        except OSError as why:
            raise NoEntry("The server is gone") from why
        self.pipe.send(Facing(round(now * 1000) % 65536, 0))
        if now - self.beat > 5:
            self.beat = now
            self.pipe.send(Pulse())
        self.pipe.flush()
        self.next = now + 0.125
        return 8


def main() -> None:
    asked = argparse.ArgumentParser()
    asked.add_argument("--port", type=int, required=True)
    asked.add_argument("--rows", required=True)
    asked.add_argument("--names", required=True, help="how their names begin")
    asked.add_argument("--first", type=int, default=0)
    asked.add_argument("--many", type=int, required=True)
    asked.add_argument("--role", default="", help="all of them this, and not a mixture")
    asked.add_argument("--silent", action="store_true")
    asked.add_argument("--places", type=int, default=1, help="starts to spread them over")
    asked.add_argument("--near", type=int, default=0)
    asked.add_argument("--far", type=int, default=150)
    asked.add_argument("--at-once", type=int, default=1)
    asked.add_argument("--cores", type=int, nargs=2, default=(4, 16))
    options = asked.parse_args()
    keep_to(range(*options.cores), politely=True)
    dice = random.Random(options.first * 7919 + 5)
    land = Ground(2026)
    if options.silent:
        net.arrive = lambda welcome, ground: SimpleNamespace()  # no world of their own: there would be no room for so many
    over = threading.Event()
    threading.Thread(target=lambda: (sys.stdin.read(), over.set()), daemon=True).start()

    waiting: deque[Bot | Silent] = deque()
    for n in range(options.first, options.first + options.many):
        name = f"{options.names}{n}"
        waiting.append(Silent(name) if options.silent else Bot(name, options.role or ROLES[(n * 7) % 10 % 3 if (n * 7) % 10 < 9 else 0], random.Random(n), (options.near, options.far)))
    coming: list[tuple] = []
    here: list[Bot | Silent] = []
    gone: Counter[str] = Counter()
    refused: Counter[str] = Counter()
    ticks = meant = 0.0
    told = before = time.perf_counter()

    with open(options.rows, "w", encoding="utf-8", buffering=1) as out:
        while not over.is_set():
            now = time.perf_counter()
            while waiting and len(coming) < options.at_once:
                bot = waiting.popleft()
                n = int(bot.name.removeprefix(options.names))
                try:
                    wire = socket.create_connection(("127.0.0.1", options.port), 5, source_address=(f"127.0.0.{2 + n // 12_000}", 0))  # one address has 16,384 ports and no more
                except OSError as why:
                    refused[f"no line: {type(why).__name__}"] += 1
                    waiting.append(bot)
                    break
                coming.append((bot, entering(Pipe(wire, net.FROM_SERVERS), bot.name, bot.name.encode().ljust(32), land.twin() if not options.silent else land, species=int(bot.role == "builder"), place=n % options.places)))
            for each in list(coming):
                bot, steps = each
                try:
                    next(steps)
                except StopIteration as done:
                    who, link = done.value
                    if bot.role == "walker":
                        link._post = Timed(link._post)
                    bot.begin(who, link)
                    here.append(bot)
                    coming.remove(each)
                except NoEntry as why:
                    refused[str(why)[:60]] += 1
                    coming.remove(each)
                    waiting.append(bot)  # as people do: try again
            idle = True
            meant += (now - before) * TICKS * len(here)
            before = now
            for bot in list(here):
                if bot.next > now:
                    continue
                idle = False
                try:
                    ticks += bot.turn(time.perf_counter())
                except Exception as why:  # whatever it was, that one is out
                    gone[f"{type(why).__name__}: {str(why)[:60]}"] += 1
                    here.remove(bot)
            if now - told >= 1:
                posts = [bot.link._post for bot in here if bot.role == "walker"]
                out.write(json.dumps({"at": now, "here": len(here), "waiting": len(waiting) + len(coming), "pace": ticks / max(meant, 1), "gone": dict(gone), "refused": dict(refused),
                                      "answers": [round(each, 4) for post in posts for each in post.answers], "sights": [round(each, 4) for post in posts for each in post.sights],
                                      "unanswered": max((now - post.sent[0] for post in posts if post.sent), default=0.0),
                                      "back": sum(bot.link.refused for bot in here), "did": dict(sum((bot.did for bot in here), Counter()))}) + "\n")
                for post in posts:
                    post.answers.clear(), post.sights.clear()
                told, ticks, meant = now, 0.0, 0.0
            if idle:
                time.sleep(0.002)


if __name__ == "__main__":
    main()
