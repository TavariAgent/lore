"""The rivers, from the server: here it would take minutes to find them (world/waters.py)."""

import time
from typing import Final

import js  # type: ignore[import-not-found]


PATIENCE: Final = 60.0  # seconds. They take one to three, and others may be before us
AGAIN: Final = 0.4


def ask(file: str) -> bytes | None:
    """One country of them, or nothing if there is none to be had. After a leap the server may have to look for it first. Nothing can go on without, so that is waited for."""
    until = time.monotonic() + PATIENCE
    while (had := _ask(file)) == b"" and time.monotonic() < until:
        time.sleep(AGAIN)
    return had or None


def _ask(file: str) -> bytes | None:
    """What the server says: the file, no bytes if it is still looking, or nothing. It waits for the answer, in a worker as well as on the page, which allows that for text alone.
    So each byte comes as a letter."""
    asked = js.XMLHttpRequest.new()
    asked.open("GET", f"rivers/{file}", False)
    asked.overrideMimeType("text/plain; charset=x-user-defined")
    try:
        asked.send()
    except Exception:  # no line
        return None
    if asked.status == 202:
        return b""
    return str(asked.responseText).encode("utf-16-le")[::2] if asked.status == 200 else None
