"""A server with no window, for others to join.

    python -m world_base.host                        as server.properties beside the worlds says. The first time that is made: anyone who can reach this machine, port 4477
    python -m world_base.host --bind 100.64.0.7      only over the VPN whose address that is
    python -m world_base.host --password moss --admin Joe
    python -m world_base.host --survival --public "The Long Night"          for everyone, and on the list of servers
    python -m world_base.host --survival --public "The Long Night" --pia    behind Private Internet Access
    python -m world_base.host --survival --public "The Long Night" --web play.example.com --list     behind Cloudflare Tunnel, for browsers too
    python -m world_base.service                                            without a window, whenever the computer starts
    python -m world_base.host --survival --public Home --list               and keep a list for others

Type into it while it runs: who, say <words>, kick <name>, ban <name>, unban <name or address>, admin <name>, servers, unlist <address>, relist <address>, stop.
All of it is explained in documents/hosting.md.
"""

import argparse
import io
import json
import os
import queue
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any, Final

from .release import called, page_of
from .settings import FILE, LIVE, Settings, add_flags, all_of, change, clash, folder_of, given, made_of, read, shown
from .world.bluffs import Hewn
from .world.body import Body
from .world.confirm import Server
from .world.creatures import Wild
from .world.fluids import quickest
from .world.ground import Ground
from .world import bluffs, lots, pia, rivers, valleys, waters
from .world.lists import Directory, Teller
from .world.net import PORT, VERSION, Host
from .world.nests import Cell
from .world.ring import STEPS_PER_M
from .world.runner import SisterRunner
from .world.starts import starts
from .world.safe import Unsafe
from .world.store import SAVES, Store, TooNew
from .world.web import Site

SEED: Final = 2026


OURS: Final = "# where this server is now"  # ends our line on a signpost


def open_host(seed: int = SEED, bind: str = "", port: int = PORT, password: str = "", admins: tuple[str, ...] = (), most: int = 32,
              keep: bool = True, dev: bool = False, survival: bool = False, pvp: bool = True, warp: bool = False, homes: bool = True,
              valley: bool = False) -> Host:
    rivers.FOLDER[0] = rivers.FOLDER[0] or SAVES / "rivers"
    store = Store(seed, SAVES / folder_of(survival, valley) if keep else None)
    bluffs.ready()
    land = Ground(seed, hewers=SisterRunner[Hewn]("rock"))
    places = (valleys.valley(seed, SAVES),) if valley else starts(seed, SAVES)

    if valley:
        land.lots.cleared = tuple((each.x, each.y) for each in places)

    def start(place: int) -> Body:
        """Round the place they chose, so that nobody stands inside anybody."""
        x, y = (at := places[place if 0 <= place < len(places) else 0]).x, at.y
        n = host.server.arrived
        east, north = (n * 37 % 17 - 8) * STEPS_PER_M, (n * 53 % 17 - 8) * STEPS_PER_M
        return Body(x + east, y + north, land.height(x + east, y + north))

    round_about = tuple((each.x, each.y) for each in places)
    server = Server(land, store=store, wild=Wild(land, scouts=SisterRunner[Cell]("scout")), dev=dev, admins=admins, survival=survival, pvp=pvp, stepper=quickest(warp), homes=round_about if homes else (),
                    rings=valleys.RINGS if valley else lots.RINGS)
    server.haven = land.commons = round_about
    host = Host(server, store, bind, port, password, most, start)
    host.about = replace(host.about, survival=survival, pvp=pvp)
    return host


@dataclass(slots=True)
class Outside:
    """How the world sees this server, and who is told when that changes."""

    host: Host
    teller: Teller | None = None  # of the lists we want to be on
    signpost: Path | None = None  # a text to write the address into
    moved: str = ""  # a command to run then
    behind: bool = False  # PIA, which gives us another port now and then
    asks: Callable[[], pia.Way] = pia.way
    every: float = 10.0
    found: "queue.Queue[pia.Way]" = field(default_factory=lambda: queue.Queue[pia.Way]())
    now: pia.Way = pia.Way("", -1)
    _over: threading.Event = field(default_factory=threading.Event)

    def start(self) -> "Outside":
        if self.behind:
            threading.Thread(target=self._watch, daemon=True, name="pia").start()
        return self

    def _watch(self) -> None:
        """Asking takes a moment, so it is done to one side."""
        while not self._over.is_set():
            self.found.put(self.asks())
            self._over.wait(self.every)

    def step(self) -> None:
        while not self.found.empty():
            way = self.found.get()
            if way == self.now:
                continue
            if way.port != self.now.port:
                self.host.also(way.port)  # what came by the old port is gone with it
            self.now = way
            if self.teller:
                self.teller.moved(way.address, way.port)  # 0, and it says nothing at all: from here it would be our own address that they see
            if not way.port:
                self.host.log(f"[lore] {way.why}\n    Until then nobody outside can come in")
                continue
            self.here(way.address, way.port)

    def here(self, address: str, port: int) -> None:
        self.host.log(f"[lore] The world finds this server at {address}:{port}")
        if self.signpost:
            self.signpost.parent.mkdir(parents=True, exist_ok=True)
            others = [line for line in self.signpost.read_text(encoding="utf-8-sig").splitlines() if not line.endswith(OURS)] if self.signpost.exists() else []
            self.signpost.write_text("\n".join([*others, f"{address}:{port}  {OURS}"]) + "\n", encoding="utf-8")
        if self.moved:
            subprocess.Popen(self.moved, shell=True, env={**os.environ, "LORE_ADDRESS": f"{address}:{port}"})  # what the host themselves asked for

    def stop(self) -> None:
        self._over.set()
        if self.teller:
            self.teller.stop()


