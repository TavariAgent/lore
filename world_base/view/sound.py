"""What it sounds like. Our own small mixer, in NumPy, over whatever miniaudio can play to. In a browser the page does the mixing: see `browser/speaker.py`.

The bought sounds are played if they are here, and our own (`made.py`) where they are not. Whoever has both may choose, and `world_saves/sound.json` remembers it.

Sounds come from somewhere: fainter with distance, and to one side. Each is pitched a little
differently every time, so that ten slimes do not sound like one.
"""

import io
import json
import math
import random
import threading
import wave
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from ..world.runner import BROWSER
from ..world.store import SAVES
from .kit import SOUNDS, Kit
from .made import made

type F32 = npt.NDArray[np.float32]

RATE: Final = 44_100
MOST: Final = 24  # voices at once: the oldest gives way
LOUD: Final = 0.35  # of full scale, for a sound at its loudest, so that several fit
HEARD: Final = 45.0  # metres until there is nothing left to hear


@dataclass(slots=True)
class Voice:
    wave: F32
    left: float
    right: float
    at: int = 0


def place(east: float, north: float, up: float, yaw: float) -> tuple[float, float]:
    """How loud in each ear something is, from where it is and the way we face, in metres."""
    far = math.sqrt(east * east + north * north + up * up)
    if far >= HEARD:
        return 0.0, 0.0
    near = (1 - far / HEARD) / (1 + far * 0.18)
    aside = (east * math.cos(yaw) - north * math.sin(yaw)) / max(far, 2.0)
    return near * math.sqrt(max(0.0, (1 - aside * 0.8) / 2)) * 1.41, near * math.sqrt(max(0.0, (1 + aside * 0.8) / 2)) * 1.41


class Mixer:
    """Adds voices together. One thread starts them, another asks for the sum."""

    def __init__(self) -> None:
        self._voices: list[Voice] = []
        self._hums: dict[str, tuple[F32, int, float, float]] = {}
        self._lock = threading.Lock()

    def start(self, voice: Voice) -> None:
        with self._lock:
            self._voices = [*self._voices[1 - MOST:], voice]

    def hum(self, name: str, wave_: F32, loud: float) -> None:
        """Something that goes on and on, as loud as it was last said to be."""
        with self._lock:
            at, now = self._hums[name][1:3] if name in self._hums else (0, 0.0)
            self._hums[name] = wave_, at, now, loud

    def mix(self, count: int) -> npt.NDArray[np.int16]:
        """The next `count` samples, for two ears."""
        out = np.zeros((count, 2), dtype=np.float32)
        with self._lock:
            for voice in self._voices:
                part = voice.wave[voice.at : voice.at + count]
                out[: len(part), 0] += part * voice.left
                out[: len(part), 1] += part * voice.right
                voice.at += count
            for name, (wave_, at, now, goal) in list(self._hums.items()):
                then = now + (goal - now) * min(count / RATE * 1.5, 1.0)
                part = np.take(wave_, np.arange(at, at + count), mode="wrap") * np.linspace(now, then, count, dtype=np.float32)
                out += part[:, None]
                self._hums[name] = wave_, (at + count) % len(wave_), then, goal
            self._voices = [voice for voice in self._voices if voice.at < len(voice.wave)]
        loud: npt.NDArray[np.int16] = (np.tanh(out) * 32000).astype(np.int16)  # never clips, only leans
        return loud


