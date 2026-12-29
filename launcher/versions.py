"""The versions a server can run, side by side.

Each is a whole game with its Python, as `installer/build.py --folder` makes it, and is never changed once it is here. The world is not in there but beside them, and they share it.
What a version has to keep to is in documents/how-it-is-built.md, under "The launcher".
"""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, cast

CONTRACTS: Final = (1,)  # the ones we know how to run
WINDOWS: Final = sys.platform == "win32"
_QUIET: Final = 0x08000000 if WINDOWS else 0  # no window
_NAME: Final = re.compile(r"[A-Za-z0-9]([\w.+-]{0,38}[\w+-])?", re.ASCII)  # no dot at the end: Windows would leave it out


class No(Exception):
    """What was asked can't be done, and why."""


def load(where: Path) -> dict[str, Any]:
    """What stands in there, or nothing. On Windows a file can't be read at the moment somebody puts a newer one in its place, so it looks again before it says so."""
    for again in range(6):
        if again:
            time.sleep(0.01)
        try:
            what: Any = json.loads(where.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            continue
        return cast("dict[str, Any]", what) if isinstance(what, dict) else {}
    return {}


def put(where: Path, what: dict[str, Any]) -> None:
    """Whole, or not at all."""
    where.parent.mkdir(parents=True, exist_ok=True)
    half = where.with_name(f"{where.name}.{os.getpid()}.new")
    half.write_text(json.dumps(what, indent=1), encoding="utf-8")
    for _ in range(40):
        try:
            half.replace(where)
            return
        except PermissionError:  # on Windows, while somebody reads it
            time.sleep(0.025)
    half.unlink(missing_ok=True)


@dataclass(frozen=True)
class Version:
    folder: Path
    name: str
    release: str
    protocol: str
    land: int
    save: int
    start: tuple[str, ...]
    changed: bool  # made from files that were not committed
    commit: str
    added: float = 0.0
    settings: tuple[str, ...] = ()  # a program of its own that changes server.properties, if it has one

    @property
    def command(self) -> list[str]:
        """How it is begun, in its own folder. The server's flags come after it."""
        return [str(self.folder / self.start[0]), *self.start[1:]]

    def surroundings(self, saves: Path) -> dict[str, str]:
        return os.environ | {"LORE_SAVES": str(saves)}

    @property
    def tool(self) -> list[str]:
        return [str(self.folder / self.settings[0]), *self.settings[1:]] if self.settings else []


def read(folder: Path) -> Version:
    """What the `version.json` in there says."""
    try:
        loaded: Any = json.loads((folder / "version.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise No(f"{folder} is not a version. Make one with: python installer/build.py --folder") from None
    except (OSError, ValueError) as why:
        raise No(f"{folder / 'version.json'} can't be read: {why}") from None
    kinds: Final = {"name": str, "release": str, "protocol": str, "land": int, "save": int, "start": list, "contract": int, "changed": bool, "commit": str}
    told = cast("dict[str, Any]", loaded if isinstance(loaded, dict) else {})
    if not all(isinstance(told.get(word), kind) for word, kind in kinds.items()) or not told["start"] or not all(isinstance(each, str) for each in told["start"]):
        raise No(f"{folder / 'version.json'} is not complete")
    if told["contract"] not in CONTRACTS:
        raise No(f"{told['name']} wants another launcher: it keeps to contract {told['contract']}, and this one knows {', '.join(map(str, CONTRACTS))}")
    added, tool = told.get("added"), told.get("settings", [])
    if not isinstance(tool, list) or not all(isinstance(each, str) for each in cast("list[object]", tool)):
        raise No(f"{folder / 'version.json'} is not complete")
    return Version(folder, told["name"], told["release"], told["protocol"], told["land"], told["save"], tuple(told["start"]), told["changed"], told["commit"],
                   added if isinstance(added, int | float) else 0.0, tuple(cast("list[str]", tool)))


def fair(name: str) -> str:
    if not _NAME.fullmatch(name):
        raise No("A name is up to 40 letters, digits and . _ + -, like 0.4.0-mine")
    return name


@dataclass(frozen=True)
class World:
    """A file that a world is in. A version looks for the one with its own land, and refuses it if the number is higher than it knows."""
    where: Path
    land: int
    save: int | None  # nobody can read it


def _save_of(where: Path) -> int | None:
    """The number of how it was written. A server may have it open. If none has, nothing is left beside it by looking."""
    beside = where.with_name(where.name + "-wal")
    try:
        if beside.exists() and beside.stat().st_size:  # the newest is in there
            with closing(sqlite3.connect(f"{where.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as db:
                return int(db.execute("PRAGMA user_version").fetchone()[0])
        with where.open("rb") as file:
            head = file.read(100)
        return int.from_bytes(head[60:64], "big") if len(head) == 100 and head.startswith(b"SQLite format 3\0") else None
    except (OSError, sqlite3.Error):
        return None


def move(this: Path, there: Path, seconds: float) -> None:
    """Whole, or not at all. Windows refuses for a moment after something ran in there, and for as long as it does."""
    end = time.monotonic() + seconds
    while True:
        try:
            this.rename(there)
            return
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.2)


class Home:
    """The folder where all of it is."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.kept = self.root / "versions"
        self.saves = self.root / "world_saves"
        self.backups = self.root / "backups"

    def record(self) -> dict[str, Any]:
        """What the launcher has to know tomorrow: `version`, the one that is to run, `before`, the one before it, and `switch` while it goes from one to the other."""
        where = self.root / "launcher.json"
        for _ in range(20):
            if (what := load(where)) or not where.exists():
                return what
            time.sleep(0.025)  # somebody writes it at this very moment
        raise No(f"{where} can't be read")  # to take it for empty would forget which version runs, or that a switch was half done

    def note(self, **what: Any) -> None:
        """Change that. What is None is taken out."""
        put(self.root / "launcher.json", {name: value for name, value in (self.record() | what).items() if value is not None})

    def all(self) -> Iterator[Version]:
        """Every version here, the one that came last at the end. One that is broken is left out: see `broken`."""
        yield from sorted((each for each in self._tried() if isinstance(each, Version)), key=lambda each: (each.added, each.name))

    def broken(self) -> list[str]:
        return [str(each) for each in self._tried() if isinstance(each, No)]

    def _tried(self) -> Iterator[Version | No]:
        for each in sorted(self.kept.iterdir()) if self.kept.is_dir() else ():
            if each.is_dir() and _NAME.fullmatch(each.name):  # what begins with a dot is half copied, or half gone
                try:
                    yield read(each)
                except No as why:
                    yield why

    def chosen(self) -> Version:
        """The one that is to run. With only one there is nothing to choose."""
        name = self.record().get("version")
        if name is None:
            there = list(self.all())
            if len(there) == 1:
                return there[0]
            raise No("There is no version yet. Add one first" if not there else f"Nobody has said which one: {', '.join(each.name for each in there)}")
        return self.named(str(name))

    def named(self, name: str) -> Version:
        folder = self.kept / fair(name)
        if not folder.is_dir():
            raise No(f"There is no {name}. There are: {', '.join(each.name for each in self.all()) or 'none'}")
        return read(folder)

    def world(self) -> World | None:
        """The one that was played last."""
        found = [(max(each.stat().st_mtime for each in (file, file.with_name(file.name + "-wal")) if each.exists()), file, int(land[1]))
                 for file in self.saves.glob("hosted*/world_*.db") if (land := re.fullmatch(r"world_\d+_v(\d+)\.db", file.name))]
        if not found:
            return None
        _, where, number = max(found)
        return World(where, number, _save_of(where))

    def running(self) -> set[str]:
        """The names of those that say they live. Each writes `alive` beside its save every second."""
        names = set[str]()
        for folder in self.saves.glob("hosted*"):
            told = load(folder / "alive")
            try:
                if told.get("release") and time.time() - (folder / "alive").stat().st_mtime < 15:  # one from before 0.3.3 says no release. It was not begun from here
                    names.add(str(told["release"]))
            except OSError:
                if load(folder / "alive"):  # replaced just now, so it lives
                    names.add(str(told["release"]))
        return names

    def refused(self, version: Version) -> bool:
        """Is there a world here that it would open, and that a newer one has written in?"""
        return any((save := _save_of(file)) is None or save > version.save for file in self.saves.glob(f"hosted*/world_*_v{version.land}.db"))

    def takes(self, version: Version, saves: Path | None = None) -> str:
        """What it says against the settings there, or nothing."""
        try:
            done = subprocess.run([*version.command, "--check"], cwd=version.folder, env=os.environ | {"LORE_SAVES": str(saves or self.saves)}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=180, check=False, creationflags=_QUIET)
        except (OSError, subprocess.TimeoutExpired) as why:
            return str(why)
        return (done.stdout.strip() or f"It ended with {done.returncode}")[-1500:] if done.returncode else ""

    def meets(self, version: Version) -> str:
        """What would happen to the world as it is now."""
        world = self.world()
        if world is None:
            return "there is no world yet"
        if version.land != world.land:
            older = world.where.with_name(re.sub(r"_v\d+\.db$", f"_v{version.land}.db", world.where.name))
            if not older.exists():
                return "begins a new one: the land is another"
            if self.refused(version):
                return "refuses its own: a newer one has written in it"
            return f"goes on with its own, last played {day(older.stat().st_mtime)}: the land is another"
        if world.save is None:
            return "nobody can read it"
        return "reads it" if world.save <= version.save else "refuses it: a newer one has written in it"

    def add(self, source: Path, name: str = "") -> Version:
        source = source.resolve()
        made = read(source)
        name = fair(name or made.name)
        if re.fullmatch(r"[\d.]+", name) and (made.changed or name != made.release):  # the website links to the installer of that name
            raise No(f"Plain numbers are for a release as it was committed, and this is {made.release}{' with changes' if made.changed else ''}. Give it another name: --as {name}-mine")
        goes, half = self.kept / name, self.kept / f".{name}.new"
        if goes.exists():
            raise No(f"There is a {name} already. Give this one another name with --as, or forget that one")
        if self.root.is_relative_to(source):
            raise No(f"{self.root} is inside of {source}")
        self.kept.mkdir(parents=True, exist_ok=True)
        if half.exists():  # it was broken off
            shutil.rmtree(half)
        try:
            shutil.copytree(source, half, symlinks=True, ignore=lambda folder, _: {"world_saves"} if Path(folder) == source else set[str]())  # a world, and its keys, stay where they are
            told = json.loads((half / "version.json").read_text(encoding="utf-8"))
            (half / "version.json").write_text(json.dumps(told | {"name": name, "added": round(time.time(), 3)}, indent=1), encoding="utf-8")
            self._try(read(half))
            move(half, goes, 20)
        except BaseException:
            shutil.rmtree(half, ignore_errors=True)
            raise
        return read(goes)

    def _try(self, version: Version) -> None:
        """Does it run at all, on this computer? It opens nothing for this, and the settings are another question: an older version may not know all of them."""
        if said := self.takes(version, self.kept / ".nothing"):
            raise No(f"It does not run here. What it said:\n{said}")

    def forget(self, name: str) -> None:
        folder, gone = self.kept / fair(name), self.kept / f".{name}.gone"
        if not folder.is_dir():
            raise No(f"There is no {name}. There are: {', '.join(each.name for each in self.all()) or 'none'}")
        if name.lower() in {each.lower() for each in self.running()}:
            raise No(f"{name} is running")
        record = self.record()
        if name.lower() == str(record.get("version", "")).lower():
            raise No(f"{name} is the one that is to run. Choose another one first")
        if record.get("switch"):
            raise No("It is going from one version to another just now")
        if (folder / "world_saves").exists():
            raise No(f"Somebody has run {name} by hand, and its world is in {folder / 'world_saves'}. Take that away first, or delete it")
        if gone.exists():
            shutil.rmtree(gone)
        try:
            move(folder, gone, 2)  # first out of the way in one go, so that there is never half a version
        except PermissionError:
            raise No(f"{name} is in use. Something still runs in there, or looks into it") from None
        shutil.rmtree(gone, ignore_errors=True)
        if gone.exists():
            raise No(f"{name} is forgotten, but not all of it could be deleted. The rest is in {gone}")


def day(when: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(when)) if when else "-"
