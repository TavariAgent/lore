"""Draws what people build: real pieces in wood, stone and metal, and those still to be built as outlines of light."""

from typing import Final

import numpy as np
from PIL import Image, ImageDraw

from ..world.changes import Watch
from ..world.fluids import CELL
from ..world.ground import Ground
from ..world.planet import apart
from ..world.ring import STEPS_PER_M
from ..world.works import GRID, PIECES, Work
from . import gl
from .board import face
from .fire import Light, shine
from .roots import SETS, Roots
from .scene import aim
from .skins import LAYER
from .woods import Rows, Woods, bevelled, plain_boxes

SEEN_M: Final = 420.0
NEAR_M: Final = 40.0
NEAR, FAR, PLAN, OPEN, BARRED, MARKED, HELD = range(7)  # how a piece is drawn. The last three are outlines: where it may not go or is about to be gone, the one a key would take away, and the one before us
_HOWS: Final = 7
RANKS: Final = 31  # there is room for less than 32 between two turns: see WOOD_VERTEX
_LIGHT: Final = {PLAN: ("ghost", 0.01), BARRED: ("barred", -0.01), MARKED: ("marked", -0.02), HELD: ("held", 0.0)}  # and how much smaller than the real one, in metres, so that the two never fight over the same spot
_DOOR: Final = ((-5, -1, 0, -3, 9, 18),)  # turned on its hinge
type Spot = tuple[int, int, int, int, int]  # kind, x, y, z, quarter turns


def _rows(kind: int, how: int) -> Rows:
    piece = PIECES[kind]
    boxes = _DOOR if how == OPEN else (*piece.boxes, *piece.panes) if how in _LIGHT else piece.boxes
    if not boxes:  # all of it is glass: see glass.py
        return np.zeros((0, 8), dtype=np.float32)
    at = np.array(boxes, dtype=np.float32) / 8
    if how in _LIGHT:
        look, less = _LIGHT[how]
        return plain_boxes(at[:, :3] + less, at[:, 3:] - less, LAYER[look])
    made: list[Rows] = []
    upright = (at[:, 5] - at[:, 2] > np.maximum(at[:, 3] - at[:, 0], at[:, 4] - at[:, 1])) & (piece.skin == "grain")
    for some, skin in ((~upright, piece.skin), (upright, "grain up")):  # the grain of wood goes along it
        if some.any():
            made.append((plain_boxes if how == FAR else bevelled)(at[some, :3], at[some, 3:], LAYER[skin]))
    if piece.says:
        made.append(_letters(piece.says, at[-1]))
    return np.concatenate(made)


def _letters(lines: tuple[str, ...], board: "np.ndarray[tuple[int, ...], np.dtype[np.float32]]") -> Rows:
    """Words on both sides of a board, as thin boxes: each stretch of dots that is as wide in some rows on end is one."""
    x0, y0, z0, x1, y1, z1 = map(float, board)
    dot = 0.036  # metres
    wide, tall = int((x1 - x0) / dot), int((z1 - z0) / dot)
    page = Image.new("1", (wide, tall))
    pen, line = ImageDraw.Draw(page), tall / len(lines)
    for n, words in enumerate(lines):
        pen.text((wide / 2, line * (n + 0.5)), words, font=face(line * 0.8), anchor="mm", fill=1)
    dots, open_, done = np.asarray(page), dict[tuple[int, int], int](), list[tuple[int, int, int, int]]()
    for row in range(tall + 1):
        edges = np.flatnonzero(np.diff(np.concatenate(([0], dots[row].astype(np.int8), [0])))).tolist() if row < tall else []
        now = {(edges[i], edges[i + 1]) for i in range(0, len(edges), 2)}
        for run in [run for run in open_ if run not in now]:
            done.append((*run, open_.pop(run), row))
        for run in now:
            open_.setdefault(run, row)
    low, high = list[tuple[float, float, float]](), list[tuple[float, float, float]]()
    for left, right, top, under in done:
        low += [(x0 + left * dot, y0 - 0.02, z1 - under * dot), (x1 - right * dot, y1, z1 - under * dot)]
        high += [(x0 + right * dot, y0, z1 - top * dot), (x1 - left * dot, y1 + 0.02, z1 - top * dot)]
    return plain_boxes(np.array(low, dtype=np.float32), np.array(high, dtype=np.float32), LAYER["paint"])


