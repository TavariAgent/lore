"""The world as it was: kept at every switch, and brought back if one goes wrong.

A copy has everything in `world_saves` that matters, the keys and the settings too. The saves go through SQLite itself, since the newest of a running world is not in the file yet.
Nothing is ever deleted to bring one back. What was there goes to the copies as well.
"""

import shutil
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path
from typing import Final

from .versions import Home, No, Version, load, move, put

MOST: Final = 20
LEFT, ASKED, UNDONE = "left", "asked", "undone"  # why it was made: that version was left, somebody wanted it, or it is what an undone switch had made of the world
_PASSING: Final = ("alive", "alive.new", "orders.txt", "orders.taken")  # what only says something while a server runs


@dataclass(frozen=True)
class Kept:
    folder: Path
    version: str
    at: float
    why: str

    @property
    def saves(self) -> Path:
        return self.folder / "world_saves"


def copy_world(saves: Path, into: Path, only: str = "*") -> None:
    """All of it, as it is at this moment, or what is in folders called `only`. A server may be running."""
    into.mkdir(parents=True)
    for each in sorted(saves.rglob("*")):
        if not fnmatch(each.relative_to(saves).parts[0], only):
            continue
        goes = into / each.relative_to(saves)
        if each.is_dir():
            goes.mkdir(parents=True, exist_ok=True)
        elif each.name in _PASSING or each.name.endswith((".log", "-wal", "-shm", ".new")):
            continue
        elif each.suffix == ".db":
            goes.parent.mkdir(parents=True, exist_ok=True)
            _copy_save(each, goes)
        else:
            goes.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(each, goes)


def in_use(save: Path) -> bool:
    """Does somebody have it open? Windows lets nobody rename a file then, not even to its own name. Elsewhere one can't tell like this."""
    try:
        save.rename(save)
    except OSError:
        return True
    return False


def _copy_save(this: Path, there: Path) -> None:
    beside = this.with_name(this.name + "-wal")
    how = "mode=ro" if beside.exists() else "immutable=1"  # with nothing beside it nobody has it open, and looking leaves nothing behind
    try:
        with closing(sqlite3.connect(f"{this.resolve().as_uri()}?{how}", uri=True, timeout=30)) as old, closing(sqlite3.connect(there)) as new:
            old.backup(new)
            fine = new.execute("PRAGMA quick_check(1)").fetchone()[0]
    except sqlite3.Error as why:
        raise No(f"{this.name} can't be copied: {why}") from None
    if fine != "ok":
        raise No(f"The copy of {this.name} is not whole: {fine}")
    shutil.copystat(this, there)


def _named(home: Home, version: str) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for number in range(100):
        where = home.backups / f"{stamp}{f'-{number}' if number else ''}-{version or 'none'}"
        if not where.exists():
            return where
    raise No("Too many copies in one second")


def keep_world(home: Home, version: str, why: str) -> Kept | None:
    """Copy the world as it is. Nothing if there is none."""
    if not home.saves.is_dir() or not any(home.saves.rglob("*")):
        return None
    where = _named(home, version)
    half = where.with_name("." + where.name)
    try:
        copy_world(home.saves, half / "world_saves")
        made = Kept(where, version, time.time(), why)
        put(half / "about.json", {"version": version, "at": made.at, "why": why})
        move(half, where, 10)
    except BaseException:
        shutil.rmtree(half, ignore_errors=True)
        raise
    return made


def all_kept(home: Home) -> list[Kept]:
    """The newest first."""
    found: list[Kept] = []
    for each in home.backups.iterdir() if home.backups.is_dir() else ():
        about = load(each / "about.json")
        at = about.get("at")
        if not each.name.startswith(".") and (each / "world_saves").is_dir() and isinstance(at, int | float):
            found.append(Kept(each, str(about.get("version", "")), at, str(about.get("why", ""))))
    return sorted(found, key=lambda each: -each.at)


def when_left(home: Home, version: Version) -> Kept | None:
    """The world as it was when that version was left, if it can still read it."""
    for each in all_kept(home):
        if each.version == version.name and each.why == LEFT:
            then = Home(each.folder)  # it is laid out like a home, so the same question can be asked of it
            return each if not then.refused(version) else None
    return None


def bring_back(home: Home, kept: Kept) -> None:
    """Put this one in the place of the world as it is, and that to the copies. If it is broken off, it can be done once more."""
    fresh = home.root / ".world_saves.new"
    if fresh.exists():
        shutil.rmtree(fresh)
    shutil.copytree(kept.saves, fresh)
    if home.saves.exists():
        aside = _named(home, "undone")
        aside.mkdir(parents=True)
        put(aside / "about.json", {"version": home.record().get("version") or "", "at": time.time(), "why": UNDONE})
        move(home.saves, aside / "world_saves", 20)
    move(fresh, home.saves, 20)


def thin_out(home: Home) -> None:
    """The last ones are kept, and of each version that is still here the one it can go back to."""
    here = {each.name for each in home.all()}
    for number, each in enumerate(all_kept(home)):
        if each.version in here and each.why == LEFT:
            here.discard(each.version)
        elif number >= MOST:
            shutil.rmtree(each.folder, ignore_errors=True)
