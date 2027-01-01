"""What survives when the game closes.

The world is grown from its seed, so none of it is kept: a new database is empty, and
only what players changed goes in. That is a row for each hole and one for each player.

Holes only mean something on the land they were dug in. So the seed and the generator's
version are in the file's name: when the land changes, a new file begins and the old
one stays as it was.
"""

import json
import os
import sqlite3
import time
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import asdict
from pathlib import Path
from hashlib import blake2b
from secrets import randbelow, token_bytes
from typing import Any, Final, NamedTuple, cast

from . import nights
from .body import Body
from .cells import Removal
from .creatures import KINDS as CREATURES
from .elites import Elite
from .guardians import TOP
from .kinds import KINDS
from .life import KEPT, Life
from .pools import Pool
from .surface import GENERATOR_VERSION
from .things import GEAR, gear, plain
from .works import PIECES, Lot, Work


def saves_at(asked: str) -> Path:
    """Beside the game. Whoever keeps several versions of it for one world says in `LORE_SAVES` where that is."""
    return Path(asked).resolve() if asked else Path(__file__).parents[2] / "world_saves"


SAVES: Final = saves_at(os.environ.get("LORE_SAVES", ""))
SAVE: Final = 4  # what is written, and how. It goes up when an older release would no longer read all of it: a new kind of thing, a new field of a life
_GEAR_WAS, _STUFFS_WAS = 100, 10  # where gear began until save 2, and how many numbers each family had until save 3

_TABLES: Final = """
CREATE TABLE IF NOT EXISTS holes (
    number INTEGER PRIMARY KEY, by TEXT NOT NULL,
    x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL, radius INTEGER NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS people (
    name TEXT PRIMARY KEY COLLATE NOCASE, x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS pools (
    across INTEGER NOT NULL, along INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
    wide INTEGER NOT NULL, born REAL NOT NULL, ends REAL NOT NULL, waves INTEGER NOT NULL, done INTEGER NOT NULL,
    over INTEGER NOT NULL, held TEXT NOT NULL, PRIMARY KEY (across, along)
) STRICT;
CREATE TABLE IF NOT EXISTS fates (
    name TEXT NOT NULL, kind INTEGER NOT NULL, draw INTEGER NOT NULL, PRIMARY KEY (name, kind)
) STRICT;
CREATE TABLE IF NOT EXISTS reviews (
    name TEXT NOT NULL, kind INTEGER NOT NULL, at REAL NOT NULL, touches INTEGER NOT NULL, crossed INTEGER NOT NULL,
    masks INTEGER NOT NULL, fooled INTEGER NOT NULL, best INTEGER NOT NULL, lived INTEGER NOT NULL, PRIMARY KEY (name, kind)
) STRICT;
CREATE TABLE IF NOT EXISTS works (number INTEGER PRIMARY KEY, what TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS lots (owner INTEGER PRIMARY KEY, what TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS razed (number INTEGER PRIMARY KEY) STRICT;
CREATE TABLE IF NOT EXISTS codes (number INTEGER PRIMARY KEY, code INTEGER NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS taken (across INTEGER NOT NULL, along INTEGER NOT NULL, place INTEGER NOT NULL, at REAL NOT NULL,
    PRIMARY KEY (across, along, place)) STRICT;
CREATE TABLE IF NOT EXISTS keys (name TEXT PRIMARY KEY COLLATE NOCASE, key BLOB NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS styles (name TEXT PRIMARY KEY COLLATE NOCASE, title TEXT NOT NULL, icon TEXT NOT NULL, colours TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS elites (number INTEGER PRIMARY KEY, what TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS nights (across INTEGER NOT NULL, along INTEGER NOT NULL, what TEXT NOT NULL, PRIMARY KEY (across, along)) STRICT;
CREATE TABLE IF NOT EXISTS tallies (name TEXT NOT NULL, what TEXT NOT NULL, much INTEGER NOT NULL, PRIMARY KEY (name, what)) STRICT;
CREATE TABLE IF NOT EXISTS basins (number INTEGER PRIMARY KEY, x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL, owner TEXT NOT NULL,
    still INTEGER NOT NULL, cells BLOB NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS facts (name TEXT PRIMARY KEY, what TEXT NOT NULL) STRICT;
"""


class Review(NamedTuple):
    """Someone who touched the wrong spirits so often that a legend turned away."""

    name: str
    kind: int
    at: float
    touches: int
    crossed: int
    masks: int
    fooled: int
    best: int
    lived: int


