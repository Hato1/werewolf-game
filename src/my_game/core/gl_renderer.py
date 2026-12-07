"""OpenGL rendering backend built on ModernGL."""

from __future__ import annotations

import array
import sys
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import pygame as pg

from my_game import constants
from my_game.core.logger import get_logger
from my_game.werewolf.assets import Shaders

# Pygbag does not support ModernGL, so it is only imported on desktop platforms.
if TYPE_CHECKING:
    import moderngl
elif sys.platform != "emscripten":
    import importlib

    moderngl = importlib.import_module("moderngl")

logger = get_logger(__name__)


def _screen_to_normalised(x: float, y: float) -> tuple[float, float]:
    """Convert internal screen coordinates into normalized shader coordinates."""
    return x / constants.SCREEN_SIZE[0], y / constants.SCREEN_SIZE[1]


def _unit_direction(x: float, y: float) -> tuple[float, float]:
    """Return a unit-length screen-space direction."""
    direction = pg.Vector2(x, y)
    if direction.length_squared() == 0:
        return 0.0, 0.0
    direction.normalize_ip()
    return direction.x, direction.y


_QUAD_VERTEX_SHADER: Final = "quad.vert"
_LIT_FRAGMENT_SHADER: Final = "lit.frag"
_UNLIT_FRAGMENT_SHADER: Final = "unlit.frag"
_SHADER_SOURCES: Final = {
    _QUAD_VERTEX_SHADER: Shaders.STANDARD_VERT,
    _LIT_FRAGMENT_SHADER: Shaders.POINT_LIGHTS_FRAG,
    _UNLIT_FRAGMENT_SHADER: Shaders.UNLIT_FRAG,
}
_MAX_POINT_LIGHTS: Final = 6
_LOGICAL_RESOLUTION: Final = (480, 270)
_DEFAULT_LIGHT_POSITION: Final = (0.0, 0.0, 0.0)
_DEFAULT_POINT_LIGHT_COLOR: Final = (1.0, 0.75, 0.45)
_DEFAULT_POINT_LIGHT_INTENSITY: Final = 1.0
_DEFAULT_POINT_LIGHT_FLICKER: Final = 0.25
_QUAD_VERTEX_DATA: Final = array.array(
    "f",
    (
        # position (x, y), texture coordinate (u, v)
        -1.0,
        1.0,
        0.0,
        0.0,
        1.0,
        1.0,
        1.0,
        0.0,
        -1.0,
        -1.0,
        0.0,
        1.0,
        1.0,
        -1.0,
        1.0,
        1.0,
    ),
)


@dataclass
class PointLight:
    """CPU-side state for one shader point light."""

    position: tuple[float, float, float] = _DEFAULT_LIGHT_POSITION
    radius: float = 0.0
    color: tuple[float, float, float] = _DEFAULT_POINT_LIGHT_COLOR
    intensity: float = _DEFAULT_POINT_LIGHT_INTENSITY
    flicker: float = _DEFAULT_POINT_LIGHT_FLICKER

    @property
    def position_radius(self) -> tuple[float, float, float, float]:
        """Return the packed shader uniform value."""
        return (*self.position, self.radius)

    @property
    def color_intensity(self) -> tuple[float, float, float, float]:
        """Return the packed shader uniform value."""
        return (*self.color, self.intensity)


