"""Sounds of our own, one for every name in `kit.SOUNDS`: sums of sines and sifted noise, and nothing recorded.

They are heard where the bought ones are not: in a browser, and by whoever runs the game out of the repository. `made` always gives the same sound for a name, and more
than one where it is heard often, so that they take turns.
"""

import math
from collections.abc import Callable, Sequence
from typing import Final

import numpy as np
import numpy.typing as npt

type F32 = npt.NDArray[np.float32]

RATE: Final = 44_100
WOOD: Final = (1.0, 1.0, 1.0), (3.93, 0.28, 0.35), (9.2, 0.10, 0.15)  # how high, how loud and how long each part of a struck bar is
METAL: Final = (1.0, 1.0, 1.0), (2.76, 0.62, 0.7), (5.40, 0.42, 0.45), (8.93, 0.22, 0.3)
GLASS: Final = (1.0, 1.0, 1.0), (2.0, 0.25, 0.6), (3.01, 0.18, 0.4), (4.17, 0.09, 0.25)


def _wave(made_of: npt.ArrayLike) -> F32:
    return np.asarray(made_of, dtype=np.float32)


def _time(long: float) -> F32:
    out: F32 = np.arange(round(long * RATE), dtype=np.float32) / np.float32(RATE)
    return out


def _swell(long: float, rise: float, fall: float) -> F32:
    """Up in `rise` seconds, and from there down to a third in every `fall`. It ends in silence, so that nothing clicks."""
    at = _time(long)
    out: F32 = np.minimum(at / max(rise, 1e-4), 1.0) * np.exp(-np.maximum(at - rise, 0.0) / fall) * np.minimum((long - at) / min(0.02, long / 4), 1.0)
    return out.astype(np.float32)


def _sing(high: npt.ArrayLike, long: float, parts: Sequence[float] = (1.0,)) -> F32:
    """A voice that may slide: `high` in waves a second, at every moment, and how loud each of its overtones is."""
    turn = np.cumsum(np.broadcast_to(np.asarray(high, dtype=np.float64), round(long * RATE))) * (math.tau / RATE)
    out: F32 = sum((loud * np.sin(turn * (i + 1)) for i, loud in enumerate(parts)), np.zeros(len(turn))).astype(np.float32)
    return out


def _slide(first: float, last: float, long: float, bend: float = 1.0) -> F32:
    out: F32 = (first * (last / first) ** ((_time(long) / long) ** bend)).astype(np.float32)
    return out


def _hiss(long: float, low: float, high: float, seed: int) -> F32:
    """Noise between two heights, with soft edges, about as loud as a voice."""
    count = round(long * RATE)
    heights = np.fft.rfftfreq(count, 1 / RATE)
    sieve = 1 / (1 + (heights / high) ** 6) * (1 - 1 / (1 + (heights / low) ** 4))
    noise = np.fft.irfft(np.fft.rfft(np.random.default_rng(seed).normal(size=count)) * sieve, count)
    out: F32 = (noise / (noise.std() * 1.6)).astype(np.float32)
    return out


def _gust(long: float, first: float, last: float, seed: int, wide: float = 1.7) -> F32:
    """Noise that slides: five of them, each handing over to the next."""
    at, out = _time(long) / long, np.zeros(round(long * RATE), dtype=np.float32)
    for i in range(5):
        middle = first * (last / first) ** (i / 4)
        out += _hiss(long, middle / wide, middle * wide, seed + i) * np.exp(-((at - i / 4) / 0.2) ** 2)
    return out


def _struck(high: float, long: float, ring: float, parts: Sequence[tuple[float, float, float]] = WOOD) -> F32:
    out = np.zeros(round(long * RATE), dtype=np.float32)
    for above, loud, lasts in parts:
        if high * above < 16_000:
            out += _sing(high * above, long) * _swell(long, 0.002, ring * lasts) * np.float32(loud)
    return out


