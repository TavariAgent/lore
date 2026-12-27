"""The port that Private Internet Access lets through, for whoever hosts behind it.

PIA gives one port on its own address to whoever asks for one, in most places outside the United States, and it may be another each time one connects. So a host
cannot simply write its address down. This asks PIA's own program (`piactl`, which comes with it) what it is now. It changes nothing about PIA.
"""

import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Final, NamedTuple

_WHERE: Final = (r"C:\Program Files\Private Internet Access\piactl.exe", "/opt/piavpn/bin/piactl", "/usr/local/bin/piactl")
HELP: Final = """PIA gives no port yet. In its settings under Network switch on Port Forwarding, choose a place outside the United States, and connect again.
    Or type:  piactl set requestportforward true"""


class Way(NamedTuple):
    """How it stands."""

    address: str  # by which the world sees us, or nothing while there is no way in
    port: int
    why: str = ""  # there is none


def _program() -> str | None:
    return shutil.which("piactl") or next((each for each in _WHERE if Path(each).exists()), None)


def ask(what: str) -> str:
    """One question to piactl, or nothing if there is nobody to ask."""
    program = _program()
    if program is None:
        return ""
    quiet = {"creationflags": 0x08000000} if sys.platform == "win32" else {}  # no window for a moment
    try:
        done = subprocess.run([program, "get", what], capture_output=True, text=True, timeout=5, check=False, **quiet)  # type: ignore[call-overload]
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return str(done.stdout).strip()


def way(asked: Callable[[str], str] = ask) -> Way:
    state = asked("connectionstate")
    if not state:
        return Way("", 0, "piactl does not answer. Is PIA installed, and running?")
    if state != "Connected":
        return Way("", 0, f"PIA is not connected ({state})")
    port, address = asked("portforward"), asked("vpnip")
    if not port.isdecimal() or not 0 < int(port) < 65536:
        return Way("", 0, f"{HELP}\n    It says: {port or 'nothing'}")
    if address.count(".") != 3:
        return Way("", 0, "PIA does not say its address yet")
    return Way(address, int(port))
