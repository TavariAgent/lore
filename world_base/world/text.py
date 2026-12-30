"""The door for words. Whatever somebody else wrote comes through here before it is shown, kept or logged.

A name says who one is, so what doesn't fit is refused, and they are told why. Chat and titles are only read: there, what can't be seen is taken out, and every language may be spoken.
"""

import ipaddress
import re
import unicodedata
from typing import Final

NAME_MOST: Final = 20
NAMES: Final = f"A name is 2 to {NAME_MOST} letters and numbers, all of one alphabet. Between them may be a space, _ - or '"
_NAME: Final = re.compile(rf"[\w '-]{{2,{NAME_MOST}}}")  # \w is every letter and number of every alphabet, and _
_NEW: Final = re.compile(r"(?!.*  ).*[^\W_].*")  # no two spaces together, which look like one, and something one can call


def fair_name(name: object) -> bool:
    return (isinstance(name, str) and _NAME.fullmatch(name) is not None and name == name.strip()
            and unicodedata.normalize("NFKC", name) == name and len({unicodedata.name(letter, "?").split()[0] for letter in name if letter.isalpha()}) <= 1)  # no letters that only look like others


def new_name(name: str) -> bool:
    """For a name nobody has had yet. Whoever has one from before keeps it."""
    return fair_name(name) and _NEW.fullmatch(name) is not None


def words(what: object, most: int) -> str:
    """The same with nothing hidden in it: no line ends, no orders to a terminal, nothing that turns the direction round."""
    return "".join(letter for letter in what if letter.isprintable()).strip()[:most] if isinstance(what, str) else ""


def ip_of(what: str) -> str:
    """An address of the internet, written the one usual way. Nothing if it is none."""
    try:
        return str(ipaddress.ip_address(what)) if "%" not in what else ""  # after a % anything at all could stand
    except ValueError:
        return ""


def lines_of(place: str) -> tuple[str, ...]:
    """Whose line an address is on. With IPv4 that is the address. With IPv6 one line has 2 ** 64 of them and changes them at will, and some have thousands of such blocks:
    so it is the block of 64 bits, and then the one of 48 it lies in. Inside a home every machine is its own."""
    try:
        at = ipaddress.ip_address(place)
    except ValueError:
        return (place,)
    if isinstance(at, ipaddress.IPv4Address):
        return (place,)
    if at.ipv4_mapped:
        return (str(at.ipv4_mapped),)
    return tuple(str(ipaddress.ip_network((int(at), bits), strict=False)) for bits in (64, 48)) if at.is_global else (place,)
