"""What is compiled gives the same as NumPy, to the last bit. The rock of cliffs has such a test in test_cliffs.py."""
import numpy as np
import pytest

from world_base.world import edges, kernels, noise, terrain
from world_base.world.ring import FACE_STEPS

pytestmark = pytest.mark.skipif(not kernels.there, reason="Numba is not installed")


def both(monkeypatch, rule):
    """What comes out compiled, and what comes out of NumPy."""
    out = []
    for on in (True, False):
        monkeypatch.setattr(kernels, "on", [on])
        out.append(rule())
    return out


@pytest.mark.parametrize("many", (1, 441, 20_000))
def test_noise_is_the_same(monkeypatch, many):
    dice = np.random.default_rng(many)
    x, y = dice.integers(-FACE_STEPS // 9, FACE_STEPS, (2, many))
    for rule in (noise.perlin, noise.perlins, noise.simplex, noise.scatter):
        for seed, salt, quads in ((2026, 3, 2640), (7, 9, 241), (1 << 60, 61, 33), (0, 0, 1)):
            one, two = both(monkeypatch, lambda: np.array(rule(seed, salt, x, y, quads)))
            assert np.array_equal(one, two) and np.ptp(one) > 0 or many == 1


def test_noise_takes_arrays_of_any_shape(monkeypatch):
    """Rows against columns, every other one, and some that nobody may write to."""
    x = np.arange(100) * (7 << 9)
    x.flags.writeable = False
    for a, b in ((x[:, None], x[None, :]), (x[::2], x[::-2]), (x.reshape(-1, 2), x.reshape(-1, 2)), (x[:0], x[:0])):
        one, two = both(monkeypatch, lambda: noise.simplex(5, 6, a, b, 11))
        assert np.array_equal(one, two) and one.shape == np.broadcast_shapes(a.shape, b.shape)


@pytest.mark.parametrize("step", (1, 240))
def test_land_is_the_same(monkeypatch, step):
    at = np.meshgrid(7169393 + np.arange(40) * step, 9340375 + np.arange(40) * step)
    one, two = both(monkeypatch, lambda: terrain.grow(2026, *at, step))
    for part in ("height", "humidity", "mountain", "ravine", "water"):
        assert np.array_equal(getattr(one, part), getattr(two, part)), part


@pytest.mark.parametrize("shape", ((3, 9, 4), (5, 5, 5), (18, 18, 20)))
def test_edges_and_triangles_are_the_same(monkeypatch, shape):
    dice, cells = np.random.default_rng(3), tuple(each - 1 for each in shape)
    for full in (0, 0.05, 0.5, 0.97, 1):
        for low, high in (((True, True), (False, False)), ((False, True), (True, False)), ((True, True), (True, True))):
            solid, bevel = dice.random(shape) < full, dice.integers(0, 120, cells)
            for shift in (None, dice.integers(-90, 90, (*cells, 3)).astype(np.int32)):
                one, two = both(monkeypatch, lambda: (*edges.stitched(solid, bevel, 512, low, high, shift), edges.wall(solid, lambda at: at.sum(1) % 99, 512, low, high, shift)))
                assert all(np.array_equal(a, b) and a.dtype == b.dtype for a, b in zip(one, two, strict=True))
