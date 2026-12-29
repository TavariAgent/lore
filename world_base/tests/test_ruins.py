"""The places that are kept for ruins: the same for everybody, fit to build on, and in nobody's way."""

import threading

import numpy as np

from world_base.world import ruins, terrain
from world_base.world.biomes import find_home
from world_base.world.ring import FACE_QUADS, QUAD_BITS
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.ruins import BESIDE, SQUARE, WIDE, in_square, site
from world_base.world.starts import starts

SEED = 2026
HOME = find_home(SEED)
ACROSS, ALONG = ((at >> QUAD_BITS) // SQUARE for at in HOME)
SITES = [each for i in range(-12, 12) for j in range(-12, 12) if (each := in_square(SEED, ACROSS + i, ALONG + j))]


def test_there_are_some_but_not_everywhere():
    assert 24 * 24 // 20 < len(SITES) < 24 * 24 // 2
    wide = sorted(each.wide >> QUAD_BITS for each in SITES)
    assert WIDE[0] <= wide[0] and wide[-1] <= WIDE[1] and wide[len(wide) // 2] < sum(WIDE) // 2  # more houses than towns
    assert {each.turn for each in SITES} == {0, 1, 2, 3}
    ground = sum(np.pi * each.wide**2 for each in SITES) / (24 * SQUARE << QUAD_BITS) ** 2
    assert ground < 0.005  # builders lose next to nothing


def test_a_place_knows_the_ruin_it_belongs_to():
    for each in SITES[:40]:
        edge = each.wide + BESIDE
        assert site(SEED, each.x, each.y) == site(SEED, each.x + each.wide, each.y) == site(SEED, each.x, each.y - edge) == each
        assert site(SEED, each.x + edge + 1, each.y) is None and site(SEED, each.x + each.wide, each.y + each.wide) is None


def test_the_land_would_have_been_built_on():
    for each in SITES[:40]:
        far = np.arange(-each.wide, each.wide + 1, 3 << QUAD_BITS) >> QUAD_BITS
        x, y = np.meshgrid((each.x >> QUAD_BITS) + far, (each.y >> QUAD_BITS) + far)
        land = terrain.grow(SEED, x, y)
        assert land.height.min() > 0 and np.ptp(land.height) < 40 * M
        middle = terrain.grow(SEED, np.array([each.x >> QUAD_BITS]), np.array([each.y >> QUAD_BITS]))
        assert not middle.water[0] and not middle.ravine[0] and not middle.mountain[0] and middle.height[0] > ruins.LOW


def test_both_sides_and_every_thread_know_the_same():
    squares = [(ACROSS + i, ALONG + j) for i in range(6) for j in range(6)]
    first = [in_square(SEED, *at) for at in squares]
    in_square.cache_clear()
    got = []
    threads = [threading.Thread(target=lambda: got.append([in_square(SEED, *at) for at in squares])) for _ in range(4)]
    for each in threads:
        each.start()
    for each in threads:
        each.join()
    assert got == [first] * 4
    assert [in_square(SEED + 1, *at) for at in squares] != first


def test_no_site_lies_over_an_edge_or_on_a_start():
    last = FACE_QUADS // SQUARE
    for along in range(last // 2, last // 2 + 60):
        for across in (0, last - 1, last, 2 * last):
            each = in_square(SEED, across, along)
            if each:
                left = (each.x >> QUAD_BITS) % (2 * FACE_QUADS)
                assert (each.wide >> QUAD_BITS) < left < FACE_QUADS - (each.wide >> QUAD_BITS)
    for start in starts(SEED):
        assert all(site(SEED, start.x + dx * M, start.y + dy * M) is None for dx in (-40, 0, 40) for dy in (-40, 0, 40))
