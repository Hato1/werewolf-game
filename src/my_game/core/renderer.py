"""Callable drawing interface that routes surfaces to the active render backend."""

import sys

import pygame as pg

from my_game.constants import SCREEN_SIZE
from my_game.core.gl_renderer import GLRenderer
from my_game.core.input_manager import InputManager
from my_game.core.logger import get_logger

logger = get_logger(__name__)

# Masks for a 32-bit surface without an alpha channel (RGBA order).
# On macOS the default surface format includes an alpha channel. Drawing alpha-blended
# sprites onto that surface leaves the frame transparent, which shows up as a black
# screen when the software renderer blits it to the display.
OPAQUE_SURFACE_MASKS = (0xFF0000, 0x00FF00, 0x0000FF, 0)


def make_opaque_surface(size: tuple[int, int]) -> pg.Surface:
    """Create a surface with an opaque 32-bit pixel format on every platform."""
    return pg.Surface(size, 0, 32, OPAQUE_SURFACE_MASKS)


def set_opengl_flags():
    # Set OpenGL context attributes for Pygame before creating the window.
    # Without this the OpenGL context may not be created with the desired version and profile.
    # And on some platforms, failing to set these attributes may result in an incompatible OpenGL context.
    pg.display.gl_set_attribute(pg.GL_CONTEXT_MAJOR_VERSION, 3)
    pg.display.gl_set_attribute(pg.GL_CONTEXT_MINOR_VERSION, 3)
    pg.display.gl_set_attribute(pg.GL_CONTEXT_PROFILE_MASK, pg.GL_CONTEXT_PROFILE_CORE)
    pg.display.gl_set_attribute(pg.GL_CONTEXT_FORWARD_COMPATIBLE_FLAG, 1)


def get_available_scales() -> list[int]:
    """Get list of available resolution scales that fit in the user's display."""
    if sys.platform == "emscripten":
        return [1]

    try:
        # TODO: Don't default to the first display size blindly, consider all available displays.
        display_info = pg.display.get_desktop_sizes()[0]
    except pg.error:
        display_info = (3840, 2160)
        logger.exception(f"Failed to get display info. Defaulting to {display_info}.")

    max_width = display_info[0]
    max_height = display_info[1]

    base_width = SCREEN_SIZE[0]
    base_height = SCREEN_SIZE[1]

    available_scales = []
    scale = 0
    while True:
        scale += 1
        scaled_width = base_width * scale
        scaled_height = base_height * scale
        if scaled_width <= max_width and scaled_height <= max_height:
            available_scales.append(scale)
        else:
            break

    return available_scales if available_scales else [1]


def suggest_resolution_scale():
    """Suggest a sane resolution scale based on available display scales."""
    scales = get_available_scales()
    if len(scales) > 2:  # noqa: PLR2004
        return scales[-2]
    return scales[-1]


