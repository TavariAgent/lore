"""Draws the live land. Owns the GPU buffers; belongs to the thread with the context."""

import math
import time as clock
from typing import Final

import numpy as np
import numpy.typing as npt

from ..world.field import QUADS_WIDE, Column, Cutout, place
from ..world.biomes import COLD_BITS
from ..world.ground import FROZEN_FROM
from ..world.planet import RADIUS_M, apart, face_of, home, seen_from, sun_at
from ..world.ring import FACE_QUADS, QUAD_BITS, QUAD_M, STEPS_PER_M
from ..world.segments import COUNT, QUADS, STRIDES
from ..world.stream import Change, Key, camera_offsets, complete
from ..world.terrain import FOOT, FROZEN, ORDINARY_M, RIM, volcano
from . import gl
from .bedrock import Bedrock
from .bluffs import Bluffs
from .fire import Light, shine
from .kit import Kit
from .shaders import BLUFF_VERTEX, CUT_VERTEX, DAYLIGHT, GROUND_FRAGMENT, GROUND_VERTEX, SEA_FRAGMENT, SKY_FRAGMENT, SKY_VERTEX, SPOT_FRAGMENT
from .slices import MERGES_M, NEVER, Slices
from .soil import soils


SIDE: Final = QUADS + 1
CORNERS: Final = (SIDE + 2) ** 2  # of a segment, each with its height, climate and how high water stands
ACROSS: Final = 4  # segments side by side on the sheet they lie on: see `stored` in shaders.py
SEEN_M: Final = 900.0  # holes farther off are inside coarser land, which has none
FOV: Final = math.radians(70)
NEAR_M: Final = 200.0  # land this near is always drawn, whichever way one looks
TURNS: Final = 0.1  # what is in sight is worked out for a view this much wider to all sides, so that it holds until one has turned as far
MOVES_M: Final = 4.0  # or has gone as far
GLIDE_S: Final = 0.5  # so long does land take from its base to how it is
STANDS_M: Final = 64.0  # but not this near: there it is what one stands on, and that is as it is
HEM_M: Final = 500.0  # a base is off by up to half of this, so where it meets finished land the skirts hang so much deeper
DEEPEST_M: Final = 12_000.0  # no sea of a base has its bed below this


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


class Sight:
    """Says when to look again at what is in sight."""

    def __init__(self) -> None:
        self._from: tuple[tuple[int, int, int], float, float, tuple[object, ...]] | None = None

    def forget(self) -> None:
        self._from = None

    def stale(self, eye: tuple[int, int, int], yaw: float, pitch: float, *of: object) -> bool:
        """Whether what `in_sight` said the last time this was so does not hold any more. `of`: whatever else it hangs on."""
        if self._from is not None:
            at, around, up, rest = self._from
            if rest == of and math.dist(at, eye) <= MOVES_M * STEPS_PER_M and abs(math.remainder(yaw - around, math.tau)) + abs(pitch - up) <= TURNS:
                return False
        self._from = eye, yaw, pitch, of
        return True


def in_sight(middle: npt.NDArray[np.floating], reach: npt.NDArray[np.floating], yaw: float, pitch: float, size: tuple[int, int]) -> npt.NDArray[np.bool_]:
    """Which of these balls may be in the picture, now or before `Sight` is stale. `middle` is in metres from the eye, and nothing of a thing is farther from there than its `reach`.

    It may say yes to one that is outside of it, but never no to one that shows.
    """
    reach = reach + np.linalg.norm(middle, axis=1) * TURNS + MOVES_M * 1.1  # turning by an angle moves nothing by more than that much of how far off it is
    seen = middle @ view_rows(yaw, pitch).T.astype(np.float64)  # right, up, ahead
    focal = 1.0 / math.tan(FOV / 2)
    out: npt.NDArray[np.bool_] = seen[:, 2] > -reach
    for across, lens in ((0, focal * size[1] / size[0]), (1, focal)):  # how far it is outside of the two edges on either side
        out &= np.abs(seen[:, across]) * lens - seen[:, 2] < reach * math.hypot(lens, 1.0)
    return out