def aloud() -> None:
    """Every name and every word can be written down. On Windows a file would only take the letters of this country, and anyone else's name would stop the server."""
    for each in (sys.stdout, sys.stderr):
        if isinstance(each, io.TextIOWrapper) and not each.isatty():
            each.reconfigure(encoding="utf-8", errors="replace")


def gone(file: Path, patience: float = 3.0) -> None:
    """Take a file away. Windows refuses while somebody reads it, and whoever looks after this server reads `alive` often:
    then it looked as if the server broke when it was told to stop, and it was begun again."""
    end = time.monotonic() + patience
    while True:
        try:
            return file.unlink(missing_ok=True)
        except OSError:
            if time.monotonic() > end:
                return  # it ended as it should all the same
            time.sleep(0.02)


def beat(where: Path, host: Host, since: float) -> None:
    """Say in `alive` that the world still moves, and in which release. Whoever looks after this server reads it: service.py, and a launcher.
    The loop that moves the world has to call this. A thread of its own would go on saying it while the world hangs."""
    fresh = where / "alive.new"
    try:
        fresh.write_text(json.dumps({"release": host.release, "version": VERSION, "pid": os.getpid(), "port": host.port, "since": round(since),
                                     "players": len(host.server.guests), "most": host.row().most}), encoding="utf-8")
        fresh.replace(where / "alive")  # whole, or not at all
    except OSError:
        pass  # somebody reads it at this very moment. The next one comes in a second


def gather(where: Path | None, flags: Mapping[str, Any]) -> tuple[Settings, list[str]]:
    """What to start with: a flag, or else the file, or else as usual. And what is wrong with that."""
    try:
        said, wrong = read(where) if where else ({}, [])
    except FileNotFoundError:  # it will be made
        said, wrong = {}, []
    now = made_of({**said, **flags})
    return now, wrong or clash(now)


def complaint(where: Path | None, wrong: list[str]) -> str:
    return "\n    ".join([f"[lore] Something is wrong with {'the settings in ' + str(where) if where else 'these flags'}:", *wrong])


def again(host: Host, where: Path | None, flags: Mapping[str, Any], was: Settings) -> tuple[Settings, list[str]]:
    """Read the file once more and take over what can change while the world goes on. What was a flag stays as it is."""
    if where is None or not where.exists():
        return was, ["[lore] There is no file to read. This server was started with flags"]
    then, wrong = gather(where, flags)
    if wrong:
        return was, [complaint(where, wrong), "[lore] Nothing is changed"]
    new, old = all_of(then), all_of(was)
    differs = [name for name in new if new[name] != old[name]]
    host.settle(then.players, then.password, then.per_address, then.about)
    lines = [f"[lore] {name} is {'another one' if name == 'password' else shown(new[name]) or 'nothing'} now" for name in differs if name in LIVE]
    if late := [name for name in differs if name not in LIVE]:
        lines.append(f"[lore] From the next start: {', '.join(late)}")
    return made_of(old | {name: new[name] for name in LIVE}), lines or ["[lore] It is all as before"]