@dataclass
class LightingState:
    """Lighting values uploaded to the lit pipeline each frame."""

    point_lights: list[PointLight] = field(default_factory=lambda: [PointLight() for _ in range(_MAX_POINT_LIGHTS)])
    main_light_position: tuple[float, float, float] = _DEFAULT_LIGHT_POSITION
    main_light_directional: bool = False
    main_light_intensity: float = 1.0
    main_light_radius: float = 1.0
    main_light_ignore_distance: bool = False
    main_light_pixel_per_sample: float = 1.0
    main_light_sample_count: int = 128

    def reset(self) -> None:
        """Restore all lighting values to the renderer defaults."""
        self.point_lights = [PointLight() for _ in range(_MAX_POINT_LIGHTS)]
        self.point_lights[0].position = (0.5, 0.2, 0.5)
        self.main_light_position = _DEFAULT_LIGHT_POSITION
        self.main_light_directional = False
        self.main_light_intensity = 1.0
        self.main_light_radius = 1.0
        self.main_light_ignore_distance = False
        self.main_light_pixel_per_sample = 1.0
        self.main_light_sample_count = 128

    @property
    def point_light_position_radius_values(self) -> list[tuple[float, float, float, float]]:
        """Return point-light position/radius values for the shader."""
        return [light.position_radius for light in self.point_lights]

    @property
    def point_light_color_intensity_values(self) -> list[tuple[float, float, float, float]]:
        """Return point-light color/intensity values for the shader."""
        return [light.color_intensity for light in self.point_lights]

    @property
    def point_light_flicker_values(self) -> list[float]:
        """Return point-light flicker values for the shader."""
        return [light.flicker for light in self.point_lights]


