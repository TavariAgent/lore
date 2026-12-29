"""Finding out what the picture takes on a computer."""

from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("glfw")
pytest.importorskip("moderngl")

from world_base.view import gl, measure  # noqa: E402
from world_base.view.measure import AGAIN, ALL, EMPTY, PARTS, TRIALS, Measure, Row, middle, told  # noqa: E402

TAKES = {"ground": 0.004, "bodies": 0.002, "rain": 0.001, "sky": 0.0005}  # seconds of the card. Nothing else is here


class Computer:
    """One whose clock goes only as we draw, with a screen that wants a picture every 16 ms."""

    def __init__(self, monkeypatch, every=0.016, python=0.003):
        self.now, self.every, self.python, self.swaps, self.hows = 100.0, every, python, [], []
        self.ctx = SimpleNamespace(how=gl.How(), sent={}, size=(1600, 900), card="A card", finish=self.finish)
        self.heaven = SimpleNamespace(wet=0.25, snow=0.125)
        monkeypatch.setattr(measure, "glfw", SimpleNamespace(swap_interval=self.swaps.append))
        monkeypatch.setattr(measure, "time", SimpleNamespace(perf_counter=lambda: self.now))
        self.measure = Measure(self.ctx, self.heaven)

    def finish(self):
        self.now += sum(TAKES[part] for part in self.ctx.sent) / (4 if self.ctx.how.half else 1)

    def frame(self, settled=True):
        began = self.now
        if self.measure.frame(began, settled):
            return False
        if self.measure.going and (not self.hows or self.hows[-1] != self.ctx.how):
            self.hows.append(self.ctx.how)
        self.heaven.wet = 1.0  # as the storm would
        self.ctx.sent = {part: (2, 500) for part in TAKES if part not in self.ctx.how.without}
        self.now += self.python
        if self.measure.drawn(began):
            self.now = max(self.now, began + self.every)
        return self.measure.going

    def as_it_was(self):
        return not self.measure.going and self.ctx.how == gl.How() and (self.heaven.wet, self.heaven.snow) == (0.25, 0.125) and self.swaps[-1] == 1 and self.measure.weather is None


def test_it_measures_one_after_another(monkeypatch):
    here = Computer(monkeypatch)
    here.measure.begin(here.now)
    assert here.measure.weather == measure.STORM and here.swaps == [0]
    while here.frame():
        pass
    assert here.as_it_was() and here.now < 100 + 3.6 * len(TRIALS)
    rows = {row.name: row for row in here.measure.rows}
    assert [*rows] == [trial.name for trial in TRIALS]
    assert rows[ALL.name].every == pytest.approx(16) and rows[ALL.name].done == pytest.approx(10.5) and rows[ALL.name].python == pytest.approx(3)
    assert rows["Ground"].done == pytest.approx(6.5) and rows["Rain"].done == pytest.approx(9.5) and rows[EMPTY.name].done == pytest.approx(3)
    assert (rows["Ground"].draws, rows["Ground"].triangles, rows[ALL.name].triangles) == (2, 500, 2000)
    assert rows["Grass"] == Row("Grass")  # none of it was drawn, so no time goes to it
    text = here.measure.text()
    assert "A card" in text and "1600 x 900" in text and "none here" in text and "+4.0" in text
    assert "The screen wants a picture every 16.0 ms" in text and "leave this out: Half as wide and high. 5.6 of 10.5 ms" in text


@pytest.mark.parametrize("pictures", (0, 5, 200, 700, 1500))
def test_broken_off_it_leaves_all_as_it_was(monkeypatch, pictures):
    here = Computer(monkeypatch)
    here.measure.begin(here.now)
    for _ in range(pictures):
        assert here.frame()
    here.measure.stop()
    assert here.as_it_was() and not here.measure.rows
    here.swaps.clear()
    here.measure.stop()  # a second time it touches nothing
    assert not here.swaps


def test_a_slow_computer_gets_enough_pictures_and_land_is_waited_for(monkeypatch):
    here = Computer(monkeypatch, every=1.0)
    here.measure.begin(here.now)
    while here.now < 110:
        assert here.frame(settled=False) and here.measure.says[0].endswith("the land")
    while here.frame(settled=False):
        pass
    assert here.as_it_was() and "Land was still being made" in here.measure.told[-1]
    assert here.measure.rows[0].every == pytest.approx(1000)


def rows(every, done, python, empty=(16.0, 2.0, 1.5), ground=0.0, last=None):
    first = Row(ALL.name, every, done, python)
    return first, Row("Ground", every, done - ground, python), Row("Grass"), Row(EMPTY.name, *empty), Row(AGAIN.name, every, last or done, python)


def test_what_the_numbers_say():
    def says(*args, browser=True, **more):
        return " ".join(told(rows(*args, **more), browser))
    fast = says(16.1, 5.0, 2.0)
    assert "The screen wants a picture every 16.0 ms" in fast and "Nothing stands out" in fast
    slow = says(60.0, 55.0, 5.0, ground=30.0)
    assert "screen" not in slow and "leave this out: Ground. 30.0 of 55.0" in slow
    assert "Python takes most of it" in says(30.0, 28.0, 25.0)
    held = says(166.0, 12.0, 6.0, empty=(166.0, 4.0, 3.0))  # six a second, whatever is drawn
    assert "the browser holds them back" in held and "The screen wants" not in held
    assert "the driver holds them back" in says(166.0, 12.0, 6.0, empty=(166.0, 4.0, 3.0), browser=False)
    assert "neither to Python nor to drawing" in says(90.0, 20.0, 6.0)
    assert "measure again" in says(20.0, 10.0, 3.0, last=15.0)


def test_a_hitch_does_not_count():
    assert middle([5.0] * 19 + [900.0]) == 5.0 and middle([3.0]) == 3.0


def test_every_part_has_a_name_that_is_drawn():
    """Or it would be left out in vain, and the table would say there is none of it."""
    from pathlib import Path
    view = Path(measure.__file__).parent
    source = "".join((view / name).read_text(encoding="utf-8") for name in ("__main__.py", "scene.py"))
    assert all(f'shows("{trial.part}")' in source for trial in PARTS)


def test_a_part_is_left_out_and_the_rest_is_counted(ctx):
    program = ctx.program(vertex_shader="""
#version 330 core
void main() { gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.5, 1.0); }""", fragment_shader="""
#version 330 core
out vec4 colour;
void main() { colour = vec4(1.0, 0.4, 0.2, 1.0); }""")
    whole = ctx.vertex_array(program, [])
    try:
        for how in (gl.How(), gl.How(half=True), gl.How(samples=False), gl.How(samples=False, half=True), gl.How(frozenset(("rain",))), gl.How()):
            ctx.how = how
            target = ctx.begin((320, 180))
            assert target.size == ctx.size == ((160, 90) if how.half else (320, 180))
            ctx.disable(gl.DEPTH_TEST | gl.CULL_FACE | gl.BLEND)
            for part in ("ground", "rain"):
                if ctx.shows(part):
                    whole.render(gl.TRIANGLES, vertices=3, instances=2)
            assert ctx.sent == {part: (1, 2) for part in ("ground", "rain") if part not in how.without}
            ctx.finish()
            assert (np.frombuffer(target.read(), dtype=np.uint8).reshape(-1, 4)[:, :3] == (255, 102, 51)).all()
    finally:
        ctx.how = gl.How()
