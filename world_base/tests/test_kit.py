"""Bought sounds and pictures: all there, or quietly not."""

import io
import math
import random
import threading
import wave
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PIL")

from world_base.pack import wanted  # noqa: E402
from world_base.view.hud import _pieces  # noqa: E402
from world_base.view.kit import BIN, ICONS, SHEETS, SOUNDS, Kit  # noqa: E402
from world_base.view.sound import HEARD, MOST, RATE, Mixer, Sound, Voice, place, read  # noqa: E402

NOTHING = Kit(Path("no such file"))
bought = pytest.mark.skipif(not BIN.exists(), reason="the packs are not here")


@bought
def test_everything_named_is_in_the_packed_file():
    kit = Kit()
    assert kit and all(len(kit.sounds(name)) == len(files) for name, files in SOUNDS.items())
    for name in SHEETS:
        frames, rate = kit.sheet(name)
        assert len(frames) > 3 and 4 < rate < 40 and max(frames[0].size) <= 64
    for name in ICONS:
        icon = kit.icon(name, 24)
        assert icon is not None and icon.height == 24
    assert sum(map(len, wanted().values())) == len(kit._files)


@bought
def test_sounds_play_and_end():
    sound = Sound(Kit(), device=False)
    for name in SOUNDS:
        sound.play(name)
    assert np.abs(sound.mixer.mix(2000)).max() > 1000
    for _ in range(400):
        sound.mixer.mix(2000)
    assert not sound.mixer._voices
    sound.on = False
    sound.play("cut")
    assert not sound.mixer._voices


def test_without_the_packs_nothing_breaks():
    assert not NOTHING and NOTHING.sheet("hit_spark") == ([], 1.0) and NOTHING.icon("sword", 20) is None
    Sound(NOTHING).play("cut")
    assert _pieces("Press [counter] as it leaps", NOTHING, 20) == ["Press ", "[C]", " as it leaps"]


def test_near_is_louder_and_right_is_right():
    left, right = place(5, 0, 0, 0.0)  # east of us, and we look north
    assert right > 2 * left > 0
    assert place(5, 0, 0, math.pi)[0] == pytest.approx(right)  # and it is on the left if we turn about
    assert sum(place(0, 2, 0, 0)) > sum(place(0, 20, 0, 0)) > 0 == sum(place(0, HEARD, 0, 0))


def test_the_mixer_never_clips_and_never_grows():
    mixer, dice = Mixer(), random.Random(1)
    done = threading.Event()

    def feed():
        while not done.is_set():
            assert mixer.mix(512).shape == (512, 2)

    ear = threading.Thread(target=feed)
    ear.start()
    for _ in range(3000):
        mixer.start(Voice(np.full(dice.randint(1, 4000), 1.0, dtype=np.float32), 1.0, 1.0))
        assert len(mixer._voices) <= MOST
    done.set()
    ear.join()
    mixer.mix(4000)
    mixer.start(Voice(np.ones(100, dtype=np.float32), 9.0, -9.0))
    out = mixer.mix(200)
    assert 31000 < out[0, 0] <= 32000 and out[0, 1] < -31000 and not out[150].any()


def test_reading_a_wave():
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(RATE)
        out.writeframes(np.array([0, 16384, -32768], dtype=np.int16).tobytes())
    assert read(file.getvalue()).tolist() == [0.0, 0.5, -1.0]
