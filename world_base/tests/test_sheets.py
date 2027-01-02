"""Sheets of pictures: cut up, mended, and used."""
import zipfile

import numpy as np
import pytest
from PIL import Image

from world_base.view import sheets
from world_base.view.skins import LARGE, LEAVES
from world_base.view.soil import SOILS, soils


def jump(tile):
    """How much changes over its edges, against how much from one dot to the next inside."""
    tile = tile.astype(float)
    return max(np.abs(each[:, 0] - each[:, -1]).mean() / max(np.abs(np.diff(each, axis=1)).mean(), 0.5) for each in (tile, tile.swapaxes(0, 1)))


def painted(seed=4):
    """A sheet like one from an image AI: crooked lines, tiles that do not repeat, each with one side darker. And how high it stands: where it is dark."""
    dice, side = np.random.default_rng(seed), 1024
    at = [0, 259, 508, 770, side]
    whole, high = np.zeros((side, side, 3)), np.zeros((side, side))
    for n in range(16):
        i, j = divmod(n, 4)
        tall, wide = at[i + 1] - at[i], at[j + 1] - at[j]
        rough = np.asarray(Image.fromarray(dice.integers(0, 255, (40, 40), dtype=np.uint8)).resize((wide, tall), Image.Resampling.BICUBIC), dtype=float)
        colour = np.array((40 + 11 * n, 200 - 9 * n, 30 + n % 5 * 40))
        whole[at[i]:at[i + 1], at[j]:at[j + 1]] = (colour + (rough[..., None] - 127) * 0.2) * np.linspace(0.8, 1.2, wide)[:, None]
        high[at[i]:at[i + 1], at[j]:at[j + 1]] = 130 - (rough - 127) * 0.2
    return Image.fromarray(np.clip(whole, 0, 255).astype(np.uint8)), Image.fromarray(high.astype(np.uint8)), at


def test_crooked_lines_are_found():
    sheet, _, at = painted()
    grey = np.asarray(sheet, dtype=np.float32).mean(axis=2)
    assert sheets.lines(grey, 4) == at and sheets.lines(grey.T, 4) == at


def test_tiles_repeat_afterwards_and_heights_stay_with_their_colours():
    sheet, high, _ = painted()
    tiles = sheets.mended(sheet, high, 4)
    assert len(tiles) == 16
    for colour, stands in tiles:
        assert colour.shape == (256, 256, 3) and stands.shape == (256, 256) and jump(colour) < 4 and jump(stands) < 4
        assert abs(float(colour[:, :128].mean()) - float(colour[:, 128:].mean())) < 0.06 * colour.mean()  # it was a fifth and more
        assert np.corrcoef(colour.mean(axis=2).ravel(), stands.ravel())[0, 1] < -0.8 and np.ptp(stands) > 230


def test_what_is_nearly_flat_gets_no_stairs():
    wave = np.sin(np.arange(256) / 256 * 2 * np.pi)[None, :].repeat(256, axis=0)
    steps = np.round(wave * 6 + 100).astype(np.float32)  # 13 of them, and it is to fill 256
    assert np.abs(np.diff(sheets.stretched(steps).astype(int), axis=1)).max() < 12 < 255 / 13


def test_what_the_game_uses_is_all_there_and_repeats():
    wanted = {row[4] for row in SOILS.values()} | {which for which, _ in LARGE.values()}
    for name in wanted:
        colour, high = sheets.tile(name)
        assert colour.size == high.size and colour.width >= 256 and jump(np.asarray(colour)) < 4.5 and np.ptp(np.asarray(high)) > 200, name
    with pytest.raises(KeyError, match="no such stuff"):
        sheets.tile("no such stuff")


def test_leaves_have_gaps_between_them_and_repeat():
    for name in {which for which, *_ in LEAVES.values()}:
        colour, high, solid = (np.asarray(each) for each in (*sheets.tile(name), sheets.solid(name)))
        assert colour.shape[:2] == high.shape == solid.shape and 0.25 < (solid < 128).mean() < 0.42, name
        assert jump(colour) < 4.5 and high[solid > 200].mean() > high[solid < 50].mean() + 40, name


