"""The graphics card and NumPy have to grow the same broad land, to the bit."""

import re
from collections.abc import Iterator

import numpy as np
import pytest

pytest.importorskip("moderngl")

from world_base.view import bedrock  # noqa: E402
from world_base.view.bedrock import Bedrock, expected, own, read  # noqa: E402
from world_base.world import terrain  # noqa: E402
from world_base.world.biomes import find_home  # noqa: E402
from world_base.world.ring import FACE_QUADS, QUAD_BITS  # noqa: E402
from world_base.world.segments import COUNT, QUADS, STRIDES  # noqa: E402
from world_base.world.surface import generate  # noqa: E402

SEED = 2026
HOME = tuple(each >> QUAD_BITS for each in find_home(SEED))
LEVELS = range(len(STRIDES))
NAMES = (("height", "climate", "water", "again"), ("land", "highland", "hills", "calm"), ("crest", "bite", "belt", "humidity"), ("east", "north", "surface", "ranges"))


def test_the_page_compiles_the_very_same_text(ctx, monkeypatch):
    asked = []
    monkeypatch.setattr(bedrock.gl.Program, "_make", lambda self: asked.append(self._texts) or original(self))
    vertex, fragment = bedrock.ahead()
    Bedrock(ctx, SEED).release()
    assert asked == [(vertex, fragment)] and vertex.startswith("#version")


original = bedrock.gl.Program._make


