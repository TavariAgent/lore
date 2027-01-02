"""The base surface and its signatures. Integers only: this is what gets agreed.

`terrain.grow` is the whole landscape. Bump GENERATOR_VERSION whenever its
result changes, so stored edits know which ground they sit on.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from . import terrain
from .biomes import pack
from .ring import I64
from .segments import QUADS, STRIDES

type U64 = npt.NDArray[np.uint64]
type I32 = npt.NDArray[np.int32]

GENERATOR_VERSION: Final = 9

_GOLDEN: Final = np.uint64(0x9E3779B97F4A7C15)
_MUL_A: Final = np.uint64(0xBF58476D1CE4E5B9)
_MUL_B: Final = np.uint64(0x94D049BB133111EB)
_S30, _S27, _S31 = np.uint64(30), np.uint64(27), np.uint64(31)


def mix(value: U64) -> U64:
    """SplitMix64. Unsigned wraparound, so every machine gets the same bits."""
    value = value + _GOLDEN
    value = (value ^ (value >> _S30)) * _MUL_A
    value = (value ^ (value >> _S27)) * _MUL_B
    return value ^ (value >> _S31)


@dataclass(frozen=True, slots=True)
class Patch:
    """A batch of generated segments. Row i of every array is one segment."""

    address: I64  # (n, 3) level, x, y
    heights: I32  # (n, 34, 34) corners, with one extra all round for slopes
    climate: I32  # (n, 34, 34) humidity, mountain and ravine, packed by biomes.pack
    water: I32  # (n, 34, 34) how high water stands there
    quads: U64  # (n, 31, 31) signature per mesh quad
    signature: U64  # (n,) signature per segment


def generate(seed: int, address: I64) -> Patch:
    """Grow a batch of segments from nothing but the seed and their addresses."""
    level, sx, sy = address[:, 0], address[:, 1], address[:, 2]
    stride = np.asarray(STRIDES, dtype=np.int64)[level]
    along = np.arange(-1, QUADS + 2, dtype=np.int64)
    # Global corners: neighbours ask for the very same quad corners, so seams cannot open.
    axis_x = (sx[:, None] * QUADS + along) * stride[:, None]
    axis_y = (sy[:, None] * QUADS + along) * stride[:, None]
    shape = (len(address), QUADS + 3, QUADS + 3)
    x = np.broadcast_to(axis_x[:, None, :], shape)
    y = np.broadcast_to(axis_y[:, :, None], shape)
    heights = np.empty(shape, dtype=np.int32)
    climate = np.empty(shape, dtype=np.int32)
    water = np.empty(shape, dtype=np.int32)
    for each in sorted({int(one) for one in level}):
        rows = level == each
        land = terrain.grow(seed, x[rows], y[rows], STRIDES[each])
        heights[rows], climate[rows], water[rows] = land.height, pack(land), land.water

    # The extra ring belongs to the neighbours, so it is drawn but not signed.
    x, y = x[:, 1:-1, 1:-1], y[:, 1:-1, 1:-1]
    inner = heights[:, 1:-1, 1:-1].astype(np.int64) << 24 | climate[:, 1:-1, 1:-1]
    inner = inner * 31 + water[:, 1:-1, 1:-1]
    h = inner.astype(np.uint64)
    root = np.array([seed & (1 << 64) - 1], dtype=np.uint64)
    root = mix(mix(root) ^ np.uint64(GENERATOR_VERSION))
    quads = mix(root ^ level.astype(np.uint64))[:, None, None]
    parts = (
        x[:, :-1, :-1].astype(np.uint64),
        y[:, :-1, :-1].astype(np.uint64),
        h[:, :-1, :-1],
        h[:, :-1, 1:],
        h[:, 1:, :-1],
        h[:, 1:, 1:],
    )
    for part in parts:
        quads = mix(quads ^ part)
    # Each quad already holds its own address, so a plain sum keeps position.
    # It also means one changed tile updates the total without a full re-hash.
    return Patch(address, heights, climate, water, quads, mix(quads.sum(axis=(1, 2), dtype=np.uint64)))


def agree(client: U64, server: U64) -> npt.NDArray[np.bool_]:
    """The handshake: which segments did both sides grow identically?"""
    return np.equal(client, server)
