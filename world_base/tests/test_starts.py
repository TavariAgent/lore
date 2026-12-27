"""Where players begin, and the maps they choose it on."""

import numpy as np

from world_base.world import terrain
from world_base.world.biomes import find_home
from world_base.world.ground import Ground
from world_base.world.planet import face_of
from world_base.world.ring import QUAD_BITS
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.starts import LEVELS, RINGS_M, SHIPPED, _file, _rings, keep, kinds, round_about, starts

SEED = 2026
SIX = starts(SEED)


def test_the_starts_that_come_with_the_game_are_of_this_land():
    """If this fails the land has changed: run python -m world_base.view.chart, and commit what it writes."""
    assert _file(SEED, SHIPPED).exists()
    assert (SIX[0].x, SIX[0].y) == find_home(SEED)
    for each in SIX:
        assert each.rings == _rings(SEED, each.x, each.y)


def test_one_on_each_face_all_on_dry_grass():
    ground = Ground(SEED)
    assert sorted(face_of(each.x) for each in SIX) == list(range(6)) and len({each.name for each in SIX}) == 6
    for each in SIX:
        assert ground.biome(each.x, each.y) == "Grassland" and not ground.water(each.x, each.y)
        assert ground.height(each.x, each.y) > 8 * M


def test_harder_the_farther_out():
    for each in SIX:
        assert len(each.rings) == len(RINGS_M) and list(each.rings) == sorted(each.rings)
        assert each.rings[0] <= 15
    assert max(each.rings[-1] for each in SIX) > 20


def test_a_map_knows_what_the_rules_know():
    """The names on the map are those the ground itself gives."""
    ground = Ground(SEED)
    land = round_about(SEED, SIX[0].x, SIX[0].y, 60_000, 24)
    step = 2 * 60_000 // 4 // 24
    of = kinds(land)
    dice = np.random.default_rng(4)
    for i, j in dice.integers(0, 24, (60, 2)).tolist():
        x, y = SIX[0].x + (j - 12) * step * (1 << QUAD_BITS), SIX[0].y + (i - 12) * step * (1 << QUAD_BITS)
        true = terrain.grow(SEED, np.array([x >> QUAD_BITS]), np.array([y >> QUAD_BITS]), 1, wet=False)
        coarse = terrain.grow(SEED, np.array([x >> QUAD_BITS]), np.array([y >> QUAD_BITS]), step, wet=False)
        if true.height[0] == coarse.height[0]:
            assert LEVELS[int(of[i, j])][0].split()[0] in ground.biome(x, y) or "Lake" in ground.biome(x, y)


def test_kept_for_a_seed_of_ones_own(tmp_path):
    keep(5, SIX, tmp_path)
    assert starts(5, tmp_path) == SIX


def test_the_page_offers_all_six(monkeypatch):
    from world_base.view import front
    page = front.Front.__new__(front.Front)
    page._place, page._places, page._maps, page._drawing = 2, SIX, {2: ()}, -1
    page._typed = {"name": "Joe", "address": "", "password": ""}
    page.choice, page._sorry, page._at, page._sure = None, "", "", ""

    class Board:
        def fresh(self):
            pass

    page._board = Board()
    page._asking = front.Choice(survival=True)
    _, rows, _ = page._starts()
    said = [entry for entry in rows.entries if entry.do]
    assert [entry.text.split(maxsplit=1)[1] for entry in said[:6]] == [each.name for each in SIX] and said[2].on
    said[4].do()
    assert page._place == 4
    page._maps[4] = ()
    next(entry for entry in page._starts()[1].entries if entry.text == "Begin here").do()
    assert page.choice.place == 4 and page.choice.survival and page.choice.name == "Joe"
