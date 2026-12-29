"""Make the installer for Windows: python installer/build.py

What comes out is `build/lore-<version>-setup.exe`, with the game, a Python of its own without the GIL, and every package it needs. Nobody needs Python, a venv or an
administrator for it. If `world_assets/hoakit.bin` is there it goes in, too. That file is not in the repository, and must not be.

It wants pip, git and NSIS (https://nsis.sourceforge.io, or `apt install nsis`). It runs on Windows and on Linux alike, since everything in there is only fetched and packed.
Downloads are kept in `build/`, so the second time is quick.

    python installer/build.py --folder              the same as a folder, `build/lore-<version>`, for a server that keeps several versions: see launcher/
    python installer/build.py --folder --as mine    under a name of its own. With changes that are not committed it needs one

That wants no NSIS, and is for the kind of computer it is made on. On Linux it has a venv of this Python instead of one from python.org.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from pathlib import Path
from typing import Final

HERE: Final = Path(__file__).resolve().parent
ROOT: Final = HERE.parent
OUT: Final = ROOT / "build"
PYTHON: Final = "3.14.11"  # after another one, put its hash here as well. The first run says what it is
HASH: Final = "8599c29996ad5ead0a3b779bcb15fc9ec9957b645ee019a9b60f37ca77d18162"
WHERE: Final = f"https://api.nuget.org/v3-flatcontainer/python-freethreaded/{PYTHON}/python-freethreaded.{PYTHON}.nupkg"  # the Python that python.org makes, as a zip
ABOUT: Final = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
# What a game has no use for. It is two thirds of it.
UNUSED: Final = ("Lib/test", "Lib/idlelib", "Lib/tkinter", "Lib/turtledemo", "Lib/ensurepip", "Lib/lib2to3", "Lib/pydoc_data", "Lib/site-packages", "include", "libs", "tcl", "Scripts")
UNUSED_DLLS: Final = ("_ctypes_test", "_tkinter", "xxlimited", "_test", "winsound", "libtommath", "tcl", "tk", "python.cat")
GAME: Final = ("world_base/", "world_assets/", "engine_tools/", "site/", "documents/", "servers.txt", "LICENSE", "README.md", "CHANGES.md")


def fetch_python() -> Path:
    kept = OUT / f"python-{PYTHON}t.zip"
    if not kept.exists():
        print(f"Fetching Python {PYTHON} ...")
        with urllib.request.urlopen(WHERE, timeout=120) as answer:
            kept.write_bytes(answer.read())
    found = hashlib.sha256(kept.read_bytes()).hexdigest()
    if found != HASH:
        kept.unlink()
        sys.exit(f"That is not the Python we know. Its hash is {found}")
    return kept


def put_python(there: Path) -> None:
    with zipfile.ZipFile(fetch_python()) as packed:
        for each in packed.infolist():
            name = each.filename.removeprefix("tools/")
            if name == each.filename or each.is_dir() or any(name.startswith(f"{unused}/") for unused in UNUSED) or "/__pycache__/" in name:
                continue
            if name.startswith("DLLs/") and name.removeprefix("DLLs/").startswith(UNUSED_DLLS):
                continue
            goes = there / name
            if not goes.resolve().is_relative_to(there.resolve()):
                sys.exit(f"{name} wants to go somewhere else")
            goes.parent.mkdir(parents=True, exist_ok=True)
            goes.write_bytes(packed.read(each))
    # With this file it looks here and nowhere else: not at another Python on the same computer, nor at its settings.
    (there / "python314t._pth").write_text("Lib\nDLLs\nLib\\site-packages\n..\n", encoding="utf-8")


def put_packages(there: Path) -> None:
    print("Fetching the packages ...")
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-compile", "--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.14",
                    "--implementation", "cp", "--abi", "cp314t", "--abi", "none", "--target", str(there), "--upgrade", *ABOUT["dependencies"]], check=True)
    for folder in [*there.rglob("tests"), there / "bin"]:
        shutil.rmtree(folder, ignore_errors=True)


def put_venv(there: Path) -> None:
    print("Making a venv ...")
    subprocess.run([sys.executable, "-m", "venv", str(there)], check=True)
    subprocess.run([str(there / "bin" / "python"), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-compile", *ABOUT["dependencies"]], check=True)


def put_game(there: Path, new_too: bool = False, wanted: tuple[str, ...] = GAME) -> None:
    also = ["--cached", "--others", "--exclude-standard"] if new_too else []  # files that git does not know yet, but does not ignore either
    listed = subprocess.run(["git", "ls-files", "-z", *also], cwd=ROOT, capture_output=True, check=False).stdout.decode().split("\0")
    names = [name for name in listed if name] or [each.relative_to(ROOT).as_posix() for each in ROOT.rglob("*") if each.is_file()]
    for name in names:
        if name.startswith(wanted) and "/tests/" not in name and "/__pycache__/" not in name and (ROOT / name).exists():
            (there / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, there / name)
    for name in ("play.pyw", "lore.ico"):
        shutil.copyfile(HERE / name, there / name)
    bought = ROOT / "world_assets" / "hoakit.bin"
    if bought.exists():
        shutil.copyfile(bought, there / "world_assets" / "hoakit.bin")
    else:
        print("There is no world_assets/hoakit.bin, so this one has our own sounds only")


def nsis() -> str:
    for each in ("makensis", r"C:\Program Files (x86)\NSIS\makensis.exe", r"C:\Program Files\NSIS\makensis.exe"):
        if found := shutil.which(each):
            return found
    sys.exit("NSIS is missing: https://nsis.sourceforge.io")


def git(*words: str) -> str:
    return subprocess.run(["git", *words], cwd=ROOT, capture_output=True, encoding="utf-8", check=False).stdout.strip()


def named(asked: str, changed: bool) -> str:
    """What a folder is called. Plain numbers are for a release exactly as it was committed: the website links to the installer of that name."""
    name = asked or ABOUT["version"]
    if not re.fullmatch(r"[A-Za-z0-9]([\w.+-]{0,38}[\w+-])?", name, re.ASCII):
        sys.exit("A name is up to 40 letters, digits and . _ + -, like 0.4.0-mine")
    if re.fullmatch(r"[\d.]+", name) and (changed or name != ABOUT["version"]):
        sys.exit("There are changes that are not committed. Commit them, or give it a name: --as 0.4.0-mine" if changed else f"This is {ABOUT['version']}, so it can't be called {name}")
    return name


# Asked of the folder itself, by its own Python. So this is what will run, and not what we believe we put there.
ASKED: Final = """import json
from world_base.release import CONTRACT, RELEASE
from world_base.world.net import VERSION
from world_base.world.store import SAVE
from world_base.world.surface import GENERATOR_VERSION
print(json.dumps({"release": RELEASE, "protocol": VERSION, "land": GENERATOR_VERSION, "save": SAVE, "contract": CONTRACT}))"""


def make_folder(asked: str) -> None:
    changed = bool(git("status", "--porcelain", "--", *GAME, "launcher", "pyproject.toml", "installer"))
    name = named(asked, changed)
    there = OUT / f"lore-{name}"
    if (there / "world_saves").exists():
        sys.exit(f"Somebody has played in {there}. Take its world_saves away first")
    shutil.rmtree(there, ignore_errors=True)
    there.mkdir(parents=True)
    if sys.platform == "win32":
        python = "python/python.exe"
        put_python(there / "python")
        put_packages(there / "python" / "Lib" / "site-packages")
    else:
        python = "python/bin/python"
        put_venv(there / "python")
    put_game(there, new_too=True, wanted=(*GAME, "launcher/"))
    print("Compiling ...")  # now, since nobody writes into it later. By what is in the files and not by their dates, so that a copy is as good
    subprocess.run([str(there / python), "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash", "."], cwd=there, stdout=subprocess.DEVNULL, check=False)
    told = subprocess.run([str(there / python), "-B", "-c", ASKED], cwd=there, stdout=subprocess.PIPE, encoding="utf-8", check=True).stdout
    about = {"name": name, **json.loads(told), "commit": git("rev-parse", "--short", "HEAD"), "changed": changed, "start": [python, "-B", "-u", "-m", "world_base.host", "--by-file"],
             "settings": [python, "-B", "-m", "world_base.settings"]}
    (there / "version.json").write_text(json.dumps(about, indent=1), encoding="utf-8")
    print(f"{there}, {sum(each.stat().st_size for each in there.rglob('*') if each.is_file()) >> 20} MB")


def main() -> None:
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--folder", action="store_true", help="make a folder and no installer")
    asked.add_argument("--as", dest="name", default="", metavar="NAME", help="what the folder is called, if not like the release")
    options = asked.parse_args()
    if options.folder:
        make_folder(options.name)
        return
    if options.name:
        asked.error("--as goes with --folder")
    maker = nsis()
    game, out = OUT / "game", OUT / f"lore-{ABOUT['version']}-setup.exe"
    shutil.rmtree(game, ignore_errors=True)
    game.mkdir(parents=True)
    put_python(game / "python")
    put_packages(game / "python" / "Lib" / "site-packages")
    put_game(game)
    large = sum(each.stat().st_size for each in game.rglob("*") if each.is_file())
    print(f"Packing {large >> 20} MB ...")
    subprocess.run([maker, "-V2", "-INPUTCHARSET", "UTF8", f"-DVERSION={ABOUT['version']}", f"-DGAME={game}", f"-DHERE={HERE}", f"-DOUT={out}", f"-DKILOBYTES={large >> 10}", str(HERE / "lore.nsi")], check=True)
    made = out.read_bytes()
    (OUT / "SHA256SUMS.txt").write_text(f"{hashlib.sha256(made).hexdigest()}  {out.name}\n", encoding="utf-8")
    print(f"{out}, {len(made) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
