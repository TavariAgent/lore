"""What GLFW is on a desktop, for a page with a canvas on it: as much of it as the game asks for, by the same names.

`site/boot.js` hears the keys and the mouse and puts them into a row. `poll_events` empties that row, just as GLFW does.
A browser never holds the pointer without being asked by a click, and lets go of it on Escape. So the game may want it (`CURSOR_DISABLED`) and not have it yet.
"""

from collections.abc import Callable
from typing import Any, Final

import js  # type: ignore[import-not-found]

RELEASE, PRESS, REPEAT = 0, 1, 2
MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT, MOUSE_BUTTON_MIDDLE = 0, 1, 2
MOD_SHIFT, MOD_CONTROL, MOD_ALT = 1, 2, 4
CURSOR, CURSOR_NORMAL, CURSOR_DISABLED = 0x33001, 0x34001, 0x34003
CONTEXT_VERSION_MAJOR = CONTEXT_VERSION_MINOR = OPENGL_PROFILE = OPENGL_CORE_PROFILE = OPENGL_FORWARD_COMPAT = SAMPLES = 0
_CODES: Final[dict[str, int]] = {
    **{f"Key{letter}": ord(letter) for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}, **{f"Digit{n}": 48 + n for n in range(10)},
    **{f"F{n}": 289 + n for n in range(1, 26)}, **{f"Numpad{n}": 320 + n for n in range(10)},
    "Space": 32, "Quote": 39, "Comma": 44, "Minus": 45, "Period": 46, "Slash": 47, "Semicolon": 59, "Equal": 61, "BracketLeft": 91, "Backslash": 92,
    "BracketRight": 93, "Backquote": 96, "IntlBackslash": 162, "Escape": 256, "Enter": 257, "Tab": 258, "Backspace": 259, "Insert": 260, "Delete": 261, "ArrowRight": 262,
    "ArrowLeft": 263, "ArrowDown": 264, "ArrowUp": 265, "PageUp": 266, "PageDown": 267, "Home": 268, "End": 269, "CapsLock": 280, "NumpadEnter": 335,
    "ShiftLeft": 340, "ControlLeft": 341, "AltLeft": 342, "ShiftRight": 344, "ControlRight": 345, "AltRight": 346}
_NAMES: Final = {"KEY_SPACE": 32, "KEY_COMMA": 44, "KEY_PERIOD": 46, "KEY_SLASH": 47, "KEY_BACKSLASH": 92, "KEY_GRAVE_ACCENT": 96, "KEY_ESCAPE": 256, "KEY_ENTER": 257, "KEY_TAB": 258,
                 "KEY_BACKSPACE": 259, "KEY_INSERT": 260, "KEY_DELETE": 261, "KEY_RIGHT": 262, "KEY_LEFT": 263, "KEY_DOWN": 264, "KEY_UP": 265, "KEY_PAGE_UP": 266,
                 "KEY_PAGE_DOWN": 267, "KEY_HOME": 268, "KEY_END": 269, "KEY_CAPS_LOCK": 280, "KEY_KP_ENTER": 335, "KEY_LEFT_SHIFT": 340, "KEY_LEFT_CONTROL": 341,
                 "KEY_LEFT_ALT": 342, "KEY_RIGHT_SHIFT": 344, "KEY_RIGHT_CONTROL": 345, "KEY_RIGHT_ALT": 346}
globals().update(_NAMES)
globals().update({f"KEY_{chr(code)}": code for code in (*range(48, 58), *range(65, 91))})
globals().update({f"KEY_F{n}": 289 + n for n in range(1, 26)})
globals().update({f"KEY_KP_{n}": 320 + n for n in range(10)})

type Heard = Callable[..., None]


class Window:
    def __init__(self) -> None:
        self.heard: dict[str, Heard | None] = {}
        self.down: set[int] = set()
        self.buttons: set[int] = set()
        self.at = [0.0, 0.0]
        self.wants = CURSOR_NORMAL
        self.closing = False


