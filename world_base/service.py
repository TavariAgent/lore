"""A server that begins with the computer, and has no window.

    python -m world_base.service install --survival --public "The Long Night" --web play.example.com --list --admin Joe
    python -m world_base.service start          now, without waiting for the next time you sign in
    python -m world_base.service status
    python -m world_base.service set players 64          change a line of server.properties. One may also write in there oneself
    python -m world_base.service reload       and take it over without a stop, where that can be: players, password, per-address, about
    python -m world_base.service say Back in five minutes          and everything else one can type into a server's window: who, kick, ban, stop
    python -m world_base.service remove

    python -m world_base.service install --versions --home D:/lore-server --survival --port 4477
                                                   for whoever ships versions: a home that keeps several and goes from one to another, with this one as the first. See launcher/

Everything it is started with stands in `server.properties`, beside the worlds. It runs as you, and not as the whole computer. If the server breaks, it is begun again, and `server.log` beside the save says what happened. On Windows a small file in your
Startup folder begins it, on Linux a systemd unit of your own. Nothing else is changed, and `remove` takes that away again.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Final

from .release import called
from .settings import FILE, FOLDERS, LIVE, change, clash, folder_of, from_flags, made_of, read, shown, take
from .world.store import SAVES

ROOT: Final = Path(__file__).parents[1]
KEPT: Final = SAVES / "service.json"  # where the flags were, before there was a file for them
WINDOWS: Final = sys.platform == "win32"
NAME: Final = "lore-server"
_QUIET: Final = 0x08000000 | 0x00000200  # no window, and Ctrl+C elsewhere does not reach it


def _starter() -> Path:
    if WINDOWS:
        return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup" / f"{NAME}.cmd"
    return Path.home() / ".config/systemd/user" / f"{NAME}.service"


def _python() -> str:
    """The one that opens no window, if there is one."""
    beside = Path(sys.executable)
    quiet = beside.with_name(beside.name.replace("python", "pythonw", 1))
    return str(quiet if WINDOWS and quiet.exists() else beside)


def folder(flags: list[str]) -> Path:
    """Where its world, its log and its orders are."""
    try:
        said = read(SAVES / FILE)[0]
    except FileNotFoundError:
        said = {}
    now = made_of(said | (from_flags(flags) if flags else {}))
    return SAVES / folder_of(now.survival, now.valley)


def running() -> Path | None:
    """The folder of the one that runs. Not the one that the file means: somebody may have changed that since."""
    return next((each for each in (SAVES / name for name in FOLDERS) if alive(each)), None)


def script(python: str, windows: bool = WINDOWS) -> str:
    elsewhere = os.environ.get("LORE_SAVES", "")  # it has to be said again when the computer starts, or another world would come up
    if windows:
        saves = f'set "LORE_SAVES={SAVES}"\r\n' if elsewhere else ""
        return f'@echo off\r\ncd /d "{ROOT}"\r\n{saves}start "" /b "{python}" -m world_base.service run\r\n'
    saves = f'Environment="LORE_SAVES={SAVES}"\n' if elsewhere else ""
    return (f"[Unit]\nDescription=A server of lore\nAfter=network-online.target\n\n[Service]\nWorkingDirectory={ROOT}\n{saves}ExecStart={python} -m world_base.service run\n"
            "Restart=on-failure\n\n[Install]\nWantedBy=default.target\n")


def install(flags: list[str]) -> None:
    where = SAVES / FILE
    try:
        said = from_flags(flags)
        before = from_flags([str(each) for each in json.loads(KEPT.read_text(encoding="utf-8"))]) if KEPT.exists() and not flags else {}  # as it was installed last
        change(where, before | said)
    except ValueError as why:
        sys.exit(f"[lore] Nothing is installed: {why}")
    if KEPT.exists():
        KEPT.replace(KEPT.with_name("service.json.old"))
    starter = _starter()
    starter.parent.mkdir(parents=True, exist_ok=True)
    starter.write_bytes(script(_python()).encode())
    if not WINDOWS:
        subprocess.run(["systemctl", "--user", "enable", NAME], check=False)
    print(f"[lore] It begins whenever you sign in, from {starter}\n    Now: python -m world_base.service start\n    Its settings are in {where}. Not as usual are:")
    now, wrong = read(where)
    for name, value in made_of(now).said().items():
        print(f"        {name} = {'(kept to itself)' if name == 'password' else shown(value)}")
    if wrong:
        print("    It can't start like that:\n        " + "\n        ".join(wrong))


def with_versions(words: list[str]) -> None:
    """Set up the launcher, with this copy as its first version. From here on it is the launcher that everything is asked of."""
    asked = argparse.ArgumentParser(prog="python -m world_base.service install --versions", description="All other flags go into server.properties of that home.")
    asked.add_argument("--home", type=Path, metavar="FOLDER", help="where the versions and the world are to be")
    asked.add_argument("--called", default="", metavar="NAME", help="for a fork, so that it can stand beside lore. It needs a --port of its own as well")
    asked.add_argument("--as", dest="name", default="", metavar="NAME", help="what this version is called, if not like the release")
    options, flags = asked.parse_known_args(words)
    try:
        said = from_flags(flags)  # better now than after everything is built
    except ValueError as why:
        sys.exit(f"[lore] Nothing is set up: {why}")
    source = ROOT
    if not (ROOT / "version.json").exists():
        done = subprocess.run([sys.executable, str(ROOT / "installer" / "build.py"), "--folder", *(["--as", options.name] if options.name else [])], check=False)
        if done.returncode:
            sys.exit("[lore] Nothing is set up")
        source = ROOT / "build" / f"lore-{options.name or called()}"
    from launcher.__main__ import usual
    from launcher.installed import set_up
    from launcher.keeper import kept
    from launcher.versions import Home, No
    home = Home(options.home or usual())
    try:
        print(set_up(home, source, options.called, kept(home)))
        if said or not (home.saves / FILE).exists():
            change(home.saves / FILE, said)
    except (No, OSError, ValueError) as why:
        sys.exit(f"[lore] {why}")
    print(f"    Its settings are in {home.saves / FILE}")


def remove() -> None:
    if not WINDOWS:
        subprocess.run(["systemctl", "--user", "disable", NAME], check=False)
    _starter().unlink(missing_ok=True)
    print("[lore] It does not begin by itself any more. If it runs now: python -m world_base.service stop")


def _flags() -> list[str]:
    """What has to be said as flags still: nothing. An installation from before there was a file has them in service.json, and they go into the file once."""
    if KEPT.exists():
        old = [str(each) for each in json.loads(KEPT.read_text(encoding="utf-8"))]
        try:
            change(SAVES / FILE, from_flags(old))
        except (ValueError, OSError) as why:  # it goes on as it always did
            print(f"[lore] These flags can't stand in {FILE}, so they stay in {KEPT}: {why}")
            return old
        KEPT.replace(KEPT.with_name("service.json.old"))
        print(f"[lore] The settings are in {SAVES / FILE} now")
    elif not (SAVES / FILE).exists():
        sys.exit("[lore] Nothing is installed. python -m world_base.service says how")
    return []


def settle(name: str, text: str) -> None:
    if _flags():
        sys.exit("[lore] Nothing is changed")
    where = SAVES / FILE
    try:
        change(where, {name: take(name, text)})
    except ValueError as why:
        sys.exit(f"[lore] Nothing is changed: {why}")
    how = "from the next start" if name not in LIVE else "from the next start, or at once with: python -m world_base.service reload"
    print(f"[lore] {name} is {'another one' if name == 'password' else shown(take(name, text)) or 'nothing'} {how}")
    if wrong := read(where)[1]:
        print("[lore] But it can't start like that:\n    " + "\n    ".join(wrong))


def alive(where: Path) -> bool:
    """It writes a file every second as long as its world moves: see `beat` in host.py."""
    beat = where / "alive"
    return beat.exists() and time.time() - beat.stat().st_mtime < 15


def order(line: str) -> None:
    where = running()
    if where is None:
        sys.exit("[lore] It does not run")
    log = where / "server.log"
    seen = log.stat().st_size if log.exists() else 0
    with (where / "orders.txt").open("a", encoding="utf-8") as orders:
        orders.write(line + "\n")
    time.sleep(2.5)  # it looks once a second
    if log.exists():
        with log.open("rb") as said:
            said.seek(seen)
            print(said.read().decode("utf-8", "replace").rstrip())


def start() -> None:
    if running():
        sys.exit("[lore] It runs already")
    flags = _flags()
    tried = subprocess.run([sys.executable, "-m", "world_base.host", "--by-file", *flags, "--check"], cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace", check=False)
    if tried.returncode:  # better here than in a log
        sys.exit(tried.stderr.strip())
    subprocess.Popen([_python(), "-m", "world_base.service", "run"], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     **({"creationflags": _QUIET} if WINDOWS else {"start_new_session": True}))
    for _ in range(40):
        time.sleep(0.5)
        if running():
            print("[lore] It runs")
            return
    sys.exit(f"[lore] It does not come up. {folder(flags) / 'server.log'} may say why")


def run() -> None:
    """Stay with the server, and begin it again if it breaks: at once, then ever more slowly."""
    if running():
        return
    flags = _flags()
    rest = 2.0
    while True:
        began = time.monotonic()
        where = folder(flags)  # each time, since somebody may have changed it
        where.mkdir(parents=True, exist_ok=True)
        log = where / "server.log"
        if log.exists() and log.stat().st_size > 5_000_000:
            log.replace(where / "server.old.log")
        with log.open("ab") as said:
            done = subprocess.run([_python(), "-u", "-m", "world_base.host", "--by-file", *flags], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=said, stderr=said, check=False,
                                  **({"creationflags": _QUIET} if WINDOWS else {}))  # type: ignore[call-overload]
        if done.returncode == 0:  # somebody said stop
            return
        rest = 2.0 if time.monotonic() - began > 600 else min(rest * 2, 300.0)
        time.sleep(rest)


def main() -> None:
    match sys.argv[1:]:
        case ["install", "--versions", *words]:
            with_versions(words)
        case ["install", *flags]:
            install(flags)
        case ["remove"]:
            remove()
        case ["start"]:
            start()
        case ["run"]:
            run()
        case ["set", name, *what]:
            settle(name.lower(), " ".join(what))
        case ["set"]:
            sys.exit(f"[lore] Say it like this: set players 64. All there are stand in {SAVES / FILE}")
        case ["status"]:
            print("[lore] It runs" if running() else "[lore] It does not run")
        case [*words] if words:
            order(" ".join(words))
        case _:
            print(__doc__)


if __name__ == "__main__":
    main()
