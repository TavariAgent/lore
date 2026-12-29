"""Is it still running, and is it still the same one? Numbers of processes are used again, so a number alone says nothing: when it began belongs to it."""

import os
import signal
import subprocess
import sys
from pathlib import Path


if sys.platform == "win32":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _KERNEL = ctypes.WinDLL("kernel32", use_last_error=True)
    _KERNEL.OpenProcess.restype = wintypes.HANDLE
    _KERNEL.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _KERNEL.CloseHandle.argtypes = [wintypes.HANDLE]
    _KERNEL.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _KERNEL.GetProcessTimes.argtypes = [wintypes.HANDLE, *[ctypes.POINTER(wintypes.FILETIME)] * 4]

    def born(pid: int) -> float | None:
        """When it began, or nothing if it runs no more. One that is not ours to look at is none of ours."""
        held = _KERNEL.OpenProcess(0x00100000 | 0x1000, False, pid) if 0 < pid < 1 << 32 else None
        if not held:
            return None
        try:
            times = [wintypes.FILETIME() for _ in range(4)]
            if _KERNEL.WaitForSingleObject(held, 0) != 0x102 or not _KERNEL.GetProcessTimes(held, *map(ctypes.byref, times)):
                return None
            return ((times[0].dwHighDateTime << 32) + times[0].dwLowDateTime) / 1e7 - 11644473600.0  # it counts from 1601
        finally:
            _KERNEL.CloseHandle(held)

    def _grab(number: int) -> None:
        os.lseek(number, 0, os.SEEK_SET)
        msvcrt.locking(number, msvcrt.LK_NBLCK, 1)
else:
    import fcntl

    def born(pid: int) -> float | None:
        """When it began, or nothing if it runs no more."""
        try:
            words = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()
            boot = next(line for line in Path("/proc/stat").read_text(encoding="utf-8").splitlines() if line.startswith("btime"))
        except (OSError, StopIteration):
            return None
        return None if words[0] in "ZX" else int(boot.split()[1]) + int(words[19]) / os.sysconf("SC_CLK_TCK")

    def _grab(number: int) -> None:
        fcntl.flock(number, fcntl.LOCK_EX | fcntl.LOCK_NB)


def lives(pid: int, since: float) -> bool:
    """The one that began then, and not a later one with its number."""
    now = born(pid)
    return now is not None and abs(now - since) < 2


def kill(pid: int, since: float) -> None:
    if lives(pid, since):
        try:
            if sys.platform == "win32":
                os.kill(pid, signal.SIGTERM)  # which asks nothing there, and ends it
            else:
                os.kill(pid, signal.SIGKILL)
        except OSError:
            pass  # it was faster


def end_all(pid: int) -> None:
    """One that we began ourselves, in a group of its own, and all that came out of it."""
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=20, check=False, creationflags=0x08000000)
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass


class Lock:
    """Held by one process at a time, for as long as it lives. However that ends, the system lets go of it."""

    def __init__(self, where: Path) -> None:
        self.where = where
        self._held: int | None = None

    def take(self) -> bool:
        self.where.parent.mkdir(parents=True, exist_ok=True)
        number = os.open(self.where, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _grab(number)
        except OSError:
            os.close(number)
            return False
        self._held = number
        return True

    def drop(self) -> None:
        if self._held is not None:
            os.close(self._held)
            self._held = None

    def held(self) -> bool:
        """By somebody else, right now."""
        if not self.where.exists():
            return False
        mine = Lock(self.where)
        free = mine.take()
        mine.drop()
        return not free
