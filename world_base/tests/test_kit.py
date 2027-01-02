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
from world_base.view.hearing import BOOM, CARRIES, HEARD, ROUND, gains, late, near, place  # noqa: E402
from world_base.view.sound import MOST, RATE, Mixer, Sound, Voice, below, rain, read, speakers  # noqa: E402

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
                                     hum=lambda *said: told.append(said), hush=lambda: told.append("hush"), ways=lambda: 6)
    monkeypatch.setitem(sys.modules, "js", SimpleNamespace(lore=SimpleNamespace(sound=page)))
    monkeypatch.setitem(sys.modules, "pyodide", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "pyodide.ffi", SimpleNamespace(to_js=lambda wave_: wave_))
    monkeypatch.delitem(sys.modules, "world_base.browser.speaker", raising=False)
    monkeypatch.setattr("world_base.view.sound.BROWSER", True)
    sound = Sound(NOTHING, where=NOWHERE)
    assert {name for name, _ in told} == {f"{name} {turn}" for name in SOUNDS for turn in range(len(made(name)))} | {"thunder 0", "rain 0"}
    told.clear()
    sound.play("stone", 0.5, pitch=12)
    sound.play("explode", 1.0, place(-100, 0, 0, 0.0))  # a hundred metres to the left
    (name, each, pace, most, wait, boom), (far, sides, _, dulled, later, deep) = told
    assert (name, each, pace, most, wait, boom) == ("stone 0", pytest.approx([0.175, 0.175, 0, 0, 0, 0]), 2, 0, 0, 0)
    assert far == "explode 0" and len(sides) == 6 and max(sides) == sides[4] > 4 * sides[1] and 2000 < dulled < 8000 and later == pytest.approx(100 / 343) and deep > 0
    told.clear()
    sound.two = True
    sound.play("explode", 1.0, place(-100, 0, 0, 0.0))
    assert len(told[0][1]) == 2 and told[0][1][0] > 2 * told[0][1][1] and told[0][5] == 0
    told.clear()
    for loud, two in ((0.0, True), (0.5, True), (0.5, True), (0.5, False), (0.0, False), (0.0, False)):  # it is asked in every frame, and only passes on what is new
        sound.two = two
        sound.hum("rain", loud)
    assert told == [("rain 0", pytest.approx(0.175), 2), ("rain 0", pytest.approx(0.175), 6), ("rain 0", 0.0, 6)]
    sound.on = False
    sound.play("stone")
    sound.close()
    assert told[3:] == ["hush"] and not sound.mixer._voices
    sys.modules.pop("world_base.browser.speaker", None)


def test_near_is_louder_and_right_is_right():
    left, right = gains(place(5, 0, 0, 0.0), 2)  # east of us, and we look north
    assert right > 2 * left > 0
    assert gains(place(5, 0, 0, math.pi), 2)[0] == pytest.approx(right)  # and it is on the left if we turn about
    assert near("cut", 0) == 1 and near("cut", 2) > near("cut", 20) > 0 == near("cut", HEARD) == near("explode", CARRIES["explode"])


def test_each_sound_carries_as_far_as_it_should():
    assert set(CARRIES) <= {*SOUNDS, "thunder"}
    for name, far in CARRIES.items():
        assert near(name, far * 0.99) > 0 == near(name, far * 1.01)
    assert near("swing", 30) == 0 < near("blocked", 30) < near("explode", 30)
    sound = Sound(NOTHING, device=False, where=NOWHERE)
    sound.play("swing", 1.0, place(0, 30, 0, 0))
    assert not sound.mixer._voices
    sound.play("explode", 1.0, place(0, 200, 0, 0))  # seen at once, and heard more than half a second later
    wait = round(late(200) * RATE)
    assert not sound.mixer.mix(wait).any() and np.abs(sound.mixer.mix(6000)).max() > 200
    sound.play("thunder", 1.0, place(0, 1200, 0, 0), due=True)  # the game has waited for it already
    sound._slow.join()
    assert sound.mixer.mix(6000).any()