def around(level, x, y, reach=1):
    """The segments of a level round a place, in quads."""
    wide = QUADS * STRIDES[level]
    return [(level, x // wide + i, y // wide + j) for i in range(-reach, reach + 1) for j in range(-reach, reach + 1)]


def differences(ctx, seed, keys) -> Iterator[str]:
    """What the card says otherwise, and by how much."""
    rock = Bedrock(ctx, seed, more=True)
    target, pages = rock.sheets(len(keys))
    rock.lay(target, list(enumerate(keys)))
    got = [read(page) for page in pages]
    for slot, key in enumerate(keys):
        for sheet, right, names in zip(got, expected(seed, key), NAMES, strict=True):
            for part, name in enumerate(names):
                off = np.abs(sheet[slot, ..., part].astype(np.int64) - right[..., part])
                if off.any():
                    yield f"{name} of {key}: {np.count_nonzero(off)} corners, by up to {off.max()}"
    target.release()
    for page in pages:
        page.release()
    rock.release()


@pytest.mark.parametrize("level", LEVELS)
def test_every_size_on_every_face(ctx, level):
    """Anywhere, and at the edges and corners of all six: the poles are the middles of the last two."""
    rng, last = np.random.default_rng(level), COUNT[level] - 1
    keys = []
    for face in range(6):
        some = [(int(a), int(b)) for a, b in rng.integers(0, last + 1, (14, 2))]
        some += [(0, 0), (last, last), (0, last), (last, 0), (0, last // 3), (last // 3, last), (last // 2, last // 2)]
        keys += [(level, 2 * face * COUNT[level] + x, y) for x, y in some]
    seen = [expected(SEED, key) for key in keys]
    assert any((sheet[0][..., 0] < 0).any() for sheet in seen)  # there are seas among them, and mountains wherever they are not finer than the corners
    assert any((sheet[3][..., 3] > 0).any() for sheet in seen) == (terrain.PEAKS[0][0] >= 3 * STRIDES[level])
    assert not list(differences(ctx, SEED, keys))


@pytest.mark.parametrize("level", LEVELS)
def test_giants_from_foot_to_top(ctx, level):
    great = terrain.giants(SEED, *HOME, 4_000_000)[:3]
    assert len(great) == 3
    keys = [key for each in great for spot in ((each.x, each.y), (each.x + each.wide // 2, each.y), (each.x, each.y - each.wide)) for key in around(level, *spot)]
    keys = list(dict.fromkeys(keys))
    if level < 5:
        assert max(expected(SEED, key)[0][..., 0].max() for key in keys) > 20_000 * terrain.M
    assert not list(differences(ctx, SEED, keys))


def joined(seed, face=0):
    """Some walls of a face, from the squares round its middle outwards."""
    own_, found, middle = terrain.seed_of(seed, face), {}, FACE_QUADS // terrain.GIANTS // 2
    for i in range(middle - 12, middle + 12, 2):
        for j in range(middle - 12, middle + 12, 2):
            for wall in terrain.walls_of(own_, i, j):
                found[wall.one.x, wall.one.y, wall.other.x, wall.other.y] = wall
    return list(found.values())


@pytest.mark.parametrize("level", LEVELS)
def test_walls_from_one_giant_to_the_other(ctx, level):
    walls = joined(SEED)
    assert len(walls) > 20
    keys = []
    for wall in walls[::max(len(walls) // 12, 1)]:
        for part, aside in ((1, 0), (2, 0), (3, 0), (2, 3), (1, -4)):
            x = wall.one.x + (wall.other.x - wall.one.x) * part // 4 + aside * wall.one.wide // 4
            y = wall.one.y + (wall.other.y - wall.one.y) * part // 4 + aside * wall.one.wide // 4
            keys += around(level, x, y, 0)
    assert not list(differences(ctx, SEED, list(dict.fromkeys(keys))))


def test_other_seeds(ctx):
    rng = np.random.default_rng(1)
    for seed in (0, 1, 77, (1 << 63) + 12345):
        keys = [(level, 2 * int(rng.integers(6)) * COUNT[level] + int(rng.integers(COUNT[level])), int(rng.integers(COUNT[level]))) for level in LEVELS for _ in range(6)]
        assert not list(differences(ctx, seed, keys))


def test_a_card_that_counts_otherwise_is_found_out(ctx, monkeypatch):
    keys = around(0, *HOME)
    good = Bedrock(ctx, SEED)
    assert good.agrees(keys)
    good.release()
    for right, wrong in (("6 * t - 15 * ONE", "6 * t - 15 * ONE + 1"), ("h.y >> 29), KX)", "h.y >> 28), KX)"), ("+ down(calm, 14)", "+ calm / 14 + 1")):
        assert bedrock.BEDROCK_FRAGMENT.count(right) == 1
        with monkeypatch.context() as other:
            other.setattr(bedrock, "BEDROCK_FRAGMENT", bedrock.BEDROCK_FRAGMENT.replace(right, wrong))
            bad = Bedrock(ctx, SEED)
        assert not bad.agrees(keys)
        bad.release()


def test_every_kind_of_noise_stands_once():
    """A browser on Windows copies a function into every place that calls it. Written out call by call, this took the page 8 seconds."""
    text = bedrock.BEDROCK_FRAGMENT
    assert [len(re.findall(rf"\b{name}\(", text)) for name in ("perlin", "simplex", "scatter", "sharp", "bump")] == [2] * 5  # where it is written, and where it is called


@pytest.mark.parametrize("more", (False, True))
def test_only_its_own_slots_are_written(ctx, more):
    """In step with what stands already: a sheet is never laid as a whole."""
    keys = around(1, *HOME)
    rock = Bedrock(ctx, SEED, more)
    target, pages = rock.sheets(40)
    assert len(pages) == (4 if more else 1)
    for page in pages:
        page.write(np.full((40, bedrock.CORNERS, 4), 7, dtype=np.int32).tobytes())
    slots = [3, 38, 9, 0, 17, 22, 21, 39, 8]
    rock.lay(target, list(zip(slots, keys, strict=True)))
    rock.lay(target, [])
    for part, page in enumerate(pages):
        sheet = read(page)
        for slot, key in zip(slots, keys, strict=True):
            assert np.array_equal(sheet[slot], expected(SEED, key)[part])
        assert (np.delete(sheet, slots, axis=0) == 7).all()


def test_the_base_is_the_land_itself_where_it_is_coarse(ctx):
    """From 30 km segments on nothing is missing but lakes, poles, joins, and the lines of the greatest ravines. Whoever stops there shows what is true."""
    rng, missing = np.random.default_rng(4), []
    for level in (4, 5):
        middle = COUNT[level] // 2
        keys = [(level, 2 * int(rng.integers(4)) * COUNT[level] + middle + int(rng.integers(-middle // 2, middle // 2)), middle + int(rng.integers(-middle // 2, middle // 2))) for _ in range(40)]
        whole = generate(SEED, np.array(keys)).heights
        missing += [int(np.abs(expected(SEED, key)[0][..., 0] - whole[n]).max()) for n, key in enumerate(keys)]
    assert np.mean(np.array(missing) == 0) > 0.9


def test_the_base_leaves_the_land_as_it_was():
    """`terrain.base` is made of the same steps: with the rest left out, the first of them say the same as the whole land does."""
    level, sx, sy = around(6, *HOME, reach=0)[0]
    x, y, stride, face = own((level, sx, sy))
    assert 0 <= x < FACE_QUADS and stride == STRIDES[6] and face == 0
    along = np.arange(4, dtype=np.int64) * stride + stride
    land = terrain.grow(SEED, x + along, y + along, stride, wet=False)
    b = terrain.base(SEED, face, x + along, y + along, stride)
    assert np.array_equal(land.humidity, b.humidity) and np.array_equal(land.mountain, b.mountain)
