"""Draws the live land. Owns the GPU buffers; belongs to the thread with the context."""

import math
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt

from ..world.field import QUADS_WIDE, Column, Cutout, place
from ..world.biomes import COLD_BITS
from ..world.ground import FROZEN_FROM
from ..world.planet import RADIUS_M, apart, face_of, home, seen_from, sun_at
from ..world.ring import FACE_QUADS, QUAD_BITS, QUAD_M, STEPS_PER_M
from ..world.segments import COUNT, QUADS, STRIDES
from ..world.stream import Change, Key, camera_offsets
from ..world.terrain import FOOT, FROZEN, RIM, volcano
from . import gl
from .fire import Light, shine
from .kit import Kit
from .shaders import CUT_VERTEX, DAYLIGHT, GROUND_FRAGMENT, GROUND_VERTEX, SEA_FRAGMENT, SKY_FRAGMENT, SKY_VERTEX
from .soil import soils


SIDE: Final = QUADS + 1
CORNERS: Final = (SIDE + 2) ** 2  # of a segment, each with its height, climate and how high water stands
ACROSS: Final = 4  # segments side by side on the sheet they lie on: see `stored` in shaders.py
SEEN_M: Final = 900.0  # holes farther off are inside coarser land, which has none
FOV: Final = math.radians(70)


def view_rows(yaw: float, pitch: float) -> np.ndarray[tuple[int, int], np.dtype[np.float32]]:
    """Rows right, up, forward. Yaw 0 looks north and turns toward east."""
    sy, cy, sp, cp = math.sin(yaw), math.cos(yaw), math.sin(pitch), math.cos(pitch)
    return np.array([[cy, -sy, 0], [-sy * sp, -cy * sp, cp], [sy * cp, cy * cp, sp]], dtype=np.float32)


WATER: Final = [0]  # how high the water stands where the eye is, in steps. Below it, water is the air


