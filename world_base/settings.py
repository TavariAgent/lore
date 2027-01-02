"""What a server is started with, and the file it can stand in: `server.properties`, beside the worlds.

Each setting is said once, in `Settings`: its flag, its line in the file, what it may be and what it is for. The flag has the same name, and counts for more than the file.
The file is read strictly. A server that starts with half of what was meant is worse than one that says which line is wrong.

    python -m world_base.settings FILE                  what stands in it, and what is wrong with it
    python -m world_base.settings FILE players 64       change a line
    python -m world_base.settings FILE --alone 5000     for a try: on that port, for this computer only, and nobody hears of it
    python -m world_base.settings FILE --flags LIST     take over the flags a server was installed with before there was this file, from its service.json

That is for the launcher, which asks each version for its own settings and knows none itself.
"""

import argparse
import difflib
import io
import json
import os
import re
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Final, cast

from .world.lists import web_name
from .world.net import PER_PLACE, PORT
from .world.text import fair_name

FILE: Final = "server.properties"
_LINE: Final = re.compile(r"([A-Za-z][A-Za-z-]*)\s*=\s*(.*)", re.ASCII)
_YES: Final = {"yes": True, "true": True, "on": True, "no": False, "false": False, "off": False}


def _switch(text: str) -> bool:
    if text.lower() not in _YES:
        raise ValueError("yes or no")
    return _YES[text.lower()]


def _number(least: int, most: int) -> Callable[[str], int]:
    def take(text: str) -> int:
        if not re.fullmatch(r"[0-9]{1,9}", text) or not least <= int(text) <= most:
            raise ValueError(f"a number from {least} to {most}")
        return int(text)
    return take


def _words(text: str) -> str:
    if len(text) > 400 or not text.isprintable():
        raise ValueError("up to 400 letters in one line")
    return text


def _names(text: str) -> tuple[str, ...]:
    names = tuple(each.strip() for each in text.split(",")) if text else ()
    if not all(map(fair_name, names)):
        raise ValueError("names of players, with a comma between them")
    return names


def _address(text: str) -> str:
    if not re.fullmatch(r"[\w.:%-]{0,80}", text, re.ASCII):
        raise ValueError("an address of this machine, like 192.168.0.7, or nothing for all it has")
    return text


def _web(text: str) -> str:
    name = text.lower().removeprefix("https://").removeprefix("wss://").rstrip("/")
    if name and not web_name(f"wss://{name}"):
        raise ValueError("a name like play.example.com")
    return name


def _is[T](usual: T, take: Callable[[str], T], about: str, *, called: str = "", part: str = "", live: bool = False) -> T:
    """A setting: what it is if nobody says, and how to read it. `part` is the heading it begins, `live` that it can change while the server runs."""
    made: T = field(default=usual, metadata={"take": take, "about": about, "called": called, "part": part, "live": live})
    return made


@dataclass(frozen=True, slots=True)
class Settings:
    players: int = _is(32, _number(1, 100_000), "how many fit", called="N", part="Who may come", live=True)
    admin: tuple[str, ...] = _is((), _names, "who may type orders in the game. With a comma between them if there are more", called="NAME")
    password: str = _is("", _words, "asked of everyone. Nothing for none", called="WORDS", live=True)
    per_address: int = _is(PER_PLACE, _number(0, 100_000), "connections from one address at once. 0 for as many as they like, if your VPN shows everyone by the same address", called="N", live=True)
    survival: bool = _is(False, _switch, "nothing is given, and nobody says what there is. It is a world of its own, beside the other one", part="What kind of world")
    peaceful: bool = _is(False, _switch, "players cannot hurt each other. Without it they can, but not within 100 m of home")
    homes: bool = _is(True, _switch, "everybody gets a square kilometre near a start, with a house on it, that nobody else can change")
    valley: bool = _is(False, _switch, "everybody begins at one place, by a lake in a valley closed in by mountains, and not at one of six. It is a world of its own, beside the others")
    public: str = _is("", _words, "be on the list of servers, by this name. Everyone who looks at it sees the address", called="NAME", part="How it is found")
    about: str = _is("", _words, "a line about it, for that list", called="WORDS", live=True)
    web: str = _is("", _web, "the name by which a tunnel brings people here, like play.example.com. Then this server listens to this machine alone, and looks at no address on its list", called="NAME")
    site: bool = _is(True, _switch, "show browsers the game, and the page about it")
    list: bool = _is(False, _switch, "keep a list of servers for others")
    inside: bool = _is(False, _switch, "and take addresses on it that only work inside this network or VPN")
    port: int = _is(PORT, _number(0, 65535), "where it listens", called="N", part="Where it listens")
    bind: str = _is("", _address, "the address to listen on. Nothing for all of this machine's", called="ADDRESS")
    pia: bool = _is(False, _switch, "behind Private Internet Access: find out the port it lets through, and follow it")
    signpost: str = _is("", _words, "write the address into this file whenever it changes: a servers.txt, say", called="FILE")
    moved: str = _is("", _words, "and run this command then, with the address in LORE_ADDRESS", called="COMMAND")
    warp: bool = _is(False, _switch, "move fluids with NVIDIA Warp, on the graphics card if there is one", part="How it works")

    def said(self) -> dict[str, Any]:
        """Only what is not as it would be anyway."""
        return {name: value for name, value in all_of(self).items() if value != all_of(USUAL)[name]}


