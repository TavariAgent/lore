"""What it sounds like. Our own small mixer, in NumPy, over whatever miniaudio can play to. In a browser the page does the mixing: see `browser/speaker.py`.

The bought sounds are played if they are here, and our own (`made.py`) where they are not. Whoever has both may choose, and `world_saves/sound.json` remembers it.

Sounds come from somewhere: fainter, duller and later with distance, and from one side: see `hearing.py`. Where the sound device has speakers
all round, 5.1 or 7.1, they come from behind as well. Each is pitched a little differently every time, so that ten slimes do not sound like one.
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
from .hearing import BOOM, DEEP, Place, dull, gains, late, near
from .kit import SOUNDS, Kit
from .made import made

type F32 = npt.NDArray[np.float32]

RATE: Final = 44_100
MOST: Final = 24  # voices at once: the oldest gives way
LOUD: Final = 0.35  # of full scale, for a sound at its loudest, so that several fit
LONG: Final = 3 * RATE  # a sound this long is made ready beside the game
BOOMS: Final = 120.0  # waves a second: the deep speaker gets what is below
BOOMING: Final = 0.5  # and how loud


@dataclass(slots=True)
class Voice:
    wave: F32
    loud: F32  # in each speaker
    at: int = 0  # below 0: it is still on its way
    deep: F32 | None = None  # what the deep speaker gets of it


class Mixer:
    """Adds voices together. One thread starts them, another asks for the sum."""

    def __init__(self, ways: int = 2) -> None:
        self.ways = ways  # how many speakers
        self._voices: list[Voice] = []
        self._hums: dict[str, tuple[F32, int, float, float]] = {}
        self._lock = threading.Lock()

    def spread(self, ways: int) -> None:
        """From now on for so many speakers. What was to be heard was worked out for others, so it ends."""
        with self._lock:
            self.ways, self._voices = ways, []

    def start(self, voice: Voice) -> None:
        with self._lock:
            if len(voice.loud) != self.ways:
                return  # made ready for other speakers than there are by now
            self._voices = [*self._voices[1 - MOST:], voice]

    def hum(self, name: str, wave_: F32, loud: float) -> None:
        """Something that goes on and on, as loud as it was last said to be."""
        with self._lock:
            at, now = self._hums[name][1:3] if name in self._hums else (0, 0.0)
            self._hums[name] = wave_, at, now, loud

    def mix(self, count: int) -> npt.NDArray[np.int16]:
        """The next `count` samples, for every speaker."""
        with self._lock:
            out = np.zeros((count, self.ways), dtype=np.float32)
            for voice in self._voices:
                part = voice.wave[max(voice.at, 0) : max(voice.at + count, 0)]
                since = min(max(-voice.at, 0), count)
                out[since : since + len(part)] += part[:, None] * voice.loud
                if voice.deep is not None:
                    out[since : since + len(part), BOOM] += voice.deep[max(voice.at, 0) : max(voice.at + count, 0)]
                voice.at += count
            for name, (wave_, at, now, goal) in list(self._hums.items()):
                then = now + (goal - now) * min(count / RATE * 1.5, 1.0)
                fade = np.linspace(now, then, count, dtype=np.float32)
                if self.ways == 2:
                    out += (np.take(wave_, np.arange(at, at + count), mode="wrap") * fade)[:, None]
                else:  # another stretch of it from each side, or it would seem to fall in the middle of our head
                    ring = [which for which in range(self.ways) if which != BOOM]
                    for n, which in enumerate(ring):
                        begin = at + n * len(wave_) // len(ring)
                        out[:, which] += np.take(wave_, np.arange(begin, begin + count), mode="wrap") * fade * math.sqrt(2 / len(ring))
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


def below(wave_: F32, most: float) -> F32:
    """What is left of it if so many waves a second are the most that come through. It comes a little later, never earlier, so it begins without a click."""
    long = 1 << (len(wave_) + RATE // 50).bit_length()
    high = np.arange(long // 2 + 1, dtype=np.float32) * np.float32(RATE / long / most)
    out: F32 = np.fft.irfft(np.fft.rfft(wave_, long) / (1 + 1j * high) ** 2, long)[: len(wave_)].astype(np.float32)
    return out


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


def speakers(miniaudio: Any) -> int:
    """How many the device has that everything is played on: 2, or 6 for 5.1, or 8 for 7.1. Nothing else has an order all agree on."""
    try:
        known, found, count = miniaudio.Devices(), miniaudio.ffi.new("ma_device_info**"), miniaudio.ffi.new("ma_uint32*")
        if miniaudio.lib.ma_context_get_devices(known._context, found, count, miniaudio.ffi.NULL, miniaudio.ffi.NULL):
            return 2
        for n in range(count[0]):
            if found[0][n].isDefault:
                has = max(each["channels"] for each in known._get_info(miniaudio.DeviceType.PLAYBACK, found[0][n])["formats"])
                return 8 if has >= 8 else 6 if has >= 6 else 2
    except Exception as error:  # another miniaudio, or a device that will not say: two are always right
        print(f"[lore] Sound for two speakers: {error}")
    return 2


class Sound:
    """Every method does nothing if there is nothing to play on."""

    def __init__(self, kit: Kit, device: bool = True, where: Path = SAVES) -> None:
        self._kit, self._file, self._thunder = kit, where / "sound.json", thunder()
        self.both = any(kit.sounds(name) for name in SOUNDS)  # there is something to choose from
        self.own = not self.both or self._chosen("own")
        self.two = self._chosen("two")  # two speakers, whatever the device has
        self._waves = self._set()
        self._rain = rain()
        self._turn: dict[str, int] = {}
        self._most = 2
        self._slow: threading.Thread | None = None
        self.mixer = Mixer()
        self.on = True
        self._device: Any = None
        self._page: Any = None  # who plays it in a browser
        if BROWSER:
            from ..browser.speaker import Speaker

            self._page = Speaker({**self._waves, "rain": [self._rain]})  # it says for itself how many speakers it has
        elif device:
            self._open()

    def _chosen(self, what: str) -> bool:
        try:
            return json.loads(self._file.read_text(encoding="utf-8"))[what] is True
        except (OSError, ValueError, KeyError, TypeError):
            return False  # nothing kept, or nothing one can read

    def _set(self) -> dict[str, list[F32]]:
        return {name: (not self.own and [read(file) for file in self._kit.sounds(name)]) or made(name) for name in SOUNDS} | {"thunder": [self._thunder]}

    def choose(self, own: bool) -> None:
        """Our own sounds or the bought ones, from the next one on."""
        if self.both and own != self.own:
            self.own = own
            self._waves = self._set()
            self._keep()
        self.play("level", 0.7)  # so that one hears what one gets

    def _keep(self) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        self._file.write_text(json.dumps({"own": self.own, "two": self.two}), encoding="utf-8")

    @property
    def most(self) -> int:
        """How many speakers there are to choose from: 2, 6 for 5.1, or 8 for 7.1."""
        return self._page.ways() if self._page is not None else self._most

    @property
    def ways(self) -> int:
        return 2 if self.two else self.most

    def spread(self, two: bool) -> None:
        """Two speakers, or all there are."""
        if two != self.two:
            self.two = two
            self._keep()
            if self._device is not None:
                self._device.close()
                self._open()
        self.play("explode", 0.5, Place(12.0, 2.4, 1.0))  # from behind, if there is a behind

    def _open(self) -> None:
        try:
            import miniaudio  # type: ignore[import-untyped]

            self._most = speakers(miniaudio)
            self.mixer.spread(self.ways)
            self._device = miniaudio.PlaybackDevice(
                output_format=miniaudio.SampleFormat.SIGNED16, nchannels=self.ways, sample_rate=RATE, buffersize_msec=50)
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

    def play(self, name: str, loud: float = 1.0, at: Place | None = None, pitch: float = 0.0, due: bool = False) -> None:
        """`pitch` in half tones up, for tunes. Without one, each time is a little different. `due`: it has been on its way already, so it is heard at once."""
        waves = self._waves.get(name)
        loud *= 1.0 if at is None else near(name, at.far)
        if not waves or not self.on or loud < 0.01:
            return
        ways, far = self.ways, 0.0 if at is None else at.far
        each, most, wait = [loud * LOUD * part for part in gains(at, ways)], dull(far), 0.0 if due else late(far)
        boom = loud * LOUD * BOOMING if name in DEEP and ways > 2 else 0.0
        self._turn[name] = turn = (self._turn.get(name, -1) + 1) % len(waves)
        whole = waves[turn]
        pace = 2 ** (pitch / 12) if pitch else random.uniform(0.94, 1.06)  # a little faster or slower, which is also a little higher or lower
        if self._page is not None:
            self._page.play(name, turn, each, pace, most, wait, boom)
            return

        def ready() -> None:
            steps = np.arange(0, len(whole) - 1, pace, dtype=np.float32)
            voice: F32 = np.interp(steps, np.arange(len(whole)), whole).astype(np.float32)
            if most:
                voice = below(voice, most)
            self.mixer.start(Voice(voice, np.array(each, dtype=np.float32), -round(wait * RATE), below(voice, BOOMS) * np.float32(boom) if boom else None))

        if len(whole) < LONG:
            ready()
        else:  # thunder takes 20 ms to make ready, and the picture does not wait for it
            self._slow = threading.Thread(target=ready, daemon=True)
            self._slow.start()

    def hum(self, name: str, loud: float) -> None:
        """Keep on: only rain so far."""
        if name != "rain":
            return
        if self._page is not None:
            self._page.hum(name, loud * LOUD if self.on else 0.0, self.ways)
        else:
            self.mixer.hum(name, self._rain, loud * LOUD if self.on else 0.0)

    def close(self) -> None:
        if self._page is not None:
            self._page.close()
        if self._device is not None:
            self._device.close()
            self._device = None
