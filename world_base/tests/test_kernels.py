"""What is compiled gives the same as NumPy, to the last bit. The rock of cliffs has such a test in test_cliffs.py."""
import subprocess
import sys

import numpy as np
import pytest

from world_base.world import edges, field, kernels, noise, terrain
from world_base.world.cells import CHUNK, CHUNK_BITS, Removal
from world_base.world.ring import FACE_QUADS, FACE_STEPS, QUAD_BITS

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


def places():
    """Some of everything: giants, walls between them, edges, corners, both poles, the volcano, and anywhere at all."""
    half, dice = FACE_QUADS // 2, np.random.default_rng(5)
    cone = terrain.volcano(2026)
    found = [(cone.x - 2000, cone.y - 2000, 200, 1), (cone.x - 2000, cone.y - 2000, 200, 8)]
    found += [(2 * FACE_QUADS * face + half + east, half, 700, stride) for face in (4, 5) for east in (0, 1_250_000, 1_600_000) for stride in (1, 16)]
    found += [(2 * FACE_QUADS * face + x, y, 800, 4) for face in (0, 3, 5) for x, y in ((-9000, half), (FACE_QUADS - 9000, half), (half, -9000), (-9000, -9000), (900_000, 300_000))]
    for each in terrain.giants(2026, half, half, 1_000_000)[:6]:
        found += [(each.x - each.wide // 2, each.y + each.wide // 5, 1, 1), (each.x - 120_000, each.y - 120_000, 12_000, 64)]
    return found + [(*(int(at) for at in dice.integers(0, FACE_QUADS, 2)), stride, stride) for stride in (1, 2, 4, 16, 64, 256, 1024) for _ in range(3)]


def test_all_land_is_the_same(monkeypatch):
    seen = dict.fromkeys(("height", "humidity", "mountain", "ravine", "water", "cold"), 0)
    for x, y, step, stride in places():
        at = np.meshgrid(x + np.arange(20) * step, y + np.arange(20) * step, indexing="ij")
        one, two = both(monkeypatch, lambda: terrain.grow(2026, *at, stride))
        for part in seen:
            assert np.array_equal(getattr(one, part), getattr(two, part)), (part, x, y, step, stride)
            seen[part] += np.count_nonzero(getattr(one, part))
    assert min(seen.values()) > 9


def test_lakes_are_the_same(monkeypatch):
    wet = 0
    for lake in terrain.lakes_near(2026, 7169393, 9340375, 40_000)[:5]:
        at = np.meshgrid(lake.x + np.arange(-30, 30) * (lake.wide // 12 + 1), lake.y + np.arange(-30, 30) * (lake.wide // 12 + 1))
        one, two = both(monkeypatch, lambda: terrain.grow(2026, *at))
        assert np.array_equal(one.height, two.height) and np.array_equal(one.water, two.water)
        wet += np.count_nonzero(one.water)
    assert wet > 1000


def test_hollows_are_the_same(monkeypatch):
    """Cells, edges and triangles to the step, and what goes into the ground or comes out of it. Light and shade may differ in the last place of a float."""
    dice, top = np.random.default_rng(4), int(terrain.grow(2026, *np.meshgrid([7169393], [9340375])).height[0, 0])
    x, y = 7169393 << QUAD_BITS, 9340375 << QUAD_BITS
    column, floor = (x >> CHUNK_BITS, y >> CHUNK_BITS), (top >> CHUNK_BITS) - 3
    for holes in (1, 5, 30):
        balls = [Removal(*(int(at) for at in dice.integers(0, CHUNK, 2)), top - int(dice.integers(-2, 30)) * 1024, int(dice.integers(600, 5000))) for _ in range(holes)]
        stack = {}
        for ball in (Removal((column[0] << CHUNK_BITS) + ball.x, (column[1] << CHUNK_BITS) + ball.y, ball.z, ball.radius) for ball in balls):
            for chunk in {(*column, floor + n) for n in range(5)}:
                stack[chunk] = (*stack.get(chunk, ()), ball)
        for before in (stack, {}):
            one, two = both(monkeypatch, lambda: field.cut(2026, column, range(floor, floor + 5), stack, before))
            assert np.array_equal(one.vertices[:, :3], two.vertices[:, :3]) and len(one.vertices) > 100
            assert np.abs(one.vertices - two.vertices).max() < 1e-4
            assert (one.opened, one.soil, one.rock, one.base) == (two.opened, two.soil, two.rock, two.base) and (one.rock > 0) == (not before)


def test_what_grows_is_gathered_the_same(monkeypatch):
    from world_base.view.gather import PARTS, Gatherer
    from world_base.world.plots import LEVELS, STANDS

    dice, plots = np.random.default_rng(8), {}
    for i in range(-6, 7):
        for j in range(-6, 7):
            rows = np.zeros((int(dice.integers(0, 90)), STANDS + LEVELS), dtype=np.int64)
            many = len(rows)
            rows[:, :2] = dice.integers(0, 1 << 17, (many, 2)) + (i << 17, j << 17)
            rows[:, 2], rows[:, 3], rows[:, 4] = dice.integers(0, 90_000, many), dice.integers(0, PARTS // 3, many), dice.integers(0, 4, many)
            rows[:, 5], rows[:, 6], rows[:, 7:] = dice.integers(0, 4, many), dice.random(many) < 0.9, dice.integers(0, 90_000, (many, LEVELS - 1))
            plots[False, i, j] = rows
    live = {(int(level), int(x), int(y)) for level, x, y in dice.integers((0, -6, -6), (5, 6, 6), (150, 3))}
    gatherer = Gatherer(dice.random(PARTS) * 9)
    for x, y, land in ((0, 0, live), (90_000, -70_000, live), (0, 0, set()), (1 << 30, 0, live)):
        one, two = both(monkeypatch, lambda: gatherer.gather(plots, x, y, land, 140))
        assert all(np.array_equal(a, b) for a, b in zip(one, two, strict=True))
        assert (len(one.spots) > 100) == (land is live and x < 1 << 30)


def test_what_is_kept_on_disk_goes_by_what_went_into_it():
    """With a new version of the game, a number in another file may be another."""
    code, rule = "def rule(x): return x * WIDE + below(x)", {}
    marks = set()
    for wide, below in ((3, kernels._ease), (4, kernels._ease), (3, kernels._luck), (np.arange(3), kernels._ease), (np.arange(4), kernels._ease)):
        rule = {"WIDE": wide, "below": below}
        exec(code, rule)
        marks.add(kernels._mark(rule["rule"]))
        assert kernels._mark(rule["rule"]) in marks
    assert len(marks) == 5


def test_nobody_waits_while_they_are_compiled():
    code = """
from threading import Event
from world_base.world import kernels
go, seen = Event(), []
def rule():
    seen.append(kernels.on[0])
    go.wait()
one = kernels.warm(rule)
seen.append(kernels.on[0])
go.set()
one.join()
print(seen.count(True) == seen.count(False) == 1 and kernels.on[0] and kernels.warm(rule) is one)
"""
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.split() == ["True"]