def main() -> None:
    aloud()
    asked = argparse.ArgumentParser(prog="python -m world_base.host", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_flags(asked)
    asked.add_argument("--settings", action="store_true", help=f"take {FILE} beside the worlds, and these flags on top of it. Without any flags it does so anyway")
    asked.add_argument("--throwaway", action="store_true", help="keep nothing")
    asked.add_argument("--by-file", action="store_true", help=argparse.SUPPRESS)  # the file too, and orders come from orders.txt beside the save: see service.py
    asked.add_argument("--check", action="store_true", help="say whether these flags and the file are right, and do nothing else")
    options = asked.parse_args()
    flags = given(options)
    # Somebody's quick test with flags of its own must never come up under the name of the main server, whose file is in the same place.
    where = SAVES / FILE if options.settings or options.by_file or not flags and not options.throwaway else None
    now, wrong = gather(where, flags)
    if wrong:
        print(complaint(where, wrong), file=sys.stderr)
        sys.exit(2)
    if options.check:
        print(f"[lore] {called()} takes these settings")
        return
    known_as = f"wss://{now.web}" if now.web else ""
    try:
        host = open_host(bind=now.bind or ("127.0.0.1" if known_as else ""), port=now.port, password=now.password, admins=now.admin, most=now.players,
                         keep=not options.throwaway, survival=now.survival, pvp=not now.peaceful, warp=now.warp, homes=now.homes, valley=now.valley)
    except (Unsafe, TooNew) as why:
        sys.exit(f"[lore] {why}")
    if where and not where.exists() and not flags:
        change(where, {})
        print(f"[lore] Its settings are in {where}")
    print("[lore] The rivers look for their way. The first start of a release takes about half a minute, later ones do not", flush=True)
    waters.prepare(waters.near(SEED, *host.server.haven), lambda done, many: print(f"[lore] {done} of {many} countries", flush=True))
    host.per_place = now.per_address
    host.about = replace(host.about, name=now.public or "A server", about=now.about, address=known_as)
    if now.site:
        host.site = Site()
        host.site.rivers = partial(waters.handed, SEED)
        host.site.front(known_as.removeprefix("wss://"), installer=page_of(host.release))
        host.site.pack(Path(__file__).parents[1])
    if now.list:
        host.list = Directory(shunned=host.shunned, anywhere=now.inside, unseen=bool(known_as))
    teller = None
    if now.public:
        behind: Callable[[], bool] = lambda: not now.pia or pia.ask("connectionstate") == "Connected"
        teller = Teller(0 if now.pia else host.port, sure=behind, keeps=now.list, row=host.row, itself=(known_as, 443)).start()
    outside = Outside(host, teller, Path(now.signpost) if now.signpost else None, now.moved, now.pia).start()
    if known_as:
        print(f"[lore] {VERSION}. Listening to this machine alone, port {host.port}, for the tunnel. Once that is up:\n    browsers    https://{known_as.removeprefix('wss://')}\n"
              f"    desktops    python -m world_base.view --join {known_as.removeprefix('wss://')} --name <name>")
    else:
        print(f"[lore] {VERSION}. Listening on {now.bind or 'every address'}, port {host.port}. Join with\n"
              f"    python -m world_base.view --join {now.bind or '<this address>'}:{host.port} --name <name>\n"
              f"    or a browser at http://{now.bind or '<this address>'}:{host.port}")
    for name in now.admin:
        print(f"[lore] {name} is an admin. A name nobody has used yet can only be taken from this machine: join 127.0.0.1:{host.port}")
    typed: queue.Queue[str] = queue.Queue()

    def listen() -> None:
        for line in sys.stdin or ():  # without a window there is nothing to hear
            typed.put(line.strip())

    beside = SAVES / folder_of(now.survival, now.valley)

    def look() -> None:
        while True:
            try:
                taken = (beside / "orders.txt").replace(beside / "orders.taken")
                for line in taken.read_text(encoding="utf-8", errors="replace").splitlines():
                    typed.put(line.strip())
                taken.unlink()
            except OSError:
                pass  # nobody has written any
            time.sleep(1)

    if options.by_file:
        beside.mkdir(parents=True, exist_ok=True)
        for old in ("orders.txt", "orders.taken"):  # they were for one that is gone. A stop among them would end this one at once
            (beside / old).unlink(missing_ok=True)
    since, told, meant = time.time(), -9.0, False
    for ears in (listen, look) if options.by_file else (listen,):
        threading.Thread(target=ears, daemon=True, name="typed").start()
    try:
        while True:
            host.step()
            outside.step()
            if options.by_file and time.monotonic() - told >= 1:
                told = time.monotonic()
                beat(beside, host, since)
            while not typed.empty():
                word, _, rest = typed.get().partition(" ")
                match word.lower():
                    case "stop":
                        meant = True
                        return
                    case "who":
                        for guest in host.server.guests.values():
                            print(f"    {guest.name}: {guest.refused} refused, flags {sorted(set(guest.flags))}")
                        print(f"[lore] {len(host.server.guests)} here")
                    case "say":
                        host.server.say(rest)
                    case "kick" | "ban":
                        print("[lore] Done" if host.kick(rest, word == "ban") or word == "ban" else "[lore] Nobody by that name")
                    case "unban":
                        print("[lore] They may come back" if host.unban(rest) else f"[lore] Banned are: {', '.join(sorted(host.banned)) or 'nobody'}")
                    case "admin":
                        print(f"[lore] {rest} is an admin now" if host.server.make_admin(rest) else "[lore] Nobody by that name is here")
                    case "reload":
                        now, lines = again(host, where, flags, now)
                        print("\n".join(lines))
                    case "servers":
                        for row in host.list.rows() if host.list else ():
                            print(f"    {row.address}:{row.port}  {row.name}  {row.players} of {row.most}  {row.version}")
                        print(f"[lore] {len(host.list.rows())} on the list" if host.list else "[lore] No list is kept here: start with --list")
                    case "unlist" | "relist":
                        host.shun(rest.partition(":")[0], word == "unlist")
                        print("[lore] Done")
                    case "":
                        pass
                    case _:
                        print("[lore] who, say, kick, ban, unban, admin, reload, servers, unlist, relist or stop")
    except KeyboardInterrupt:
        meant = True
    finally:
        outside.stop()
        host.close()
        host.server.close()
        if options.by_file and meant:  # if it broke, `alive` stays. That is how one can tell
            gone(beside / "alive")
        print("[lore] Everything is written down. Goodbye")


if __name__ == "__main__":
    main()