_the: Final = Window()


def init() -> bool:
    return True


def terminate() -> None:
    pass


def window_hint(_what: int, _worth: Any) -> None:
    pass


def create_window(*_of: Any) -> Window:
    return _the


def make_context_current(_window: Window) -> None:
    pass


def swap_interval(_frames: int) -> None:
    pass


def swap_buffers(_window: Window) -> None:
    """The browser does that, once we give it back its time."""


def get_framebuffer_size(_window: Window) -> tuple[int, int]:
    return int(js.lore.canvas.width), int(js.lore.canvas.height)


def get_window_size(_window: Window) -> tuple[int, int]:
    return int(js.lore.canvas.clientWidth), int(js.lore.canvas.clientHeight)


def get_cursor_pos(window: Window) -> tuple[float, float]:
    return window.at[0], window.at[1]


def set_cursor_pos(window: Window, x: float, y: float) -> None:
    window.at[:] = x, y


def get_key(window: Window, key: int) -> int:
    return int(key in window.down)


def get_mouse_button(window: Window, button: int) -> int:
    return int(button in window.buttons)


def get_clipboard_string(_window: Window) -> bytes:
    return b""


def set_clipboard_string(_window: Window, text: str) -> None:
    """If the browser does not let us, the page shows it in a box, to be copied by hand."""
    if not js.lore.copy(text):
        raise OSError("the browser keeps its clipboard to itself")


def card() -> str:
    """What draws here, if the browser says so."""
    return str(js.lore.card)


def browser() -> str:
    return str(js.lore.browser)


def set_window_title(_window: Window, text: str) -> None:
    js.lore.title(text)


def set_input_mode(window: Window, _mode: int, worth: int) -> None:
    window.wants = worth
    js.lore.hold(worth == CURSOR_DISABLED)


def window_should_close(window: Window) -> bool:
    return window.closing


def set_window_should_close(window: Window, yes: bool) -> None:
    window.closing = yes


def set_key_callback(window: Window, heard: Heard | None) -> None:
    window.heard["key"] = heard


def set_char_callback(window: Window, heard: Heard | None) -> None:
    window.heard["char"] = heard


def set_mouse_button_callback(window: Window, heard: Heard | None) -> None:
    window.heard["button"] = heard


def set_scroll_callback(window: Window, heard: Heard | None) -> None:
    window.heard["scroll"] = heard


def _tell(what: str, *more: Any) -> None:
    heard = _the.heard.get(what)
    if heard:
        heard(_the, *more)


def poll_events() -> None:
    for kind, first, second, third in js.lore.take().to_py():
        match kind:
            case "down":
                key = _CODES.get(first)
                if key == _NAMES["KEY_ESCAPE"] and _the.wants == CURSOR_DISABLED:
                    continue  # the browser has taken that to mean that it should let go of the pointer
                if key is not None:
                    again = key in _the.down
                    _the.down.add(key)
                    _tell("key", key, 0, REPEAT if again else PRESS, third)
                if len(second) == 1 and not third & (MOD_CONTROL | MOD_ALT):
                    _tell("char", ord(second))
            case "up":
                key = _CODES.get(first)
                if key is not None:
                    _the.down.discard(key)
                    _tell("key", key, 0, RELEASE, third)
            case "press" | "let":
                button = {0: 0, 1: 2, 2: 1}.get(first, first)  # they count the wheel before the right one
                (_the.buttons.add if kind == "press" else _the.buttons.discard)(button)
                _tell("button", button, int(kind == "press"), 0)
            case "by":
                _the.at[0] += first
                _the.at[1] += second
            case "to":
                _the.at[:] = first, second
            case "wheel":
                _tell("scroll", 0.0, first)
            case "away":  # to another window: nobody will tell us when these are let go
                for key in list(_the.down):
                    _tell("key", key, 0, RELEASE, 0)
                for button in list(_the.buttons):
                    _tell("button", button, 0, 0)
                _the.down.clear()
                _the.buttons.clear()
