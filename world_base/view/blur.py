"""The world going out of focus, while the mind is somewhere else."""


from . import gl
from .shaders import BLUR_FRAGMENT, HUD_VERTEX


class Blur:
    def __init__(self, ctx: gl.Context) -> None:
        self._ctx = ctx
        self.program = ctx.program(vertex_shader=HUD_VERTEX, fragment_shader=BLUR_FRAGMENT)
        self._vao = ctx.vertex_array(self.program, [])
        self._size = (0, 0)
        self._texture: gl.Texture | None = None

    def draw(self, target: gl.Framebuffer, strength: float, dark: float = 0.0) -> None:
        """Soften what has been drawn so far. 0 leaves it alone, 1 leaves only light. `dark` takes the edges away, and leaves the rest sharp."""
        if max(strength, dark) < 0.01:
            return
        size = target.viewport[2], target.viewport[3]
        if size != self._size or self._texture is None:
            if self._texture is not None:
                self._texture.release()
            self._size, self._texture = size, self._ctx.texture(size, 4, smaller=True)
        self._ctx.copy(self._texture, target)
        self._texture.build_mipmaps()
        self._texture.looked_at(min_filter=gl.LINEAR_MIPMAP_LINEAR)
        target.use()
        self._ctx.disable(gl.DEPTH_TEST | gl.CULL_FACE | gl.BLEND)
        self._texture.use(0)
        self.program["screen"], self.program["box"] = size, (0, 0, *size)
        self.program["strength"], self.program["dark"] = min(strength, 1.0), min(dark, 1.0)
        self._vao.render(gl.TRIANGLE_STRIP, vertices=4)
