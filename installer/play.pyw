"""What the shortcut starts. There is no window with text behind an installed game, so all that it would say goes into `world_saves/last.log`."""

import ctypes
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "world_saves" / "last.log"


def main() -> None:
    os.chdir(ROOT)
    LOG.parent.mkdir(exist_ok=True)
    sys.stdout = sys.stderr = LOG.open("w", encoding="utf-8", buffering=1)
    try:
        from world_base.view.__main__ import main as play
        play()
    except Exception as why:
        traceback.print_exc()
        ctypes.windll.user32.MessageBoxW(None, f"lore had to stop: {type(why).__name__}: {why}\n\nWhat happened is in\n{LOG}", "lore", 0x10)


if __name__ == "__main__":
    main()
