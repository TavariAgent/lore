"""Turns what the two sides say into bytes, and back.

Only what is on the list can be made from bytes: whole numbers, text, rows of them, and the handful of
classes named by `carry`. A stranger's bytes can therefore be nonsense, but never anything more than that.
"""

import struct
from collections.abc import Collection, Iterable, Sequence
from dataclasses import fields, is_dataclass
from typing import Any, Final, cast

DEEPEST: Final = 12  # rows within rows
LONGEST: Final = 126  # bytes of one whole number. `Life.found` has a bit for each of a thousand materials
_NONE, _TRUE, _FALSE, _INT, _FLOAT, _TEXT, _ROW, _LIST, _MADE, _BYTES = range(10)
_SMALL: Final = 64  # from here on the byte is itself a number, from -32 up
_CARRIED: Final[list[type]] = []
_NUMBER: Final[dict[type, int]] = {}


class Garbled(ValueError):
    """These bytes are not something we would have sent."""


def carry(*kinds: type) -> None:
    """Allow these classes on the wire. Both sides have to name them in the same order."""
    for kind in kinds:
        if kind not in _NUMBER:
            _NUMBER[kind] = len(_CARRIED)
            _CARRIED.append(kind)


def _parts(kind: type[Any]) -> tuple[str, ...]:
    named: tuple[str, ...] | None = getattr(kind, "_fields", None)
    return named if named is not None else tuple(each.name for each in fields(kind))


def _count(out: bytearray, number: int) -> None:
    while number > 127:
        out.append(number & 127 | 128)
        number >>= 7
    out.append(number)


def _write(out: bytearray, what: Any) -> None:
    kind = type(cast("object", what))
    if kind in _NUMBER:
        out.append(_MADE)
        out.append(_NUMBER[kind])
        for name in _parts(kind):
            _write(out, getattr(what, name))
    elif what is None:
        out.append(_NONE)
    elif kind is bool:
        out.append(_TRUE if what else _FALSE)
    elif isinstance(what, int):  # an enum's number is a number
        number = int(what)
        if -32 <= number < 256 - _SMALL - 32:
            out.append(_SMALL + 32 + number)
        else:
            size = number.bit_length() // 8 + 1
            out += bytes((_INT, size)) + number.to_bytes(size, "little", signed=True)
    elif kind is float:
        out.append(_FLOAT)
        out += struct.pack("<d", what)
    elif isinstance(what, str):
        text = what.encode()
        out.append(_TEXT)
        _count(out, len(text))
        out += text
    elif kind is bytes:
        out.append(_BYTES)
        _count(out, len(what))
        out += what
    elif isinstance(what, tuple | list):
        out.append(_ROW if isinstance(what, tuple) else _LIST)
        row = cast("Sequence[Any]", what)
        _count(out, len(row))
        for each in row:
            _write(out, each)
    else:
        raise TypeError(f"{kind.__name__} does not travel")


type Known = dict[int, tuple[object, bytes]]


def pack(what: object, known: Known | None = None) -> bytes:
    """With `known`, what stands in several messages is only turned into bytes once: the bytes are kept there by where it is in memory, and it beside them, so that
    nothing else can come to be in that place. The bytes are the same either way. Nothing in it may change for as long as `known` is used."""
    out = bytearray()
    if known is None or type(what) not in _NUMBER:
        _write(out, what)
        return bytes(out)
    out += bytes((_MADE, _NUMBER[type(what)]))
    for name in _parts(type(what)):
        part = getattr(what, name)
        if type(part) is tuple:
            row = cast("tuple[object, ...]", part)
            out.append(_ROW)
            _count(out, len(row))
            for each in row:
                _again(out, each, known)
        else:
            _again(out, part, known)
    return bytes(out)


def prepare(things: Iterable[object], known: Known) -> None:
    """Turn these into bytes now, so that nobody has to wait for it later."""
    for each in things:
        _again(bytearray(), each, known)


def _again(out: bytearray, what: object, known: Known) -> None:
    if type(what) not in _NUMBER:
        _write(out, what)
        return
    kept = known.get(id(what))
    if kept is None:
        mine = bytearray()
        _write(mine, what)
        kept = known[id(what)] = what, bytes(mine)
    out += kept[1]


class _Reader:
    def __init__(self, data: bytes, allowed: Collection[type] | None) -> None:
        self._data, self._at, self._allowed = data, 0, allowed

    def take(self, size: int) -> bytes:
        if size < 0 or self._at + size > len(self._data):
            raise Garbled("it stops too soon")
        self._at += size
        return self._data[self._at - size : self._at]

    def count(self) -> int:
        number = shift = 0
        while True:
            byte = self.take(1)[0]
            number |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return number
            if shift > 28:
                raise Garbled("a count too large")

    def done(self) -> bool:
        return self._at == len(self._data)

    def read(self, deep: int = 0) -> Any:
        if deep > DEEPEST:
            raise Garbled("rows within rows within rows")
        tag = self.take(1)[0]
        if tag >= _SMALL:
            return tag - _SMALL - 32
        match tag:
            case 0:
                return None
            case 1 | 2:
                return tag == _TRUE
            case 3:
                size = self.take(1)[0]
                if not 0 < size <= LONGEST:
                    raise Garbled("a number too large")
                return int.from_bytes(self.take(size), "little", signed=True)
            case 4:
                return struct.unpack("<d", self.take(8))[0]
            case 5:
                try:
                    return self.take(self.count()).decode()
                except UnicodeDecodeError as why:
                    raise Garbled("not text") from why
            case 6 | 7:
                many = self.count()
                if many > len(self._data) - self._at:  # each is a byte at least
                    raise Garbled("a row longer than all there is")
                rows = [self.read(deep + 1) for _ in range(many)]
                return tuple(rows) if tag == _ROW else rows
            case 8:
                number = self.take(1)[0]
                if number >= len(_CARRIED):
                    raise Garbled("no such thing")
                kind = _CARRIED[number]
                if self._allowed is not None and kind not in self._allowed:
                    raise Garbled(f"not yours to send: {kind.__name__}")
                return kind(*[self.read(deep + 1) for _ in _parts(kind)])
            case 9:
                return self.take(self.count())
            case _:
                raise Garbled("no such thing")


def unpack(data: bytes, allowed: Collection[type] | None = None) -> Any:
    """What these bytes say. With `allowed`, only those classes may be in it."""
    reader = _Reader(data, allowed)
    what = reader.read()
    if not reader.done():
        raise Garbled("more than one thing")
    return what


def travels(kind: type) -> bool:
    return kind in _NUMBER and (hasattr(kind, "_fields") or is_dataclass(kind))
