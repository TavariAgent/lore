"""Stays with the server: begins it, begins it again if it breaks, and ends it when asked. It has no window.

There is one keeper for each home, and it is the only one that starts or stops a server there. What one wants of it is left in `asks/`, and what it is doing stands in `state.json`, every second.
If the keeper itself is gone, the server goes on. The next keeper finds it and takes it over, so that there are never two.

Going from one version to another is done here as well. What is about to happen is written down as `switch` in `launcher.json` before it is done, in one of two steps:

    asked   nothing is touched yet. Broken off here, the old version simply runs again
    ready   the world is copied, and that copy is named. Broken off here, the world is brought back from it, and the old version runs again

unless the new one has come up already. Then people may have played in it, and it stays.
"""

import os
import shutil
import subprocess
import sys
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from secrets import token_hex
from typing import Any, Final, cast

from .installed import begin_with_computer
from .process import end_all, Lock, born, kill, lives
from .versions import WINDOWS, Home, No, Version, load, put
from .worlds import LEFT, Kept, all_kept, bring_back, keep_world, thin_out, when_left

STOPPED, STARTING, RUNNING, STOPPING, WAITING = "stopped", "starting", "running", "stopping", "waiting"
ROOT: Final = Path(__file__).parents[1]
QUIET: Final = 0x08000000 | 0x00000200 if WINDOWS else 0  # no window, and Ctrl+C elsewhere does not reach it


@dataclass(frozen=True)
class Patience:
    """In seconds."""
    starts: float = 120.0  # until its world moves
    hangs: float = 120.0  # with a world that stands still. A long one: to end it loses what was not written down yet
    ends: float = 120.0  # after it was asked to stop
    rest: float = 2.0  # before it is begun again. Twice as long each time
    most: float = 300.0
    switch: float = 60.0  # until a version one has gone to is up. Else one goes back
    steady: float = 600.0  # after that long it was all right, and one begins with a short rest again


@dataclass
class Server:
    pid: int
    since: float  # when that process began
    version: str
    folder: Path | None = None  # where its save is, once its world moves
    child: "subprocess.Popen[bytes] | None" = None  # if this keeper began it
    beat: float = 0.0  # when `alive` was written last
    told: dict[str, Any] = field(default_factory=dict[str, Any])  # and what was in it


def ended_lines(log: Path, most: int = 3, since: int = 0) -> str:
    """The last it said, which is most often why. What stands before `since` was somebody else."""
    try:
        with log.open("rb") as said:
            said.seek(max(log.stat().st_size - 4000, since))
            lines = [line.strip() for line in said.read().decode("utf-8", "replace").splitlines() if line.strip()]
    except OSError:
        return ""
    return " / ".join(lines[-most:])[-600:]