class Renderer:
    def __init__(
        self,
        input_manager: InputManager,
        *,
        open_gl: bool,
        scale_factor: int,
        fullscreen: bool,
        icon: pg.Surface | None = None,
    ) -> None:
        self.options = 0
        self.windowed_scale_factor = scale_factor
        self.scale_factor = scale_factor
        self.input_manager = input_manager
        self.fullscreen = fullscreen

        pg.init()

        if open_gl and sys.platform != "emscripten":
            set_opengl_flags()
            self.options |= pg.OPENGL | pg.DOUBLEBUF
        if self.fullscreen and sys.platform != "emscripten":
            self.options |= pg.FULLSCREEN
            self.scale_factor = get_available_scales()[-1]
        if icon:
            pg.display.set_icon(icon)
        self.screen = self.make_screen()
        self.input_manager.set_screen_scale_factor(self.scale_factor)

        self.surface = make_opaque_surface(SCREEN_SIZE)
        self.gl_renderer = GLRenderer() if open_gl else None

    @property
    def rect(self) -> pg.Rect:
        return self.surface.get_rect()

    def make_screen(self) -> pg.Surface:
        scaled_screen_size = (SCREEN_SIZE[0] * self.scale_factor, SCREEN_SIZE[1] * self.scale_factor)
        screen = pg.display.set_mode(scaled_screen_size, self.options)
        return screen

    def toggle_fullscreen(self) -> None:
        """Toggle fullscreen mode."""
        self.fullscreen = not self.fullscreen
        if self.fullscreen:
            self.options |= pg.FULLSCREEN
            new_scale_factor = get_available_scales()[-1]
        else:
            self.options &= ~pg.FULLSCREEN
            new_scale_factor = self.windowed_scale_factor
        self.set_scale_factor(new_scale_factor, entering_fullscreen=self.fullscreen)

    def set_scale_factor(self, scale_factor: int, *, entering_fullscreen: bool = False) -> None:
        """Change the resolution scale and recreate the screen.

        Args:
            scale_factor: New scale factor for resolution.
        """
        if not entering_fullscreen:
            self.windowed_scale_factor = scale_factor

            if self.fullscreen:
                logger.warning("Cannot change windowed scale factor while in fullscreen mode.")
                return

        # Releasing must happen while the old OpenGL context is still current.
        # ``make_screen`` destroys and recreates the context, so releasing
        # afterwards would delete old object IDs inside the new context.
        gl_renderer = self.gl_renderer
        if gl_renderer is not None:
            gl_renderer.release_context()
            self.gl_renderer = None

        self.scale_factor = scale_factor
        self.screen = self.make_screen()
        self.input_manager.set_screen_scale_factor(scale_factor)
        if gl_renderer is not None:
            self.gl_renderer = GLRenderer()

    def fill(self, color: pg.Color | str) -> None:
        self.surface.fill(color)
        if self.gl_renderer is not None:
            self.gl_renderer.blit_to_lit(self.surface, self.rect)

    def fit(self, surface: pg.Surface) -> pg.Surface:
        if self.gl_renderer is not None:
            return self.gl_renderer.resize_surface_to_fit(surface)
        return pg.transform.scale(surface, self.surface.get_size())

    def update(self) -> None:
        surf = self.surface.copy()
        surf = pg.transform.scale_by(surf, self.scale_factor)
        self.screen.blit(surf, (0, 0))
        if self.gl_renderer:
            self.gl_renderer.update(self)
        else:
            pg.display.update()
        pg.display.flip()

    def __call__(  # noqa: PLR0913
        self,
        surface: pg.Surface,
        rect: pg.Rect | None = None,
        *,
        fit: bool = False,
        unlit: bool = False,
        to_normal: bool = False,
        to_mask: bool = False,
    ) -> None:
        """Draws the given surface to the target rectangle, using the appropriate render backend.

        Args:
            surface (pg.Surface): The surface to draw.
            rect (pg.Rect | None): The target rectangle. If None, uses the surface's rect.
            unlit (bool): If True, draws to the unlit buffer when using GLRenderer.
            fit (bool): If True, scales the surface to fit the target rectangle.
            to_normal (bool): If True, draws to the normal buffer when using GLRenderer.
            to_mask (bool): If True, draws to the mask buffer when using GLRenderer.
        """
        if sum([to_normal, to_mask, unlit]) > 1:
            raise ValueError("Only one of to_normal, to_mask, or unlit can be True at a time.")

        if fit:
            surface = self.fit(surface)
        target_rect = rect if rect is not None else surface.get_rect()

        if self.gl_renderer is None:
            if not to_mask and not to_normal:
                self.surface.blit(surface, target_rect)
        elif to_mask:
            self.gl_renderer.blit_to_light_mask(surface, target_rect)
        elif to_normal:
            self.gl_renderer.blit_to_normals(surface, target_rect)
        elif unlit:
            self.gl_renderer.blit_to_unlit(surface, target_rect)
        else:
            self.gl_renderer.blit_to_lit(surface, target_rect)
        # reminder about drawing to the outlined layer!
        # use self.gl_renderer.queue_outline_render_object(self.gl_renderer.create_outline_render_object(surface, intensity,z_index, offset, pixel_size))
        # to draw a surface at a position with outline, z index, and other variables
        # the queue is cleared every frame so you need to queue the render object each frame!


class DummyRenderer(Renderer):
    def __init__(self):
        self.surface = make_opaque_surface(SCREEN_SIZE)

    def get_rect(self) -> pg.Rect:
        return self.surface.get_rect()

    def __call__(  # noqa: PLR0913
        self,
        surface: pg.Surface,
        rect: pg.Rect | None = None,
        *,
        fit: bool = False,
        unlit: bool = False,
        to_normal: bool = False,
        to_mask: bool = False,
    ) -> None:
        """Draws the given surface to the target rectangle, using the appropriate render backend.

        Args:
            surface (pg.Surface): The surface to draw.
            rect (pg.Rect | None): The target rectangle. If None, uses the surface's rect.
            unlit (bool): If True, draws to the unlit buffer when using GLRenderer.
            fit (bool): If True, scales the surface to fit the target rectangle.
            to_normal (bool): If True, draws to the normal buffer when using GLRenderer.
            to_mask (bool): If True, draws to the mask buffer when using GLRenderer.
        """
        if sum([to_normal, to_mask, unlit]) > 1:
            raise ValueError("Only one of to_normal, to_mask, or unlit can be True at a time.")

        target_rect = rect if rect is not None else surface.get_rect()

        if not to_mask and not to_normal:
            self.surface.blit(surface, target_rect)
