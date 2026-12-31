"""What the crowd test asks of Windows itself: memory, and who goes first. Elsewhere it knows nothing and changes nothing."""

import ctypes
import sys
from typing import Final

WINDOWS: Final = sys.platform == "win32"
BELOW_NORMAL: Final = 0x4000


class _Memory(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("load", ctypes.c_uint32), *((name, ctypes.c_uint64) for name in (
        "total", "free", "page_total", "page_free", "virtual_total", "virtual_free", "extended"))]


class _Counters(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32), *((name, ctypes.c_size_t) for name in (
        "peak", "working", "peak_paged", "paged", "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile"))]


def _kernel():
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    return kernel


def free_mb() -> int:
    """Memory nobody uses."""
    if not WINDOWS:
        return 1 << 20
    found = _Memory(size=ctypes.sizeof(_Memory))
    _kernel().GlobalMemoryStatusEx(ctypes.byref(found))
    return found.free >> 20


def mine_mb() -> int:
    """What this process has asked for, whether or not Windows has put some of it on the disk."""
    if not WINDOWS:
        return 0
    kernel, found = _kernel(), _Counters(size=ctypes.sizeof(_Counters))
    kernel.K32GetProcessMemoryInfo(ctypes.c_void_p(kernel.GetCurrentProcess()), ctypes.byref(found), found.size)
    return found.pagefile >> 20


def keep_to(cores: range, politely: bool) -> None:
    """Run on these logical processors alone, and `politely` let everyone else on this machine go first."""
    if not WINDOWS:
        return
    kernel = _kernel()
    me = ctypes.c_void_p(kernel.GetCurrentProcess())
    kernel.SetProcessAffinityMask(me, ctypes.c_size_t(sum(1 << core for core in cores)))
    if politely:
        kernel.SetPriorityClass(me, BELOW_NORMAL)