def _tune(notes: Sequence[tuple[float, float]], long: float, ring: float, parts: Sequence[tuple[float, float, float]] = GLASS, base: float = 523.25) -> F32:
    """Struck notes: when each begins, and how many half tones above `base` it is."""
    out = np.zeros(round(long * RATE), dtype=np.float32)
    for when, tone in notes:
        begin = round(when * RATE)
        note = _struck(base * 2 ** (tone / 12), long - when, ring, parts)[: len(out) - begin]
        out[begin : begin + len(note)] += note
    return out


def _crumbs(long: float, many: int, low: float, high: float, seed: int, lasts: float = 0.012, early: float = 1.6) -> F32:
    """Many small knocks, most of them soon: things that break, or drops that fall."""
    luck, out = np.random.default_rng(seed), np.zeros(round(long * RATE), dtype=np.float32)
    size = round(lasts * 5 * RATE)
    for _ in range(many):
        begin = int(luck.random() ** early * (len(out) - size))
        at = _time(lasts * 5)
        out[begin : begin + size] += np.sin(math.tau * low * (high / low) ** luck.random() * at + luck.random() * 6).astype(np.float32) * np.exp(-at / lasts) * np.float32(luck.random())
    return out


def _thump(first: float, last: float, long: float, fall: float) -> F32:
    return _sing(_slide(first, last, long, 0.5), long) * _swell(long, 0.002, fall)


# Each of them. `turn` is 0, 1 or 2, and makes it another of the same.


def _swing(turn: int) -> F32:
    return _gust(0.17, 700 + 90 * turn, 3200 + 300 * turn, 10 + 7 * turn) * _swell(0.17, 0.08, 0.035)


def _stab(turn: int) -> F32:
    return _gust(0.10, 2600, 6500 + 700 * turn, 40 + 7 * turn) * _swell(0.10, 0.035, 0.02)


def _cut(turn: int) -> F32:
    wet = _hiss(0.32, 260, 1500, 60 + turn) * (0.5 + 0.5 * np.sin(_time(0.32) * (150 + 20 * turn))) * _swell(0.32, 0.01, 0.07)
    return (_thump(260 - 30 * turn, 85, 0.32, 0.09) * np.float32(0.9) + wet * np.float32(0.55)).astype(np.float32, copy=False)


def _burst(_turn: int) -> F32:
    return _sing(_slide(420, 1500, 0.10, 1.4), 0.10, (1.0, 0.25)) * _swell(0.10, 0.004, 0.035)


def _countered(_turn: int) -> F32:
    return _wave(_thump(230, 55, 0.5, 0.09) + _struck(1180, 0.5, 0.12, METAL) * np.float32(0.4) + _hiss(0.5, 900, 6000, 80) * _swell(0.5, 0.001, 0.018))


def _blocked(turn: int) -> F32:
    return _wave(_struck(440 + 65 * turn, 0.7, 0.16, METAL) + _hiss(0.7, 1500, 7000, 90 + turn) * _swell(0.7, 0.001, 0.008) + _thump(170, 80, 0.7, 0.03) * np.float32(0.6))


def _dodged(turn: int) -> F32:
    return _gust(0.42, 420, 2300 + 300 * turn, 100 + 7 * turn) * _swell(0.42, 0.2, 0.08)


def _hurt(turn: int) -> F32:
    return (_thump(210 - 20 * turn, 52, 0.24, 0.05) * np.float32(1.3) + _hiss(0.24, 250, 1700, 120 + turn) * _swell(0.24, 0.001, 0.02)).astype(np.float32, copy=False)


def _knocked_out(_turn: int) -> F32:
    high = _slide(430, 62, 0.75, 0.8) * (1 + 0.03 * np.sin(_time(0.75) * 40))
    return _sing(high, 0.75, (1.0, 0.4, 0.28, 0.12)) * _swell(0.75, 0.01, 0.4)


def _level(turn: int) -> F32:
    return _tune(((0.0, 0), (0.07, 4), (0.14, 7), (0.21, 12), (0.21, 16 + 3 * turn)), 1.0, 0.24)


def _quest(_turn: int) -> F32:
    return _tune(((0.0, -5), (0.11, 0), (0.22, 4), (0.33, 7), (0.50, 12), (0.50, 4), (0.50, 7)), 1.5, 0.34)


def _skill(_turn: int) -> F32:
    return _tune(((0.0, 7), (0.09, 14), (0.18, 19), (0.24, 26)), 1.1, 0.26)


