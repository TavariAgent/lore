"""A server that begins with the computer, and has no window.

    python -m world_base.service install --survival --public "The Long Night" --web play.example.com --list --admin Joe
    python -m world_base.service start          now, without waiting for the next time you sign in
    python -m world_base.service status
    python -m world_base.service say Back in five minutes          and everything else one can type into a server's window: who, kick, ban, stop
    python -m world_base.service remove

It runs as you, and not as the whole computer. If the server breaks, it is begun again, and `server.log` beside the save says what happened. On Windows a small file in your
Startup folder begins it, on Linux a systemd unit of your own. Nothing else is changed, and `remove` takes that away again.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Final

from .world.store import SAVES

ROOT: Final = Path(__file__).parents[1]
KEPT: Final = SAVES / "service.json"  # what the server is begun with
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
    return SAVES / ("hosted-survival" if "--survival" in flags else "hosted")


def script(python: str, windows: bool = WINDOWS) -> str:
    if windows:
        return f'@echo off\r\ncd /d "{ROOT}"\r\nstart "" /b "{python}" -m world_base.service run\r\n'
    return (f"[Unit]\nDescription=A server of lore\nAfter=network-online.target\n\n[Service]\nWorkingDirectory={ROOT}\nExecStart={python} -m world_base.service run\n"
            "Restart=on-failure\n\n[Install]\nWantedBy=default.target\n")


def install(flags: list[str]) -> None:
    KEPT.parent.mkdir(parents=True, exist_ok=True)
    KEPT.write_text(json.dumps(flags, indent=1), encoding="utf-8")
    where = _starter()
    where.parent.mkdir(parents=True, exist_ok=True)
    where.write_bytes(script(_python()).encode())
    if not WINDOWS:
        subprocess.run(["systemctl", "--user", "enable", NAME], check=False)
    print(f"[lore] It begins whenever you sign in, from {where}\n    Now: python -m world_base.service start")


def remove() -> None:
    if not WINDOWS:
        subprocess.run(["systemctl", "--user", "disable", NAME], check=False)
    _starter().unlink(missing_ok=True)
    print("[lore] It does not begin by itself any more. If it runs now: python -m world_base.service stop")


def _flags() -> list[str]:
    if not KEPT.exists():
        sys.exit("[lore] Nothing is installed. python -m world_base.service says how")
    return [str(each) for each in json.loads(KEPT.read_text(encoding="utf-8"))]


def alive(where: Path) -> bool:
    """It touches a file every few seconds as long as it runs."""
    beat = where / "alive"
    return beat.exists() and time.time() - beat.stat().st_mtime < 15


def order(line: str) -> None:
    where = folder(_flags())
    if not alive(where):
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
    if alive(folder(_flags())):
        sys.exit("[lore] It runs already")
    subprocess.Popen([_python(), "-m", "world_base.service", "run"], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     **({"creationflags": _QUIET} if WINDOWS else {"start_new_session": True}))
    for _ in range(40):
        time.sleep(0.5)
        if alive(folder(_flags())):
            print("[lore] It runs")
            return
    sys.exit(f"[lore] It does not come up. {folder(_flags()) / 'server.log'} may say why")


def run() -> None:
    """Stay with the server, and begin it again if it breaks: at once, then ever more slowly."""
    flags = _flags()
    where = folder(flags)
    where.mkdir(parents=True, exist_ok=True)
    if alive(where):
        return
    rest = 2.0
    while True:
        began = time.monotonic()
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
        case ["install", *flags]:
            install(flags)
        case ["remove"]:
            remove()
        case ["start"]:
            start()
        case ["run"]:
            run()
        case ["status"]:
            print("[lore] It runs" if alive(folder(_flags())) else "[lore] It does not run")
        case [*words] if words:
            order(" ".join(words))
        case _:
            print(__doc__)


if __name__ == "__main__":
    main()
