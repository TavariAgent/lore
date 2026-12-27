"""A server with no window, for others to join.

    python -m world_base.host                        anyone who can reach this machine, port 4477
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
import os
import queue
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final

from .world.body import Body
from .world.confirm import Server
from .world.creatures import Wild
from .world.fluids import quickest
from .world.ground import Ground
from .world import pia
from .world.lists import Directory, Teller, web_name
from .world.net import PER_PLACE, PORT, VERSION, Host
from .world.nests import Cell
from .world.ring import STEPS_PER_M
from .world.runner import SisterRunner
from .world.starts import starts
from .world.safe import Unsafe
from .world.store import SAVES, Store
from .world.web import Site

SEED: Final = 2026


OURS: Final = "# where this server is now"  # ends our line on a signpost


def open_host(seed: int = SEED, bind: str = "", port: int = PORT, password: str = "", admins: tuple[str, ...] = (), most: int = 32,
              keep: bool = True, dev: bool = False, survival: bool = False, pvp: bool = True, warp: bool = False) -> Host:
    store = Store(seed, SAVES / ("hosted-survival" if survival else "hosted") if keep else None)
    land = Ground(seed)
    places = starts(seed, SAVES)

    def start(place: int) -> Body:
        """Round the place they chose, so that nobody stands inside anybody."""
        x, y = (at := places[place if 0 <= place < len(places) else 0]).x, at.y
        n = host.server.arrived
        east, north = (n * 37 % 17 - 8) * STEPS_PER_M, (n * 53 % 17 - 8) * STEPS_PER_M
        return Body(x + east, y + north, land.height(x + east, y + north))

    server = Server(land, store=store, wild=Wild(land, scouts=SisterRunner[Cell]("scout")), dev=dev, admins=admins, survival=survival, pvp=pvp, stepper=quickest(warp))
    server.haven = land.commons = tuple((each.x, each.y) for each in places)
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


def main() -> None:
    asked = argparse.ArgumentParser(prog="python -m world_base.host", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--bind", default="", help="the address to listen on. Leave it out for all of this machine's")
    asked.add_argument("--port", type=int, default=PORT)
    asked.add_argument("--password", default="")
    asked.add_argument("--admin", action="append", default=[], metavar="NAME", help="may type orders in the game. Say it again for more")
    asked.add_argument("--players", type=int, default=32, metavar="N")
    asked.add_argument("--throwaway", action="store_true", help="keep nothing")
    asked.add_argument("--survival", action="store_true", help="nothing is given, and nobody says what there is")
    asked.add_argument("--peaceful", action="store_true", help="players cannot hurt each other. Without it they can, but not within 100 m of home")
    asked.add_argument("--per-address", type=int, default=PER_PLACE, metavar="N", help="connections from one address at once. 0 for as many as they like, if your VPN shows everyone by the same address")
    asked.add_argument("--public", metavar="NAME", default="", help="be on the list of servers, by this name. Everyone who looks at it sees the address")
    asked.add_argument("--about", default="", help="a line about it, for that list")
    asked.add_argument("--list", action="store_true", help="keep a list of servers for others")
    asked.add_argument("--inside", action="store_true", help="and take addresses on it that only work inside this network or VPN")
    asked.add_argument("--pia", action="store_true", help="behind Private Internet Access: find out the port it lets through, and follow it")
    asked.add_argument("--web", metavar="NAME", default="", help="the name by which a tunnel brings people here, like play.example.com. Then this server listens to this machine alone, and looks at no address on its list")
    asked.add_argument("--no-site", action="store_true", help="show browsers no pages")
    asked.add_argument("--signpost", metavar="FILE", type=Path, help="write the address there whenever it changes: a servers.txt, say")
    asked.add_argument("--moved", metavar="COMMAND", default="", help="and run this then, with the address in LORE_ADDRESS")
    asked.add_argument("--by-file", action="store_true", help=argparse.SUPPRESS)  # orders come from orders.txt beside the save: see service.py
    asked.add_argument("--warp", action="store_true", help="move fluids with NVIDIA Warp, on the graphics card if there is one")
    options = asked.parse_args()
    if options.pia and options.bind:
        asked.error("--pia listens where PIA says, so leave out --bind")
    known_as = "wss://" + options.web.lower().removeprefix("https://").removeprefix("wss://").rstrip("/") if options.web else ""
    if known_as and (options.pia or not web_name(known_as)):
        asked.error("--web wants a name like play.example.com, and no --pia beside it")
    try:
        host = open_host(bind=options.bind or ("127.0.0.1" if known_as else ""), port=options.port, password=options.password, admins=tuple(options.admin), most=options.players,
                         keep=not options.throwaway, survival=options.survival, pvp=not options.peaceful, warp=options.warp)
    except Unsafe as why:
        sys.exit(f"[lore] {why}")
    host.per_place = max(options.per_address, 0)
    host.about = replace(host.about, name=options.public or "A server", about=options.about, address=known_as)
    if not options.no_site:
        host.site = Site()
        host.site.front(known_as.removeprefix("wss://"))
        host.site.pack(Path(__file__).parents[1])
    if options.list:
        host.list = Directory(shunned=host.shunned, anywhere=options.inside, unseen=bool(known_as))
    teller = None
    if options.public:
        behind: Callable[[], bool] = lambda: not options.pia or pia.ask("connectionstate") == "Connected"
        teller = Teller(0 if options.pia else host.port, sure=behind, keeps=options.list, row=host.row, itself=(known_as, 443)).start()
    outside = Outside(host, teller, options.signpost, options.moved, options.pia).start()
    if known_as:
        print(f"[lore] {VERSION}. Listening to this machine alone, port {host.port}, for the tunnel. Once that is up:\n    browsers    https://{known_as.removeprefix('wss://')}\n"
              f"    desktops    python -m world_base.view --join {known_as.removeprefix('wss://')} --name <name>")
    else:
        print(f"[lore] {VERSION}. Listening on {options.bind or 'every address'}, port {host.port}. Join with\n"
              f"    python -m world_base.view --join {options.bind or '<this address>'}:{host.port} --name <name>\n"
              f"    or a browser at http://{options.bind or '<this address>'}:{host.port}")
    for name in options.admin:
        print(f"[lore] {name} is an admin. A name nobody has used yet can only be taken from this machine: join 127.0.0.1:{host.port}")
    typed: queue.Queue[str] = queue.Queue()

    def listen() -> None:
        for line in sys.stdin:
            typed.put(line.strip())

    beside = SAVES / ("hosted-survival" if options.survival else "hosted")

    def look() -> None:
        while True:
            beside.mkdir(parents=True, exist_ok=True)
            (beside / "alive").touch()
            try:
                taken = (beside / "orders.txt").replace(beside / "orders.taken")
                for line in taken.read_text(encoding="utf-8").splitlines():
                    typed.put(line.strip())
                taken.unlink()
            except OSError:
                pass  # nobody has written any
            time.sleep(1)

    threading.Thread(target=look if options.by_file else listen, daemon=True, name="typed").start()
    try:
        while True:
            host.step()
            outside.step()
            while not typed.empty():
                word, _, rest = typed.get().partition(" ")
                match word.lower():
                    case "stop":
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
                        print("[lore] who, say, kick, ban, unban, admin, servers, unlist, relist or stop")
    except KeyboardInterrupt:
        pass
    finally:
        outside.stop()
        host.close()
        host.server.close()
        if options.by_file:
            (beside / "alive").unlink(missing_ok=True)
        print("[lore] Everything is written down. Goodbye")


if __name__ == "__main__":
    main()