def _wield(_turn: int) -> F32:
    return (_hiss(0.08, 1800, 6500, 140) * _swell(0.08, 0.001, 0.005) + _struck(1250, 0.08, 0.012) * np.float32(0.7)).astype(np.float32, copy=False)


def _no(_turn: int) -> F32:
    return (_thump(150, 92, 0.24, 0.05) + _sing(131, 0.24, (0.3, 0.2, 0.12)) * _swell(0.24, 0.004, 0.05)).astype(np.float32, copy=False)


def _sit(_turn: int) -> F32:
    chord = sum((_sing(261.6 * 2 ** (tone / 12) * lean, 1.6) for tone in (0, 7, 14) for lean in (0.997, 1.003)), np.zeros(round(1.6 * RATE), dtype=np.float32))
    return _wave(chord * _swell(1.6, 0.5, 0.35) * np.float32(0.25) + _tune(((0.15, 19), (0.33, 24), (0.52, 26), (0.74, 31)), 1.6, 0.3) * np.float32(0.22))


def _spirit(_turn: int) -> F32:
    return _struck(523.25, 0.8, 0.16)


def _lost(_turn: int) -> F32:
    return _wave(_sing(_slide(760, 210, 0.6), 0.6, (1.0, 0.3)) * _swell(0.6, 0.01, 0.17) + _gust(0.6, 4200, 600, 160) * _swell(0.6, 0.01, 0.14) * np.float32(0.4))


def _offer(turn: int) -> F32:
    luck = np.random.default_rng(170 + turn)
    motes = [(i * 0.045 + float(luck.random()) * 0.02, float(luck.choice((12, 14, 16, 19, 21, 24, 26, 28))) + i * 0.4) for i in range(11)]
    return _wave(_tune(motes, 1.0, 0.11) * np.float32(0.6) + _gust(1.0, 900, 5200, 180 + turn) * _swell(1.0, 0.42, 0.1) * np.float32(0.4))


def _still(_turn: int) -> F32:
    high = _slide(740, 185, 1.1, 0.7)
    return (_sing(high, 1.1, (1.0, 0.2)) + _sing(high * np.float32(1.012), 1.1)) * _swell(1.1, 0.05, 0.45)


def _cleansed(_turn: int) -> F32:
    return _tune(((0.0, -12), (0.06, 0), (0.12, 4), (0.18, 7), (0.24, 11), (0.30, 14), (0.44, 19)), 1.7, 0.42)


def _laugh(turn: int) -> F32:
    high = _slide(560 + 50 * turn, 700 + 60 * turn, 0.085, 0.6)
    return _sing(high, 0.085, (0.7, 1.0, 0.35, 0.15)) * _swell(0.085, 0.008, 0.03)


def _crossed(_turn: int) -> F32:
    high, shake = _slide(330, 208, 0.9), 0.65 + 0.35 * np.sin(_time(0.9) * 55)
    return ((_sing(high, 0.9, (1.0, 0.5, 0.3)) + _sing(high * np.float32(1.06), 0.9, (1.0, 0.5, 0.3))) * _swell(0.9, 0.03, 0.3) * shake).astype(np.float32)


def _sworn(turn: int) -> F32:
    out = np.zeros(round(1.6 * RATE), dtype=np.float32)
    for when, tone, lasts in ((0.0, 0, 0.13), (0.15, 0, 0.13), (0.30, 7, 0.2), (0.52, 5 if turn else 4, 0.16), (0.70, 12, 0.9), (0.70, 7, 0.9), (0.70, 4, 0.9)):
        begin, high = round(when * RATE), 261.6 * 2 ** (tone / 12)
        note = _sing(high, lasts, (1.0, 0.75, 0.55, 0.38, 0.24, 0.14)) * _swell(lasts, 0.025, lasts * 0.6)
        out[begin : begin + len(note)] += note[: len(out) - begin]
    return out


def _mourned(_turn: int) -> F32:
    high = _slide(880, 392, 1.2) * (1 + 0.025 * np.sin(_time(1.2) * 34))
    return _wave(_sing(high, 1.2, (1.0, 0.12)) * _swell(1.2, 0.12, 0.4) + _gust(1.2, 2600, 900, 200) * _swell(1.2, 0.2, 0.35) * np.float32(0.3))