def read(file: bytes) -> F32:
    with wave.open(io.BytesIO(file)) as source:
        if (source.getsampwidth(), source.getframerate()) != (2, RATE):
            raise ValueError("sounds are 16 bit, 44,100 a second")
        heard = np.frombuffer(source.readframes(source.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        out: F32 = heard.reshape(-1, source.getnchannels()).mean(axis=1).astype(np.float32)
        return out


def _smooth(noise: F32, over: int) -> F32:
    """A noise with everything quicker than so many samples taken out, and its ends joined."""
    out: F32 = np.fft.irfft(np.fft.rfft(noise) / (1 + (np.arange(len(noise) // 2 + 1) * over / len(noise)) ** 2), len(noise)).astype(np.float32)
    return out / np.float32(np.abs(out).max())


def rain() -> F32:
    """Five seconds of it, made here: a hiss, and the nearer drops in it."""
    luck, long = np.random.default_rng(5), 5 * RATE
    hiss = luck.normal(size=long).astype(np.float32)
    drops = np.zeros(long, dtype=np.float32)
    drops[luck.integers(0, long, 2600)] = luck.random(2600).astype(np.float32) ** 3
    return ((_smooth(hiss, 14) - 0.6 * _smooth(hiss, 220)) * 0.5 + _smooth(drops, 30) * 0.5).astype(np.float32, copy=False)


def thunder() -> F32:
    """A crack and a long roll."""
    luck, long = np.random.default_rng(9), 6 * RATE
    at = np.arange(long, dtype=np.float32) / RATE
    roll = _smooth(luck.normal(size=long).astype(np.float32), 900) * np.exp(-at * 0.8) * (0.6 + 0.4 * _smooth(luck.normal(size=long).astype(np.float32), 20_000))
    crack = _smooth(luck.normal(size=long).astype(np.float32), 60) * np.exp(-at * 7) * 0.5
    out: F32 = ((roll * 1.6 + crack) * np.minimum(at * 30, 1)).astype(np.float32)
    return out


class Sound:
    """Every method does nothing if there is nothing to play on."""

    def __init__(self, kit: Kit, device: bool = True, where: Path = SAVES) -> None:
        self._kit, self._file, self._thunder = kit, where / "sound.json", thunder()
        self.both = any(kit.sounds(name) for name in SOUNDS)  # there is something to choose from
        self.own = not self.both or self._chosen()
        self._waves = self._set()
        self._rain = rain()
        self._turn: dict[str, int] = {}
        self.mixer = Mixer()
        self.on = True
        self._device: Any = None
        self._page: Any = None  # who plays it in a browser
        if BROWSER:
            from ..browser.speaker import Speaker

            self._page = Speaker({**self._waves, "rain": [self._rain]})
        elif device:
            self._open()

    def _chosen(self) -> bool:
        try:
            return json.loads(self._file.read_text(encoding="utf-8"))["own"] is True
        except (OSError, ValueError, KeyError, TypeError):
            return False  # nothing kept, or nothing one can read

    def _set(self) -> dict[str, list[F32]]:
        return {name: (not self.own and [read(file) for file in self._kit.sounds(name)]) or made(name) for name in SOUNDS} | {"thunder": [self._thunder]}

    def choose(self, own: bool) -> None:
        """Our own sounds or the bought ones, from the next one on."""
        if self.both and own != self.own:
            self.own = own
            self._waves = self._set()
            self._file.parent.mkdir(parents=True, exist_ok=True)
            self._file.write_text(json.dumps({"own": own}), encoding="utf-8")
        self.play("level", 0.7)  # so that one hears what one gets

    def _open(self) -> None:
        try:
            import miniaudio  # type: ignore[import-untyped]

            self._device = miniaudio.PlaybackDevice(
                output_format=miniaudio.SampleFormat.SIGNED16, nchannels=2, sample_rate=RATE, buffersize_msec=50)
            feed = self._feed()
            next(feed)
            self._device.start(feed)
        except Exception as error:  # no library, no card, someone else has it: the game goes on without
            print(f"[lore] No sound: {error}. It needs `pip install miniaudio`, and something to play on.")
            self._device = None

    def _feed(self) -> Generator[bytes, int]:
        count = yield b""
        while True:
            count = yield self.mixer.mix(count).tobytes()

    def play(self, name: str, loud: float = 1.0, ears: tuple[float, float] = (1.0, 1.0), pitch: float = 0.0) -> None:
        """`pitch` in half tones up, for tunes. Without one, each time is a little different."""
        waves = self._waves.get(name)
        if not waves or not self.on or max(ears) * loud < 0.01:
            return
        self._turn[name] = turn = (self._turn.get(name, -1) + 1) % len(waves)
        whole = waves[turn]
        pace = 2 ** (pitch / 12) if pitch else random.uniform(0.94, 1.06)  # a little faster or slower, which is also a little higher or lower
        if self._page is not None:
            self._page.play(name, turn, ears[0] * loud * LOUD, ears[1] * loud * LOUD, pace)
            return
        steps = np.arange(0, len(whole) - 1, pace, dtype=np.float32)
        voice: F32 = np.interp(steps, np.arange(len(whole)), whole).astype(np.float32)
        self.mixer.start(Voice(voice, ears[0] * loud * LOUD, ears[1] * loud * LOUD))

    def hum(self, name: str, loud: float) -> None:
        """Keep on: only rain so far."""
        if name != "rain":
            return
        if self._page is not None:
            self._page.hum(name, loud * LOUD if self.on else 0.0)
        else:
            self.mixer.hum(name, self._rain, loud * LOUD if self.on else 0.0)

    def close(self) -> None:
        if self._page is not None:
            self._page.close()
        if self._device is not None:
            self._device.close()
            self._device = None
