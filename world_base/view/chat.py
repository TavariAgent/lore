"""What people say to each other, and the line for saying something."""

from dataclasses import dataclass, field
from typing import Final

from ..world.confirm import CHAT_MOST, Said

LASTS: Final = 12.0  # seconds a line stays while nobody is typing
SHOWN: Final = 9

type Ink = tuple[int, int, int, int]


@dataclass(slots=True)
class Chat:
    open: bool = False
    line: str = ""
    log: list[tuple[float, str, bool]] = field(default_factory=list[tuple[float, str, bool]])  # when, what, and if the server said it

    def hear(self, said: Said, now: float) -> None:
        self.note(f"{said.name}: {said.text}" if said.name else said.text, now, server=not said.name)

    def note(self, text: str, now: float, server: bool = True) -> None:
        self.log = [*self.log[-60:], (now, text, server)]

    def type(self, letter: str) -> None:
        if len(self.line) < CHAT_MOST and letter.isprintable():
            self.line += letter

    def take(self) -> str:
        """What was typed. The line closes."""
        said, self.line, self.open = self.line.strip(), "", False
        return said

    def lines(self, now: float, ink: Ink, faint: Ink, gold: Ink) -> tuple[tuple[str, int, Ink], ...]:
        shown = [(text, 15, gold if server else ink) for when, text, server in self.log[-SHOWN:] if self.open or now - when < LASTS]
        return (*shown, (f"> {self.line}_", 16, ink)) if self.open else tuple(shown)