class TooNew(RuntimeError):
    """A newer release has written this world. We would read it, leave out what we do not know, and write it down without that."""


def _file(seed: int, folder: Path) -> Path:
    return folder / f"world_{seed}_v{GENERATOR_VERSION}.db"


def _secret(folder: Path | None) -> bytes:
    """The key of the seals, in a file of its own beside the save. Whoever moves a world takes it along, or every seal looks broken."""
    where = folder / "seal.key" if folder else None
    if where is None:
        return token_bytes(32)
    if not where.exists():
        where.write_bytes(token_bytes(32))
    return where.read_bytes()


def _lasting(folder: Path | None) -> bytes:
    """What a server is known by, for good: see safe.py. Whoever has this file can say that they are this server."""
    where = folder / "server.key" if folder else None
    if where is None:
        return token_bytes(32)
    if not where.exists():
        where.write_bytes(token_bytes(32))
    return where.read_bytes()


def put_aside(seed: int, folder: Path = SAVES) -> None:
    """Make room for a new world. The old one keeps the name `before`, in place of the one before it."""
    where = _file(seed, folder)
    kept = where.with_name(f"{where.stem}.before.db")
    for tail in ("", "-wal", "-shm"):
        old, new = where.with_name(where.name + tail), kept.with_name(kept.name + tail)
        new.unlink(missing_ok=True)
        if old.exists():
            old.rename(new)