def rank(kind: int, x: int, y: int, z: int, turn: int) -> int:
    """Which of two pieces is seen where they share a face, or they would flicker. Two that touch hardly ever have the same: see WOOD_VERTEX."""
    return (x // GRID + 3 * (y // GRID) + 5 * (z // (GRID // 2)) + 7 * kind + 11 * turn) % RANKS


class Homes:
    def __init__(self, ctx: gl.Context, ground: Ground, woods: Woods) -> None:
        self._ctx, self._ground, self._woods = ctx, ground, woods
        self._roots = Roots(ground)
        rows: list[Rows] = []
        self._part = np.zeros((len(PIECES) * _HOWS, 2), dtype=np.int64)
        total = 0
        for kind in range(len(PIECES)):
            for how in range(_HOWS):
                made = _rows(kind, how)
                self._part[kind * _HOWS + how] = total, len(made)
                rows.append(made)
                total += len(made)
        self._mesh = ctx.buffer(np.concatenate(rows).tobytes())
        self._spots = ctx.buffer(reserve=1 << 14, dynamic=True)
        self._vao = self._arrange()
        self._was: object = None
        self._watch = Watch(ground.works.log)
        self._count, self._anchor, self._base = 0, (0, 0), 0
        self.fires: list[tuple[tuple[int, int, int], float]] = []  # where light comes from, and how strong

    def _arrange(self) -> gl.VertexArray:
        return self._ctx.vertex_array(self._woods.program, [(self._mesh, "3f 3f 2f", "in_position", "in_normal", "in_look"),
                                                            (self._spots, "4f/i", "in_spot")])

    def update(self, x: int, y: int, plan: Spot | None, good: bool = True, marked: int = 0, going: tuple[int, ...] = ()) -> None:
        """Gather what stands round here, and the piece about to be put down, red where it may not be. One outline may be marked, and any number about to go."""
        now = self._watch.look(x, y, round((SEEN_M + 40) * STEPS_PER_M)), x >> 13, y >> 13, plan, good, marked, going
        if now == self._was:
            return
        self._was, self._anchor, self._count = now, (x, y), 0
        near = self._ground.works.in_sight(x, y, round(SEEN_M * STEPS_PER_M))
        self.fires = [((work.x, work.y, work.z + work.piece.boxes[-1][5] * STEPS_PER_M // 8), work.piece.glow / 10)
                      for work in near if work.stands and work.piece.glow]
        lit = {marked: MARKED} | dict.fromkeys(going, BARRED)
        found = [each for work in near if not work.moves for each in self._drawn(work, x, y, lit)]  # bodies and wagons are drawn as what they are: see cast.py and carts.py
        if plan is not None:
            found.append((plan[0] * _HOWS + (HELD if good else BARRED), *apart(x, y, *plan[1:3]), plan[3], plan[4], 0))
        if not found:
            return
        table = np.array(found, dtype=np.int64)
        table = table[np.argsort(table[:, 0], kind="stable")]
        self._base = int(table[0, 3])
        spots = np.column_stack([table[:, 1] / STEPS_PER_M, table[:, 2] / STEPS_PER_M, (table[:, 3] - self._base) / STEPS_PER_M, table[:, 4] + table[:, 5] / 64]).astype(np.float32)
        kinds, first, many = np.unique(table[:, 0], return_index=True, return_counts=True)
        orders = np.column_stack([self._part[kinds, 1], many, self._part[kinds, 0], first])
        if self._spots.size < spots.nbytes:
            self._spots.release()
            self._spots = self._ctx.buffer(reserve=spots.nbytes * 2, dynamic=True)
            self._vao.release()
            self._vao = self._arrange()
        self._spots.write(spots.tobytes())
        self._vao.orders(orders)
        self._count = len(orders)

    def _drawn(self, work: Work, x: int, y: int, lit: dict[int, int]) -> list[tuple[int, int, int, int, int, int]]:
        dx, dy = apart(x, y, work.x, work.y)
        how = lit.get(work.number, PLAN) if not work.stands else OPEN if work.open and work.piece.opens else NEAR if max(abs(dx), abs(dy)) < NEAR_M * STEPS_PER_M else FAR
        lift, many = self._roots.of(work)
        own = rank(work.kind, work.x, work.y, work.z, work.turn)
        return [(work.kind * _HOWS + how, dx, dy, work.z + lift, work.turn, own),
                *((SETS[work.kind] * _HOWS + how, dx, dy, work.z - (n + 1) * CELL, work.turn, own) for n in range(many))]

    def draw(self, target: gl.Framebuffer, eye: tuple[int, int, int], yaw: float, pitch: float, time: float, lantern: float,
             lights: list[Light]) -> None:
        if not self._count:
            return
        program = self._woods.program
        aim(program, target, *eye, yaw, pitch)
        shine((program,), lights, [])
        program["canopy_at"] = 0.0, 0.0, 0.0
        program["shift"] = tuple((a - b) / STEPS_PER_M for a, b in zip((*self._anchor, self._base), eye, strict=True))
        program["time"], program["lantern"], program["far"] = time, lantern, SEEN_M
        self._woods.dress()
        self._ctx.enable(gl.DEPTH_TEST)
        self._ctx.disable(gl.CULL_FACE | gl.BLEND)
        self._vao.draw_each()
