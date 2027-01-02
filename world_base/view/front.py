"""The first page: whose world to go to. Flags on the command line skip it."""

import json
import math
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Any, Final

import glfw
from PIL import Image

from ..world import lists, safe
from ..world.lists import Row
from ..world.net import PORT, VERSION
from ..world.planet import face_of
from ..world.starts import SIX, Start
from ..world.store import SAVES
from ..world.text import NAMES, fair_name
from ..world.valleys import places
from . import gl
from .board import FAINT, GOLD, INK, Board, Column, Entry
from .chart import country, marked
from .hud import Hud
from .kit import Kit

LAST: Final = SAVES / "front.json"  # what was typed last time, except the password
SEED: Final = 2026
PLACES: Final = ("the middle", "east of it", "the far side", "west of it", "the north", "the south")  # by face
_RINGS: Final = ("to its door", "within 15 km", "within 60")
_FIELDS: Final = {"name": "Your name", "address": "Address", "password": "Password, if it has one"}


@dataclass(slots=True)
class Choice:
    """Where to go."""

    join: str = ""  # an address, or nothing for our own world
    survival: bool = False
    fresh: bool = False
    name: str = "player"
    password: str = ""
    place: int = 0  # which of the starts, for whoever is new there
    key: str = ""  # what that server is known by, if it was found on a list


OPEN: Final = (("no", "Only whoever you give your address to can find it."),
               ("yes", "Everyone who looks at the list sees your address. Your router has to let port 4477 through."),
               ("yes, by PIA", "Everyone sees the address PIA gives you, and not your own. Needs PIA with Port Forwarding on: see documents/hosting.md."))


