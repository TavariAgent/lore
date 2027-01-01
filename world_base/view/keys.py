"""Which key does what. Everything but the mouse can be changed, and is kept in `world_saves/keys.json`.

To add something a key can do, add a row to `DOES`, and ask for it by name.
"""

import json
from pathlib import Path
from typing import Final

import glfw

from ..world.runner import BROWSER
from ..world.store import SAVES

DOES: Final[dict[str, tuple[str, int]]] = {
    "forward": ("Walk forward", glfw.KEY_W), "back": ("Walk back", glfw.KEY_S), "leftward": ("Step left", glfw.KEY_A), "rightward": ("Step right", glfw.KEY_D),
    "jump": ("Jump, or rise", glfw.KEY_SPACE), "down": ("Dive, or sink", glfw.KEY_LEFT_CONTROL), "run": ("Run", glfw.KEY_LEFT_SHIFT),
    "counter": ("Counter", glfw.KEY_C), "use": ("Gather, open, bring, dig, drink", glfw.KEY_E), "take": ("Take what lies in an outline, or drag a body", glfw.KEY_Q),
    "menu": ("Yourself, and every other page", glfw.KEY_TAB), "bag": ("Your bag", glfw.KEY_I), "craft": ("Craft and forge", glfw.KEY_K),
    "condition": ("Your condition: food, water, air", glfw.KEY_U),
    "build": ("Build", glfw.KEY_B), "turn": ("Turn a piece, or set up a totem", glfw.KEY_R), "unbuild": ("Take a piece down, or an outline away", glfw.KEY_X),
    "snap": ("Building: pieces join what is there, or not", glfw.KEY_GRAVE_ACCENT),
    "lock": ("Lock, or pick a lock", glfw.KEY_Z), "meditate": ("Sit and meditate", glfw.KEY_M), "legend": ("Call a legend", glfw.KEY_G),
    "view": ("See yourself", glfw.KEY_V), "lantern": ("Your light, on and off", glfw.KEY_T), "sound": ("Sound on or off", glfw.KEY_N),
    "relief": ("Depth in the ground, on or off", glfw.KEY_O),
    "ride": ("Get into a boat, a blimp, an engine or a friend's, or off", glfw.KEY_J),
    "cruise": ("Hold course: ahead at full speed until you steer", glfw.KEY_COMMA),
    "throw": ("Throw a charge", glfw.KEY_PERIOD), "map": ("Map", glfw.KEY_BACKSLASH),
    "art": ("Do what a unique piece can do", glfw.KEY_LEFT_ALT),
    "talk": ("Say something", glfw.KEY_ENTER), "pour": ("Let a staff pour", glfw.KEY_H),
    "fly": ("Admin: fly", glfw.KEY_F), "levels": ("Admin: show the detail levels", glfw.KEY_L), "blast": ("Admin: blast", glfw.KEY_P),
    "order": ("Admin: type an order", glfw.KEY_SLASH)}
if BROWSER:  # which closes the page at Ctrl and W, and nobody could stop it
    DOES.update({"down": ("Dive, or sink", glfw.KEY_F), "fly": ("Admin: fly", glfw.KEY_F1 + 8)})
_NAMED: Final = {
    glfw.KEY_SPACE: "Space", glfw.KEY_LEFT_CONTROL: "Ctrl", glfw.KEY_LEFT_SHIFT: "Shift", glfw.KEY_LEFT_ALT: "Alt", glfw.KEY_TAB: "Tab",
    glfw.KEY_ENTER: "Enter", glfw.KEY_BACKSPACE: "Backspace", glfw.KEY_RIGHT_SHIFT: "Right shift", glfw.KEY_RIGHT_CONTROL: "Right ctrl",
    glfw.KEY_RIGHT_ALT: "Right alt", glfw.KEY_CAPS_LOCK: "Caps lock", glfw.KEY_UP: "Up", glfw.KEY_DOWN: "Down", glfw.KEY_LEFT: "Left",
    glfw.KEY_RIGHT: "Right", glfw.KEY_SLASH: "/", glfw.KEY_COMMA: "Comma", glfw.KEY_PERIOD: "Period", glfw.KEY_BACKSLASH: "Backslash", glfw.KEY_GRAVE_ACCENT: "Backtick", glfw.KEY_INSERT: "Insert", glfw.KEY_DELETE: "Delete", glfw.KEY_HOME: "Home",
    glfw.KEY_END: "End", glfw.KEY_PAGE_UP: "Page up", glfw.KEY_PAGE_DOWN: "Page down"}


def spelled(key: int) -> str:
    if key in _NAMED:
        return _NAMED[key]
    if glfw.KEY_F1 <= key <= glfw.KEY_F25:
        return f"F{key - glfw.KEY_F1 + 1}"
    if glfw.KEY_KP_0 <= key <= glfw.KEY_KP_9:
        return f"Pad {key - glfw.KEY_KP_0}"
    return chr(key) if 32 < key < 127 else f"Key {key}"


class Keys:
    def __init__(self, where: Path = SAVES) -> None:
        self._file = where / "keys.json"
        self.now = {name: key for name, (_, key) in DOES.items()}
        try:
            kept = json.loads(self._file.read_text(encoding="utf-8"))
            self.now |= {name: key for name, key in kept.items() if name in DOES and isinstance(key, int)}
        except (OSError, ValueError, AttributeError):
            pass  # none kept, or nothing one can read

    def __getitem__(self, name: str) -> int:
        return self.now[name]

    def does(self, key: int) -> str:
        """What a key is for, or nothing."""
        return next((name for name, each in self.now.items() if each == key), "")

    def spell(self, name: str) -> str:
        return spelled(self.now[name])

    def told(self, words: str) -> str:
        """With the keys as they are now, for what is written like [jump]."""
        for name in ("art", "jump"):
            words = words.replace(f"[{name}]", self.spell(name))
        return words

    def change(self, name: str, key: int) -> None:
        """Whatever had that key before gets this one's, so that nothing is ever left without."""
        other = self.does(key)
        if other:
            self.now[other] = self.now[name]
        self.now[name] = key
        self.save()

    def reset(self) -> None:
        self.now = {name: key for name, (_, key) in DOES.items()}
        self.save()

    def save(self) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        self._file.write_text(json.dumps(self.now, indent=1), encoding="utf-8")


KEYS: Final = Keys()