@pytest.mark.parametrize("ways", [6, 8])
def test_every_speaker_has_its_own_side_and_all_together_are_as_loud(ways):
    for which, turn in ROUND[ways]:  # right where one stands, it alone is heard
        each = gains(place(50 * math.sin(math.radians(turn)), 50 * math.cos(math.radians(turn)), 0, 0.0), ways)
        assert each[which] == pytest.approx(math.sqrt(2)) and sum(each) == pytest.approx(math.sqrt(2), abs=1e-6), (which, turn)
    last = None
    for turn in range(0, 721, 2):  # all the way round, without a hole or a jump
        each = np.array(gains(place(50 * math.sin(math.radians(turn)), 50 * math.cos(math.radians(turn)), 0, 0.7), ways))
        assert (each ** 2).sum() == pytest.approx(2) and each[BOOM] == 0
        assert last is None or np.abs(each - last).max() < 0.16
        last = each
    above = gains(place(0, 0, 10, 0.0), ways)
    assert np.ptp([loud for which, loud in enumerate(above) if which != BOOM]) < 1e-9 and np.square(above).sum() == pytest.approx(2)
    assert gains(None, ways) == [1, 1] + [0] * (ways - 2)


def test_seven_speakers_and_a_deep_one():
    sound = Sound(NOTHING, device=False, where=NOWHERE)
    sound._most = 8
    sound.mixer.spread(8)
    sound.play("explode", 1.0, place(0, -10, 0, 0.0))  # behind us
    out = np.abs(sound.mixer.mix(20_000).astype(float)).mean(axis=0)
    assert out.shape == (8,) and out[4] == pytest.approx(out[5]) and out[4] > 20 * max(out[0], out[1], out[2], 0.01) and out[BOOM] > 20
    sound.mixer.spread(8)
    sound.play("stone", 1.0, place(3, 0, 0, 0.0))
    assert not sound.mixer.mix(5000)[:, BOOM].any()  # a step has nothing to give it
    sound.hum("rain", 1.0)
    for _ in range(30):
        out = sound.mixer.mix(4000).astype(float)
    sides = [which for which in range(8) if which != BOOM]
    assert not out[:, BOOM].any() and np.ptp(np.abs(out[:, sides]).mean(axis=0)) < 0.2 * np.abs(out[:, sides]).mean()
    assert all(abs(np.corrcoef(out[:, a], out[:, b])[0, 1]) < 0.3 for a in sides for b in sides if a < b)  # drops all round, not one rain in our head


def test_two_speakers_may_be_chosen_and_it_stays_so(tmp_path):
    sound = Sound(NOTHING, device=False, where=tmp_path)
    sound._most = 8
    assert sound.ways == 8
    sound.spread(True)
    assert sound.ways == 2 and sound.most == 8 and Sound(NOTHING, device=False, where=tmp_path).two
    sound.spread(False)
    assert sound.ways == 8 and not Sound(NOTHING, device=False, where=tmp_path).two


def test_a_device_that_says_nothing_gets_two():
    assert speakers(SimpleNamespace()) == 2


def test_far_sounds_are_dull():
    knock = below(np.ones(4000, dtype=np.float32), 300)
    assert abs(knock[0]) < 0.01 and np.abs(np.diff(knock)).max() < 0.05 and knock[2000] == pytest.approx(1, abs=0.01)  # the hardest one there is, and no click
    at = np.arange(RATE) / RATE
    low, high = (np.sin(2 * np.pi * waves * at).astype(np.float32) for waves in (100, 8000))
    assert np.abs(below(low, 1000)).max() > 0.95 and np.abs(below(high, 1000)).max() < 0.07 and len(below(rain(), 500)) == 5 * RATE


def test_the_mixer_never_clips_and_never_grows():
    mixer, dice = Mixer(), random.Random(1)
    done = threading.Event()

    def feed():
        while not done.is_set():
            assert mixer.mix(512).shape in ((512, 2), (512, 8))

    ear = threading.Thread(target=feed)
    ear.start()
    for n in range(3000):
        mixer.start(Voice(np.full(dice.randint(1, 4000), 1.0, dtype=np.float32), np.ones(mixer.ways, dtype=np.float32), dice.randint(-3000, 0)))
        assert len(mixer._voices) <= MOST
        if n % 500 == 499:
            mixer.spread(8 if mixer.ways == 2 else 2)  # somebody changes it meanwhile
    mixer.spread(2)
    done.set()
    ear.join()
    mixer.mix(4000)
    mixer.start(Voice(np.ones(100, dtype=np.float32), np.array((9, -9), dtype=np.float32)))
    out = mixer.mix(200)
    assert 31000 < out[0, 0] <= 32000 and out[0, 1] < -31000 and not out[150].any()


def test_reading_a_wave():
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(RATE)
        out.writeframes(np.array([0, 16384, -32768], dtype=np.int16).tobytes())
    assert read(file.getvalue()).tolist() == [0.0, 0.5, -1.0]
