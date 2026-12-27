"""Bought sounds and pictures: all there, or quietly not."""

import io
import math
import random
import sys
import threading
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("PIL")

from world_base.pack import wanted  # noqa: E402
from world_base.view.hud import _pieces  # noqa: E402
from world_base.view.kit import BIN, ICONS, SHEETS, SOUNDS, Kit  # noqa: E402
from world_base.view.made import made  # noqa: E402
from world_base.view.sound import HEARD, MOST, RATE, Mixer, Sound, Voice, place, read  # noqa: E402

NOTHING = Kit(Path("no such file"))
NOWHERE = Path("no such folder")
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
    sound = Sound(Kit(), device=False, where=NOWHERE)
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
    Sound(NOTHING, device=False, where=NOWHERE).play("cut")
    assert _pieces("Press [counter] as it leaps", NOTHING, 20) == ["Press ", "[C]", " as it leaps"]


def test_we_have_a_sound_of_our_own_for_everything():
    for name in SOUNDS:
        ways = made(name)
        assert ways, name
        for wave_ in ways:
            assert wave_.dtype == np.float32 and 0.05 < len(wave_) / RATE < 2.0 and np.isfinite(wave_).all()
            assert 0.3 < np.abs(wave_).max() < 1.0  # to be heard, and never cut off
            assert abs(wave_[0]) < 0.05 and abs(wave_[-1]) < 0.01 and abs(wave_.mean()) < 0.01, name  # or it would click
        assert all(np.array_equal(a, b) for a, b in zip(ways, made(name), strict=True))
        assert len({wave_.tobytes() for wave_ in ways}) == len(ways)
    assert made("no such sound") == []


def test_it_is_heard_without_the_packs():
    sound = Sound(NOTHING, device=False, where=NOWHERE)
    for name in SOUNDS:
        sound.play(name)
        assert np.abs(sound.mixer.mix(4000)).max() > 300, name


def test_one_may_choose_between_both(tmp_path):
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(RATE)
        out.writeframes(np.full(3000, 8000, dtype=np.int16).tobytes())
    kit = SimpleNamespace(sounds=lambda name: [file.getvalue()] if name != "stone" else [])  # somebody has not packed that one
    sound = Sound(kit, device=False, where=tmp_path)
    assert sound.both and not sound.own and len(sound._waves["dig"][0]) == 3000
    assert np.array_equal(sound._waves["stone"][0], made("stone")[0])
    sound.choose(True)
    assert sound.own and all(np.array_equal(sound._waves[name][0], made(name)[0]) for name in SOUNDS) and sound.mixer._voices
    assert Sound(kit, device=False, where=tmp_path).own  # and it is still so the next time
    sound.choose(False)
    assert len(sound._waves["dig"][0]) == 3000 and not Sound(kit, device=False, where=tmp_path).own
    (tmp_path / "sound.json").write_text("[broken")
    assert not Sound(kit, device=False, where=tmp_path).own
    alone = Sound(NOTHING, device=False, where=tmp_path)
    alone.choose(False)
    assert alone.own and not alone.both


def test_a_page_is_told_which_and_how(monkeypatch):
    told, page = [], SimpleNamespace(learn=lambda name, wave_: told.append((name, len(wave_))), play=lambda *said: told.append(said),
                                     hum=lambda *said: told.append(said), hush=lambda: told.append("hush"))
    monkeypatch.setitem(sys.modules, "js", SimpleNamespace(lore=SimpleNamespace(sound=page)))
    monkeypatch.setitem(sys.modules, "pyodide", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "pyodide.ffi", SimpleNamespace(to_js=lambda wave_: wave_))
    monkeypatch.delitem(sys.modules, "world_base.browser.speaker", raising=False)
    monkeypatch.setattr("world_base.view.sound.BROWSER", True)
    sound = Sound(NOTHING, where=NOWHERE)
    assert {name for name, _ in told} == {f"{name} {turn}" for name in SOUNDS for turn in range(len(made(name)))} | {"thunder 0", "rain 0"}
    told.clear()
    sound.play("stone", 0.5, (1.0, 0.2))
    sound.play("stone", 0.5, pitch=12)
    assert told[0][:3] == ("stone 0", pytest.approx(0.175), pytest.approx(0.035)) and 0.94 <= told[0][3] <= 1.06
    assert told[1][0] == "stone 1" and told[1][3] == 2
    told.clear()
    for loud in (0.0, 0.5, 0.5, 0.5, 0.0, 0.0):  # it is asked in every frame, and only passes on what is new
        sound.hum("rain", loud)
    assert told == [("rain 0", pytest.approx(0.175)), ("rain 0", 0.0)]
    sound.on = False
    sound.play("stone")
    sound.close()
    assert told[2:] == ["hush"] and not sound.mixer._voices
    sys.modules.pop("world_base.browser.speaker", None)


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
