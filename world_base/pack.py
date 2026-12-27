"""python -m world_base.pack [folder] : pack what the game uses of the HoaKit zips into one file.

The folder is where the zips are, Downloads if you do not say. They are only read.
"""

import io
import sys
import zipfile
from pathlib import Path

from PIL import Image

from .view.kit import BIN, ICONS, SHEETS, SOUNDS, TILES, packed_as


def wanted() -> dict[str, list[str]]:
    """Files to take, by pack, without the folder that each pack has around everything."""
    sources = [f"{s}.wav" for group in SOUNDS.values() for s in group]
    sources += [f"{s}{end}" for s in SHEETS.values() for end in (".png", ".json")]
    sources += [f"{s}.png" for s in ICONS.values()]
    sources += [f"{s}.png" for pair in TILES.values() for s in pair]
    by_pack: dict[str, list[str]] = {}
    for source in sorted(set(sources)):
        pack, path = source.split(":")
        by_pack.setdefault(pack, []).append(path)
    return by_pack


def _lighter(picture: bytes) -> bytes:
    """Heights come four times as fine as the colours they are used with."""
    out = io.BytesIO()
    Image.open(io.BytesIO(picture)).convert("L").resize((512, 512), Image.Resampling.BOX).save(out, "PNG")
    return out.getvalue()


def pack(folder: Path, where: Path = BIN) -> int:
    """Returns how many files went in. Says what is missing instead of leaving it out quietly."""
    taken: dict[str, bytes] = {}
    for name, paths in wanted().items():
        found = sorted(folder.glob(f"HoaKit_{name}*.zip"))
        if not found:
            raise FileNotFoundError(f"no HoaKit_{name} zip in {folder}")
        with zipfile.ZipFile(found[-1]) as bought:
            inside = {each.split("/", 1)[-1]: each for each in bought.namelist()}
            missing = [path for path in paths if path not in inside]
            if missing:
                raise FileNotFoundError(f"HoaKit_{name} has no {', '.join(missing)}")
            for path in paths:
                data = bought.read(inside[path])
                taken[packed_as(f"{name}:{path}")] = _lighter(data) if path.endswith("_height_1024.png") else data
    where.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(where, "w", zipfile.ZIP_DEFLATED) as out:
        for name, data in taken.items():
            out.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED)
    return len(taken)


if __name__ == "__main__":
    here = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Downloads"
    print(f"packed {pack(here)} files from {here} into {BIN}")