USUAL: Final = Settings()


def folder_of(survival: bool, valley: bool) -> str:
    """Where beside the worlds of our own this one is kept."""
    return "hosted" + "-survival" * survival + "-valley" * valley


FOLDERS: Final = tuple(folder_of(survival, valley) for survival in (True, False) for valley in (False, True))
_ABOUT: Final[dict[str, Mapping[str, Any]]] = {each.name.replace("_", "-"): each.metadata for each in fields(Settings)}
LIVE: Final = tuple(name for name, about in _ABOUT.items() if about["live"])


def all_of(what: Settings) -> dict[str, Any]:
    return {name: getattr(what, name.replace("-", "_")) for name in _ABOUT}


def made_of(said: Mapping[str, Any]) -> Settings:
    return Settings(**{name.replace("-", "_"): value for name, value in said.items()})


def take(name: str, text: str) -> Any:
    """What these words mean for that setting. Raises `ValueError` with what is wrong."""
    if name not in _ABOUT:
        near = difflib.get_close_matches(name, _ABOUT, 1)
        raise ValueError(f"there is no setting called {name[:40]}" + (f". Is it {near[0]}?" if near else ""))
    try:
        return _ABOUT[name]["take"](text)
    except ValueError as why:
        seen = "" if name == "password" else f", and not {text[:60]!r}" if text else ", and there is nothing"
        raise ValueError(f"{name} wants {why}{seen}") from None


def shown(value: Any) -> str:
    return ("yes" if value else "no") if isinstance(value, bool) else ", ".join(cast("tuple[str, ...]", value)) if isinstance(value, tuple) else str(value)


def clash(what: Settings) -> list[str]:
    """What is right by itself, and not together."""
    wrong: list[str] = []
    if what.pia and what.bind:
        wrong.append("pia listens where PIA says, so leave out bind")
    if what.pia and what.web:
        wrong.append("web and pia are two ways to be found. Choose one")
    return wrong


# As flags

def add_flags(asked: argparse.ArgumentParser) -> None:
    """One for each. What nobody gives is None, so that one can tell."""
    def taker(name: str) -> Callable[[str], Any]:
        def taken(text: str) -> Any:
            try:
                return take(name, text)
            except ValueError as why:
                raise argparse.ArgumentTypeError(str(why)) from None
        return taken

    for name, about in _ABOUT.items():
        words = about["about"].replace("%", "%%")
        if about["take"] is _switch:
            asked.add_argument(f"--{name}", action=argparse.BooleanOptionalAction, default=None, help=words)
        else:
            asked.add_argument(f"--{name}", action="append" if name == "admin" else "store", type=taker(name), default=None, metavar=about["called"], help=words)


def given(options: argparse.Namespace) -> dict[str, Any]:
    found = {name: getattr(options, name.replace("-", "_")) for name in _ABOUT}
    if found["admin"] is not None:
        found["admin"] = tuple(each for names in found["admin"] for each in names)
    return {name: value for name, value in found.items() if value is not None}


class _Raises(argparse.ArgumentParser):
    def error(self, message: str) -> Any:
        raise ValueError(message)


def from_flags(flags: list[str]) -> dict[str, Any]:
    """What these flags say. Raises `ValueError` if there is one that can't stand in the file."""
    asked = _Raises(add_help=False)
    add_flags(asked)
    return given(asked.parse_args(flags))


# As a file