class Finder:
    """Asks every list we know who is there. Each in a thread of its own, since some of them never answer."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, int], Row] = {}
        self.took: dict[tuple[str, int], float] = {}  # seconds to one and back, once somebody looked closer
        self.asked, self.answered, self.busy = 0, 0, True
        self._hush = threading.Lock()
        threading.Thread(target=self._find, daemon=True, name="finder").start()

    def _find(self) -> None:
        known = lists.known()
        self.asked = len(known)
        each = [threading.Thread(target=self.look, args=where, daemon=True, name="look") for where in known]
        for one in each:
            one.start()
        for one in each:
            one.join()
        self.busy = False

    def look(self, address: str, port: int) -> None:
        try:
            rows, took = lists.look(address, port)
        except (OSError, ValueError):
            return
        with self._hush:
            self.answered += 1
            self.took[address, port] = took
            for row in rows:
                self.rows.setdefault((row.address, row.port), row)
            self.rows[address, port] = rows[0]


def _aloud() -> str:
    """The Python that has a window for text. An installed game runs on the one without, and a server needs somewhere to say things and be told them."""
    mine = Path(sys.executable)
    aloud = mine.with_name(mine.name.lower().replace("pythonw", "python"))
    return str(aloud if sys.platform == "win32" and aloud.exists() else mine)


class Front:
    def __init__(self, window: Any, sorry: str = "") -> None:
        self._window, self._sorry = window, sorry
        self._ctx = gl.context()
        kit = Kit()
        self._hud, self._board = Hud(self._ctx, kit), Board(kit)
        self._typed = {"name": "", "address": "", "password": ""}
        try:
            kept = json.loads(LAST.read_text(encoding="utf-8"))
            self._typed |= {name: str(kept[name]) for name in ("name", "address") if name in kept}
        except (OSError, ValueError, TypeError):
            pass
        self._at = "" if self._typed["name"] else "name"
        self._sure = ""  # a world about to be begun anew, waiting to be asked twice
        self.choice: Choice | None = None
        self._until = 0.0  # how long to wait for a world we started ourselves
        self._asking: Choice | None = None  # a world to begin, once we know where in it
        self._place = 0
        self._places: tuple[Start, ...] = ()
        self._maps: dict[int, tuple[Image.Image, ...]] = {}  # the planet with one start marked, and the country round that one
        self._drawing = -1
        self._finder: Finder | None = None  # while the page with the servers is open
        self._valley = False  # does everybody begin at one place in what we host?
        self._open = 0  # is what we host for everyone to find? One of `OPEN`

    def ask(self) -> Choice | None:
        """Show the page until something is chosen. Nothing means they have gone."""
        glfw.set_key_callback(self._window, self._on_key)
        glfw.set_char_callback(self._window, self._on_letter)
        glfw.set_mouse_button_callback(self._window, self._on_click)
        glfw.set_scroll_callback(self._window, lambda _window, _x, up: self._board.wheel(self._pointed(), up))
        glfw.set_input_mode(self._window, glfw.CURSOR, glfw.CURSOR_NORMAL)
        glfw.set_window_title(self._window, "lore")
        while self.choice is None and not glfw.window_should_close(self._window):
            glfw.poll_events()
            size = glfw.get_framebuffer_size(self._window)
            if min(size) > 0:
                target = self._ctx.begin(size)
                dusk = 0.5 + 0.5 * math.sin(time.perf_counter() * 0.15)
                target.clear(0.05 + 0.05 * dusk, 0.08 + 0.03 * dusk, 0.13)
                self._board.paint((), self._servers(self._finder) if self._finder else self._columns() if self._asking is None else self._starts(), self._sorry or ("Esc leaves" if self._asking is None and self._finder is None else "Esc goes back"), self._pointed(), max(size[1] / 900, 0.3))
                self._hud.board(target, self._board)
                self._ctx.end()
            glfw.swap_buffers(self._window)
            if self._until:
                self._knock()
        if self.choice is not None:
            SAVES.mkdir(parents=True, exist_ok=True)
            LAST.write_text(json.dumps({name: self._typed[name] for name in ("name", "address")}), encoding="utf-8")
        self._ctx.release()
        return self.choice

    def _columns(self) -> tuple[Column, ...]:
        def field(name: str) -> tuple[Entry, Entry]:
            shown = "*" * len(self._typed[name]) if name == "password" else self._typed[name]
            return (Entry(_FIELDS[name], ink=FAINT, size=13),
                    Entry(shown + "_" if self._at == name else shown or "click, and type", size=18, do=partial(self._write, name), on=self._at == name,
                          ink=INK if shown or self._at == name else FAINT))

        def world(title: str, about: str, survival: bool) -> tuple[Entry, ...]:
            name = "survival" if survival else "tutorial"
            there = any((SAVES / "survival" if survival else SAVES).glob("*.db"))
            out = [Entry(title, size=22, ink=GOLD, do=partial(self._go if there else self._where, Choice(survival=survival))), Entry(about, ink=FAINT, size=14)]
            if there:
                out.append(Entry("Really? Click again, and the old one is put aside" if self._sure == name else "Begin a new one", size=14,
                                 do=partial(self._anew, name, survival)))
            return (*out, Entry(""))
        return (
            Column("lore", 1.2, (
                *field("name"), Entry(""),
                *world("Tutorial", "Skills and gear are handed over one after another, and quests lead from each to the next. It never ends.", False),
                *world("Survival", "Bare hands. Nobody tells you what there is, and everything you own you have made or taken.", True))),
            Column("With others", 1.0, (
                Entry("Find a server", size=22, ink=GOLD, do=self._find), Entry("Who is out there, and who is on.", ink=FAINT, size=14), Entry(""),
                *field("address"), *field("password"),
                Entry("If I am new there, I begin at", right=self._places[self._place if self._place < SIX else 0].name if self._places else "the first start", size=14,
                      do=partial(self._where, Choice(join="?"))), Entry(""),
                Entry("Join", size=22, ink=GOLD, do=partial(self._join, False)),
                Entry("The address of whoever hosts it.", ink=FAINT, size=14), Entry(""),
                Entry("Host the tutorial, and join it", size=17, do=partial(self._host, False)), Entry("Host survival, and join it", size=17, do=partial(self._host, True)),
                Entry("All begin in one valley", right="yes" if self._valley else "no", size=14, do=self._one, on=self._valley),
                Entry("By a lake with mountains all round it. That is a world of its own.", ink=FAINT, size=13),
                Entry("On the list of servers", right=OPEN[self._open][0], size=14, do=self._opens, on=bool(self._open)), Entry(OPEN[self._open][1], ink=FAINT, size=13),
                Entry("Opens a second window that runs the world, with you as its admin. Type stop in it, and the world stops. "
                      "The password above will be asked of everyone. Without one, whoever can reach this machine can come in.", ink=FAINT, size=14))))

    # ---- the servers there are

    def _find(self) -> None:
        self._finder, self._at, self._sorry = Finder(), "", ""
        self._board.fresh()

    def _one(self) -> None:
        self._valley = not self._valley

    def _opens(self) -> None:
        self._open = (self._open + 1) % len(OPEN)

    def _servers(self, finder: Finder) -> tuple[Column, ...]:
        found: list[Entry] = []
        for where, row in sorted(finder.rows.items(), key=lambda each: (each[1].version != VERSION, each[0] not in finder.took, -each[1].players, each[1].name)):
            fits, took = row.version == VERSION, finder.took.get(where)
            found.append(Entry(row.name, right=f"{row.players} of {row.most}" + (f"   {took * 1000:.0f} ms" if took is not None else ""), size=18, ink=INK if fits else FAINT,
                               do=partial(self._enter, row) if fits else partial(self._cannot, row)))
            says = [row.about] if row.about else []
            says.append("Survival" if row.survival else "Tutorial")
            says.append("Players can hurt each other" if row.pvp else "Players cannot hurt each other")
            says += ["Asks for a password"] if row.locked else []
            says += [] if fits else [f"It runs {row.version}, and you have {VERSION}"]
            found.append(Entry(".  ".join(says), ink=FAINT, size=13))
        if not found:
            found = [Entry("Asking around ..." if finder.busy else "Nobody answers." if finder.asked else "No list is known yet.", ink=FAINT)]
            if not finder.busy:
                found.append(Entry("Lists and servers stand in servers.txt, one address on each line. Type one under Address on the first page, and remember it here.", ink=FAINT, size=13))
        address = self._typed["address"].strip()
        side = [Entry("Ask again", size=17, do=self._find), Entry("Back", size=17, do=self._back), Entry(""),
                Entry(f"{finder.answered} of {finder.asked} known addresses answered", ink=FAINT, size=13), Entry("")]
        if address:
            side += [Entry(f"Remember {address}", size=15, do=self._remember), Entry("It is asked from now on, too: for itself, and for its list.", ink=FAINT, size=13), Entry("")]
        side.append(Entry("Strangers run these. What you type there they can read, and your address they see, as with any server. The name you use is safe: no server can take it to another.",
                          ink=FAINT, size=13))
        return Column(f"Servers: {len(finder.rows)}", 2.0, tuple(found)), Column("", 1.0, tuple(side))

    def _enter(self, row: Row) -> None:
        if not self._typed["name"].strip():
            self._sorry = "A name first, on the page before: the others have to call you something."
        elif row.locked and not self._typed["password"]:
            self._sorry = "That one asks for a password. Type it on the page before."
        else:
            self._go(Choice(join=f"{row.address}:{row.port}", password=self._typed["password"], place=self._place, key=row.key))

    def _cannot(self, row: Row) -> None:
        self._sorry = f"{row.name} runs {row.version}. You have {VERSION}. One of you needs the newer release."

    def _remember(self) -> None:
        try:
            new = lists.add(self._typed["address"].strip())
        except (OSError, ValueError) as why:
            self._sorry = f"That does not work: {why}"
            return
        self._sorry = "Remembered." if new else "That one is known already."
        self._finder = Finder()

    def _where(self, choice: Choice) -> None:
        """Another page first: where to begin."""
        self._asking, self._sure, self._at, self._sorry = choice, "", "", ""
        self._board.fresh()
        self._mark(self._place if self._place < SIX or not choice.join else 0)

    def _mark(self, place: int) -> None:
        self._place = place

    def _draw(self, place: int) -> None:
        """Find the starts and draw the maps, to one side: neither may take as long as it likes otherwise."""
        try:
            self._places = self._places or places(SEED, SAVES)
            start = self._places[place]
            self._maps[place] = marked(SEED, self._places, place), *country(SEED, start.x, start.y, tuple((each.x, each.y) for each in self._places))
        except Exception as why:  # it runs to one side, where nobody would hear of it
            self._maps[place], self._sorry = (), f"No maps: {why}"
        finally:
            self._drawing = -1

    def _starts(self) -> tuple[Column, ...]:
        """The planet, the places on it to begin at, and the country round the one chosen."""
        if self._place not in self._maps and self._drawing < 0:
            self._drawing = self._place
            threading.Thread(target=self._draw, args=(self._place,), daemon=True, name="maps").start()
        maps, choice = self._maps.get(self._place), self._asking
        assert choice is not None
        joining = choice.join == "?"
        back = Entry("Back", size=15, do=self._back)
        if not self._places:
            return (Column("Where to begin", 1.0, (Entry("Unfolding the planet...", ink=FAINT), back)),)
        rows: list[Entry] = []
        for n, start in enumerate(self._places[:SIX] if joining else self._places):
            if n == SIX:
                rows.append(Entry("In a valley, closed in on every side", ink=GOLD, size=14))
            rows += [Entry(f"{n + 1}   {start.name}", right=PLACES[face_of(start.x)], size=17, do=partial(self._mark, n), on=n == self._place),
                     Entry("Come at level " + ", ".join(f"{level} {words}" for level, words in zip(start.rings, _RINGS, strict=True)), ink=FAINT, size=12)]
        begin = Entry("Begin here" if not joining else "Begin there", size=22, ink=GOLD, do=self._back if joining else partial(self._go, replace(choice, place=self._place)))
        seen = self._place + 1
        waiting = Entry("Drawing...", ink=FAINT)
        planet = (Entry("", view=maps[0], seen=seen) if maps else waiting,
                  Entry("The planet has six faces, laid out here as if unfolded. 1 and 2 look at each other over an ocean, about two hours in a rowing boat. The others are months of "
                        "running apart, and there are no portals: whoever wants to meet begins at the same one, or builds a way."
                        + (" A server may have a single start, and then all begin there." if joining else " 7 lies by a lake with snow mountains all round it."), ink=FAINT, size=13))
        around = (Entry("", view=maps[1], seen=seen), Entry("", view=maps[2], seen=seen), Entry(
            "120 km across. Below, how hard the land is: green for anyone, red for level 30 and up. Nobody is kept out of anywhere.",
            ink=FAINT, size=12)) if maps else (waiting,)
        return (Column("Where to begin", 1.75, planet), Column("Six starts, all on grass", 1.3, (*rows, Entry(""), begin, back)),
                Column(f"Round {self._places[self._place].name}", 0.9, around))

    def _back(self) -> None:
        self._asking = self._finder = None
        self._board.fresh()

    def _write(self, name: str) -> None:
        self._at = "" if self._at == name else name

    def _go(self, choice: Choice) -> None:
        choice.name = self._typed["name"].strip() or "player"
        self.choice = choice

    def _anew(self, name: str, survival: bool) -> None:
        if self._sure == name:
            self._where(Choice(survival=survival, fresh=True))
        self._sure = name

    def _join(self, own: bool) -> None:
        address = f"127.0.0.1:{PORT}" if own else self._typed["address"].strip()
        if not self._typed["name"].strip():
            self._sorry, self._at = "A name first: the others have to call you something.", "name"
        elif not address:
            self._sorry, self._at = "An address first.", "address"
        else:
            self._go(Choice(join=address, password=self._typed["password"], place=self._place))

    def _host(self, survival: bool) -> None:
        name = self._typed["name"].strip()
        if not name:
            self._join(True)
            return
        if not fair_name(name):
            self._sorry, self._at = NAMES, "name"
            return
        try:
            safe.ready()
        except safe.Unsafe as why:  # the other window would be gone before anyone could read it
            self._sorry = str(why)
            return
        order = [_aloud(), "-m", "world_base.host", "--admin", name, *(["--survival"] if survival else []), *(["--valley"] if self._valley else [])]
        if self._open:
            order += ["--public", f"{name}'s world"] + ["--pia"] * (self._open == 2)
        if self._typed["password"]:
            order += ["--password", self._typed["password"]]
        if sys.platform == "win32":
            subprocess.Popen(order, creationflags=subprocess.CREATE_NEW_CONSOLE)
        else:
            subprocess.Popen(order, stdin=subprocess.DEVNULL)
        self._until, self._sorry = time.perf_counter() + 30, "The world is waking up ..."

    def _knock(self) -> None:
        """Is the world we started there yet?"""
        try:
            socket.create_connection(("127.0.0.1", PORT), 0.1).close()
        except OSError:
            if time.perf_counter() > self._until:
                self._until, self._sorry = 0.0, "It did not start. Its own window says why."
        else:
            self._until = 0.0
            self._join(True)

    def _on_key(self, _window: Any, key: int, _scan: int, action: int, _mods: int) -> None:
        if action == glfw.RELEASE:
            return
        if key == glfw.KEY_ESCAPE and (self._asking is not None or self._finder is not None):
            self._back()
        elif key == glfw.KEY_ESCAPE:
            glfw.set_window_should_close(self._window, True)
        elif self._at and key == glfw.KEY_BACKSPACE:
            self._typed[self._at] = self._typed[self._at][:-1]
        elif self._at and key == glfw.KEY_V and _mods & glfw.MOD_CONTROL:
            pasted = glfw.get_clipboard_string(self._window) or b""
            for letter in pasted if isinstance(pasted, str) else pasted.decode(errors="ignore"):
                self._on_letter(None, ord(letter))
        elif key in (glfw.KEY_ENTER, glfw.KEY_TAB):
            names = list(_FIELDS)
            self._at = "" if key == glfw.KEY_ENTER or not self._at else names[(names.index(self._at) + 1) % len(names)]

    def _on_letter(self, _window: Any, letter: int) -> None:
        if self._at and chr(letter).isprintable() and len(self._typed[self._at]) < (16 if self._at == "name" else 80):
            self._typed[self._at] += chr(letter)

    def _on_click(self, _window: Any, button: int, action: int, _mods: int) -> None:
        if button == glfw.MOUSE_BUTTON_LEFT and action == glfw.PRESS:
            self._sorry = ""
            self._board.click(self._pointed())

    def _pointed(self) -> tuple[float, float]:
        return self._board.under(self._window)