def _gather(_turn: int) -> F32:
    at = _time(0.85)
    return (_sing(_slide(196, 880, 0.85, 1.5), 0.85, (1.0, 0.35, 0.15)) * (0.75 + 0.25 * np.sin(at * (60 + 70 * at))) * _swell(0.85, 0.66, 0.06)).astype(np.float32)


def _throw(turn: int) -> F32:
    return (_gust(0.42, 2600 + 300 * turn, 500, 210 + 7 * turn) * _swell(0.42, 0.02, 0.10) + _thump(190, 70, 0.42, 0.12) * np.float32(0.7)
            + _hiss(0.42, 90, 420, 230 + turn) * _swell(0.42, 0.04, 0.12) * np.float32(0.6)).astype(np.float32, copy=False)


def _explode(turn: int) -> F32:
    return (_thump(150 - 15 * turn, 34, 0.7, 0.16) * np.float32(1.3) + _hiss(0.7, 60, 900 + 150 * turn, 240 + turn) * _swell(0.7, 0.003, 0.12)
            + _hiss(0.7, 900, 5000, 250 + turn) * _swell(0.7, 0.001, 0.025) * np.float32(0.7)).astype(np.float32, copy=False)


def _blast(_turn: int) -> F32:
    return _wave((_thump(120, 26, 1.3, 0.35) * np.float32(1.3) + _hiss(1.3, 50, 1100, 260) * _swell(1.3, 0.004, 0.3) + _hiss(1.3, 700, 6000, 261) * _swell(1.3, 0.001, 0.09)
            + _crumbs(1.3, 90, 250, 2600, 262, early=1.0) * np.float32(0.4)))


def _dig(turn: int) -> F32:
    return _wave(_crumbs(0.5, 80, 200, 3000, 270 + turn, 0.009) * np.float32(0.8) + _hiss(0.5, 250, 2600, 275 + turn) * _swell(0.5, 0.004, 0.07) * np.float32(0.8) + _thump(130, 60, 0.5, 0.05))


def _grass(turn: int) -> F32:
    at = _time(0.13)
    return (_hiss(0.13, 1900, 7500 - 900 * turn, 280 + turn) * (np.exp(-((at - 0.025) / 0.013) ** 2) + 0.55 * np.exp(-((at - 0.07 - 0.008 * turn) / 0.018) ** 2))).astype(np.float32)


def _stone(turn: int) -> F32:
    return (_thump(240 + 25 * turn, 110, 0.13, 0.014) + _hiss(0.13, 500, 3200, 290 + turn) * _swell(0.13, 0.001, 0.011) * np.float32(0.7)).astype(np.float32, copy=False)


def _wade(turn: int) -> F32:
    return (_hiss(0.34, 700, 5200, 300 + turn) * _swell(0.34, 0.025, 0.055) + _crumbs(0.34, 16, 500, 2200, 304 + turn, 0.014) * np.float32(0.6)).astype(np.float32, copy=False)


def _jump(turn: int) -> F32:
    return _wave(_sing(_slide(210 + 15 * turn, 400 + 20 * turn, 0.15), 0.15, (1.0, 0.15)) * _swell(0.15, 0.02, 0.05) + _hiss(0.15, 600, 2600, 310 + turn) * _swell(0.15, 0.03, 0.03) * np.float32(0.3))


def _land(turn: int) -> F32:
    return _wave(_thump(130 - 12 * turn, 48, 0.2, 0.045) * np.float32(1.2) + _hiss(0.2, 200, 1400, 320 + turn) * _swell(0.2, 0.002, 0.02) * np.float32(0.5))


def _leap(turn: int) -> F32:
    at = _time(0.42)
    high = (170 + 20 * turn) * (1 + 1.7 * np.sin(np.minimum(at / 0.42, 1) * math.pi * 0.8)) * (1 + 0.10 * np.sin(at * 95) * np.exp(-at * 4))
    return _sing(high.astype(np.float32), 0.42, (1.0, 0.3, 0.1)) * _swell(0.42, 0.01, 0.15)


