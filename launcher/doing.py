"""What one can do with it. The commands and the panel both come here."""

import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import mkdtemp
from typing import Any, Final

from .keeper import QUIET, RUNNING, STARTING, STOPPED, WAITING, ask, begin_keeper, kept, wait_for
from .versions import Home, No, Version, day, load, move
from .worlds import ASKED, LEFT, all_kept, copy_world, in_use, keep_world, thin_out, when_left

WARN: Final = 60  # seconds people get to put down what they hold


def minute(at: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at))


def table(home: Home) -> str:
    runs, record = {each.lower() for each in home.running()}, home.record()
    left: dict[str, str] = {}
    for copy in all_kept(home):
        if copy.why == LEFT:
            left.setdefault(copy.version, day(copy.at))
    rows = [("", "", "added", "last ran", "with the world as it is now")]
    for each in home.all():
        now = each.name.lower() in runs
        rows.append(("*" if now else "-" if each.name == record.get("version") else "", each.name, day(each.added), "now" if now else left.get(each.name, "never"), home.meets(each)))
    wide = [max(len(row[column]) for row in rows) for column in range(4)]
    lines = ["  ".join([*(word.ljust(width) for word, width in zip(row, wide, strict=False)), row[4]]) for row in rows]
    if len(rows) == 1:
        lines = [f"There are no versions in {home.kept} yet"]
    if runs:
        lines.append("* runs now")
    elif record.get("version"):
        lines.append("- is the one that start begins")
    return "\n".join([*lines, *home.broken()])


def status(home: Home) -> str:
    if not kept(home):
        runs = home.running()
        return f"There is no keeper, but {', '.join(runs)} runs. start takes it over" if runs else "Nothing runs here"
    now = load(home.root / "state.json")
    told: dict[str, Any] = now.get("server") or {}
    lines = [f"{now.get('version', '')} is {now.get('state')}".strip() if now.get("version") else f"The server is {now.get('state')}"]
    if now.get("state") == RUNNING:
        lines[0] += f" since {minute(told.get('since', 0))}, {told.get('players')} of {told.get('most')} playing, port {told.get('port')}"
    if now.get("state") == WAITING:
        lines[0] += f". It is begun again in {now.get('next', 0):.0f} s"
    if switch := now.get("switch"):
        lines.append(f"It goes to {switch['to']}" + (f" in {switch['in']} s. stay calls that off" if switch.get("in") else " now"))
    if now.get("why"):
        lines.append(str(now["why"]))
    if now.get("last") and now["last"] != now.get("why"):
        lines.append(str(now["last"]))
    return "\n    ".join(lines)


def start(home: Home) -> bool:
    if kept(home):
        print(ask(home, "start"))
    else:
        begin_keeper(home)
    now = wait_for(home, RUNNING, WAITING)
    print(status(home))
    return now.get("state") == RUNNING


def stop(home: Home) -> None:
    print(ask(home, "stop"))
    wait_for(home, STOPPED)
    print(status(home))


def restart(home: Home) -> None:
    said = ask(home, "restart")
    print(said)
    if not said.startswith("No"):
        wait_for(home, STARTING, STOPPED, WAITING, seconds=15)
        wait_for(home, RUNNING, WAITING)
        print(status(home))


def log(home: Home) -> str:
    where = home.root / "server.log"
    return "\n".join(where.read_text(encoding="utf-8", errors="replace").splitlines()[-30:]) if where.exists() else "It has said nothing yet"


def say(home: Home, words: str) -> None:
    """And what the server wrote about it."""
    where = home.root / "server.log"
    seen = where.stat().st_size if where.exists() else 0
    print(ask(home, "order", words))
    time.sleep(1.5)  # it looks once a second
    if where.exists():
        with where.open("rb") as said:
            said.seek(seen)
            print(said.read().decode("utf-8", "replace").rstrip())


# from one version to another

def go_to(home: Home, name: str, seconds: int = WARN, world: str = "") -> bool:
    home.named(name)
    if not kept(home):
        begin_keeper(home, still=True)
    said = ask(home, "use", f"{name} {seconds} {world}", seconds=400)  # it asks that version what it thinks of the settings first
    print(said)
    if said.startswith("No"):
        return False
    where = home.root / "state.json"
    told = False
    while not (now := load(where)) or "switch" in now or now.get("wanted") and now.get("state") in (STOPPED, STARTING):
        if not kept(home):
            raise No("The keeper is gone in the middle of it. start puts it right")
        if not told and now.get("switch", {}).get("in"):
            told = True
            print(f"In {now['switch']['in']} s, since somebody plays. They are told. stay calls it off")
        time.sleep(0.2)
    print(status(home))
    return str(now.get("last", "")).startswith("It went")


def before(home: Home) -> Version:
    name = home.record().get("before")
    if not name:
        raise No("There is none before this one")
    return home.named(str(name))


def needs_old(home: Home, version: Version) -> str:
    """If it can't read the world as it is: what would happen, in words. Nothing if it can."""
    if not home.refused(version):
        return ""
    then = when_left(home, version)
    if then is None:
        raise No(f"{version.name} can't read this world any more, and there is no copy from when it was left")
    return (f"{version.name} can't read this world any more. It can go on with the world as it was when it was left, {minute(then.at)}. "
            "What people did since then is not in that one. It is kept as a copy, and nothing is deleted")


