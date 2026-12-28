"""A line that nobody else can read, and a server that is who it says it is.

A server has a key of its own for good, in `server.key` beside the save, and its public half is its name. When a player joins, both sides also throw away a fresh
key each, and what the line is locked with comes out of all of them together:

    player  one fresh key
    server  its lasting key, and one fresh key
    both    X25519 between the player's and each of the server's, and a hash over that and over everything said so far

From then on every frame goes through ChaCha20-Poly1305, one key each way, numbered from nothing. So whoever listens on the way hears noise, whoever changes a byte ends the
connection, and whoever only *says* that they are some server cannot read a word of what comes next, since they do not have its key. That matters once there are servers of
people nobody knows: a player proves who they are with something made from the server's public key (net.py), so what one server learns opens nothing on another.

The mathematics is not ours. It is the `cryptography` package, which is all of this that has to be beyond doubt.
"""

import hmac
from dataclasses import dataclass, field
from hashlib import blake2b
from typing import Any, Final

# pyright: reportPossiblyUnboundVariable=false
# Without the package these names are missing, and `ready` stops anyone before they are reached.

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    _found = True
except ImportError:  # a world of one's own needs none of it
    _found = False
HERE: Final = _found

LONG: Final = 32  # bytes in a key


class Unsafe(RuntimeError):
    """This line cannot be made safe."""


def ready() -> None:
    if not HERE:
        raise Unsafe("Playing with others needs one more package:  pip install cryptography")


@dataclass(slots=True)
class Lock:
    """One way along a line. Every frame has the next number, so none can be left out, repeated or swapped."""

    cipher: Any
    count: int = 0

    def shut(self, data: bytes) -> bytes:
        self.count += 1
        return bytes(self.cipher.encrypt(self.count.to_bytes(12, "little"), data, None))

    def open(self, data: bytes) -> bytes | None:
        """What was in it, or nothing if this is not what was sent."""
        self.count += 1
        try:
            return bytes(self.cipher.decrypt(self.count.to_bytes(12, "little"), data, None))
        except InvalidTag:
            return None


@dataclass(frozen=True, slots=True)
class Line:
    """What both ends know once they have shaken hands."""

    up: Lock  # from the player to the server
    down: Lock
    binding: bytes  # a hash of the whole handshake, for proofs to stand on


def _line(first: bytes, second: bytes, said: bytes) -> Line:
    root = blake2b(first + second, key=b"lore line", digest_size=64).digest()
    up, down, binding = (blake2b(said, key=root, person=who, digest_size=LONG).digest() for who in (b"up", b"down", b"binding"))
    return Line(Lock(ChaCha20Poly1305(up)), Lock(ChaCha20Poly1305(down)), binding)


def _public(key: Any) -> bytes:
    return bytes(key.public_key().public_bytes_raw())


def _shared(mine: Any, theirs: bytes) -> bytes:
    if type(theirs) is not bytes or len(theirs) != LONG:
        raise Unsafe("that is no key")
    try:
        return bytes(mine.exchange(X25519PublicKey.from_public_bytes(theirs)))
    except ValueError as why:  # one of the few points that give the same whatever is done with them
        raise Unsafe("that is no key") from why


@dataclass(slots=True)
class Ours:
    """The server's side of it."""

    secret: bytes  # the lasting key
    public: bytes = field(init=False)

    def __post_init__(self) -> None:
        ready()
        self.public = _public(X25519PrivateKey.from_private_bytes(self.secret))

    def fresh(self) -> tuple[Any, bytes]:
        key = X25519PrivateKey.generate()
        return key, _public(key)

    def line(self, fresh: Any, theirs: bytes, said: bytes) -> Line:
        return _line(_shared(fresh, theirs), _shared(X25519PrivateKey.from_private_bytes(self.secret), theirs), said)


@dataclass(slots=True)
class Theirs:
    """And the player's."""

    _key: Any = field(init=False)
    public: bytes = field(init=False)

    def __post_init__(self) -> None:
        ready()
        self._key = X25519PrivateKey.generate()
        self.public = _public(self._key)

    def line(self, server: bytes, fresh: bytes, said: bytes) -> Line:
        return _line(_shared(self._key, fresh), _shared(self._key, server), said)


def proof(key: bytes, *parts: bytes) -> str:
    return hmac.new(key, b"|".join(parts), "sha256").hexdigest()