def discs(clear):
    """Four tiles of round leaves, light in the middle, with nothing between them or with pink."""
    across, along = np.mgrid[:512, :512] % 64 - 32
    far = np.hypot(across, along)
    colour = np.dstack([np.full((512, 512), 60.0), 200 - far * 3, np.full((512, 512), 40.0)])
    if clear:
        return Image.fromarray(np.dstack([colour, (far < 29) * 255]).astype(np.uint8))
    return Image.fromarray(np.where((far < 29)[..., None], colour, (255, 0, 255)).astype(np.uint8))


@pytest.mark.parametrize("clear", [True, False])
def test_holes_are_found_and_heights_guessed(clear):
    rgb, solid = sheets.holed(discs(clear))
    assert abs((solid < 0.5).mean() - (1 - np.pi * 29**2 / 64**2)) < 0.03 and rgb[solid < 0.1][:, 0].max() < 130  # no pink is left
    high = np.asarray(sheets.guessed(discs(clear)), dtype=float)
    assert high[32, 32] > high[32, 10] + 10 > high[0, 0] + 40
    with pytest.raises(ValueError, match="no holes"):
        sheets.holed(Image.new("RGB", (256, 256), (40, 160, 50)))


def test_leaves_without_a_material_are_kept_all_the_same(tmp_path, monkeypatch):
    monkeypatch.setattr(sheets, "WHERE", tmp_path / "kept")
    sheets._tiles.cache_clear()
    sheets._holes.cache_clear()
    try:
        discs(True).save(tmp_path / "painted.png")
        sheets.keep("blooms", tmp_path)
        assert sheets.tile("maple")[0].size == sheets.solid("maple").size == (512, 512)
    finally:
        sheets._tiles.cache_clear()
        sheets._holes.cache_clear()


def test_the_ground_has_the_colours_the_rest_is_painted_for():
    colours, reliefs = soils()
    assert colours.shape[1:3] == reliefs.shape[1:3] == (512, 512)
    for layer, (name, row) in zip(colours, SOILS.items(), strict=True):
        assert np.abs(layer.mean(axis=(0, 1)) - row[5]).max() < 16, name


def test_one_tile_can_be_changed_and_the_rest_stay(tmp_path, monkeypatch):
    monkeypatch.setattr(sheets, "WHERE", tmp_path / "kept")
    sheets._tiles.cache_clear()
    try:
        for name, seed in (("one", 4), ("other", 9)):
            (tmp_path / name).mkdir()
            colour, high, _ = painted(seed)
            (Image.eval(colour, lambda v: 255 - v) if name == "other" else colour).save(tmp_path / name / "basecolor.png")
            high.save(tmp_path / name / "height.png")
        with zipfile.ZipFile(tmp_path / "other.zip", "w") as packed:  # as it is downloaded
            for each in (tmp_path / "other").iterdir():
                packed.write(each, f"layer/{each.name}")
        with pytest.raises(ValueError, match="no ground yet"):
            sheets.keep("ground", tmp_path / "one", ("grass",))
        sheets.keep("ground", tmp_path / "one")
        before = {name: sheets._tiles("ground")[name] for name in sheets.SHEETS["ground"]}
        with pytest.raises(ValueError, match="has no gras"):
            sheets.keep("ground", tmp_path / "other.zip", ("gras",))
        sheets.keep("ground", tmp_path / "other.zip", ("grass",))
        for name, was in before.items():
            now = sheets._tiles("ground")[name]
            assert (np.abs(now[0].astype(int) - was[0]).mean() < 2) == (name != "grass") and np.array_equal(now[1], was[1]) == (name != "grass")
        with zipfile.ZipFile(tmp_path / "flat.zip", "w") as packed:
            packed.write(tmp_path / "one" / "basecolor.png", "basecolor.png")
        with pytest.raises(ValueError, match="no height.png"):
            sheets.keep("ground", tmp_path / "flat.zip")
    finally:
        sheets._tiles.cache_clear()
