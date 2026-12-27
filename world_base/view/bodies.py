"""Draws figures: meshes made of their cells, moved by poses."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from ..world.edges import wall
from ..world.figures import EMPTY, Figure, Part
from ..world.ring import STEPS_PER_M
from . import gl
from .shaders import BODY_FRAGMENT, BODY_VERTEX

type F32 = npt.NDArray[np.float32]
type F64 = npt.NDArray[np.float64]

MOST_PARTS: Final = 24
MOST_COLOURS: Final = 12
_FINE: Final = 256  # steps to a cell while meshing, so bevels have room


@dataclass(frozen=True, slots=True)
class Turn:
    """How a part is held: degrees about its joint, and a push in cells."""

    pitch: float = 0.0  # tips forward
    roll: float = 0.0  # leans right
    yaw: float = 0.0  # turns right
    push: tuple[float, float, float] = (0.0, 0.0, 0.0)


type Pose = Mapping[str, Turn]


def part_mesh(part: Part, bevel: int = 56) -> F64:
    """(n, 7): place in cells from the figure's origin, normal, slot. Closed, like all walls."""
    low = np.array([min(b[i] for b in _corners(part)) for i in range(3)])
    high = np.array([max(b[i] for b in _corners(part)) for i in range(3, 6)])
    slots = np.full(high - low + 2, EMPTY, dtype=np.int64)
    for box in part.boxes:
        a, b = (np.array(at) - low + 1 for at in ((box.x0, box.y0, box.z0), (box.x1, box.y1, box.z1)))
        slots[a[0] : b[0], a[1] : b[1], a[2] : b[2]] = box.slot
    solid = slots != EMPTY
    # One more empty layer above, since a block does not own what stands on its high sides.
    solid, slots = np.pad(solid, ((0, 1),) * 3), np.pad(slots, ((0, 1),) * 3, constant_values=EMPTY)
    triangles = wall(solid, np.full(np.array(solid.shape) - 1, bevel, dtype=np.int64), _FINE).astype(np.float64) / _FINE
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    length = np.linalg.norm(normal, axis=1)
    triangles, normal = triangles[length > 1e-9], normal[length > 1e-9] / length[length > 1e-9, None]
    # The colour is that of the solid cell nearest behind the middle of the triangle.
    middle = triangles.mean(axis=1) - normal * 0.3
    full = np.argwhere(solid)
    nearest = np.argmin(((middle[:, None] - (full - 0.5)[None]) ** 2).sum(axis=-1), axis=1)
    slot = slots[tuple(full[nearest].T)]
    out = np.empty((len(triangles), 3, 7))
    out[..., :3] = triangles + low
    out[..., 3:6], out[..., 6] = normal[:, None], slot[:, None]
    flat: F64 = out.reshape(-1, 7)
    return flat


def _corners(part: Part) -> list[tuple[int, int, int, int, int, int]]:
    return [(b.x0, b.y0, b.z0, b.x1, b.y1, b.z1) for b in part.boxes if b.slot != EMPTY]


def _moved(turn: Turn, joint: tuple[float, float, float]) -> F64:
    """The matrix that turns a part about its joint, in cells."""
    cp, sp = math.cos(math.radians(turn.pitch)), math.sin(math.radians(turn.pitch))
    cr, sr = math.cos(math.radians(turn.roll)), math.sin(math.radians(turn.roll))
    cy, sy = math.cos(math.radians(turn.yaw)), math.sin(math.radians(turn.yaw))
    pitch = np.array([[1, 0, 0], [0, cp, sp], [0, -sp, cp]])
    roll = np.array([[cr, 0, sr], [0, 1, 0], [-sr, 0, cr]])
    yaw = np.array([[cy, sy, 0], [-sy, cy, 0], [0, 0, 1]])
    out = np.eye(4)
    out[:3, :3] = yaw @ pitch @ roll
    at = np.array(joint)
    out[:3, 3] = at + np.array(turn.push) - out[:3, :3] @ at
    return out


