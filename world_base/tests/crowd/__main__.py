"""How many players does a server carry, and what gives way first? N0 of network-plan.md.

    python -m world_base.tests.crowd                                  10, 25, 50, 100 ... players in one town, until it breaks
    python -m world_base.tests.crowd --homes                          each at a home of their own, as the live server has it
    python -m world_base.tests.crowd --steps 1000 10000 --silent      they only hold a line
    python -m world_base.tests.crowd --steps 40 --stay --admin Joe    go on until Enter, so that somebody can join and look

A server and its players run as processes of their own on this machine, with real sockets, in a world that is thrown away. Everything goes to build/crowd.
`--mind` names the `alive` file of a real server on the same machine: if anybody comes to play there, the test stops at once.
"""

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any, Final

from .machine import free_mb

ROOT: Final = Path(__file__).parents[3]
OUT: Final = ROOT / "build" / "crowd"
ROOM: Final = 3000  # MB that have to stay free on this machine
WALKERS: Final = 3
POOR: Final = 8.0  # beats a second, of 16


def share(rows: list[float], part: float) -> float:
    ordered = sorted(rows)
    return ordered[min(int(len(ordered) * part), len(ordered) - 1)] if ordered else float("nan")


class Crowd:
    """One server, and so many players."""

    def __init__(self, options: argparse.Namespace, many: int, where: Path) -> None:
        self.options, self.many, self.where = options, many, where
        shutil.rmtree(where, ignore_errors=True)
        where.mkdir(parents=True)
        self.env = {**os.environ, "LORE_SAVES": str(where / "saves"), "PYTHONUNBUFFERED": "1"}
        self.log = open(where / "server.log", "w", encoding="utf-8")
        self.server = self._begin("served", "--rows", str(where / "server.jsonl"), "--cores", "0", str(options.cores), "--port", str(options.port), "--wide", str(options.wide), *(("--homes",) if options.homes else ()), *(("--no-pauses",) if options.no_pauses else ()),
                                  *(("--admin", options.admin) if options.admin else ()), *(("--profile", str(where / "server.prof")) if options.profile else ()), out=subprocess.PIPE)
        assert self.server.stdout is not None
        while not (line := self.server.stdout.readline()).startswith(b"{"):
            if not line:
                sys.exit(f"The server did not begin: see {where / 'server.log'}")
        self.about: dict[str, Any] = json.loads(line)
        threading.Thread(target=self._write_down, daemon=True).start()
        self.bots: list[subprocess.Popen[bytes]] = []
        self.files: list[Path] = []
        self.seen: dict[Path, tuple[int, list[dict[str, Any]]]] = {}

    def _begin(self, what: str, *flags: str, out: Any = None) -> "subprocess.Popen[bytes]":
        return subprocess.Popen([sys.executable, "-m", f"world_base.tests.crowd.{what}", *flags], cwd=ROOT, env=self.env, stdin=subprocess.PIPE, stdout=out or self.log, stderr=self.log)

    def _write_down(self) -> None:
        assert self.server.stdout is not None
        for line in self.server.stdout:
            self.log.write(line.decode("utf-8", "replace"))

    def fill(self) -> None:
        options, walkers = self.options, 0 if self.options.silent else min(WALKERS, self.many // 4)
        hands = min(options.hands, max(1, (self.many - walkers) // 3))
        wide = ("--near", "0", "--far", "200", "--places", "6") if options.homes else ("--near", "44", "--far", str(options.wide))
        first = 0
        for n in range(hands + bool(walkers)):
            many = walkers if n == hands else (self.many - walkers) // hands + (n < (self.many - walkers) % hands)
            file = self.where / f"bots{n}.jsonl"
            self.files.append(file)
            self.bots.append(self._begin("bots", "--cores", str(options.cores), str(os.cpu_count() or 16), "--port", str(self.about["port"]), "--rows", str(file), "--names", "Bot", "--first", str(first), "--many", str(many), "--at-once", str(options.at_once), *wide,
                                         *(("--silent",) if options.silent else ()), *(("--role", "walker") if n == hands else ("--role", options.role) if options.role else ())))
            first += many

    def rows(self, file: Path) -> list[dict[str, Any]]:
        """What that one has written so far. Only what is new is read."""
        at, rows = self.seen.get(file, (0, []))
        if file.exists():
            with file.open("rb") as told:
                told.seek(at)
                data = told.read()
            whole = data.rfind(b"\n") + 1
            rows += [json.loads(line) for line in data[:whole].splitlines()]
            self.seen[file] = at + whole, rows
        return rows

    @property
    def world(self) -> list[dict[str, Any]]:
        return self.rows(self.where / "server.jsonl")

    def trouble(self) -> str:
        """Why this has to end now, if it has to."""
        if self.server.poll() is not None:
            return "the server is gone"
        if free_mb() < ROOM:
            return f"only {free_mb()} MB of memory left on this machine"
        if self.options.mind:
            try:
                if json.loads(Path(self.options.mind).read_text(encoding="utf-8"))["players"]:
                    return "somebody plays on the real server"
            except (OSError, ValueError, KeyError):
                pass
        return ""

    def gather(self) -> tuple[float, str]:
        """Wait until all are in, or no more come. How long that took, and what stood in the way."""
        began = changed = told = time.monotonic()
        most = 0
        while True:
            time.sleep(1)
            now, here = time.monotonic(), self.world[-1]["players"] if self.world else 0
            if here > most:
                most, changed = here, now
            if now - told > 20:
                told = now
                last = self.world[-1] if self.world else {}
                print(f"    {here:>6} in after {now - began:4.0f} s, {last.get('n Sight', 0) / max(last.get('over', 1) * here, 1):4.1f} beats a second, step under way for {last.get('stuck', 0):.1f} s, {last.get('mb', 0)} MB", flush=True)
            if here >= self.many:
                return now - began, ""
            if why := self.trouble():
                return now - began, why
            if now - changed > self.options.patience:
                return now - began, f"nobody new for {self.options.patience} s"
            if now - began > self.options.wait:
                return now - began, "it took too long"

    def end(self) -> None:
        for each in self.bots:
            assert each.stdin is not None
            each.stdin.close()
        for each in self.bots:
            try:
                each.wait(15)
            except subprocess.TimeoutExpired:
                each.kill()
        assert self.server.stdin is not None
        if self.server.poll() is None:
            self.server.stdin.close()
            try:
                self.server.wait(40)
            except subprocess.TimeoutExpired:
                self.server.kill()
        self.log.close()
        shutil.rmtree(self.where / "saves", ignore_errors=True)

    def sums(self, since: float, came: float, why: str) -> dict[str, Any]:
        """What the last while was like."""
        world = [row for row in self.world if row["at"] > since]
        everyone = [row for file in self.files for row in self.rows(file) if row["at"] > since]
        lasts = [self.rows(file)[-1] for file in self.files if self.rows(file)]
        if not world:
            return {"asked": self.many, "why": why or "no answer at all"}
        over, last, first = sum(row["over"] for row in world), world[-1], world[0]
        players = statistics.fmean(row["players"] for row in world)
        steps = [step for row in world for step in row["steps"]]
        answers, sights = [each for row in everyone for each in row["answers"]], [each - self.about["began"] for row in everyone for each in row["sights"]]
        total: Counter[str] = Counter()
        for row in world:
            total.update({name: much for name, much in row.items() if name[:2] in ("s ", "n ", "b ")})
        lost, refused = Counter(last["lost"]), Counter[str]()
        gone = Counter[str]()
        for row in lasts:
            refused.update(row["refused"])
            gone.update(row["gone"])
        paces = [row["pace"] for row in everyone if row["here"]]
        return {
            "asked": self.many, "why": why, "came_in_s": round(came), "players": round(players, 1), "at_the_end": last["players"], "peak": max(row["players"] for row in self.world),
            "beats": round(total["n Sight"] / over / max(players, 1), 2),  # what players truly got. The server's own count jumps over what it leaves out
             "step_ms": [round(1000 * share(steps, part), 1) for part in (0.5, 0.95, 1.0)],
            "stuck_s": round(max(row["stuck"] for row in world), 1), "cpu": round(sum(row["cpu"] * row["over"] for row in world) / over, 2), "bots_pace": round(statistics.fmean(paces), 3) if paces else None,
            "answer_ms": [round(1000 * share(answers, part)) if answers else None for part in (0.5, 0.95, 0.99)], "sight_ms": [round(1000 * share(sights, part)) if sights else None for part in (0.5, 0.95, 0.99)],
            "unanswered_s": round(max((row["unanswered"] for row in everyone), default=0), 1),
            "kb_each": round(sum(much for name, much in total.items() if name.startswith("b ")) / over / 1024 / max(players, 1), 1), "mbit": round(sum(much for name, much in total.items() if name.startswith("b ")) / over * 8 / 1e6, 1),
            "messages": round(sum(much for name, much in total.items() if name.startswith("n ")) / over), "mb": last["mb"], "mb_a_minute": round((last["mb"] - first["mb"]) / max(last["at"] - first["at"], 1) * 60),
            "deeds": round((last["holes"] - first["holes"] + last["taken"] - first["taken"] + last["pieces"] - first["pieces"]) / max(last["at"] - first["at"], 1), 1),
            "refused": last["refused"], "flags": last["flags"], "held_mb": round(last["held"] / 1e6, 1), "homes": last["homes"], "creatures": last["creatures"],
            "lost": dict(lost), "turned_away": dict(refused), "gone": dict(gone),
            "spent": {name[2:]: round(much / over, 4) for name, much in total.most_common() if name.startswith("s ")},
            "said": {name[2:]: [round(much / over, 1), round(total[f"b {name[2:]}"] / over / 1024, 1)] for name, much in total.most_common() if name.startswith("n ")},
        }


HEAD: Final = "| Asked | In | Beats each got, of 16 | Step, ms (half, 95%, worst) | Answer, ms (half, 95%) | Sight is old, ms (half, 95%) | KB/s each | Mbit/s | Messages/s | Deeds/s | MB | Lost | Ended by |\n|" + "---|" * 13


def line(got: dict[str, Any]) -> str:
    if "beats" not in got:
        return f"| {got['asked']} | 0 |" + " |" * 10 + f" {got['why']} |"
    lost = sum(many for why, many in got["lost"].items() if why.startswith("player"))
    return (f"| {got['asked']} | {got['players']:.0f} | {got['beats']} | {', '.join(map(str, got['step_ms']))} | {got['answer_ms'][0]}, {got['answer_ms'][1]} | {got['sight_ms'][0]}, {got['sight_ms'][1]} "
            f"| {got['kb_each']} | {got['mbit']} | {got['messages']} | {got['deeds']} | {got['mb']} | {lost} | {got['why']} |")


def main() -> None:
    asked = argparse.ArgumentParser(prog="python -m world_base.tests.crowd", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--steps", type=int, nargs="+", default=[10, 25, 50, 75, 100, 150, 200, 300, 500, 1000])
    asked.add_argument("--homes", action="store_true", help="each at a home of their own, spread over all starts. Otherwise all in one town")
    asked.add_argument("--role", default="", choices=("", "digger", "gatherer", "builder", "walker"), help="all of them this, and not a mixture")
    asked.add_argument("--profile", action="store_true", help="also write server.prof beside the rows")
    asked.add_argument("--no-pauses", action="store_true", help="the server's garbage collector is off")
    asked.add_argument("--silent", action="store_true", help="they only hold a line")
    asked.add_argument("--seconds", type=float, default=30, help="to measure for, once all are in")
    asked.add_argument("--wait", type=float, default=420, help="seconds for all to come in")
    asked.add_argument("--patience", type=float, default=60, help="seconds without anybody new, and we go on with those who are here")
    asked.add_argument("--cores", type=int, default=8, help="logical processors for the server. The bots get the others")
    asked.add_argument("--hands", type=int, default=11, help="processes that play")
    asked.add_argument("--at-once", type=int, default=1, help="that each of those lets knock at the same time. The server lets 24 wait")
    asked.add_argument("--wide", type=int, default=150, help="metres round the start that a town fills")
    asked.add_argument("--port", type=int, default=0)
    asked.add_argument("--admin", default="", help="who may give orders there")
    asked.add_argument("--stay", action="store_true", help="go on until Enter is pressed")
    asked.add_argument("--on", action="store_true", help="also when a step has broken down")
    asked.add_argument("--mind", default="", help="the `alive` file of a real server on this machine")
    options = asked.parse_args()
    named = f"{'homes' if options.homes else 'town'}{'-silent' if options.silent else ''}{'-' + options.role if options.role else ''}{'-profile' if options.profile else ''}"
    print(f"{named}, {time.strftime('%Y-%m-%d %H:%M')}, {sys.version.split()[0]}\n{HEAD}", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    for many in options.steps:
        crowd = Crowd(options, many, OUT / f"{named}-{many}")
        try:
            crowd.fill()
            came, why = crowd.gather()
            time.sleep(8)
            since = time.perf_counter()
            end = time.monotonic() + options.seconds
            if options.stay:
                print(f"    {many} are in. Join 127.0.0.1:{crowd.about['port']}. Enter ends it", flush=True)
                ended = threading.Event()
                threading.Thread(target=lambda: (sys.stdin.readline(), ended.set()), daemon=True).start()
                while not ended.wait(1) and not (why := crowd.trouble()):
                    pass
                since = time.perf_counter() - options.seconds
            while time.monotonic() < end and not (why := why or crowd.trouble()).startswith(("the server", "only", "somebody")):
                time.sleep(0.5)
            got = crowd.sums(since, came, why)
        finally:
            crowd.end()
        (OUT / f"{named}-{many}.json").write_text(json.dumps(got, indent=1), encoding="utf-8")
        print(line(got), flush=True)
        if got.get("why", "").startswith("somebody") or not options.on and got.get("beats", 0) < POOR:
            break


if __name__ == "__main__":
    main()
