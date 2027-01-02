"""The only file that knows ModernGL. Everything else draws with what is here, on a desktop and in a browser alike.

ModernGL 6 wants everything said beforehand: which uniforms a program has and of what type, where each input of a shader sits, how a texture is filtered. All of that
stands in the shaders already, so `Program` reads it there. What a browser does not have, OpenGL 4 mostly, is not used at all, or has a second way here (`draw_each`).

Shaders are written once, as `#version 330 core`, in words that WebGL 2 understands too: no whole number where a fraction is meant, and no `buffer`.

The picture is drawn on a sheet of our own (`Context.begin`) and put into the window when it is done (`Context.end`), since a browser lets nobody read its window.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final

import moderngl
import numpy as np
import numpy.typing as npt

from engine_tools.type_sis.cleanup import cleanup

from .shaders import HUD_VERTEX, LARGER_FRAGMENT

BLEND, DEPTH_TEST, CULL_FACE = 1, 2, 4
TRIANGLES, TRIANGLE_STRIP, POINTS = "triangles", "triangle_strip", "points"
NEAREST, LINEAR, LINEAR_MIPMAP_LINEAR = "nearest", "linear", "linear_mipmap_linear"
ZERO, ONE, SRC_ALPHA, ONE_MINUS_SRC_ALPHA, SRC_COLOR = "zero", "one", "src_alpha", "one_minus_src_alpha", "src_color"
_FORMATS: Final = {("f1", 1): "r8unorm", ("f1", 2): "rg8unorm", ("f1", 4): "rgba8unorm", ("f2", 4): "rgba16float", ("f4", 1): "r32float", ("f4", 4): "rgba32float", ("i4", 4): "rgba32sint", ("d4", 1): "depth32float"}
_KINDS: Final = "float|vec2|vec3|vec4|int|ivec2|ivec3|ivec4|uint|uvec2|uvec3|uvec4|bool|mat2|mat3|mat4"
_UNIFORM: Final = re.compile(rf"^[ \t]*uniform[ \t]+(?:highp[ \t]+)?({_KINDS}|[iu]?sampler\w+)[ \t]+([^;]+);", re.M)
_INPUT: Final = re.compile(rf"^(?:layout\s*\(location\s*=\s*(\d+)\)\s*)?in[ \t]+({_KINDS})[ \t]+(\w+);", re.M)
_OUTPUT: Final = re.compile(rf"^out[ \t]+({_KINDS})[ \t]+(\w+);", re.M)
_NUMBER: Final = re.compile(r"-?\d+(?:\.\d*)?")

CARD: Final = "card"  # who lets go of things on the card: the thread that draws, and nobody else. No pool of Type Sister's may have this name, or a worker of it would do it and end the program
FOUND: Final[dict[str, int]] = {}  # what only the net below let go of, by kind: something forgot to

UNITS: Final = {"ground": 0, "words": 0, "seen": 0, "pages": 0, "roofs": 1, "tops": 2, "walls": 4, "relief": 3, "skins": 5, "canopy": 6, "forms": 7, "heaven": 8, "corners": 9, "places": 10, "looks": 11, "front": 12, "fine": 13, "merged": 14}  # where each picture is looked for


@dataclass(frozen=True, slots=True)
class How:
    """What is left out of the picture, while somebody measures what each thing takes: see measure.py. At any other time, nothing."""

    without: frozenset[str] = frozenset()
    samples: bool = True  # several to a dot, for smooth edges
    half: bool = False  # half as wide and half as high, and made larger in the end


def _net(thing: "Buffer | Texture | Framebuffer | Program | VertexArray", ctx: "Context", card: list[Any]) -> None:
    """A net under what is let go by hand. Once nobody holds `thing` any more, what it had on the card goes too: on the thread that draws, in
    `Context.tidy`, since no other may speak to the card. `card` is all the net holds. With the thing itself in there it would never die."""
    def let_go(of: Any = ctx.of) -> None:
        for each in card:
            if not each.released:
                of.release(each)
                FOUND[label] = FOUND.get(label, 0) + 1
    label = type(thing).__name__
    cleanup().watch(thing, let_go, pool=CARD, label=label)


class Buffer:
    def __init__(self, ctx: "Context", data: Any = None, reserve: int = 0, dynamic: bool = False) -> None:
        usage: Any = "dynamic_draw" if dynamic else "static_draw"
        self._ctx, self._usage = ctx, usage
        self.of = ctx.of.buffer(data, usage=usage) if data is not None and len(data) else ctx.of.buffer(size=max(reserve, 4), usage=usage)
        self.size: int = self.of.size
        _net(self, ctx, [self.of])

    def write(self, data: bytes, offset: int = 0) -> None:
        self.of.write(data, offset)

    def read(self) -> bytes:
        return self.of.read()

    def release(self) -> None:
        if not self.of.released:
            self._ctx.of.release(self.of)


class _Index(Buffer):
    def __init__(self, ctx: "Context", data: bytes) -> None:
        self._ctx = ctx
        self.of = ctx.of.buffer(data, index=True)
        self.size = self.of.size
        _net(self, ctx, [self.of])


class Texture:
    """A picture, or a pile of `layers`, and how it is looked at."""

    def __init__(self, ctx: "Context", size: tuple[int, int], parts: int, data: bytes | None = None, dtype: str = "f1", layers: int = 0, smaller: bool = False) -> None:
        self._ctx, self.size, self.layers = ctx, (int(size[0]), int(size[1])), layers
        self._thin = parts == 3  # there are no pictures of three parts: a fourth goes along
        form: Any = _FORMATS[dtype, 4 if self._thin else parts]
        levels = max(self.size).bit_length() if smaller else 1
        self.of = ctx.of.texture(self.size, form, array=layers, levels=levels)
        self._look: dict[str, Any] = {"min_filter": LINEAR if dtype == "f1" else NEAREST, "mag_filter": LINEAR if dtype == "f1" else NEAREST}
        self._sampler: moderngl.Sampler | None = None
        self._card: list[Any] = [self.of]  # and the sampler, while there is one
        _net(self, ctx, self._card)
        if data is not None:
            self.write(data)

    @property
    def width(self) -> int:
        return self.size[0]

    @property
    def height(self) -> int:
        return self.size[1]

    def write(self, data: bytes, place: tuple[int, int, int, int] | None = None) -> None:
        """All of it, or `place`: from where, and how wide and high."""
        if self._thin:
            thin = np.frombuffer(data, dtype=np.uint8).reshape(-1, 3)
            data = np.column_stack([thin, np.full(len(thin), 255, dtype=np.uint8)]).tobytes()
        if self.layers:
            each = len(data) // self.layers
            for layer in range(self.layers):
                self.of.write(data[layer * each : (layer + 1) * each], layer=layer)
        elif place:
            self.of.write(data, place[2:], place[:2])
        else:
            self.of.write(data)

    def read(self) -> bytes:
        return self.of.read()

    def build_mipmaps(self) -> None:
        self.of.mipmaps()

    def looked_at(self, **how: Any) -> None:
        """`min_filter`, `mag_filter`, `wrap_x`, `wrap_y`, `anisotropy`."""
        self._look |= how
        self._forget()

    def _forget(self) -> None:
        if self._sampler is not None:
            self._ctx.of.release(self._sampler)
            self._sampler = None
            del self._card[1:]

    def use(self, unit: int) -> None:
        if self._sampler is None:
            self._sampler = self._ctx.of.sampler(self.of, **self._look)
            self._card.append(self._sampler)
        self._sampler.use(unit)

    def release(self) -> None:
        self._forget()
        if not self.of.released:
            self._ctx.of.release(self.of)


class Framebuffer:
    def __init__(self, ctx: "Context", of: moderngl.Framebuffer, size: tuple[int, int], owns: tuple[Any, ...] = ()) -> None:
        self._ctx, self.of, self.size, self.owns = ctx, of, size, owns
        _net(self, ctx, [of])

    @property
    def viewport(self) -> tuple[int, int, int, int]:
        return 0, 0, *self.size

    @property
    def width(self) -> int:
        return self.size[0]

    @property
    def height(self) -> int:
        return self.size[1]

    def use(self) -> None:
        self._ctx.fbo = self
        self.of.use()

    def clear(self, red: float = 0.0, green: float = 0.0, blue: float = 0.0, alpha: float = 0.0, depth: float = 1.0) -> None:
        self._ctx.of.depth_write = True
        each: list[Any] = [(0, 0, 0, 0) if "int" in str(page.format) else (red, green, blue, alpha) for page, *_ in self.of.attachments if "depth" not in str(page.format)]
        self.of.clear_color, self.of.clear_depth = each if len(each) > 1 else each[0], depth
        self.use()
        self.of.clear()

    def read(self) -> bytes:
        """The colours, four parts to a dot, from the bottom up."""
        picture = self.owns[0]
        return bytes(self._ctx.resolved(picture.of if isinstance(picture, Texture) else picture).read())

    def release(self) -> None:
        if not self.of.released:
            self._ctx.of.release(self.of)


def _declared(source: str) -> tuple[str, dict[str, str], list[str], dict[str, Any]]:
    """The source without what WebGL cannot read, the uniforms and their types, the samplers, and what uniforms are worth unless somebody says otherwise."""
    types: dict[str, str] = {}
    samplers: list[str] = []
    worth: dict[str, Any] = {}

    def seen(found: re.Match[str]) -> str:
        kind, names = found[1], list[str]()
        for each in re.split(r",(?![^()]*\))", found[2]):
            name, _, value = (part.strip() for part in each.partition("="))
            names.append(name)
            bare, _, many = name.partition("[")
            if "sampler" in kind:
                samplers.append(bare)
            else:
                types[bare] = f"{kind}[{many}" if many else kind
                if value:
                    numbers = [float(number) for number in _NUMBER.findall(value.partition("(")[2] or value)]
                    size = {"vec2": 2, "vec3": 3, "vec4": 4}.get(kind, 1)
                    worth[bare] = tuple(numbers * size if len(numbers) == 1 else numbers) if size > 1 else numbers[0]
        return f"uniform {kind} {', '.join(names)};"
    return _UNIFORM.sub(seen, source.strip()), types, samplers, worth


def texts(vertex: str, fragment: str) -> tuple[str, str, dict[str, int]]:
    """Two shaders as ModernGL gets them, and where each input sits."""
    places: dict[str, int] = {}

    def place(found: re.Match[str]) -> str:
        places[found[3]] = at = int(found[1]) if found[1] else max(places.values(), default=-1) + 1
        return f"layout (location = {at}) in {found[2]} {found[3]};"
    return _INPUT.sub(place, _declared(vertex)[0]), _OUTPUT.sub(r"layout (location = 0) out \1 \2;", _declared(fragment)[0]), places


class Program:
    def __init__(self, ctx: "Context", vertex_shader: str, fragment_shader: str) -> None:
        self._ctx = ctx
        _, types, samplers, worth = _declared(vertex_shader)
        _, more, others, too = _declared(fragment_shader)
        ctx.of.shaders["vertex"], ctx.of.shaders["fragment"], self.places = texts(vertex_shader, fragment_shader)
        self.units = {name: UNITS[name] for name in samplers + others}
        self._texts = ctx.of.shaders["vertex"], ctx.of.shaders["fragment"]
        self._types = types | more
        self._card: list[Any] = []
        self._make()
        _net(self, ctx, self._card)
        for name, value in (worth | too).items():
            self[name] = value

    def _make(self) -> None:
        self._ctx.of.shaders["vertex"], self._ctx.of.shaders["fragment"] = self._texts
        self.of = self._ctx.of.program("vertex", "fragment", samplers=self.units, uniforms=self._types)
        self._card[:] = [self.of]

    def __contains__(self, name: object) -> bool:
        return name in self._types

    def __setitem__(self, name: str, value: Any) -> None:
        self._ctx.now(self)
        self.of[name] = value

    def release(self) -> None:
        self._ctx.of.release(self.of)


class VertexArray:
    """What to draw, and by which program."""

    def __init__(self, ctx: "Context", program: Program, content: Sequence[tuple[Any, ...]], index_buffer: _Index | None = None) -> None:
        self._ctx, self._program, self._content, self._index = ctx, program, content, index_buffer
        self.of = self._bound(0)
        self._each: list[tuple[moderngl.VertexArray, tuple[int, int, int]]] = []
        self._firsts: list[int] = []  # of each of those, which instance it begins at
        self._own: list[Any] = [] if self.of is ctx.of.empty_vertex_array else [self.of]
        self._card = self._own.copy()
        _net(self, ctx, self._card)

    def _bound(self, first: int) -> moderngl.VertexArray:
        """With what belongs to each instance beginning at the `first` of them."""
        parts: list[Any] = []
        for buffer, form, *names in self._content:
            own = form.endswith("/i")
            offset = first * 4 * sum(int(each[:-1]) for each in form.removesuffix("/i").split()) if own else 0
            parts += buffer.of.bind(form.removesuffix("/i") + " /i" * own, *(self._program.places[name] for name in names), offset=offset)
        return self._ctx.of.vertex_array(parts, self._index.of if self._index else None) if parts else self._ctx.of.empty_vertex_array

    def render(self, mode: str = TRIANGLES, vertices: int = -1, instances: int = 1, first: int = 0) -> None:
        if vertices < 0:
            vertices = self._index.size // 4 if self._index else self.of.vertices
        if vertices and instances:
            self._ctx.now(self._program)
            self._ctx.count(vertices // 3 if mode == TRIANGLES else vertices - 2, instances)
            self.of.use()
            self.of.draw(vertices, first, instances=instances, mode=mode)  # type: ignore[arg-type]

    def orders(self, rows: npt.NDArray[np.int64]) -> None:
        """What `draw_each` will draw: how many corners and instances, and the first of each."""
        if len(set(self._firsts)) < len(self._firsts):
            self._drop()
        had = {first: of for first, (of, _) in zip(self._firsts, self._each, strict=True)}  # the dear part is to make them, and most begin where they did
        self._firsts = rows[:, 3].tolist()
        self._each = [(had.pop(first) if first in had else self._bound(first), (corners, many, start)) for corners, many, start, first in rows.tolist()]
        for of in had.values():
            self._ctx.of.release(of)
        self._card[:] = self._own + [of for of, _ in self._each if of is not self._ctx.of.empty_vertex_array]

    def draw_each(self, only: Sequence[int] | None = None) -> None:
        """All of the orders. OpenGL 4 could take them at one stroke, but not a browser, and there are never more than a few hundred.

        `only`: so many instances of each, the first ones.
        """
        self._ctx.now(self._program)
        for n, (of, (corners, many, start)) in enumerate(self._each):
            if only is not None:
                many = only[n]
            if corners and many:
                self._ctx.count(corners // 3, many)
                of.use()
                of.draw(corners, start, instances=many, mode=TRIANGLES)  # type: ignore[arg-type]

    def _drop(self) -> None:
        for of, _ in self._each:
            self._ctx.of.release(of)
        self._each, self._firsts = [], []
        self._card[:] = self._own

    def release(self) -> None:
        self._drop()
        if self.of is not self._ctx.of.empty_vertex_array and not self.of.released:
            self._ctx.of.release(self.of)


class Context:
    def __init__(self) -> None:
        self.of = moderngl.get_context()
        self._bound: Program | None = None
        self._blend: tuple[str, str] = (SRC_ALPHA, ONE_MINUS_SRC_ALPHA)
        self._blends = False
        self.fbo: Framebuffer | None = None
        self._sheet: Framebuffer | None = None
        self._samples = True
        self._large: tuple[Texture, Framebuffer] | None = None  # as large as the window, for a sheet that is not
        self._stretch: tuple[Program, VertexArray] | None = None
        self._dot: Any = None  # see `finish`
        self._flat: dict[tuple[int, int], tuple[Any, Any]] = {}
        self.size = (1, 1)
        self.how = How()
        self.sent: dict[str, tuple[int, int]] = {}  # in this frame, by what it was for: how often something was drawn, and triangles
        self._for = ""

    # ---- things

    def buffer(self, data: bytes | None = None, reserve: int = 0, dynamic: bool = False) -> Buffer:
        return Buffer(self, data, reserve, dynamic)

    def index(self, data: bytes) -> _Index:
        return _Index(self, data)

    def texture(self, size: tuple[int, int], parts: int, data: bytes | None = None, dtype: str = "f1", smaller: bool = False) -> Texture:
        """With `smaller`, there is room for ever smaller copies: see `build_mipmaps`."""
        return Texture(self, size, parts, data, dtype, smaller=smaller)

    def texture_array(self, size: tuple[int, int, int], parts: int, data: bytes, smaller: bool = False) -> Texture:
        return Texture(self, size[:2], parts, data, layers=size[2], smaller=smaller)

    def program(self, vertex_shader: str, fragment_shader: str) -> Program:
        return Program(self, vertex_shader, fragment_shader)

    def vertex_array(self, program: Program, content: Sequence[tuple[Any, ...]], index_buffer: _Index | None = None) -> VertexArray:
        return VertexArray(self, program, content, index_buffer)

    def framebuffer(self, pictures: Sequence[Texture]) -> Framebuffer:
        return Framebuffer(self, self.of.framebuffer([each.of for each in pictures]), pictures[0].size, tuple(pictures))

    def sheet(self, size: tuple[int, int], samples: bool = True) -> Framebuffer:
        """Something to draw a world on, with depth."""
        colour = self.of.texture(size, "rgba8unorm", multisampled=samples)
        depth = self.of.texture(size, "depth32float", multisampled=samples)
        return Framebuffer(self, self.of.framebuffer([colour, depth]), size, (colour, depth))

    # ---- what is drawn

    @property
    def card(self) -> str:
        """What draws here, by its own name."""
        return str(self.of.info["renderer"])

    def shows(self, what: str) -> bool:
        """Whether this is drawn, and not left out. What is drawn from now on counts as it."""
        self._for = what
        return what not in self.how.without

    def shown(self) -> str:
        """As what it counts just now."""
        return self._for

    def count(self, triangles: int, instances: int) -> None:
        times, before = self.sent.get(self._for, (0, 0))
        self.sent[self._for] = times + 1, before + triangles * instances

    # ---- how to draw

    def now(self, program: Program) -> None:
        if self._bound is not program:
            self._bound = program
            program.of.use()

    def enable(self, what: int) -> None:
        self._switch(what, True)

    def disable(self, what: int) -> None:
        self._switch(what, False)

    def _switch(self, what: int, on: bool) -> None:
        if what & DEPTH_TEST:
            self.of.depth_test = on
        if what & CULL_FACE:
            self.of.cull_face = "back" if on else None
        if what & BLEND:
            self._blends = on
            self._mix()

    def _mix(self) -> None:
        if self._blends:
            self.of.blend(*self._blend)  # type: ignore[arg-type]
        else:
            self.of.blend()

    @property
    def blend_func(self) -> tuple[str, str]:
        return self._blend

    @blend_func.setter
    def blend_func(self, how: tuple[str, str]) -> None:
        self._blend = how
        if self._blends:
            self._mix()

    @property
    def depth_mask(self) -> bool:
        return self.of.depth_write

    @depth_mask.setter
    def depth_mask(self, on: bool) -> None:
        """Whether what is drawn hides what comes after it."""
        self.of.depth_write = on

    # ---- a frame

    def begin(self, size: tuple[int, int]) -> Framebuffer:
        """The sheet for this frame, as large as the window unless `how` says otherwise."""
        self.of.screen.size = size
        if self.how.half:
            size = max(size[0] // 2, 1), max(size[1] // 2, 1)
        self.size, self.sent, self._for = size, {}, ""
        if self._sheet is None or self._sheet.size != size or self._samples != self.how.samples:
            for old in (*(self._sheet.owns if self._sheet else ()), *(each for pair in self._flat.values() for each in pair[:1])):
                self.of.release(old)
            if self._sheet:
                self._sheet.release()
            self._flat.clear()
            if self._large:
                self._large[1].release()
                self._large[0].release()
                self._large = None
            self._sheet, self._samples = self.sheet(size, self.how.samples), self.how.samples
        self._blends, self._blend, self._bound = False, (SRC_ALPHA, ONE_MINUS_SRC_ALPHA), None
        self.of.start_frame()
        self._sheet.use()
        return self._sheet

    def end(self) -> None:
        """Put it into the window."""
        if self._sheet:
            picture = self.resolved(self._sheet.owns[0])
            self.of.present(picture if picture.size == self.of.screen.size else self._larger(picture, self.of.screen.size))
        self._bound = None

    def finish(self) -> None:
        """Wait until the card is done with all it was told. It is asked for a single dot of the picture, and cannot say before: that holds in a browser too."""
        if self._sheet:
            if self._dot is None:
                self._dot = self.of.texture((1, 1), "rgba8unorm")
            self.of.copy_texture(self.resolved(self._sheet.owns[0]), self._dot, (1, 1))
            self._dot.read()

    def _larger(self, picture: Any, size: tuple[int, int]) -> Any:
        """The same, as large as the window."""
        if self._large is None:
            page = self.texture(size, 4)
            self._large = page, self.framebuffer([page])
        if self._stretch is None:
            program = self.program(HUD_VERTEX, LARGER_FRAGMENT)
            self._stretch = program, self.vertex_array(program, [])
        (page, target), (program, all_of) = self._large, self._stretch
        target.use()
        self.disable(DEPTH_TEST | CULL_FACE | BLEND)
        program["screen"], program["box"] = size, (0, 0, *size)
        how: dict[str, Any] = {"min_filter": LINEAR, "mag_filter": LINEAR, "wrap_x": "clamp_to_edge", "wrap_y": "clamp_to_edge"}
        look = self.of.sampler(picture, **how)
        look.use(UNITS["seen"])
        self._for = ""
        all_of.render(TRIANGLE_STRIP, vertices=4)
        self.of.release(look)
        return page.of

    def resolved(self, picture: Any) -> Any:
        """The same with one colour to a dot."""
        if not picture.multisampled:
            return picture
        if picture.size not in self._flat:
            self._flat[picture.size] = self.of.texture(picture.size, "rgba8unorm"), None
        flat = self._flat[picture.size][0]
        self.of.copy_texture(picture, flat)
        if self.fbo:
            self.fbo.of.use()
        return flat

    def copy(self, to: Texture, target: Framebuffer) -> None:
        """What has been drawn so far, as a picture of the same size."""
        self.of.copy_texture(target.owns[0], to.of)
        target.use()

    def tidy(self) -> None:
        """Once a frame: let go of what nobody holds any more. It takes a fifth of a millisecond at most."""
        cleanup().turn(CARD)

    def release(self) -> None:
        self.of.release("all")
        self._bound = self._sheet = self.fbo = self._large = self._stretch = self._dot = None
        self._flat.clear()


def context() -> Context:
    """Of the window that is current on this thread."""
    return Context()