def _alert(_turn: int) -> F32:
    return _tune(((0.0, 14), (0.075, 20)), 0.26, 0.06, ((1.0, 1.0, 1.0), (3.0, 0.3, 0.8)))


def _emerge(turn: int) -> F32:
    out, bubble = _wade(turn + 5), _burst(0) * np.float32(0.6)
    begin = round(0.12 * RATE)
    out[begin : begin + len(bubble)] += bubble
    return out


def _rumble(_turn: int) -> F32:
    slow = 0.7 + 0.3 * np.sin(_time(1.9) * 17) * np.sin(_time(1.9) * 5.3)
    return ((_hiss(1.9, 45, 330, 330) + _crumbs(1.9, 90, 150, 1300, 331, 0.02, 1.0) * 0.5) * _swell(1.9, 0.45, 0.6) * slow).astype(np.float32)


def _overflow(_turn: int) -> F32:
    at = _time(1.1)
    high = _slide(125, 66, 1.1) * (1 + 0.04 * np.sin(at * 47))
    throat = _sing(high, 1.1, (0.7, 1.0, 0.8, 0.75, 0.5, 0.45, 0.3, 0.2)) * (0.65 + 0.35 * np.sin(at * 190))
    return ((throat * 0.5 + _hiss(1.1, 180, 1300, 340) * 0.6) * _swell(1.1, 0.12, 0.4)).astype(np.float32)


_EACH: Final[dict[str, tuple[Callable[[int], F32], int, float]]] = {  # how it is made, how many take turns, and how loud it is while it is loudest
    "swing": (_swing, 3, 0.26), "stab": (_stab, 2, 0.20), "cut": (_cut, 2, 0.38), "burst": (_burst, 1, 0.50), "countered": (_countered, 1, 0.30), "blocked": (_blocked, 2, 0.26),
    "dodged": (_dodged, 2, 0.26), "hurt": (_hurt, 3, 0.42), "knocked out": (_knocked_out, 1, 0.50), "level": (_level, 2, 0.24), "quest": (_quest, 1, 0.26), "skill": (_skill, 1, 0.22),
    "wield": (_wield, 1, 0.15), "no": (_no, 1, 0.36), "sit": (_sit, 1, 0.42), "spirit": (_spirit, 1, 0.32), "lost": (_lost, 1, 0.38), "offer": (_offer, 2, 0.22),
    "still": (_still, 1, 0.34), "cleansed": (_cleansed, 1, 0.26), "laugh": (_laugh, 3, 0.26), "crossed": (_crossed, 1, 0.44), "sworn": (_sworn, 2, 0.34), "mourned": (_mourned, 1, 0.26),
    "gather": (_gather, 1, 0.34), "throw": (_throw, 2, 0.32), "explode": (_explode, 3, 0.42), "blast": (_blast, 1, 0.44), "dig": (_dig, 2, 0.32), "grass": (_grass, 2, 0.18),
    "stone": (_stone, 3, 0.24), "wade": (_wade, 2, 0.28), "jump": (_jump, 2, 0.44), "land": (_land, 2, 0.36), "leap": (_leap, 2, 0.44), "alert": (_alert, 1, 0.26),
    "emerge": (_emerge, 2, 0.30), "rumble": (_rumble, 1, 0.36), "overflow": (_overflow, 1, 0.36)}
_MOMENT: Final = RATE // 20


def _at(wave: F32, loud: float) -> F32:
    """As loud as that over its loudest twentieth of a second. A sharp knock leans rather than being cut off."""
    power = np.concatenate(([0.0], np.cumsum(wave.astype(np.float64) ** 2)))
    span = min(_MOMENT, len(wave))
    out: F32 = np.tanh(wave * (loud / math.sqrt(float((power[span:] - power[:-span]).max()) / span + 1e-12))).astype(np.float32)
    return out


def made(name: str) -> list[F32]:
    """Each way it may sound, or nothing if we have none of that name."""
    if name not in _EACH:
        return []
    make, turns, loud = _EACH[name]
    return [_at(make(turn), loud) for turn in range(turns)]