class GLRenderer:
    """Render textured surfaces through the lit and unlit shader passes."""

    LIGHTING_SCREEN_SCALE: Final = (4, 4)

    def __init__(self) -> None:
        self.ctx = moderngl.get_context()
        self.ctx.blend("src_alpha", "one_minus_src_alpha")

        self._display_size = pg.display.get_window_size()
        self._time = 0.0
        self.lighting = LightingState()

        self._load_shaders()
        self._create_render_targets()
        self._create_samplers()
        self._create_quad()
        self._create_pipelines()

        self.lit_surface = self._new_internal_surface()
        self.normal_surface = self._new_internal_surface()
        self.mask_surface = self._new_internal_surface()
        self.unlit_surface = self._new_internal_surface()

        self.reset_lit_to_defaults()
        logger.info("Initialised OpenGL renderer")

    @staticmethod
    def _new_internal_surface() -> pg.Surface:
        """Create a transparent surface in the game's internal resolution."""
        return pg.Surface(constants.SCREEN_SIZE, pg.SRCALPHA, 32)

    def _load_shaders(self) -> None:
        """Load the shaders used by the renderer."""
        for name, source in _SHADER_SOURCES.items():
            self.ctx.shaders[name] = Shaders.load(source)

    def _create_render_targets(self) -> None:
        """Create the internal textures and framebuffers used by each pass."""
        self._albedo_texture = self.ctx.texture(constants.SCREEN_SIZE, "rgba8unorm")
        self._normal_texture = self.ctx.texture(constants.SCREEN_SIZE, "rgba8unorm")
        self._emission_texture = self.ctx.texture(constants.SCREEN_SIZE, "rgba8unorm")

        self._lit_screen_texture = self.ctx.texture(self._display_size, "rgba8unorm")
        self._screen_texture = self.ctx.texture(self._display_size, "rgba8unorm")

        self._lit_framebuffer = self.ctx.framebuffer([self._lit_screen_texture])
        self._lit_framebuffer.clear_color = (0.0, 0.0, 0.0, 1.0)
        self._unlit_framebuffer = self.ctx.framebuffer([self._screen_texture])

    def _create_samplers(self) -> None:
        """Create the nearest-neighbour samplers shared by the pipelines."""
        self._albedo_sampler = self.ctx.sampler(self._albedo_texture, min_filter="nearest", mag_filter="nearest")
        self._normal_sampler = self.ctx.sampler(self._normal_texture, min_filter="nearest", mag_filter="nearest")
        self._emission_sampler = self.ctx.sampler(self._emission_texture, min_filter="nearest", mag_filter="nearest")
        self._lit_screen_sampler = self.ctx.sampler(
            self._lit_screen_texture, min_filter="nearest", mag_filter="nearest"
        )

    def _create_quad(self) -> None:
        """Create the full-screen triangle-strip quad shared by both passes."""
        self._quad_buffer = self.ctx.buffer(_QUAD_VERTEX_DATA.tobytes())
        self._quad_vertex_array = self.ctx.vertex_array(self._quad_buffer.bind("2f 2f", 0, 1))

    def _create_pipelines(self) -> None:
        """Build the lit and unlit pipelines."""
        self._lit_pipeline = self.ctx.pipeline(
            _QUAD_VERTEX_SHADER,
            _LIT_FRAGMENT_SHADER,
            samplers={"albedo": 0, "mask": 1, "normals": 2},
            uniforms={
                "main_light_position": "vec3",
                "main_light_directional": "bool",
                "screen_size": "vec2",
                "main_light_sample_count": "float",
                "main_light_pixel_per_sample": "float",
                "main_light_intensity": "float",
                "main_light_radius": "float",
                "main_light_ignore_distance": "bool",
                "Time": "float",
                "point_light_position_radius": "vec4[6]",
                "point_light_color_intensity": "vec4[6]",
                "point_light_flicker_intensity": "float[6]",
            },
            vertex_array=self._quad_vertex_array,
            resources=self.ctx.resources(
                samplers={
                    0: self._albedo_sampler,
                    1: self._emission_sampler,
                    2: self._normal_sampler,
                }
            ),
            framebuffer=self._lit_framebuffer,
            mode="triangle_strip",
            vertices=4,
        )

        self._unlit_pipeline = self.ctx.pipeline(
            _QUAD_VERTEX_SHADER,
            _UNLIT_FRAGMENT_SHADER,
            samplers={"tex": 0, "lit_layer": 1},
            vertex_array=self._quad_vertex_array,
            resources=self.ctx.resources(
                samplers={
                    0: self._emission_sampler,
                    1: self._lit_screen_sampler,
                }
            ),
            framebuffer=self._unlit_framebuffer,
            mode="triangle_strip",
            vertices=4,
        )

    @staticmethod
    def _upload_surface(texture: moderngl.Texture, surface: pg.Surface) -> None:
        """Upload a pygame surface into a ModernGL texture."""
        texture.write(pg.image.tobytes(surface, "RGBA", flipped=False))

    def draw_lit(self) -> None:
        """Composite the lit scene into the lit-screen texture."""
        self._upload_surface(self._albedo_texture, self.lit_surface)
        self._upload_surface(self._emission_texture, self.mask_surface)
        self._upload_surface(self._normal_texture, self.normal_surface)

        self._lit_pipeline["screen_size"] = (
            1.0 / (self.lit_surface.get_width() * self.LIGHTING_SCREEN_SCALE[0]),
            1.0 / (self.lit_surface.get_height() * self.LIGHTING_SCREEN_SCALE[1]),
        )
        self._lit_pipeline["main_light_position"] = self.lighting.main_light_position
        self._lit_pipeline["main_light_directional"] = self.lighting.main_light_directional
        self._lit_pipeline["main_light_intensity"] = self.lighting.main_light_intensity
        self._lit_pipeline["main_light_radius"] = self.lighting.main_light_radius
        self._lit_pipeline["main_light_ignore_distance"] = self.lighting.main_light_ignore_distance
        self._lit_pipeline["main_light_pixel_per_sample"] = self.lighting.main_light_pixel_per_sample
        self._lit_pipeline["main_light_sample_count"] = self.lighting.main_light_sample_count
        self._lit_pipeline["point_light_position_radius"] = self.lighting.point_light_position_radius_values
        self._lit_pipeline["point_light_color_intensity"] = self.lighting.point_light_color_intensity_values
        self._lit_pipeline["point_light_flicker_intensity"] = self.lighting.point_light_flicker_values
        self._lit_pipeline["Time"] = self._time
        self._lit_pipeline.run()

        self.normal_surface.fill((0, 0, 0, 0))
        self.mask_surface.fill((0, 0, 0, 0))

    def draw_unlit(self) -> None:
        """Composite the unlit overlay into the final screen texture."""
        self._upload_surface(self._emission_texture, self.unlit_surface)
        self._unlit_pipeline.run()
        self.unlit_surface.fill((0, 0, 0, 0))

    def update(self, dt: float) -> None:
        """Render the current frame and present it to the display."""
        self.ctx.start_frame()
        self._lit_framebuffer.clear()
        self.draw_lit()
        self.draw_unlit()
        self.ctx.present(self._screen_texture)
        self._time += dt

    def blit_to_lit(self, surface: pg.Surface, rect: pg.Rect) -> None:
        """Draw a surface into the lit pass."""
        self.lit_surface.blit(surface, rect)

    def blit_to_unlit(self, surface: pg.Surface, rect: pg.Rect) -> None:
        """Draw a surface into the unlit pass."""
        self.unlit_surface.blit(surface, rect)

    def blit_to_normals(self, surface: pg.Surface, rect: pg.Rect) -> None:
        """Draw a surface into the normal-map pass."""
        self.normal_surface.blit(surface, rect)

    def blit_to_light_mask(self, surface: pg.Surface, rect: pg.Rect) -> None:
        """Draw a surface into the emission mask pass."""
        self.mask_surface.blit(surface, rect)

    def set_main_light_intensity(self, intensity: float = 1) -> None:
        """Set the intensity of the main light."""
        self.lighting.main_light_intensity = intensity

    def set_main_light_position(
        self,
        x: int,
        y: int,
        z: float = 0,
        *,
        directional: bool = False,
    ) -> None:
        """Set the main light using internal screen coordinates.

        Args:
            x: Horizontal position in internal screen coordinates.
            y: Vertical position in internal screen coordinates.
            z: Main-light depth. ``0`` is at the camera/near plane and ``1`` is
                the maximum scene depth represented by the normal-map alpha.
                Values outside the usual ``0..1`` range are supported.
            directional: Treat ``x``/``y`` as a screen-space direction vector
                rather than a scene position. ``z`` is ignored in this mode.
        """
        if directional:
            normalized_x, normalized_y = _unit_direction(x, y)
        else:
            normalized_x, normalized_y = _screen_to_normalised(x, y)
        self.lighting.main_light_position = (normalized_x, normalized_y, z)
        self.lighting.main_light_directional = directional

    def set_main_light_radius(self, radius: float) -> None:
        """Set the main light size in normalized screen units."""
        self.lighting.main_light_radius = radius

    def set_main_light_ignore_distance(self, *, do_ignore: bool) -> None:
        """Control whether distance affects light intensity."""
        self.lighting.main_light_ignore_distance = do_ignore

    def set_main_light_pixel_per_sample(self, pixels: float) -> None:
        """Set the distance between lighting samples."""
        self.lighting.main_light_pixel_per_sample = pixels

    def set_main_light_sample_count(self, samples: int) -> None:
        """Set the number of lighting samples per pixel."""
        self.lighting.main_light_sample_count = samples

    def set_point_light_position(self, index: int, x: float, y: float, z: float = 1) -> None:
        """Set a point light's normalized screen position."""
        self.lighting.point_lights[index].position = (x, y, z)

    def set_point_light_radius(self, index: int, radius: float) -> None:
        """Set a point light's radius. Zero disables the light."""
        self.lighting.point_lights[index].radius = radius

    def set_point_light_flicker_intensity(self, index: int, flicker: float = _DEFAULT_POINT_LIGHT_FLICKER) -> None:
        """Set how strongly a point light flickers."""
        self.lighting.point_lights[index].flicker = flicker

    def set_point_light_color_intensity(
        self,
        index: int,
        color: tuple[float, float, float] = _DEFAULT_POINT_LIGHT_COLOR,
        intensity: float = 1,
    ) -> None:
        """Set a point light's color and intensity."""
        self.lighting.point_lights[index].color = color
        self.lighting.point_lights[index].intensity = intensity

    def reset_lit_to_defaults(self) -> None:
        """Reset lit-pass uniforms to their default values."""
        self.lighting.reset()