class Store:
    """One world's file. Belongs to the thread that opened it."""

    def __init__(self, seed: int, folder: Path | None = SAVES) -> None:
        """No folder means nothing is kept: for tests, and for a world to throw away."""
        where = ":memory:"
        if folder is not None:
            folder.mkdir(parents=True, exist_ok=True)
            where = str(_file(seed, folder))
        self._db = sqlite3.connect(where)
        number = int(self._db.execute("PRAGMA user_version").fetchone()[0])  # 0 is from before anyone counted
        if number > SAVE:  # before anything is written
            self._db.close()
            raise TooNew(f"A newer release has played in this world: its save is number {number}, and this one knows them up to {SAVE}. Use that release, or a copy of the world from before it")
        self._secret = _secret(folder)
        self._folder = folder
        self.broken: list[str] = []  # profiles that do not fit their seal
        # Changes go to a log first, so a crash or a power cut cannot leave half of one.
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.executescript(_TABLES)
        # Worlds from before there were lives get room for them.
        if not any(row[1] == "life" for row in self._db.execute("PRAGMA table_info(people)")):
            self._db.execute("ALTER TABLE people ADD COLUMN life TEXT")
        if not any(row[1] == "seal" for row in self._db.execute("PRAGMA table_info(people)")):
            self._db.execute("ALTER TABLE people ADD COLUMN seal TEXT NOT NULL DEFAULT ''")
            self._db.execute("ALTER TABLE people ADD COLUMN host TEXT NOT NULL DEFAULT ''")
        if not any(row[1] == "left" for row in self._db.execute("PRAGMA table_info(people)")):
            self._db.execute("ALTER TABLE people ADD COLUMN left REAL NOT NULL DEFAULT 0")
        if not any(row[1] == "stilled" for row in self._db.execute("PRAGMA table_info(pools)")):
            self._db.execute("ALTER TABLE pools ADD COLUMN stilled INTEGER NOT NULL DEFAULT 0")
        if not any(row[1] == "level" for row in self._db.execute("PRAGMA table_info(pools)")):
            self._db.execute("ALTER TABLE pools ADD COLUMN level INTEGER NOT NULL DEFAULT 0")
            self._db.execute("ALTER TABLE pools ADD COLUMN molten INTEGER NOT NULL DEFAULT 0")
        with self._db:  # both or neither, or it would be moved twice
            if number < 4:
                self._make_room(_GEAR_WAS if number < 3 else GEAR)
            if number < SAVE:
                self._db.execute(f"PRAGMA user_version = {SAVE}")

    def _make_room(self, began: int) -> None:
        """Gear begins higher up than it did, so that there are numbers for more materials, and each family has more of them, for more kinds of stuff. Every piece in this world
        gets its new one. `began` is where gear began in it."""
        def moved(thing: int) -> int:
            if thing < began:
                return thing
            return thing - plain(thing) + gear(*divmod(plain(thing) - began, _STUFFS_WAS))

        def bag(held: list[int]) -> list[int]:
            return [part if n % 2 else moved(part) for n, part in enumerate(held)]

        for name, x, y, z, old, seal in self._db.execute("SELECT name, x, y, z, life, seal FROM people WHERE life IS NOT NULL").fetchall():
            life: dict[str, Any] = json.loads(old)
            life["bag"], life["orb"] = bag(life.get("bag", [])), moved(life.get("orb", 0))
            for each in ("worn", "picked"):
                life[each] = [moved(thing) for thing in life.get(each, [])]
            now = json.dumps(life)
            # Whose seal was broken keeps a broken one.
            fits = seal and seal == self._sealed(name, x, y, z, old)
            self._db.execute("UPDATE people SET life = ?, seal = ? WHERE name = ?", (now, self._sealed(name, x, y, z, now) if fits else seal, name))
        for number, what in self._db.execute("SELECT number, what FROM works").fetchall():
            work: dict[str, Any] = json.loads(what)
            if work.get("bag"):
                self._db.execute("UPDATE works SET what = ? WHERE number = ?", (json.dumps(work | {"bag": bag(work["bag"])}), number))

    def holes(self) -> list[Removal]:
        """Every hole ever made here, oldest first."""
        return [Removal(*row) for row in self._db.execute("SELECT x, y, z, radius FROM holes ORDER BY number")]

    def dig(self, by: str, holes: list[Removal]) -> None:
        with self._db:
            self._db.executemany("INSERT INTO holes (by, x, y, z, radius) VALUES (?, ?, ?, ?, ?)",
                                 [(by, h.x, h.y, h.z, h.radius) for h in holes])

    def pools(self) -> list[Pool]:
        """Every pool there has been, dry ones too: none comes twice in one place."""
        rows = self._db.execute("SELECT across, along, x, y, z, wide, born, ends, waves, done, over, held, stilled, level, molten FROM pools")
        return [Pool((r[0], r[1]), r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], bool(r[10]), json.loads(r[11]), stilled=r[12], level=r[13], molten=bool(r[14]))
                for r in rows]

    def keep(self, pools: list[Pool]) -> None:
        with self._db:
            self._db.executemany("INSERT OR REPLACE INTO pools VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
                (*p.cell, p.x, p.y, p.z, p.wide, p.born, p.ends, p.waves, p.done, int(p.over), json.dumps(p.held + p.queue),
                 p.stilled, p.level, int(p.molten))
                for p in pools])

    def elites(self) -> list[Elite]:
        """Everyone with a name whom nobody has beaten yet."""
        rows: list[dict[str, Any]] = [json.loads(row[0]) for row in self._db.execute("SELECT what FROM elites")]
        return [Elite(**row) for row in rows if row["kind"] < len(CREATURES)]

    def write_elites(self, numbers: Collection[int], all_: Mapping[int, Elite]) -> None:
        with self._db:
            self._db.executemany("INSERT OR REPLACE INTO elites VALUES (?, ?)", [(n, json.dumps(asdict(all_[n]))) for n in numbers if n in all_])
            self._db.executemany("DELETE FROM elites WHERE number = ?", [(n,) for n in numbers if n not in all_])

    def hosts(self) -> dict[nights.Square, nights.Host]:
        """What is out at night, by the square."""
        return {(i, j): nights.read((i, j), what) for i, j, what in self._db.execute("SELECT across, along, what FROM nights")}

    def count(self, hosts: Iterable[nights.Host]) -> None:
        with self._db:
            self._db.executemany("INSERT OR REPLACE INTO nights VALUES (?, ?, ?)", [(*each.square, each.text()) for each in hosts])

    def find(self, name: str) -> tuple[Body, Life | None] | None:
        """Where this player last stood, and who they were."""
        row = self._db.execute("SELECT x, y, z, life, seal, name FROM people WHERE name = ?", (name,)).fetchone()
        if row is None:
            return None
        if row[4] and row[4] != self._sealed(row[5], *row[:4]) and row[5] not in self.broken:
            self.broken.append(row[5])
        # By name, so a save from before an attribute existed simply starts it at nothing.
        saved: dict[str, Any] = json.loads(row[3]) if row[3] else {}
        kept = {k: tuple(map(int, cast("list[int]", v))) if isinstance(v, list) else int(v) for k, v in saved.items() if k in KEPT} if row[3] else None
        return Body(*row[:3]), Life(**kept) if kept else None  # type: ignore[arg-type]

    def everyone(self) -> list[tuple[str, Body, Life, str]]:
        """Every profile there is: name, place, life, and whose ride they sat in."""
        rows = self._db.execute("SELECT name, host FROM people WHERE life IS NOT NULL ORDER BY rowid").fetchall()
        return [(name, found[0], found[1], host) for name, host in rows if (found := self.find(name)) is not None and found[1] is not None]

    def _sealed(self, name: str, x: int, y: int, z: int, life: str | None) -> str:
        """A hash of a whole profile. Whoever does not have the key cannot make one that fits."""
        return blake2b(json.dumps([name.lower(), x, y, z, life]).encode(), key=self._secret, digest_size=16).hexdigest()

    def leave(self, name: str, body: Body, life: Life | None = None, host: str = "") -> None:
        kept = json.dumps({k: getattr(life, k) for k in KEPT}) if life else None
        old = self._db.execute("SELECT name, life FROM people WHERE name = ?", (name,)).fetchone()
        name, kept = (old[0], kept or old[1]) if old else (name, kept)
        with self._db:
            self._db.execute(
                "INSERT INTO people (name, x, y, z, life, seal, host) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (name) DO UPDATE SET "
                "x = excluded.x, y = excluded.y, z = excluded.z, life = excluded.life, seal = excluded.seal, host = excluded.host",
                (name, body.x, body.y, body.z, kept, self._sealed(name, body.x, body.y, body.z, kept), host))

    def gone_since(self, name: str) -> float:
        """When somebody was last here, by the clock on the wall. 0 if that was before anyone wrote it down."""
        row = self._db.execute("SELECT left FROM people WHERE name = ?", (name,)).fetchone()
        return float(row[0]) if row else 0.0

    def was_here(self, name: str) -> None:
        with self._db:
            self._db.execute("UPDATE people SET left = ? WHERE name = ?", (time.time(), name))

    def works(self) -> list[Work]:
        rows: list[dict[str, Any]] = [json.loads(row[0]) for row in self._db.execute("SELECT what FROM works")]
        # Before there was a word for it, what had been poured was marked by its harm.
        found: list[Work] = []
        for row in rows:
            if row["kind"] < len(PIECES):
                row.setdefault("poured", row["hurt"] < 0)  # asked before the harm is put right
                row["bag"], row["hurt"] = tuple(row["bag"]), max(row["hurt"], 0)
                found.append(Work(**row))
        return found

    def build(self, number: int, work: Work | None) -> None:
        with self._db:
            if work is None:
                self._db.execute("DELETE FROM works WHERE number = ?", (number,))
                self._db.execute("DELETE FROM codes WHERE number = ?", (number,))
            else:
                self._db.execute("INSERT OR REPLACE INTO works VALUES (?, ?)", (number, json.dumps(asdict(work))))

    def lots(self) -> list[Lot]:
        rows: list[dict[str, Any]] = [json.loads(row[0]) for row in self._db.execute("SELECT what FROM lots")]
        for row in rows:
            row["friends"] = tuple(row["friends"])
        return [Lot(**row) for row in rows]

    def grant(self, now: Lot | None, was: Lot | None) -> None:
        with self._db:
            if was is not None:
                self._db.execute("DELETE FROM lots WHERE owner = ?", (was.owner,))
            if now is not None:
                self._db.execute("INSERT OR REPLACE INTO lots VALUES (?, ?)", (now.owner, json.dumps(asdict(now))))

    def razed(self) -> set[int]:
        """What homes began with, and somebody took away. All else that they began with is written down nowhere."""
        return {row[0] for row in self._db.execute("SELECT number FROM razed")}

    def raze(self, number: int) -> None:
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO razed VALUES (?)", (number,))

    def basins(self) -> list[tuple[int, tuple[int, int, int], int, int, bytes]]:
        """Everything that was poured and lies there yet: number, corner, whose it is, how long it was still, and what `Basin.kept` made of it."""
        return [(row[0], (row[1], row[2], row[3]), int(row[4]), row[5], row[6]) for row in self._db.execute("SELECT * FROM basins ORDER BY number")]

    def wet(self, rows: Iterable[tuple[int, tuple[int, int, int], int, int, bytes]], dry: Iterable[int]) -> None:
        """Write some of them down, and forget those that are gone."""
        with self._db:
            self._db.executemany("INSERT OR REPLACE INTO basins VALUES (?, ?, ?, ?, ?, ?, ?)",
                                 [(number, *corner, str(owner), still, cells) for number, corner, owner, still, cells in rows])
            self._db.executemany("DELETE FROM basins WHERE number = ?", [(number,) for number in dry])

    def tallies(self) -> dict[str, Counter[str]]:
        found: dict[str, Counter[str]] = {}
        for name, what, much in self._db.execute("SELECT name, what, much FROM tallies"):
            found.setdefault(name, Counter())[what] = much
        return found

    def tally(self, rows: Iterable[tuple[str, Counter[str]]]) -> None:
        with self._db:
            self._db.executemany("INSERT OR REPLACE INTO tallies VALUES (?, ?, ?)", [(name, what, much) for name, counted in rows for what, much in counted.items()])

    def codes(self) -> dict[int, int]:
        return dict(self._db.execute("SELECT number, code FROM codes").fetchall())

    def remember(self, number: int, code: int) -> None:
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO codes VALUES (?, ?)", (number, code))

    def taken(self) -> dict[tuple[int, int, int], float]:
        return {(row[0], row[1], row[2]): row[3] for row in self._db.execute("SELECT across, along, place, at FROM taken")}

    def take(self, name: tuple[int, int, int], when: float | None) -> None:
        with self._db:
            if when is None:
                self._db.execute("DELETE FROM taken WHERE across = ? AND along = ? AND place = ?", name)
            else:
                self._db.execute("INSERT OR REPLACE INTO taken VALUES (?, ?, ?, ?)", (*name, when))

    def key(self, name: str) -> bytes | None:
        """What only the owner of a name can know."""
        row = self._db.execute("SELECT key FROM keys WHERE name = ?", (name,)).fetchone()
        return row[0] if row else None

    def lock(self, name: str, key: bytes) -> None:
        """A name belongs to whoever used it first."""
        with self._db:
            self._db.execute("INSERT OR IGNORE INTO keys VALUES (?, ?)", (name, key))

    def known_as(self) -> bool:
        """Has this server had its key for a while?"""
        return self._folder is not None and (self._folder / "server.key").exists()

    def forget_keys(self) -> None:
        with self._db:
            self._db.execute("DELETE FROM keys")

    def identity(self) -> bytes:
        return _lasting(self._folder)

    def style(self, name: str) -> tuple[str, str, tuple[int, ...]]:
        row = self._db.execute("SELECT title, icon, colours FROM styles WHERE name = ?", (name,)).fetchone()
        return (row[0], row[1], tuple(json.loads(row[2]))) if row else ("", "", ())

    def dress(self, name: str, title: str, icon: str, colours: tuple[int, ...]) -> None:
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO styles VALUES (?, ?, ?, ?)", (name, title, icon, json.dumps(colours)))

    def fact(self, name: str, new: str) -> str:
        """Something about the world itself, settled once: what it was the first time anyone asked."""
        with self._db:
            self._db.execute("INSERT OR IGNORE INTO facts VALUES (?, ?)", (name, new))
        return str(self._db.execute("SELECT what FROM facts WHERE name = ?", (name,)).fetchone()[0])

    def settle(self, name: str, what: str) -> None:
        """Change such a fact."""
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO facts VALUES (?, ?)", (name, what))

    def fates(self, name: str) -> list[int]:
        """Where each legend waits for this player, drawn the first time anyone asks and never again."""
        with self._db:
            self._db.executemany("INSERT OR IGNORE INTO fates VALUES (?, ?, ?)",
                                 [(name, kind, randbelow(TOP)) for kind in range(len(KINDS))])
        return [row[0] for row in self._db.execute("SELECT draw FROM fates WHERE name = ? ORDER BY kind", (name,))]

    def review(self, name: str, kind: int, life: Life) -> None:
        """Put someone down to be looked at: a legend has turned away from them. Only the first time counts."""
        with self._db:
            self._db.execute("INSERT OR IGNORE INTO reviews VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                name, kind, time.time(), life.touches, life.crossed, life.masks, life.fooled, life.best, life.lived))

    def reviews(self) -> list[Review]:
        return [Review(*row) for row in self._db.execute("SELECT * FROM reviews ORDER BY at")]

    def pardon(self, name: str, kind: int) -> bool:
        """It was a person after all: the range begins at 1 again. Only while they are not playing."""
        found = self.find(name)
        if found is None or found[1] is None or not any((each.name, each.kind) == (name, kind) for each in self.reviews()):
            return False
        setattr(found[1], f"low_{kind}", 0)
        self.leave(name, *found)
        with self._db:
            self._db.execute("DELETE FROM reviews WHERE name = ? AND kind = ?", (name, kind))
        return True

    def close(self) -> None:
        self._db.close()
