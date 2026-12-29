"""The launcher in a place of its own, with a Python of its own, so that no version it keeps and no folder one works in can take it away.

What there is outside of its home: a file that begins it when one signs in, and an entry in the Start menu. Both have the name it is called by, `lore-server` if nobody says, so that a fork can stand beside it.
The first of them is written only when a server has come up here. Until then the computer begins whatever it began before.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

from .versions import WINDOWS, Home, No, fair, move, read

NAME: Final = "lore-server"
HERE: Final = Path(__file__).resolve().parent
_QUIET: Final = 0x08000000 if WINDOWS else 0
_SHORTCUT: Final = "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:L_AT); $l.TargetPath = $env:L_TO; $l.WorkingDirectory = $env:L_IN; $l.IconLocation = $env:L_ICON; $l.Save()"


def called(home: Home) -> str:
    return str(home.record().get("called") or "")


def starter(name: str) -> Path:
    if WINDOWS:
        return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup" / f"{name}.cmd"
    return Path.home() / ".config/systemd/user" / f"{name}.service"


def entry(name: str) -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs" / f"{name.replace('-', ' ')}.lnk"


def script(home: Home, windows: bool = WINDOWS) -> str:
    """What begins the keeper."""
    if windows:
        root = str(home.root).replace("%", "%%")
        return f'@echo off\r\nchcp 65001 >nul\r\ncd /d "{root}"\r\nstart "" /b "{root}\\launcher\\python\\pythonw.exe" -m launcher --home "{root}" keep\r\n'
    return (f'[Unit]\nDescription=Servers of lore\nAfter=network-online.target\n\n[Service]\nEnvironment="PYTHONPATH={home.root}/launcher"\nExecStart="{sys.executable}" -m launcher --home "{home.root}" keep\n'
            "Restart=on-failure\nKillMode=process\n\n[Install]\nWantedBy=default.target\n")  # it alone is begun again. The server it kept goes on


def ours(home: Home, file: Path) -> bool:
    root = str(home.root)
    return file.exists() and any(f'"{each}"' in file.read_text(encoding="utf-8", errors="replace") for each in (root, root.replace("%", "%%")))


def begin_with_computer(home: Home) -> bool:
    """True if it did not before. What was there under that name is kept in the home."""
    name = called(home)
    if not name:  # nobody has set it up. It is only a folder
        return False
    file = starter(name)
    if ours(home, file):
        return False
    if file.exists():
        shutil.copyfile(file, home.root / f"startup.before{file.suffix}")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(script(home).encode())
    if not WINDOWS:
        subprocess.run(["systemctl", "--user", "enable", name], check=False)
    return True


def put_launcher(home: Home, source: Path) -> None:
    """This launcher, with the Python of that version, in the place of the one that is there."""
    goes, half, old = home.root / "launcher", home.root / ".launcher.new", home.root / ".launcher.old"
    for each in (half, old):
        if each.exists():
            shutil.rmtree(each)
    half.mkdir(parents=True)
    shutil.copytree(HERE, half / "launcher", ignore=shutil.ignore_patterns("__pycache__"))
    if WINDOWS:
        shutil.copytree(source / "python", half / "python", ignore=shutil.ignore_patterns("site-packages", "__pycache__"))
    if (source / "lore.ico").exists():
        shutil.copyfile(source / "lore.ico", half / "lore.ico")
    try:
        if goes.exists():
            move(goes, old, 5)
        move(half, goes, 5)
    except OSError as why:
        if old.exists() and not goes.exists():
            old.rename(goes)
        raise No(f"The launcher in {goes} is in use, so it stays as it was: {why}") from None
    shutil.rmtree(old, ignore_errors=True)


def put_commands(home: Home, name: str) -> Path:
    if WINDOWS:
        file = home.root / f"{name}.cmd"
        file.write_bytes(b'@echo off\r\n"%~dp0launcher\\python\\python.exe" -m launcher --home "%~dp0." %*\r\nif errorlevel 1 if "%~1"=="" pause\r\n')
    else:
        file = home.root / name
        file.write_text(f'#!/bin/sh\nhere=$(dirname "$(readlink -f "$0")")\nPYTHONPATH="$here/launcher" exec "{sys.executable}" -m launcher --home "$here" "$@"\n', encoding="utf-8")
        file.chmod(0o755)
    return file


def set_up(home: Home, source: Path, name: str, held: bool) -> str:
    """Make a home, or put another launcher in one. The server may go on meanwhile, only the keeper may not."""
    name = fair(name or called(home) or NAME)
    version = read(source.resolve())
    if held:
        raise No("There is a keeper, and it is this launcher that it runs from. Say leave first. The server goes on without it, and start takes it over again")
    if Path(sys.executable).is_relative_to(home.root / "launcher"):
        raise No(f"This is the very launcher that would be replaced. Go to {source} and say it there: python -m launcher --home {home.root} setup .")
    before = called(home)
    if before and before != name:
        raise No(f"It is called {before} already. Say remove first")
    home.root.mkdir(parents=True, exist_ok=True)
    put_launcher(home, source.resolve())
    home.note(called=name)
    command = put_commands(home, name)
    if (home.kept / version.name).exists():
        said = f"{version.name} is kept already"
    else:
        said = f"{home.add(source).name} is added"
    if WINDOWS:
        entry(name).parent.mkdir(parents=True, exist_ok=True)
        env = os.environ | {"L_AT": str(entry(name)), "L_TO": str(command), "L_IN": str(home.root), "L_ICON": str(home.root / "launcher" / "lore.ico")}
        try:
            made = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _SHORTCUT], env=env, capture_output=True, timeout=60, check=False, creationflags=_QUIET).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            made = False
        said += f". {entry(name).stem} is in the Start menu" if made else ". The Start menu took no entry"
    return f"{said}\n    Its commands are {command}\n    It begins with the computer once a version has come up: {command} use {version.name}"


def remove(home: Home) -> str:
    """Out of the computer. The home stays, and what runs goes on."""
    name = called(home)
    if not name:
        raise No("Nobody has set it up")
    file = starter(name)
    if ours(home, file):
        if not WINDOWS:
            subprocess.run(["systemctl", "--user", "disable", name], check=False)
        file.unlink()
    if WINDOWS:
        entry(name).unlink(missing_ok=True)
    home.note(called=None)
    return f"It does not begin with the computer any more. The world, its key, the copies and the versions are still in {home.root}. Nobody but you deletes those"