def bent(flat: npt.NDArray[np.float64], height: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """Where a place on flat land, in metres from the eye, is on the ball: BEND in shaders.py says the same."""
    along = np.hypot(flat[:, 0], flat[:, 1])
    a, tall = along / RADIUS_M, 1.0 + height / RADIUS_M
    aa = a * a
    reach = tall * (1.0 - aa / 6.0 * (1.0 - aa / 20.0 * (1.0 - aa / 42.0)))
    drop = 0.5 * along * a * tall * (1.0 - aa / 12.0 * (1.0 - aa / 30.0))
    return np.column_stack([flat[:, 0] * reach, flat[:, 1] * reach, flat[:, 2] - drop])


class Scene:
    def __init__(self, ctx: gl.Context, slots: int = 4096, kit: Kit | None = None, seed: int = 2026) -> None:
        self._ctx, self._volcano = ctx, volcano(seed)
        self._ground = ctx.program(vertex_shader=GROUND_VERTEX, fragment_shader=GROUND_FRAGMENT)
        self._sky = ctx.program(vertex_shader=SKY_VERTEX, fragment_shader=SKY_FRAGMENT)
        self._sea = ctx.program(vertex_shader=GROUND_VERTEX, fragment_shader=SEA_FRAGMENT)
        self._cut = ctx.program(vertex_shader=CUT_VERTEX, fragment_shader=GROUND_FRAGMENT)
        self._sky_vao = ctx.vertex_array(self._sky, [])
        self.slices = Slices(ctx)
        self._bluff = ctx.program(vertex_shader=BLUFF_VERTEX, fragment_shader=GROUND_FRAGMENT)
        self._bluff_spot = ctx.program(vertex_shader=BLUFF_VERTEX, fragment_shader=SPOT_FRAGMENT)
        self.bluffs = Bluffs(ctx, seed, self._bluff, self._bluff_spot)
        self._look_up, self._rocks = Sight(), np.zeros(0, dtype=np.bool_)  # which of its squares are in sight
        self.sliced = True  # whether far land is painted by spots: see slices.py
        self._colours, self._reliefs = self._load_textures(kit)
        self.deep = True  # whether the ground near by has relief
        self.one_sided = True  # whether land and the walls of caves are drawn only as seen from the air: this too only a test turns off
        self.spares = True  # whether land out of sight is left out: nobody sees a difference, so only a test turns it off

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
        self._mesh, self._skirts = ctx.index(mesh.astype(np.uint32).tobytes()), mesh.size - QUADS * QUADS * 6

        self._slot: dict[Key, int] = {}
        self._cuts: dict[Column, tuple[Cutout, gl.Buffer, gl.VertexArray] | None] = {}
        self._opened: dict[Column, frozenset[tuple[int, int]]] = {}
        self._open: dict[Key, set[tuple[int, int]]] = {}  # broken quads, by segment
        self._sharp: dict[Key, npt.NDArray[np.int32]] = {}  # corners of live level 0 segments
        self._free: list[int] = []
        self._bedrock: Bedrock | None = None  # see `lay_with`
        self._sheet_of: gl.Framebuffer | None = None  # the corners, to be drawn on
        self._based: set[int] = set()  # slots with a base that is still to be finished
        self._gliding: dict[int, tuple[int, float, tuple[int, int]]] = {}  # slot -> the one it comes from, since when, and what its span will be
        self._sight = Sight()
        self._kept: npt.NDArray[np.int64] = np.zeros(0, dtype=np.int64)  # the slots that were in sight then, wet ones first
        self._corners = ctx.texture(_sheet(slots), 4, dtype="i4")
        self._wet = np.zeros(0, dtype=np.bool_)  # by slot: is any of it under water?
        self._in_sight = 0  # how many of those the last picture shows
        self._span = np.zeros((0, 2), dtype=np.int64)  # by slot: the lowest and the highest that is drawn of it, in steps
        self._address = np.zeros((0, 3), dtype=np.int64)  # by slot
        self._places: gl.Buffer
        self._segments: gl.Buffer
        self._vao: gl.VertexArray
        self._spot_vao: gl.VertexArray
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
            if self._sheet_of is not None:
                self._sheet_of.release()
                self._sheet_of = self._ctx.framebuffer((bigger,))
            for stale in (self._vao, self._spot_vao, self._sea_vao, self._places, self._segments):
                stale.release()
        self._address = np.concatenate([self._address, np.zeros((slots - old, 3), dtype=np.int64)])
        self._wet = np.concatenate([self._wet, np.zeros(slots - old, dtype=np.bool_)])
        self._span = np.concatenate([self._span, np.zeros((slots - old, 2), dtype=np.int64)])
        self._free.extend(range(slots - 1, old - 1, -1))
        self._places = self._ctx.buffer(reserve=slots * 24, dynamic=True)
        self._segments = self._ctx.buffer(reserve=slots * 16, dynamic=True)
        per_segment = [(self._places, "3f 3f/i", "in_place", "in_glide"), (self._segments, "4i/i", "in_segment")]
        self._vao = self._ctx.vertex_array(self._ground, per_segment, index_buffer=self._mesh)
        self._spot_vao = self._ctx.vertex_array(self.slices.spot, per_segment, index_buffer=self._mesh)
        self._sea_vao = self._ctx.vertex_array(self._sea, per_segment, index_buffer=self._mesh)

    def lay_with(self, bedrock: Bedrock | None) -> None:
        """From now on `Change.laid` may be asked of us."""
        self._bedrock = bedrock
        if self._sheet_of is not None:
            self._sheet_of.release()
        self._sheet_of = self._ctx.framebuffer((self._corners,)) if bedrock else None

    def _take(self, key: Key) -> int:
        """A free slot for a segment."""
        if not self._free:
            self._reserve(2 * len(self._address))
        slot = self._free.pop()
        self._slot[key] = slot
        self._address[slot] = key
        return slot

    def _drop(self, slot: int) -> None:
        self._based.discard(slot)
        if slot in self._gliding:
            self._free.append(self._gliding.pop(slot)[0])
        self._free.append(slot)

    def _lay(self, laid: list[Key]) -> None:
        """Have the card work out what stands there for now."""
        assert self._bedrock is not None
        where = [(self._take(key), key) for key in laid]
        assert self._sheet_of is not None  # and only now: there may have been too little room for them
        self._bedrock.lay(self._sheet_of, where)
        for slot, key in where:  # nobody here knows how it came out, so it may be anything
            self._wet[slot] = True
            hem = STRIDES[key[0]] * QUAD_M
            self._span[slot] = int(-DEEPEST_M - hem) * STEPS_PER_M, max(int(ORDINARY_M), 2 * self._bedrock.tallest(key)) * STEPS_PER_M
            if not complete(key):
                self._based.add(slot)

    def apply(self, change: Change) -> None:
        """Take what the streamer said changed."""
        self._sight.forget()
        for key in change.retired:  # first of all, so that there is room for the rest. Nobody sees anything before all of it is done
            self._drop(self._slot.pop(key))
            self._sharp.pop(key, None)
        if change.laid:
            self._lay(change.laid)
        now = clock.perf_counter()
        for prop in change.props:
            was = self._slot.get(prop.key)
            slot = self._take(prop.key)
            self._wet[slot] = wet = (prop.heights < prop.water).any()
            low, high = int(prop.heights.min()), int(prop.heights.max())
            if wet:
                low, high = min(low, int(prop.water.min())), max(high, int(prop.water.max()))
            span = low - STRIDES[prop.key[0]] * QUAD_M * STEPS_PER_M, high  # its skirt hangs a quad deep
            self._span[slot] = span
            if was is not None:
                if prop.glides and prop.key not in self._open:
                    self._gliding[slot] = was, now, span
                    self._span[slot] = self._span[was]
                    self._based.discard(was)
                else:
                    self._drop(was)
            ice = ((prop.water >= FROZEN_FROM[prop.climate & 255]) | (prop.climate >> COLD_BITS >= FROZEN)).astype(np.int32) << 25
            corners = np.stack([prop.heights, prop.climate | ice, prop.water], axis=-1)
            if prop.key[0] == 0:
                self._sharp[prop.key] = corners
            self._upload(prop.key, slot, corners)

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

    def _glides(self, slots: npt.NDArray[np.int64], places: npt.NDArray[np.float32], now: float) -> npt.NDArray[np.float32]:
        """`in_glide` of the shader, for each of these."""
        out = np.tile(np.array([-1.0, 1.0, 0.0], dtype=np.float32), (len(slots), 1))
        if not self._gliding and not self._based:
            return out
        wide = places[:, 2] * QUADS
        near = np.hypot(*(np.maximum(np.maximum(places[:, i], -places[:, i] - wide), 0.0) for i in (0, 1)))
        far = np.hypot(*(np.maximum(np.abs(places[:, i]), np.abs(places[:, i] + wide)) for i in (0, 1)))
        rough = np.isin(slots, np.fromiter((*self._based, *self._gliding), dtype=np.int64))
        for n in np.flatnonzero(rough).tolist():
            if (glide := self._gliding.get(int(slots[n]))) is not None and near[n] > STANDS_M:
                part = min((now - glide[1]) / GLIDE_S, 1.0)
                out[n, :2] = glide[0], part * part * (3.0 - 2.0 * part)
        if rough.any():  # whatever touches one of them reaches at least as far out as the nearest of them begins
            out[far >= near[rough].min(), 2] = HEM_M
        return out

    def _shows(self, slots: npt.NDArray[np.int64], places: npt.NDArray[np.float32], z: int, yaw: float, pitch: float, size: tuple[int, int]) -> npt.NDArray[np.bool_]:
        """Which segments may be in the picture. Those near by and those of a giant always are.

        One lies in a ball round its middle. Laid on the planet, no two spots get farther apart than they are on flat land, but for how high up they are.
        """
        corner, wide = places[:, :2].astype(np.float64), places[:, 2].astype(np.float64) * QUADS
        low, high = (self._span[slots] / STEPS_PER_M).T
        if self._based or self._gliding:
            low = low - HEM_M
        height = (low + high) / 2
        middle = bent(np.column_stack([corner + wide[:, None] / 2, height - z / STEPS_PER_M]), height)
        reach = (wide * math.sqrt(0.5) * (1.0 + np.maximum(high, 0.0) / RADIUS_M) + (high - low) / 2) * 1.001 + 1.0
        aside = np.maximum(np.maximum(corner, -corner - wide[:, None]), 0.0)
        always: npt.NDArray[np.bool_] = (np.hypot(aside[:, 0], aside[:, 1]) < NEAR_M) | (high > ORDINARY_M)
        return always | in_sight(middle, reach, yaw, pitch, size)

    def ease(self, on: bool) -> None:
        """Low-end mode, on or off: far off, four dots share what was painted once."""
        self.slices.merges = MERGES_M if on else NEVER

    def _draw_land(self, vao: gl.VertexArray, many: int) -> None:
        if self.one_sided:  # the far side of a hill is hidden by the hill, and was half of all that got painted
            self._ctx.enable(gl.CULL_FACE)
        vao.render(gl.TRIANGLES, vertices=QUADS * QUADS * 6, instances=many)
        self._ctx.disable(gl.CULL_FACE)  # but where two sizes meet one may look at a skirt from behind
        vao.render(gl.TRIANGLES, vertices=self._skirts, first=QUADS * QUADS * 6, instances=many)

    def _draw_bluffs(self, target: gl.Framebuffer, eye: tuple[int, int, int], yaw: float, pitch: float, spots: bool) -> None:
        part = self._ctx.shown()
        if self._ctx.shows("cliffs") and self.bluffs.shown:
            if self.bluffs.changed or len(self._rocks) != len(self.bluffs.shown) or self._look_up.stale(eye, yaw, pitch, target.size, self.spares):
                if self.bluffs.changed:
                    self._look_up.forget()
                    self._look_up.stale(eye, yaw, pitch, target.size, self.spares)
                middle, reach = self.bluffs.balls(*eye)
                self._rocks = in_sight(middle, reach, yaw, pitch, target.size) if self.spares else np.ones(len(reach), dtype=np.bool_)
                self.bluffs.changed = False
            if self.one_sided:
                self._ctx.enable(gl.CULL_FACE)
            self.bluffs.draw(eye, self._rocks, spots)
            self._ctx.disable(gl.CULL_FACE)
        self._ctx.shows(part)

    def _draw_sky(self) -> None:
        """Wherever nothing stands before it. So it comes after the land, and before the water, which one sees through."""
        if self._ctx.shows("sky"):
            self._ctx.depth_mask = False
            self._sky_vao.render(gl.TRIANGLES, vertices=3)
            self._ctx.depth_mask = True

    def draw(self, target: gl.Framebuffer, x: int, y: int, z: int,
             yaw: float, pitch: float, show_levels: bool = False, time: float = 0.0,
             lantern: float = 0.0, lights: list[Light] | None = None, marks: list[Light] | None = None, sea: bool = True) -> None:
        """Draw from an eye position in steps. Whoever draws more that may stand in water goes without the `sea`, and calls `draw_sea` after all of it:
        water covers whatever is not there yet."""
        self._in_sight = 0
        target.use()
        target.clear(depth=1.0)
        for program in (self._sky, self._ground, self._sea, self._cut, self._bluff, self._bluff_spot, self.slices.spot, self.slices.paint):
            aim(program, target, x, y, z, yaw, pitch)
        dx, dy = apart(x, y, self._volcano.x << QUAD_BITS, self._volcano.y << QUAD_BITS)  # so far off that it matters to nobody, from another face
        for program in (self._ground, self._sea, self._cut, self._bluff, self.slices.paint):
            program["crater"] = dx / STEPS_PER_M, dy / STEPS_PER_M, FOOT * QUAD_M * 1.0, RIM * QUAD_M * 1.0

        shine((self._ground, self._cut, self._bluff, self.slices.paint), lights or [], marks or [])
        self._ctx.disable(gl.CULL_FACE)
        self._ctx.enable(gl.DEPTH_TEST)
        if not self._slot:
            self._draw_sky()
            return

        now = clock.perf_counter()
        for slot, (was, _, span) in [each for each in self._gliding.items() if now - each[1][1] >= GLIDE_S]:
            del self._gliding[slot]
            self._free.append(was)
            self._span[slot] = span
            self._sight.forget()
        if self._sight.stale((x, y, z), yaw, pitch, target.size, face_of(x), self.spares):
            slots = np.fromiter(self._slot.values(), dtype=np.int64, count=len(self._slot))
            slots = slots[np.argsort(~self._wet[slots], kind="stable")]
            places, turn = camera_offsets(self._address[slots], x, y)
            seen = turn >= 0
            if self.spares:
                seen &= self._shows(slots, places, z, yaw, pitch, target.size)
            self._kept = slots[seen]
        slots = self._kept
        address = self._address[slots]
        places, turn = camera_offsets(address, x, y)
        first = address[:, 1:] * (QUADS * np.array(STRIDES, dtype=np.int64)[address[:, 0], None])
        first[:, 0] %= 2 * FACE_QUADS  # along its own face
        self._places.write(np.column_stack([places, self._glides(slots, places, now)]).astype(np.float32).tobytes())
        self._segments.write(np.column_stack([slots, address[:, 0] | turn << 8, first]).astype(np.int32).tobytes())
        self._corners.use(9)
        self._colours.use(0)
        self._reliefs.use(3)
        for program in (self._ground, self._cut, self._bluff, self.slices.paint):
            program["lantern"], program["show_levels"] = lantern, show_levels
            program["deep"] = self.deep and "relief" not in self._ctx.how.without
        for program in (self._ground, self._sea, self.slices.spot):
            program["camera_z"] = z
            program["water"] = program is self._sea
        if self._ctx.shows("ground"):
            sliced = self.sliced and not show_levels
            self._ground["sliced"] = self._cut["sliced"] = self._bluff["sliced"] = sliced
            if sliced:
                self.slices.look(target.size)
                self._draw_land(self._spot_vao, len(slots))
                self._draw_bluffs(target, (x, y, z), yaw, pitch, spots=True)
                self.slices.fill()
                self._ground["merges"] = self.slices.merges
                target.use()
                self._ctx.enable(gl.DEPTH_TEST)
            self._draw_land(self._vao, len(slots))
        self._draw_bluffs(target, (x, y, z), yaw, pitch, spots=False)
        if self.one_sided:
            self._ctx.enable(gl.CULL_FACE)

        for entry in self._cuts.values() if self._ctx.shows("caves") else ():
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

        self._ctx.disable(gl.CULL_FACE)
        self._draw_sky()
        self._in_sight = int(np.count_nonzero(self._wet[slots]))
        # Waves follow the camera's grain, so they run over an edge without a line.
        self._sea["afloat"] = tuple(at % (480 << QUAD_BITS) / (1 << QUAD_BITS) for at in (x, y))
        if sea:
            self.draw_sea(target, time)

    def draw_sea(self, target: gl.Framebuffer, time: float) -> None:
        """All the water of the land that was drawn last, seen from the same place."""
        wet = self._in_sight
        if self._ctx.shows("water") and wet:
            target.use()
            self._corners.use(9)
            self._ctx.enable(gl.DEPTH_TEST)
            self._ctx.disable(gl.CULL_FACE)
            self._sea["time"] = time
            self._ctx.enable(gl.BLEND)
            self._ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
            # The skirts sit after the quads in the mesh; the sea is level and needs none.
            self._sea_vao.render(gl.TRIANGLES, vertices=QUADS * QUADS * 6, instances=wet)
            self._ctx.disable(gl.BLEND)
