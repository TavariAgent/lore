"""Which release this is. The web pages and whoever looks after a server ask for it. Whether two can play together is another question: see `VERSION` in net.py."""

import json
import re
from pathlib import Path
from typing import Final

RELEASE: Final = "0.3.5"  # as in pyproject.toml. A test holds the two together
ROOT: Final = Path(__file__).parents[1]
CONTRACT: Final = 1  # what a launcher may count on. It is in documents/how-it-is-built.md, and goes up only when an older launcher could no longer run us


def called(root: Path = ROOT) -> str:
    """The release, or the name under which this copy is kept beside others: that stands in its `version.json`."""
    try:
        name = json.loads((root / "version.json").read_text(encoding="utf-8"))["name"]
    except (OSError, ValueError, KeyError, TypeError):
        return RELEASE
    return name if isinstance(name, str) and re.fullmatch(r"[\w.+-]{1,40}", name, re.ASCII) else RELEASE


def page_of(name: str) -> str:
    """Where on GitHub its installer is, after `releases/`. A copy with a name of its own has none there, so that leads to the latest."""
    return f"tag/v{name}" if re.fullmatch(r"\d+(\.\d+)+", name, re.ASCII) else "latest"
