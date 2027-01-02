"""Sheets of pictures: cut up, mended, and used."""
import numpy as np
import pytest
from PIL import Image

from world_base.view import sheets
from world_base.view.kit import TILES, Kit


def jump(tile):
    """How much changes over its edges, and how much from one dot to the next inside."""
    tile = tile.astype(float)
    return [np.abs(each[:, 0] - each[:, -1]).mean() / np.abs(np.diff(each, axis=1)).mean() for each in (tile, tile.transpose(1, 0, 2))]


def painted(bleeds=0):
    """A sheet like one from an image AI: crooked lines, tiles that do not repeat, each with one side darker, and a neighbour that reaches in."""
    dice, side = np.random.default_rng(4), 1024
    at = [0, 259, 508, 770, side]
    whole = np.zeros((side, side, 3))
    for n in range(16):
        i, j = divmod(n, 4)
        high, wide = at[i + 1] - at[i], at[j + 1] - at[j]
        rough = np.asarray(Image.fromarray(dice.integers(0, 255, (40, 40), dtype=np.uint8)).resize((wide, high), Image.Resampling.BICUBIC), dtype=float)
        colour = np.array((40 + 11 * n, 200 - 9 * n, 30 + n % 5 * 40))
        whole[at[i]:at[i + 1], at[j]:at[j + 1]] = (colour + (rough[..., None] - 127) * 0.2) * np.linspace(0.8, 1.2, wide)[:, None]
    if bleeds:
        whole[:, :bleeds], whole[:, -bleeds:] = (255, 0, 255), (255, 0, 255)
    return Image.fromarray(np.clip(whole, 0, 255).astype(np.uint8)), at


def test_crooked_lines_are_found():
    sheet, at = painted()
    grey = np.asarray(sheet, dtype=np.float32).mean(axis=2)
    assert sheets.lines(grey, 4) == at and sheets.lines(grey.T, 4) == at


def test_tiles_repeat_afterwards_and_nothing_of_a_neighbour_is_left():
    sheet, _ = painted(bleeds=28)
    tiles = sheets.mended(sheet)
    assert len(tiles) == 16
    for tile in tiles:
        assert tile.shape == (sheets.SIDE, sheets.SIDE, 3) and max(jump(tile)) < 3
        assert not ((tile[..., 0] > 235) & (tile[..., 1] < 20) & (tile[..., 2] > 235)).any()
        halves = tile[:, :128].mean(), tile[:, 128:].mean()
        assert abs(halves[0] - halves[1]) < 0.06 * tile.mean()  # it was a fifth and more


def test_the_one_that_is_kept_is_whole_and_repeats():
    names = sheets.SHEETS["ground"]
    assert len(names) == 16 == len(set(names)) and set(TILES) <= set(names) and set(sheets.FIRST) <= set(names)
    for name in names:
        colour, high = sheets.tile(name)
        assert colour.size == high.size == (sheets.SIDE, sheets.SIDE) and max(jump(np.asarray(colour))) < 4.5, name
        assert np.ptp(np.asarray(high)) > 200


def test_bought_ones_are_used_but_for_those_where_ours_are_better(tmp_path):
    class Bought:
        def soil(self, name):
            return name, name
    assert sheets.look("grass", Bought()) == ("grass", "grass")
    for kit, name in ((Bought(), "bark"), (Bought(), "strata"), (None, "grass"), (Kit(tmp_path / "none"), "grass")):
        assert np.array_equal(np.asarray(sheets.look(name, kit)[0]), np.asarray(sheets.tile(name)[0]))
    assert sheets.tile("no such stuff") is None


def test_one_tile_can_be_changed_and_the_rest_stay(tmp_path, monkeypatch):
    monkeypatch.setattr(sheets, "WHERE", tmp_path)
    sheets._tiles.cache_clear()
    try:
        one, other = tmp_path / "one.png", tmp_path / "other.png"
        painted()[0].save(one)
        Image.fromarray(255 - np.asarray(painted()[0])).save(other)
        with pytest.raises(ValueError, match="no ground yet"):
            sheets.keep("ground", one, ("grass",))
        sheets.keep("ground", one)
        before = {name: np.asarray(sheets.tile(name)[0]) for name in sheets.SHEETS["ground"]}
        with pytest.raises(ValueError, match="has no gras"):
            sheets.keep("ground", other, ("gras",))
        sheets.keep("ground", other, ("grass",))
        for name, was in before.items():
            assert np.array_equal(np.asarray(sheets.tile(name)[0]), was) == (name != "grass")
    finally:
        sheets._tiles.cache_clear()