def pose_matrices(figure: Figure, pose: Pose, root: F64) -> F32:
    """One matrix for each part, from cells to metres from the camera."""
    done: dict[str, F64] = {"": root}
    waiting = {part.name: part for part in figure.parts}
    while waiting:
        ready = [part for part in waiting.values() if part.on in done]
        if not ready:
            raise ValueError(f"parts hang from nothing: {sorted(waiting)}")
        for part in ready:
            done[part.name] = done[part.on] @ _moved(pose.get(part.name, Turn()), part.joint)
            del waiting[part.name]
    return np.stack([done[part.name] for part in figure.parts]).astype(np.float32)


def standing(figure: Figure, east: float, north: float, up: float, heading: float,
             tilt: float = 0.0, lean: float = 0.0, size: float = 1.0, tall: float = 1.0) -> F64:
    """The matrix of a figure on its feet at a place, in metres from the camera.

    `tall` stretches it upward and thins it to match.
    """
    out = _moved(Turn(pitch=math.degrees(tilt), roll=math.degrees(lean), yaw=math.degrees(heading)), (0, 0, 0))
    out[:3, :3] *= figure.cell / STEPS_PER_M * size
    out[:3, :3] *= tall ** -0.5, tall ** -0.5, tall  # its columns are the figure's own ways
    out[:3, 3] = east, north, up
    return out


class Bodies:
    """Owns the figures' meshes on the GPU."""

    def __init__(self, ctx: gl.Context) -> None:
        self._ctx = ctx
        self.program = ctx.program(vertex_shader=BODY_VERTEX, fragment_shader=BODY_FRAGMENT)
        self._meshes: dict[tuple[Part, ...], tuple[gl.Buffer, gl.VertexArray]] = {}

    def _mesh(self, figure: Figure) -> gl.VertexArray:
        if figure.parts not in self._meshes:
            if len(figure.parts) > MOST_PARTS:
                raise ValueError(f"a figure may have {MOST_PARTS} parts, not {len(figure.parts)}")
            rows = [np.column_stack([mesh, np.full(len(mesh), i)]) for i, part in enumerate(figure.parts)
                    for mesh in (part_mesh(part),)]
            buffer = self._ctx.buffer(np.concatenate(rows).astype(np.float32).tobytes())
            vao = self._ctx.vertex_array(self.program, [(buffer, "3f 3f 1f 1f", "in_position", "in_normal", "in_slot", "in_part")])
            self._meshes[figure.parts] = buffer, vao
        return self._meshes[figure.parts][1]

    def draw(self, figure: Figure, pose: Pose, root: F64, light: tuple[float, float], flash: float = 0.0,
             clear: float = 1.0, aura: float = 0.0) -> None:
        """`light` is how much sky and how much sun reaches it, and `aura` how strongly it glows purple round its edges. The caller sets the camera.

        Under 1, `clear` lets what is behind the skin show through it: draw those last, far to near.
        """
        vao = self._mesh(figure)
        matrices = np.tile(np.eye(4, dtype=np.float32), (MOST_PARTS, 1, 1))
        matrices[: len(figure.parts)] = pose_matrices(figure, pose, root)
        self.program["pose"] = matrices.transpose(0, 2, 1).tobytes()
        colours = [*figure.palette, *[(0.0, 0.0, 0.0)] * (MOST_COLOURS - len(figure.palette))]
        self.program["palette"] = np.array(colours, dtype=np.float32).tobytes()
        self.program["light"] = light
        self.program["flash"] = flash
        self.program["clear"] = clear
        self.program["aura"] = aura
        if clear < 1:  # its own far side would show through in no order at all
            self._ctx.enable(gl.CULL_FACE)
        vao.render(gl.TRIANGLES)
        self._ctx.disable(gl.CULL_FACE)