class Keeper:
    def __init__(self, home: Home, patience: Patience | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        self.home, self.patience, self._clock = home, patience or Patience(), clock
        self.asks, self.log, self.about = home.root / "asks", home.root / "server.log", home.root / "state.json"
        self.state, self.why = STOPPED, ""
        self.server: Server | None = None
        self.wanted, self.again = True, False  # should it run? And should it stop once first?
        self.heard: dict[str, str] = {}
        self.over = False
        self._entered = self._last = self._written = clock()
        self._quiet = self._rest = 0.0
        self._began = self._next = clock()
        self.switch: dict[str, Any] | None = None  # from one version to another, as it is written down
        self._leaves = 0.0  # when, so that people can get ready
        self._warned = False
        self.last = ""  # how the last one went
        self._says = 0  # where in the log this server begins

    # what it says

    def note(self, words: str) -> None:
        where = self.home.root / "launcher.log"
        try:
            if where.exists() and where.stat().st_size > 1_000_000:
                where.replace(where.with_name("launcher.old.log"))
            with where.open("a", encoding="utf-8") as log:
                log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {words}\n")
        except OSError:
            pass

    def _go(self, state: str, why: str = "") -> None:
        self.state, self.why, self._entered, self._quiet = state, why, self._clock(), 0.0
        if state == RUNNING and self.server and not self.home.record().get("version") and (self.home.kept / self.server.version / "version.json").exists():
            self.home.note(version=self.server.version)  # it was the only one. With a second beside it one would have to ask
        self.note(f"{state}{f' {self.server.version}' if self.server else ''}{f': {why}' if why else ''}")
        self.tell()

    def tell(self) -> None:
        self._written = self._clock()
        server = self.server
        told: dict[str, Any] = {"state": self.state, "why": self.why, "keeper": os.getpid(), "at": time.time(), "heard": self.heard, "last": self.last, "wanted": self.wanted}
        if self.switch:
            told["switch"] = self.switch | ({"in": round(max(self._leaves - self._clock(), 0.0))} if self.state == RUNNING else {})
        if server:
            told |= {"version": server.version, "pid": server.pid, "since": server.since, "folder": str(server.folder or ""), "server": server.told}
        if self.state == WAITING:
            told["next"] = round(max(self._next - self._clock(), 0.0), 1)
        put(self.about, told)

    # the server

    def _beats(self) -> list[tuple[Path, float, dict[str, Any]]]:
        found: list[tuple[Path, float, dict[str, Any]]] = []
        for beat in self.home.saves.glob("*/alive"):
            try:
                found.append((beat.parent, beat.stat().st_mtime, load(beat)))
            except OSError:
                pass
        return found

    def find(self) -> Server | None:
        """One that runs already, whoever began it."""
        for folder, at, told in self._beats():
            pid, since = told.get("pid"), told.get("since")
            if isinstance(pid, int) and isinstance(since, int | float):
                began = born(pid)
                if began is not None and began < since + 2:  # a later process with the same number began after that world did
                    return Server(pid, began, str(told.get("release", "")), folder, None, at, told)
        last = load(self.about)  # one that was only just begun has no `alive` yet
        pid, since, version = last.get("pid"), last.get("since"), last.get("version")
        if isinstance(pid, int) and isinstance(since, int | float) and isinstance(version, str) and lives(pid, since):
            return Server(pid, since, version)
        return None

    def begin(self) -> None:
        """The first thing it does."""
        self.asks.mkdir(parents=True, exist_ok=True)
        for old in self.asks.iterdir():  # for a keeper that is gone. Nobody means a stop from yesterday any more
            old.unlink(missing_ok=True)
        self.switch = self.home.record().get("switch")
        if self.wanted or self.switch:
            self._launch()
        elif not self._take_over():
            self.tell()

    def _take_over(self) -> bool:
        found = self.find()
        if found is None:
            return False
        self.server, self._began, self.wanted = found, self._clock(), True
        self._go(RUNNING if found.folder else STARTING, "it ran already, and is taken over")
        return True

    def _launch(self) -> None:
        if self.switch and self._resume(self.switch):
            return
        if self._take_over():
            return
        try:
            version = self.home.chosen()
            self.server = self._start(version)
        except (No, OSError) as why:
            self.server = None
            if self.switch:
                self._undo(str(why))
            else:
                self._broke(str(why))
            return
        self._began = self._clock()
        self._go(STARTING)

    # from one version to another

    def _ask_to_switch(self, words: str) -> str:
        """`<version> <seconds until then> [old, or the name of a copy]`. With `old` the world comes back as it was when that version was left, else as it is in that copy."""
        name, seconds, world = [*words.split(), "", "", ""][:3]
        if self.switch:
            return f"No: it is going to {self.switch['to']} already"
        try:
            to = self.home.named(name)
            now = self.home.record().get("version") or (self.server.version if self.server else None)
            if to.name == now and self.server and not world:
                return f"No: {to.name} is what runs"
            old = when_left(self.home, to) if world == "old" else self._copy(world) if world else None
            if world and old is None:
                return f"No: there is no world from when {to.name} was left"
            if (Home(old.folder) if old else self.home).refused(to):
                return f"No: a newer version has written in this world, and {to.name} can't read it"
            wrong = self.home.takes(to, old.saves if old else None)  # the settings of then come back with the world of then
            if wrong and (old or not self._settings_of(to)):
                return f"No: {to.name} does not take these settings. {wrong}"
        except (No, OSError) as why:
            return f"No: {why}"
        self.switch = {"to": to.name, "from": now, "step": "asked", "ran": self.wanted, "old": old.folder.name if old else None}
        self.home.note(switch=self.switch)
        playing = self.server.told.get("players", 0) if self.server else 0
        self._leaves, self._warned = self._clock() + (min(int(seconds), 3600) if seconds.isdigit() and playing else 0), False
        if self._leaves > self._clock():
            self.order(f"say This server goes to another version in {seconds} seconds. Stay on the page, and it comes back by itself")
        self.note(f"it goes from {now} to {to.name}")
        return f"It goes to {to.name}"

    def _settings_of(self, version: Version) -> Path | None:
        """The settings it last ran with, if it takes those."""
        for each in all_kept(self.home):
            if each.version == version.name and each.why == LEFT:
                return each.saves / "server.properties" if (each.saves / "server.properties").exists() and not self.home.takes(version, each.saves) else None
        return None

    def _change(self) -> None:
        """The old one has ended. Now the world is nobody's, and can be copied."""
        switch = self.switch
        assert switch
        try:
            to = self.home.named(switch["to"])
            for folder, _, _ in self._beats():  # of one that broke. It must not be taken for the one that comes
                (folder / "alive").unlink(missing_ok=True)
            copy = keep_world(self.home, switch["from"] or "", LEFT)
            switch |= {"step": "ready", "copy": copy.folder.name if copy else None}
            self.home.note(switch=switch)
            if switch["old"]:
                bring_back(self.home, self._copy(switch["old"]))
            if self.home.takes(to) and (theirs := self._settings_of(to)):
                shutil.copyfile(theirs, self.home.saves / "server.properties")
                self.note(f"with the settings {to.name} ran with before")
            self.server = self._start(to)
        except (No, OSError) as why:
            self._undo(str(why))
            return
        self._began = self._clock()
        self._go(STARTING)

    def _copy(self, name: str) -> Kept:
        for each in all_kept(self.home):
            if each.folder.name == name:
                return each
        raise No(f"The copy {name} is gone")

    def _arrived(self) -> None:
        """It is up. From now on nothing goes back by itself: somebody may have played."""
        switch = self.switch
        assert switch
        self.last = f"It went to {switch['to']}"
        self.home.note(version=switch["to"], before=switch["from"] if switch["from"] not in (None, switch["to"]) else self.home.record().get("before"), switch=None)
        self.switch, self._rest = None, 0.0
        self.note(self.last)
        try:
            thin_out(self.home)
        except OSError as why:
            self.note(f"old copies could not be thinned out: {why}")
        try:
            if begin_with_computer(self.home):
                self.note("from now on it begins with the computer")
        except OSError as why:
            self.note(f"it can't begin with the computer: {why}")

    def _undo(self, why: str) -> None:
        """Back to how it was. What the new one has made of the world is kept too."""
        switch, server = self.switch, self.server
        assert switch
        if server:
            self._end(server)
            end = time.monotonic() + 10
            while not self._gone(server) and time.monotonic() < end:
                time.sleep(0.05)
        try:
            if server and not self._gone(server):
                raise No(f"{server.version} can't be ended, and still has the world")
            self.server = None
            if switch["step"] == "ready" and switch.get("copy"):
                bring_back(self.home, self._copy(switch["copy"]))
            self.home.note(switch=None)
        except (No, OSError) as worse:  # with half a world nothing may run. It is all still written down, so `start` tries once more
            self.wanted = False
            self.last = f"It could not go to {switch['to']}, and the world could not be brought back: {worse}. It is in {self.home.backups / str(switch.get('copy'))}. start tries again"
            self._go(STOPPED, self.last)
            return
        self.last = f"It did not go to {switch['to']}: {why}"
        self.switch = None
        self.wanted = self.wanted and switch["ran"]
        self._rest, self._next = 0.0, self._clock()
        self._go(STOPPED, self.last)

    def _resume(self, switch: dict[str, Any]) -> bool:
        """The last keeper, or the whole computer, stopped in the middle of it. True if there is nothing left to do."""
        found = self.find()
        if switch["step"] == "ready":
            if found and found.version == switch["to"]:
                self.server, self._began = found, self._clock()
                self._go(STARTING, "it was only just begun, and is taken over")
                return True
            if any(told.get("release") == switch["to"] for _, _, told in self._beats()):  # it came up, and is gone since
                self._arrived()
                return False
            self._undo("it was broken off")
            return True
        self.home.note(switch=None)
        self.switch, self.last = None, f"It did not go to {switch['to']}: it was broken off before anything was changed"
        return False

    def _start(self, version: Version) -> Server:
        for folder in self.home.saves.glob("*/"):
            for old in ("orders.txt", "orders.taken", "alive"):  # for, and of, one that is gone
                (folder / old).unlink(missing_ok=True)
        if self.log.exists() and self.log.stat().st_size > 5_000_000:
            self.log.replace(self.log.with_name("server.old.log"))
        self._says = self.log.stat().st_size if self.log.exists() else 0
        with self.log.open("ab") as said:
            child = subprocess.Popen(version.command, cwd=version.folder, env=os.environ | {"LORE_SAVES": str(self.home.saves)}, stdin=subprocess.DEVNULL, stdout=said, stderr=said,
                                     creationflags=QUIET, start_new_session=not WINDOWS)
        return Server(child.pid, born(child.pid) or time.time(), version.name, None, child)

    def _look(self, server: Server) -> bool:
        """Has its world moved since the last time?"""
        for folder, at, told in self._beats():
            if server.folder is None:
                pid = told.get("pid")
                began = born(pid) if isinstance(pid, int) else None
                if began is None or began < server.since - 2:
                    continue
                server.pid, server.since = cast("int", pid), began  # on Windows a venv's Python only begins another one, and that one is the server
            elif folder != server.folder or at == server.beat:
                continue
            server.folder, server.beat, server.told = folder, at, told or server.told
            return True
        return False

    def _gone(self, server: Server) -> bool:
        if server.child:
            server.child.poll()  # or on Linux it would stay in the list of processes
        return not lives(server.pid, server.since)

    def _meant(self, server: Server) -> bool:
        """It is gone. Did somebody want that? A server that ends as it should ends with 0, and takes its `alive` away."""
        if server.child:
            try:
                return server.child.wait(5) == 0
            except subprocess.TimeoutExpired:
                return False
        return server.folder is not None and not (server.folder / "alive").exists()

    def _end(self, server: Server) -> None:
        """At once, and with whatever it began: a command may only begin the real one, which would go on without it."""
        self.note(f"{server.version} is ended, {server.pid}")
        if server.child and server.child.poll() is None:  # as long as we hold on to it, nobody else has its number
            end_all(server.child.pid)
        kill(server.pid, server.since)

    def _broke(self, why: str) -> None:
        ran = self._clock() - self._began
        self._rest = self.patience.rest if ran > self.patience.steady else min(max(self._rest * 2, self.patience.rest), self.patience.most)
        self._next = self._clock() + self._rest
        self._go(WAITING, why)
        self.server = None

    def order(self, words: str) -> bool:
        if not self.server or not self.server.folder:
            return False
        with (self.server.folder / "orders.txt").open("a", encoding="utf-8") as orders:
            orders.write(words + "\n")
        return True

    # what is asked of it

    def hear(self, does: str, words: str) -> str:
        match does:
            case "start":
                self.wanted = True
                if self.state in (STARTING, RUNNING) and not self.again:
                    return "It runs already"
                self._rest, self._next = 0.0, self._clock()
                return "It is begun"
            case "stop":
                self.wanted = self.again = False
                if self.switch and self.switch["step"] == "asked":
                    self._stay("it was told to stop")
                return "It stops" if self.state != STOPPED else "It does not run"
            case "use":
                return self._ask_to_switch(words)
            case "stay":
                if not self.switch or self.switch["step"] != "asked":
                    return "It is too late for that" if self.switch else "It goes nowhere"
                self._stay("somebody said so")
                return "It stays"
            case "restart" if self.switch:
                return f"No: it is going to {self.switch['to']}"
            case "restart":
                self.wanted, self.again = True, self.state in (STARTING, RUNNING)
                self._rest, self._next = 0.0, self._clock()
                return "It begins again"
            case "order":
                if words.split(" ")[0].lower() == "stop":  # then it is not to be begun again either
                    return self.hear("stop", "")
                return "It is told" if self.order(words) else "It does not run"
            case "leave":
                self.over = True
                return "The keeper goes, and the server stays"
            case _:
                return f"Nobody knows what {does[:40]!r} is"

    def _stay(self, why: str) -> None:
        assert self.switch
        self.last = f"It did not go to {self.switch['to']}: {why}"
        self.switch = None
        self.home.note(switch=None)
        if self.state == RUNNING:
            self.order("say It stays as it is for now")

    def _listen(self) -> bool:
        some = False
        for ask in sorted(self.asks.glob("*.json")):
            what = load(ask)
            try:
                ask.unlink()
            except OSError:
                continue  # it is still being looked at, so it is heard the next time and not twice
            answer = self.hear(str(what.get("do", "")), " ".join(str(what.get("words", "")).split()))
            self.note(f"asked: {what.get('do')} {what.get('words', '')}".rstrip()[:300])
            self.heard = dict([*self.heard.items(), (ask.stem, answer)][-20:])
            some = True
        return some

    # and all of it, a few times a second

    def step(self) -> None:
        now = self._clock()
        passed, self._last = min(now - self._last, 1.0), now  # while the computer slept nothing stood still for longer than it should
        if self._listen():
            self.tell()
        server = self.server
        comes = self.switch if self.switch and self.switch["step"] == "ready" else None  # else the one that starts is still the old one
        match self.state:
            case "starting" if server:
                self._quiet += passed
                if self._look(server):
                    if comes and server.told.get("release") != comes["to"]:
                        self._undo(f"what came up calls itself {server.told.get('release')}")
                    else:
                        if comes:
                            self._arrived()
                        self._go(RUNNING)
                elif comes and self._gone(server):
                    self._meant(server)
                    self._undo(f"it broke. {ended_lines(self.log, since=self._says)}")
                elif comes and self._quiet > min(self.patience.switch, self.patience.starts):
                    self._undo(f"it did not come up. {ended_lines(self.log, since=self._says)}")
                elif self._gone(server):
                    self._after(server)
                elif self._quiet > self.patience.starts:
                    self._end(server)
                    self._broke("it did not come up")
            case "running" if server:
                self._quiet = 0.0 if self._look(server) else self._quiet + passed
                if self._gone(server):
                    self._after(server)
                elif self._quiet > self.patience.hangs:
                    self._end(server)
                    self._broke("its world stood still")
                elif self.switch and self.wanted and self._clock() < self._leaves:
                    if not self._warned and self._leaves - self._clock() <= 10:
                        self._warned = True
                        self.order("say Now it goes. It is back in a moment")
                elif not self.wanted or self.again or self.switch:
                    self.order("stop")
                    self._go(STOPPING)
            case "stopping" if server:
                self._look(server)
                self._quiet += passed
                if self._gone(server):
                    self._after(server)
                elif self._quiet > self.patience.ends:
                    self.note("it does not stop by itself, so it is ended")
                    self._end(server)
                    self._quiet = 0.0
            case "waiting":
                if self.switch and self.switch["step"] == "asked":  # the old one does not come up either
                    self._change()
                elif not self.wanted:
                    self._go(STOPPED)
                elif self._clock() >= self._next:
                    self._launch()
            case _:
                if self.switch and self.switch["step"] == "asked":
                    self.wanted = True  # to say which version is to run is to say that it should
                    self._change()
                elif self.wanted:
                    self._launch()
        if self._clock() - self._written >= 1:
            self.tell()

    def _after(self, server: Server) -> None:
        """It runs no more."""
        asked, meant = self.state == STOPPING, self._meant(server)
        self.again = False
        if self.switch:  # whether it was told to or broke just then: it is gone, and that is all it needs
            self.server = None
            self._change()
            return
        if asked or meant or not self.wanted:
            self.wanted = self.wanted and asked  # somebody else told it to stop, and it is not for us to know better
            self.server = None
            self._go(STOPPED)
        else:
            code = server.child.returncode if server.child else None
            self._broke(f"it broke{f', with {code}' if code is not None else ''}. {ended_lines(self.log, since=self._says)}".strip())


def keep(home: Home, patience: Patience | None = None, pause: float = 0.2, still: bool = False) -> bool:
    """Until it is told to leave. False if there is a keeper already. If `still` it begins no server by itself, and only waits for what it is told."""
    home.root.mkdir(parents=True, exist_ok=True)
    lock = Lock(home.root / "keeper.lock")
    for _ in range(20):  # somebody who only looks whether it is held holds it for a moment
        if lock.take():
            break
        time.sleep(0.1)
    else:
        return False
    keeper = Keeper(home, patience)
    keeper.wanted = not still
    keeper.note(f"The keeper begins, {os.getpid()}")
    try:
        try:
            keeper.begin()
        except Exception:
            keeper.note(traceback.format_exc())  # the first step begins it, then
        while not keeper.over:
            try:
                keeper.step()
            except Exception:  # whatever it is, without a keeper nobody would begin the server again
                keeper.note(traceback.format_exc())
                time.sleep(5)
            time.sleep(pause)
    finally:
        keeper.note("The keeper goes")
        keeper.tell()
        lock.drop()
    return True


# From the other side

def kept(home: Home) -> bool:
    """Is there a keeper?"""
    return Lock(home.root / "keeper.lock").held()


def ask(home: Home, does: str, words: str = "", seconds: float = 10.0) -> str:
    """Leave a wish, and wait for the answer."""
    if not kept(home):
        raise No("Nothing runs here")
    name = f"{time.time_ns():020d}-{token_hex(4)}"
    where = home.root / "asks" / f"{name}.json"
    put(where, {"do": does, "words": words})
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        heard = load(home.root / "state.json").get("heard", {})
        if name in heard:
            return str(heard[name])
        time.sleep(0.05)
    where.unlink(missing_ok=True)
    raise No("The keeper does not answer. launcher.log may say why")


def wait_for(home: Home, *states: str, seconds: float = 150.0) -> dict[str, Any]:
    """What it is doing once it has come to one of these, or when the time is over."""
    end = time.monotonic() + seconds
    while (now := load(home.root / "state.json")).get("state") not in states and time.monotonic() < end:
        time.sleep(0.1)
    return now


def begin_keeper(home: Home, still: bool = False) -> None:
    """In a process of its own, which goes on when this one ends."""
    python, began = Path(sys.executable), time.time()
    quiet = python.with_name(python.name.replace("python", "pythonw", 1))
    subprocess.Popen([str(quiet if WINDOWS and quiet.exists() else python), "-m", "launcher", "--home", str(home.root), "keep", *(["--still"] if still else [])], cwd=ROOT, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=QUIET, start_new_session=not WINDOWS)
    end = time.monotonic() + 15
    while load(home.root / "state.json").get("at", 0) < began:  # what stands there until then is from the one before
        if time.monotonic() > end:
            raise No(f"The keeper does not come up. {home.root / 'launcher.log'} may say why")
        time.sleep(0.1)