def _sheet(slots: int) -> tuple[int, int]:
    return ACROSS * CORNERS, -(-slots // ACROSS)


def aim(program: gl.Program, target: gl.Framebuffer, x: int, y: int, z: int, yaw: float, pitch: float) -> None:
    """Point a program's camera from an eye position in steps."""
    focal = 1.0 / math.tan(FOV / 2)
    # GLSL reads matrices by column, so rows go in transposed.
    program["view"] = view_rows(yaw, pitch).T.tobytes()
    program["lens"] = (focal * target.height / target.width, focal)
    for name, value in (("planet_radius", RADIUS_M), ("altitude", (z - WATER[0] if z < WATER[0] else max(z, 0)) / STEPS_PER_M), ("sun", sun_at(x, y)), *DAYLIGHT.items()):
        if name in program:  # a shader keeps only what it uses
            program[name] = value


class Scene:
    def __init__(self, ctx: gl.Context, slots: int = 4096, kit: Kit | None = None, seed: int = 2026) -> None:
        self._ctx, self._volcano = ctx, volcano(seed)
        self._ground = ctx.program(vertex_shader=GROUND_VERTEX, fragment_shader=GROUND_FRAGMENT)
        self._sky = ctx.program(vertex_shader=SKY_VERTEX, fragment_shader=SKY_FRAGMENT)
        self._sea = ctx.program(vertex_shader=GROUND_VERTEX, fragment_shader=SEA_FRAGMENT)
        self._cut = ctx.program(vertex_shader=CUT_VERTEX, fragment_shader=GROUND_FRAGMENT)
        self._sky_vao = ctx.vertex_array(self._sky, [])
        self._colours, self._reliefs = self._load_textures(kit)
        self.deep = True  # whether the ground near by has relief

        # One mesh, two triangles per quad, folded (0,0)-(1,1) like world/ground.py.
        # Then a skirt under each of the four edges.
        first = (np.arange(QUADS)[:, None] * SIDE + np.arange(QUADS)).ravel()
        quad = np.array([0, 1, SIDE + 1, 0, SIDE + 1, SIDE])
        along = np.arange(SIDE)
        rims = (along, along + QUADS * SIDE, along * SIDE, along * SIDE + QUADS)
        skirts = [
            np.column_stack([rim[:-1], rim[1:], hem[1:], rim[:-1], hem[1:], hem[:-1]])
            for rim, hem in ((rim, SIDE * SIDE + i * SIDE + along) for i, rim in enumerate(rims))
        ]
        mesh = np.concatenate([first[:, None] + quad, *skirts])
        self._mesh = ctx.index(mesh.astype(np.uint32).tobytes())

        self._slot: dict[Key, int] = {}
        self._cuts: dict[Column, tuple[Cutout, gl.Buffer, gl.VertexArray] | None] = {}
        self._opened: dict[Column, frozenset[tuple[int, int]]] = {}
        self._open: dict[Key, set[tuple[int, int]]] = {}  # broken quads, by segment
        self._sharp: dict[Key, npt.NDArray[np.int32]] = {}  # corners of live level 0 segments
        self._free: list[int] = []
        self._corners = ctx.texture(_sheet(slots), 4, dtype="i4")
        self._wet = np.zeros(0, dtype=np.bool_)  # by slot: is any of it under water?
        self._address = np.zeros((0, 3), dtype=np.int64)  # by slot
        self._places: gl.Buffer
        self._segments: gl.Buffer
        self._vao: gl.VertexArray
        self._sea_vao: gl.VertexArray
        self._reserve(slots)

    def _load_textures(self, kit: Kit | None) -> tuple[gl.Texture, gl.Texture]:
        """Colours, and beside them how each dot leans, stands and shines."""
        colours, reliefs, bought = soils(kit)
        made: list[gl.Texture] = []
        for pixels in (colours, reliefs):
            many, high, wide, parts = pixels.shape
            texture = self._ctx.texture_array((wide, high, many), parts, pixels.tobytes(), smaller=True)
            texture.build_mipmaps()
            # Ours has chunky dots up close, and is smooth in the distance.
            texture.looked_at(min_filter=gl.LINEAR_MIPMAP_LINEAR, mag_filter=gl.LINEAR if bought or parts == 4 else gl.NEAREST, anisotropy=16.0)
            made.append(texture)
        return made[0], made[1]

    def _reserve(self, slots: int) -> None:
        """Make room for this many segments, keeping what is already uploaded."""
        old = len(self._address)
        if old:
            bigger = self._ctx.texture(_sheet(slots), 4, dtype="i4")
            bigger.write(self._corners.read(), (0, 0, *self._corners.size))
            self._corners.release()
            self._corners = bigger
            for stale in (self._vao, self._sea_vao, self._places, self._segments):
                stale.release()
        self._address = np.concatenate([self._address, np.zeros((slots - old, 3), dtype=np.int64)])
        self._wet = np.concatenate([self._wet, np.zeros(slots - old, dtype=np.bool_)])
        self._free.extend(range(slots - 1, old - 1, -1))
        self._places = self._ctx.buffer(reserve=slots * 12, dynamic=True)
        self._segments = self._ctx.buffer(reserve=slots * 16, dynamic=True)
        per_segment = [(self._places, "3f/i", "in_place"), (self._segments, "4i/i", "in_segment")]
        self._vao = self._ctx.vertex_array(self._ground, per_segment, index_buffer=self._mesh)
        self._sea_vao = self._ctx.vertex_array(self._sea, per_segment, index_buffer=self._mesh)

    def apply(self, change: Change) -> None:
        """Take what the streamer said changed."""
        for prop in change.props:
            if not self._free:
                self._reserve(2 * len(self._address))
            slot = self._free.pop()
            self._slot[prop.key] = slot
            self._address[slot] = prop.key
            self._wet[slot] = (prop.heights < prop.water).any()
            ice = ((prop.water >= FROZEN_FROM[prop.climate & 255]) | (prop.climate >> COLD_BITS >= FROZEN)).astype(np.int32) << 25
            corners = np.stack([prop.heights, prop.climate | ice, prop.water], axis=-1)
            if prop.key[0] == 0:
                self._sharp[prop.key] = corners
            self._upload(prop.key, slot, corners)
        for key in change.retired:
            self._free.append(self._slot.pop(key))
            self._sharp.pop(key, None)

    def _upload(self, key: Key, slot: int, corners: npt.NDArray[np.int32]) -> None:
        if key in self._open:
            corners = corners.copy()
            for x, y in self._open[key]:
                corners[y + 1, x + 1, 1] |= 1 << 24
        rows = np.concatenate([corners, corners[..., :1]], axis=-1).astype(np.int32)  # three to a corner, and a picture wants four
        self._corners.write(rows.tobytes(), (slot % ACROSS * CORNERS, slot // ACROSS, CORNERS, 1))

    def carve(self, cutouts: list[Cutout]) -> None:
        """Swap in rebuilt columns, and stop the land drawing where they broke through."""
        touched: set[Key] = set()
        for cutout in cutouts:
            old = self._cuts.get(cutout.column)
            if old is not None:
                old[2].release()
                old[1].release()
            self._cuts[cutout.column] = None
            if len(cutout.vertices):
                buffer = self._ctx.buffer(cutout.vertices.tobytes())
                names = ("in_position", "in_normal", "in_climate", "in_under", "in_shade")
                vao = self._ctx.vertex_array(self._cut, [(buffer, "3f 3f 3f 1f 3f", *names)])
                self._cuts[cutout.column] = cutout, buffer, vao
            before = self._opened.get(cutout.column, frozenset())
            self._opened[cutout.column] = cutout.opened
            for x, y in before ^ cutout.opened:
                # The segments beside it keep a copy too, in their spare outer ring.
                for i in {(x - 1) // QUADS, x // QUADS, (x + 1) // QUADS}:
                    for j in {(y - 1) // QUADS, y // QUADS, (y + 1) // QUADS}:
                        # One of them may be on another face, and call the quad something else.
                        sx, sy, _ = home(i, j, COUNT[0])
                        seen = seen_from(face_of(sx, COUNT[0]), x, y, FACE_QUADS, points=False)
                        if seen is None:
                            continue
                        key = (0, sx, sy)
                        quads = self._open.setdefault(key, set())
                        # A hole that turned out never to have been closes again.
                        (quads.add if (x, y) in cutout.opened else quads.discard)(
                            (seen[0] - sx * QUADS, seen[1] - sy * QUADS))
                        touched.add(key)
        for key in touched & self._sharp.keys():
            self._upload(key, self._slot[key], self._sharp[key])

    def draw(self, target: gl.Framebuffer, x: int, y: int, z: int,
             yaw: float, pitch: float, show_levels: bool = False, time: float = 0.0,
             lantern: float = 0.0, lights: list[Light] | None = None, marks: list[Light] | None = None) -> None:
        """Draw from an eye position in steps."""
        target.use()
        target.clear(depth=1.0)
        for program in (self._sky, self._ground, self._sea, self._cut):
            aim(program, target, x, y, z, yaw, pitch)
        dx, dy = apart(x, y, self._volcano.x << QUAD_BITS, self._volcano.y << QUAD_BITS)  # so far off that it matters to nobody, from another face
        for program in (self._ground, self._sea, self._cut):
            program["crater"] = dx / STEPS_PER_M, dy / STEPS_PER_M, FOOT * QUAD_M * 1.0, RIM * QUAD_M * 1.0

        shine((self._ground, self._cut), lights or [], marks or [])
        self._ctx.disable(gl.DEPTH_TEST | gl.CULL_FACE)
        self._sky_vao.render(gl.TRIANGLES, vertices=3)
        if not self._slot:
            return

        slots = np.fromiter(self._slot.values(), dtype=np.int64, count=len(self._slot))
        slots = slots[np.argsort(~self._wet[slots], kind="stable")]  # wet ones first
        address = self._address[slots]
        places, turn = camera_offsets(address, x, y)
        seen = turn >= 0
        slots, address, places, turn = slots[seen], address[seen], places[seen], turn[seen]
        first = address[:, 1:] * (QUADS * np.array(STRIDES, dtype=np.int64)[address[:, 0], None])
        first[:, 0] %= 2 * FACE_QUADS  # along its own face
        self._places.write(places.tobytes())
        self._segments.write(np.column_stack([slots, address[:, 0] | turn << 8, first]).astype(np.int32).tobytes())
        self._corners.use(9)
        self._colours.use(0)
        self._reliefs.use(3)
        for program in (self._ground, self._cut):
            program["deep"] = self.deep
        for program in (self._ground, self._sea):
            program["camera_z"] = z
            program["water"] = program is self._sea
        self._ground["show_levels"] = show_levels
        self._ground["lantern"] = lantern
        self._ctx.enable(gl.DEPTH_TEST)
        self._vao.render(gl.TRIANGLES, instances=len(slots))

        self._cut["show_levels"] = show_levels
        self._cut["lantern"] = lantern
        for entry in self._cuts.values():
            if entry is None:
                continue
            cutout, _, vao = entry
            at = place(cutout.column, x, y)
            if at is None or math.hypot(at[0], at[1]) > SEEN_M:
                continue
            east, north, quarter = at
            self._cut["turn"] = quarter
            self._cut["corner"] = (east, north, (cutout.base - z) / STEPS_PER_M)
            self._cut["base"] = cutout.base / STEPS_PER_M
            self._cut["first"] = (cutout.column[0] * QUADS_WIDE % (2 * FACE_QUADS), cutout.column[1] * QUADS_WIDE)
            vao.render(gl.TRIANGLES)

        wet = int(np.count_nonzero(self._wet[slots]))
        if wet:
            self._sea["time"] = time
            # Waves follow the camera's grain, so they run over an edge without a line.
            self._sea["afloat"] = tuple(at % (480 << QUAD_BITS) / (1 << QUAD_BITS) for at in (x, y))
            self._ctx.enable(gl.BLEND)
            self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
            # The skirts sit after the quads in the mesh; the sea is level and needs none.
            self._sea_vao.render(gl.TRIANGLES, vertices=QUADS * QUADS * 6, instances=wet)
            self._ctx.disable(gl.BLEND)