def try_out(home: Home, name: str) -> int:
    """On a copy of the world, for this computer only. It ends with Ctrl+C, and the copy goes."""
    version = home.named(name)
    if not version.tool:
        raise No(f"{version.name} has no way to say that nobody else may come, so it can't be tried like this")
    home.root.mkdir(parents=True, exist_ok=True)
    for left in home.root.glob(".try-*"):  # somebody closed the window on that one
        if not any(time.time() - beat.stat().st_mtime < 60 for beat in (left, *left.glob("world_saves/*/alive"))):
            shutil.rmtree(left, ignore_errors=True)
    there = Path(mkdtemp(prefix=".try-", dir=home.root))
    saves = there / "world_saves"
    try:
        if home.saves.is_dir():
            copy_world(home.saves, saves)
        else:
            saves.mkdir()
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        done = subprocess.run([*version.tool, str(saves / "server.properties"), "--alone", str(port)], cwd=version.folder, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
                              errors="replace", timeout=60, check=False, creationflags=QUIET)
        if done.returncode:
            raise No(done.stdout.strip() or done.stderr.strip()[-500:])
        print(f"{version.name} on a copy of the world, at http://127.0.0.1:{port} and for this computer only. Nothing of it stays. Ctrl+C ends it", flush=True)
        server = subprocess.Popen(version.command, cwd=version.folder, env=version.surroundings(saves))
        while True:
            try:
                return server.wait()
            except KeyboardInterrupt:  # it hears that itself, and ends as it should
                continue
    finally:
        for _ in range(20):
            shutil.rmtree(there, ignore_errors=True)
            if not there.exists():
                break
            time.sleep(0.25)


# copies of the world

def back_up(home: Home) -> str:
    if home.record().get("switch"):
        raise No("It is going from one version to another just now, and that makes a copy anyway")
    made = keep_world(home, next(iter(home.running()), "") or str(home.record().get("version") or ""), ASKED)
    if made is None:
        raise No("There is no world yet")
    thin_out(home)
    return f"The world as it is now is in {made.folder}"


def bring(home: Home, saves: Path, while_it_runs: bool = False) -> str:
    """The world of a server that ran without a launcher, with its key and its settings. It is only read there, so that server is still whole if one wants it back."""
    saves = saves.resolve()
    if not any(saves.glob("hosted*/world_*.db")):
        raise No(f"There is no world of a server in {saves}. It is the folder world_saves that is wanted")
    if home.record().get("version") or home.running():
        raise No("A server has run here already, and people may have played on it. Take another home")
    if not while_it_runs and (any(time.time() - beat.stat().st_mtime < 15 for beat in saves.glob("hosted*/alive")) or any(in_use(world) for world in saves.glob("hosted*/world_*.db"))):
        raise No("The server there is running, and what people do from now on would be missing here. Stop it first. To rehearse with a copy: --while-it-runs")
    version, file = home.chosen(), home.saves / "server.properties"
    fresh = home.root / ".world_saves.new"
    if fresh.exists():
        shutil.rmtree(fresh)
    copy_world(saves, fresh, "hosted*")
    if home.saves.is_dir() and any(home.saves.glob("hosted*")):
        keep_world(home, "", ASKED)  # from a rehearsal
    home.saves.mkdir(parents=True, exist_ok=True)
    for old in home.saves.glob("hosted*"):
        shutil.rmtree(old)
    for each in fresh.iterdir():
        move(each, home.saves / each.name, 10)
    fresh.rmdir()
    said = [f"The world is here, and still in {saves} too"]
    if (saves / "server.properties").exists():
        shutil.copyfile(saves / "server.properties", file)
        said.append("with its server.properties")
    elif (saves / "service.json").exists() and version.tool:
        settings(home, "--flags", str(saves / "service.json"))
        said.append("with the flags it was installed with. What those left to the usual may be another number now, so look at: settings")
    if while_it_runs:
        said.append("This is for a rehearsal: say bring once more when that server has stopped")
    return "\n    ".join(said)


def copies(home: Home) -> str:
    why = {LEFT: "before it went to another version", ASKED: "somebody wanted it"}
    rows = [f"{each.folder.name:32}  {minute(each.at)}  {why.get(each.why, 'what was put aside when an older one came back')}" for each in all_kept(home)]
    return "\n".join(rows or ["There are none yet"])


def restore(home: Home, name: str, seconds: int = WARN) -> bool:
    if name not in {each.folder.name for each in all_kept(home)}:
        raise No(f"There is no copy called {name}. backups says which there are")
    return go_to(home, home.chosen().name, seconds, name)


# settings, which only the version itself knows

def settings(home: Home, *words: str) -> str:
    version = home.chosen()
    file = home.saves / "server.properties"
    if not version.tool:
        return f"{version.name} has no command for them. They are in {file}"
    home.saves.mkdir(parents=True, exist_ok=True)
    done = subprocess.run([*version.tool, str(file), *words], cwd=version.folder, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=60, check=False,
                          creationflags=QUIET)
    if done.returncode:
        raise No(done.stdout.strip() or done.stderr.strip()[-500:])
    return done.stdout.rstrip()


def clear_screen() -> None:
    if sys.stdout.isatty():
        print("\x1b[2J\x1b[H", end="")