def read(where: Path) -> tuple[dict[str, Any], list[str]]:
    """What stands in there, and what is wrong with it. Raises nothing but `FileNotFoundError`."""
    try:
        lines = _lines(where)
    except FileNotFoundError:
        raise
    except (OSError, ValueError) as why:
        return {}, [str(why)]
    said: dict[str, Any] = {}
    seen: dict[str, int] = {}
    wrong: list[str] = []
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = _LINE.fullmatch(line)
        if parts is None:
            wrong.append(f"line {number}: this is neither name = value nor a remark that begins with #")
            continue
        name = parts[1].lower()
        if name in seen:
            wrong.append(f"line {number}: {name} is there already, in line {seen[name]}")
            continue
        seen[name] = number
        try:
            said[name] = take(name, parts[2])
        except ValueError as why:
            wrong.append(f"line {number}: {why}")
    return said, wrong or clash(made_of(said))


def _lines(where: Path) -> list[str]:
    try:
        return where.read_bytes().decode("utf-8-sig").replace("\r\n", "\n").split("\n")  # Notepad may put a mark in front
    except UnicodeDecodeError:
        raise ValueError("it is not written in UTF-8. Save it again as that") from None


def fresh(what: Settings) -> list[str]:
    """A whole file, with what each is for."""
    lines = ["# The settings of this server. A change counts from the next start.",
             f"# With the order reload these count at once: {', '.join(LIVE)}.",
             "# Whoever has this file has the password too."]
    for name, value in all_of(what).items():
        if _ABOUT[name]["part"]:
            lines += ["", "", f"# {_ABOUT[name]['part']}"]
        lines += ["", *_entry(name, value)]
    return [*lines, ""]


def _entry(name: str, value: Any) -> list[str]:
    about = _ABOUT[name]["about"]
    return [f"# {about[0].upper()}{about[1:]}", f"{name} = {shown(value)}".rstrip()]


def change(where: Path, said: Mapping[str, Any]) -> None:
    """Put these into the file and leave all else as it is, remarks too. If there is none yet, make it."""
    for name, value in said.items():
        if take(name, shown(value).strip()) != value:
            raise ValueError(f"{name} can't stand in the file like that: no space at either end")
    if where.exists():
        old = where.read_bytes()
        lines = _lines(where)
        for name, value in said.items():
            at = [number for number, line in enumerate(lines) if (parts := _LINE.fullmatch(line.strip())) and parts[1].lower() == name]
            if at:
                lines[at[0]] = _entry(name, value)[1]
                for number in reversed(at[1:]):
                    del lines[number]
            else:
                while lines and not lines[-1].strip():
                    lines.pop()
                lines += ["", *_entry(name, value), ""]
        _write(where, lines, "\r\n" if b"\r\n" in old else "\n")
    else:
        _write(where, fresh(made_of(said)), os.linesep)


def _write(where: Path, lines: Iterable[str], end: str) -> None:
    """Whole, or not at all. Nobody else on this computer may read it, where that can be said so simply."""
    where.parent.mkdir(parents=True, exist_ok=True)
    half = where.with_name(where.name + ".new")
    half.unlink(missing_ok=True)
    with os.fdopen(os.open(half, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600), "wb") as file:
        file.write(end.join(lines).encode())
    half.replace(where)


# By itself

def alone(where: Path, port: int) -> None:
    """Whoever adds a setting that makes a server known to others has to turn it off here."""
    change(where, {"port": port, "bind": "127.0.0.1", "public": "", "web": "", "list": False, "inside": False, "pia": False, "signpost": "", "moved": ""})


def main(words: list[str]) -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        match words:
            case [file, "--alone", port]:
                alone(Path(file), take("port", port))
            case [file, "--flags", old]:
                change(Path(file), from_flags([str(each) for each in json.loads(Path(old).read_text(encoding="utf-8"))]))
            case [file, name, *what]:
                change(Path(file), {name.lower(): take(name.lower(), " ".join(what))})
            case [file]:
                try:
                    said, wrong = read(Path(file))
                except FileNotFoundError:
                    said, wrong = {}, []
                usual = all_of(USUAL)
                for name, value in (usual | said).items():
                    print(f"{'*' if value != usual[name] else ' '} {name} = {'(kept to itself)' if name == 'password' and value else shown(value)}")
                if wrong:
                    print("It can't start like that:\n    " + "\n    ".join(wrong))
            case _:
                print(__doc__)
    except (OSError, ValueError) as why:
        print(f"Nothing is changed: {why}")
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
