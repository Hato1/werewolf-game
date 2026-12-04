from __future__ import annotations

import array
import struct
import sys
from enum import Enum
from functools import lru_cache
from itertools import chain
from typing import TYPE_CHECKING, Any

from my_game import constants
from my_game.werewolf.assets import Shaders

# Pygbag doesn't support ModernGL, so we only import it on non-web platforms.
# Importlib is required to dynamically import moderngl only on non-web platforms.
# https://pygame-web.github.io/wiki/pygbag/#adding-modules
if TYPE_CHECKING:
    import moderngl
elif sys.platform != "emscripten":
    import importlib

    moderngl = importlib.import_module("moderngl")

import pygame as pg

from my_game.core.logger import get_logger

logger = get_logger(__name__)

# Pixel-store parameters that Pygame may leave dirty after recreating the
# display surface. moderngl assumes these defaults when uploading and
# downloading texture data.
_GL_PIXEL_STORE_DEFAULTS = (
    (0x0CF2, 0),  # GL_UNPACK_ROW_LENGTH
    (0x0CF3, 0),  # GL_UNPACK_SKIP_ROWS
    (0x0CF4, 0),  # GL_UNPACK_SKIP_PIXELS
    (0x0CF5, 4),  # GL_UNPACK_ALIGNMENT
    (0x0D02, 0),  # GL_PACK_ROW_LENGTH
    (0x0D03, 0),  # GL_PACK_SKIP_ROWS
    (0x0D04, 0),  # GL_PACK_SKIP_PIXELS
    (0x0D05, 4),  # GL_PACK_ALIGNMENT
)


@lru_cache(maxsize=1)
def _gl_pixel_store() -> Any:
    """Return ``glPixelStorei`` from the platform's OpenGL library, if available."""
    if sys.platform == "emscripten":
        return None

    # Imported lazily so the web build does not need ctypes.
    import ctypes
    import ctypes.util

    candidates = [ctypes.util.find_library(name) for name in ("GL", "OpenGL", "GLESv2", "opengl32")]
    # find_library can come up empty on systems without a linker cache.
    candidates += ["libGL.so.1", "libOpenGL.so.0", "libGLESv2.so.2", "opengl32.dll"]
    for path in candidates:
        if not path:
            continue
        try:
            function = ctypes.CDLL(path).glPixelStorei
        except OSError, AttributeError:
            continue
        function.argtypes = (ctypes.c_uint, ctypes.c_int)
        function.restype = None
        return function
    logger.warning("Could not load glPixelStorei; textures may be sheared after a resolution change.")
    return None


def reset_gl_pixel_store() -> None:
    """Restore the OpenGL pixel-store state to its defaults.

    Recreating the display surface with ``pygame.display.set_mode`` makes Pygame
    upload its software surface, which leaves ``GL_UNPACK_ROW_LENGTH`` set to the
    width of the previous surface. moderngl assumes tightly packed rows when
    uploading texture data, so leaving it set shears the image after a
    resolution change.
    """
    pixel_store = _gl_pixel_store()
    if pixel_store is None:
        return
    for parameter, value in _GL_PIXEL_STORE_DEFAULTS:
        pixel_store(parameter, value)


class RenderPassType(Enum):
    LIT_PASS = 0
    OUTLINE_PASS = 1
    UNLIT_PASS = 2


class GLRenderer:
    # Is Render Scale still useful?
    # render scale is useful if we want to increase scale of pixel art
    RENDER_SCALE: tuple = 4, 4
    TIME: float = 0
    LIGHT_MODE_DIRECTION = 1
    LIGHT_MODE_POINT = 2
    light_z = 0.5

    DEFAULT_POINT_LIGHT_DISABLED = (0.0, 0.0, 0.0, 0.0)
    DEFAULT_POINT_LIGHT_ENABLED = (0.5, 0.5, 0.5, 1.0)
    DEFAULT_POINT_LIGHT_COLOR = (1.0, 0.75, 0.45, 1.0)

    def release_context(self) -> None:
        """Release the cached moderngl context.

        Pygame recreates the underlying OpenGL context whenever the display mode
        changes (for example when the window is resized for a new resolution
        scale). ModernGL caches the first context it attached to, which then
        becomes stale and fails to compile shaders. Releasing it makes the next
        ``GLRenderer`` attach to the newly created context instead.
        """
        try:
            self.ctx.release("context")
        except TypeError:
            # moderngl < 6 releases the context without an argument.
            self.ctx.release()  # type: ignore[call-arg]

    def create_lit_pipeline(self):
        resources = self.ctx.resources(
            samplers={0: self.albedo_sampler, 1: self.emission_sampler, 2: self.normal_sampler},
            uniform_buffers={0: self.lit_uniform_buffer},
        )
        pipeline = self.ctx.pipeline(
            "vert_shader",
            "point_lighting_shader",
            samplers={"albedo": 0, "mask": 1, "normals": 2},
            uniform_buffers={"lit_uniform_buffer": 0},
            uniforms={
                "main_light_position": "vec3",
                "screen_size": "vec2",
                "sample_count": "float",
                "px_per_sample": "float",
                "main_light_intensity": "float",
                "light_size": "float",
                "ignore_distance": "bool",
                "Time": "float",
                "light_position_radius": "vec4[6]",
                "light_color_intensity": "vec4[6]",
                "light_flicker_intensity": "float[6]",
            },
            vertex_array=self.render_object,
            resources=resources,
            framebuffer=self.framebuffer,
        )
        return pipeline

    def create_unlit_pipeline(self):
        resources = self.ctx.resources(
            samplers={0: self.emission_sampler, 1: self.screen_sampler},
            uniform_buffers={0: self.lit_uniform_buffer},
        )
        pipeline = self.ctx.pipeline(
            "vert_shader",
            "unlit_shader",
            samplers={"tex": 0, "lit_layer": 1},
            vertex_array=self.unlit_render_object,
            resources=resources,
            framebuffer=self.unlit_framebuffer,
        )
        return pipeline

    def __init__(self):
        self.ctx = moderngl.get_context()
        self.ctx.blend("src_alpha", "one_minus_src_alpha")
        self.outline_render_list = []

        self.screen = self.ctx.texture(pg.display.get_window_size(), "rgba8unorm")

        self.lit_screen = self.ctx.texture(pg.display.get_window_size(), "rgba8unorm")

        self.framebuffer = self.ctx.framebuffer([self.lit_screen])
        self.framebuffer.clear_color = (1.0, 0.0, 1.0, 0.0)

        self.unlit_framebuffer = self.ctx.framebuffer([self.screen])

        self.albedo = self.ctx.texture(pg.display.get_window_size(), "rgba8unorm")
        self.normal = self.ctx.texture(pg.display.get_window_size(), "rgba8unorm")
        self.emission = self.ctx.texture(pg.display.get_window_size(), "rgba8unorm")

        # self.ctx.clear(0.33, 0.33, 0.33, 1)
        self._setup_viewport()
        self.albedo_sampler = self.ctx.sampler(self.albedo, min_filter="nearest", mag_filter="nearest")
        self.normal_sampler = self.ctx.sampler(self.normal, min_filter="nearest", mag_filter="nearest")
        self.emission_sampler = self.ctx.sampler(self.emission, min_filter="nearest", mag_filter="nearest")
        self.screen_sampler = self.ctx.sampler(self.lit_screen, min_filter="nearest", mag_filter="nearest")

        self.albedo_sampler.use(0)
        self.normal_sampler.use(1)
        self.emission_sampler.use(2)
        self.screen_sampler.use(3)

        # the shader skips lights with a radius less than or equal to 0
        self.light_position_radius_array = []
        self.light_color_intensity_array = []
        self.light_flicker_intensity_array = []
        for _i in range(6):
            self.light_position_radius_array.append(self.DEFAULT_POINT_LIGHT_DISABLED)
            self.light_color_intensity_array.append(self.DEFAULT_POINT_LIGHT_COLOR)
            self.light_flicker_intensity_array.append(0.25)
        # shaders are instructions for the GPU to run.
        # these are essentially glsl files that im writing as
        # multiline strings.

        # vertex shader. doesnt do anything because we're only gonna be
        # drawing to the window's size.
        self.ctx.shaders["vert_shader"] = Shaders.load(Shaders.STANDARD_VERT)

        # fragment shader for the lit pass.
        # basically smears light colors in a direction
        self.ctx.shaders["outline_vert_shader"] = Shaders.load(Shaders.OUTLINE_VERT)

        # fragment shader for the lit pass.
        # basically smears light colors in a direction
        self.ctx.shaders["lighting_shader"] = Shaders.load(Shaders.LIT_FRAG)
        self.ctx.shaders["point_lighting_shader"] = Shaders.load(Shaders.POINT_LIGHTS_FRAG)
        # fragment shader for unlit pass.
        # performs no changes.
        self.ctx.shaders["unlit_shader"] = Shaders.load(Shaders.UNLIT_FRAG)
        # with open("src/my_game/werewolf/assets/shaders/outline_fragment.shader", "r", encoding="utf-8") as f:
        self.ctx.shaders["outline_shader"] = Shaders.load(Shaders.OUTLINE_FRAG)
        # program is a shader, basically. you tell opengl to draw vertecies(vertex shader),
        # then do something on the pixels within those verticies(fragment shader)

        self.unlit_program = self.ctx.program(
            vertex_shader="vert_shader", fragment_shader="unlit_shader", samplers={"tex": 0, "lit_layer": 1}
        )
        self.unlit_program.use()
        self.outline_program = self.ctx.program(
            vertex_shader="outline_vert_shader", fragment_shader="outline_shader", samplers={"tex": 0}
        )

        self.render_object, self.unlit_render_object, self.outline_render_object = self.create_render_objects()
        self.lit_surface = pg.Surface(constants.SCREEN_SIZE, pg.SRCALPHA, 32)
        self.normal_surface = pg.Surface(constants.SCREEN_SIZE, pg.SRCALPHA, 32)

        self.unlit_surface = pg.Surface(constants.SCREEN_SIZE, pg.SRCALPHA, 32)
        self.unlit_surface.fill(pg.Color(0, 0, 0, 0))
        self.lit_surface.fill(pg.Color(0, 0, 0, 0))
        self.mask_surface = pg.Surface(constants.SCREEN_SIZE, pg.SRCALPHA, 32)
        self.mask_surface.fill(pg.Color(0, 0, 0, 0))

        buffersize = [
            (0.0, 0.1, 0.2, 0.3),
            (0.0, 0.1, 0.2, 0.3),
            (0.0, 0.1, 0.2, 0.3),
            (0.0, 0.1, 0.2, 0.3),
            (0.0, 0.1, 0.2, 0.3),
            (0.0, 0.1, 0.2, 0.3),
        ]
        bytesize = sys.getsizeof(buffersize)
        self.lit_uniform_buffer = self.ctx.buffer(size=bytesize)

        self.lit_pipeline = self.create_lit_pipeline()
        self.unlit_pipeline = self.create_unlit_pipeline()

        self.reset_lit_to_defaults()

        logger.warning("Initialised OpenGL renderer")

    def _setup_viewport(self):
        """Set the viewport to match the current framebuffer size."""
        # ``pg.display.get_surface()`` can still report the old size after a
        # runtime ``set_mode``, while ``get_window_size()`` is always current.
        width, height = pg.display.get_window_size()
        self.framebuffer.viewport = (0, 0, width, height)
        # Clear the screen to ensure clean rendering at new resolution
        # self.ctx.clear(0.33, 0.33, 0.33, 1)

    def create_render_objects(self):
        # scene_clamp = [1.0/self.RENDER_SCALE[0], 1.0/self.RENDER_SCALE[1]]
        # scene_clamp = [0, 0]
        # the quad buffer is the verts that opengl needs to draw.
        # it uses 2 vector2s for each point, being x,y and u,v coordinates
        # uvs are adjusted for render scale. not sure how to explain it,
        # but it is necessary otherwise strange visual artifacts occcur.
        quad_buffer = self.ctx.buffer(
            data=array.array(
                "f",
                [
                    # position (x,y), uv coord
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
                ],
            )
        )
        # render_object = self.ctx.vertex_array(self.program, [(quad_buffer, "2f 2f", "vert", "texcoord")])
        render_object = self.ctx.vertex_array(
            [
                *quad_buffer.bind("2f 2f", 0, 1),
                # *instance_buffer.bind('2f /i', 3),
            ]
        )
        render_object.mode = "triangle_strip"
        unlit_render_object = self.ctx.vertex_array([*quad_buffer.bind("2f 2f", 0, 1)])
        # colors = [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 1], [0, 1, 1], [1, 1, 0], [1, 0, 1]]
        # offset_buffer = self.ctx.buffer(data=array.array("f", [-0.1, 0, -0.2, 0, -0.3, 0, 0, 0.4]))
        # scale_buffer = self.ctx.buffer(data=array.array("f", [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]))

        # texture_buffer = self.ctx.buffer(data=[])
        outline_render_object = self.ctx.vertex_array([*quad_buffer.bind("2f 2f", 0, 1)])
        # self.ctx.vertex_array(
        #    self.outline_program,
        #    [
        #        *quad_buffer.bind("2f 2f", 0, 1),
        #
        #        #(offset_buffer, "2f /i", "offset"),
        #        #(scale_buffer, "2f /i", "scale"),
        #    ],
        # )

        return render_object, unlit_render_object, outline_render_object

    # creates a texture usable by opengl from a pygame surface
    # this really doesnt need to be used anywhere but here.
    def surf_to_texture(self, surface: pg.Surface, context: moderngl.Context):
        reset_gl_pixel_store()
        tex: moderngl.Texture = context.texture(
            surface.get_size(), "rgba8unorm", pg.image.tobytes(surface, "RGBA", flipped=False)
        )
        # tex.swizzle = "BGRA"
        # rgba = pg.image.frombytes(pg.image.tobytes(surface, "RGBA", True), surface.get_size(), "RGBA")
        # tex.write(rgba.get_view("0"))
        return tex

    # add an object to the draw queue. the queue is cleared after each frame.
    def queue_outline_render_object(self, object: OutlinedRenderObject):
        """Add an outline render object to the outline pass. The queue is cleared after each frame.
        Args:
            object (OutlinedRenderObject): The object to add to the queue.
        """
        self.outline_render_list.append(object)

    # create a render object to use with the draw queue.
    def create_outline_render_object(
        self, surf: pg.Surface, intensity: float, _z_index: int, offset: tuple[int, int], pixel_size: tuple[int, int]
    ):
        """Create an outline render object for drawing objects that need to have per-instance shader variables.

        Args:
            surf (pg.Surface): The surface to draw.
            intensity (float): 0-1 Scale for the outline strength of the shader to draw.
            z_index (int): The draw order of the object. Higher number will be drawn on top.
            offset (tuple[float, float]): Offset position in pixels.
            pixel_size (tuple[int, int]): Surface size in pixels.
        """
        screen_size = self.pixel_to_screen_size(pixel_size)
        return OutlinedRenderObject(
            surf, intensity, _z_index, self.pixel_to_screen_offset(offset, screen_size), screen_size
        )

    # run the lit shader.
    def draw_lit(self, renderer):
        # these need to be done every frame
        # self.ctx.present(self.screen)
        # convert surface to texture
        # self.lit_surface.fill(pg.Color(255,255,255))
        reset_gl_pixel_store()
        self.albedo.write(
            pg.image.tobytes(pg.transform.scale_by(self.lit_surface, renderer.scale_factor), "RGBA", flipped=False)
        )
        # self.albedo = self.surf_to_texture(self.lit_surface, self.ctx)
        self.emission.write(
            pg.image.tobytes(pg.transform.scale_by(self.mask_surface, renderer.scale_factor), "RGBA", flipped=False)
        )
        self.normal.write(
            pg.image.tobytes(pg.transform.scale_by(self.normal_surface, renderer.scale_factor), "RGBA", flipped=False)
        )
        # use this texture

        self.lit_pipeline["screen_size"] = [
            1 / (self.lit_surface.size[0] * self.RENDER_SCALE[0]),
            1 / (self.lit_surface.size[1] * self.RENDER_SCALE[1]),
        ]
        # these arrays need to be populated otherwise the shader breaks!

        # there are 6 vector 4s
        self.lit_uniform_buffer.write(struct.pack("<24f", *chain.from_iterable(self.light_position_radius_array)))

        # self.lit_uniform_buffer.write(array.array("f", chain.from_iterable(self.light_position_radius_array)))
        # self.lit_uniform_buffer.write(array.array("f", chain.from_iterable(self.light_color_intensity_array)))
        # self.lit_uniform_buffer.write(array.array("f", (self.light_flicker_intensity_array)))
        self.lit_pipeline["light_position_radius"] = self.light_position_radius_array
        self.lit_pipeline["light_color_intensity"] = self.light_color_intensity_array
        self.lit_pipeline["light_flicker_intensity"] = self.light_flicker_intensity_array
        self.lit_pipeline["Time"] = self.TIME
        # render it
        self.lit_pipeline.run()
        # self.emission_sampler = self.ctx.sampler(self.emission)
        # self.emission_sampler.use(1)
        # self.normal_sampler = self.ctx.sampler(self.normal)
        # self.normal_sampler.use(2)

        # self.lit_program.use()
        # self.unlit_program.use()

        self.render_object.render(mode="triangle_strip")
        # frame_tex.release()
        # mask_tex.release()
        # normal_tex.release()
        self.ctx.present(self.screen)
        # self.framebuffer.clear()

        self.normal_surface.fill(pg.Color(0, 0, 0, 0))
        self.mask_surface.fill(pg.Color(0, 0, 0, 0))

    # run the unlit shader
    def draw_unlit(self, renderer):
        # use this texture
        reset_gl_pixel_store()
        self.emission.write(
            pg.image.tobytes(pg.transform.scale_by(self.unlit_surface, renderer.scale_factor), "RGBA", flipped=False)
        )
        self.emission_sampler.use(0)
        self.screen_sampler.use(1)
        self.unlit_pipeline.run()
        # set uniform tex to using 1
        # self.unlit_program[]
        # self.program['time'] = self.time
        # render it
        self.unlit_render_object.render(mode="triangle_strip")

        self.unlit_surface.fill(pg.Color(0, 0, 0, 0))

    # called every frame to actually make things visible.
    # later draw calls are done on top of the previous ones!
    # make sure your surface is transparent!
    def update(self, renderer):
        self.ctx.start_frame()
        self.framebuffer.clear()
        self.draw_lit(renderer)
        self.draw_outlined_objects()
        self.draw_unlit(renderer)
        self.TIME += 0.02
        self.ctx.present(self.screen)
        # self.ctx.present(self.albedo)
        # self.ctx.present(self.screen)

    # called during draw outlined objects. draws X images with different
    def update_outline_render_pass(self, iterations, instace_count, surface: pg.Surface, transforms):
        pass
        # o_frame_tex = self.surf_to_texture(surface.convert_alpha(), self.ctx)
        # single_pass_outline_program = self.ctx.program(
        #    vertex_shader=self.outline_vert_shader, fragment_shader=self.outline_shader
        # )
        # o_frame_tex.use(2)
        # single_pass_outline_program["tex"] = 2
        # single_pass_outline_program["time"] = self.TIME

        # quad_buffer = self.ctx.buffer(
        #    data=array.array(
        #        "f",
        #        [
        #           # position (x,y), uv coord
        #            -1.0,
        #            1.0,
        #            0.0,
        #            0.0,
        #            1.0,
        #            1.0,
        #            1,
        #            0.0,
        #            -1.0,
        #            -1.0,
        #            0.0,
        #            1,
        #            1.0,
        #            -1.0,
        #            1,
        #            1,
        #        ],
        #    )
        # )
        # transform_buffer = self.ctx.buffer(data=transforms)

        # single_pass_render_object = self.ctx.vertex_array(
        #    single_pass_outline_program,
        #    [
        #        (quad_buffer, "2f 2f", "vert", "texcoord"),
        #        (transform_buffer, "2f 2f 1f /i", "offset", "scale", "outline_amount"),
        #    ],
        # )
        # single_pass_render_object.render(mode=moderngl.TRIANGLE_STRIP, instances=instace_count)

        # o_frame_tex.release()

    # most complicated pass because each instance of an object needs to run the outline shader.
    def draw_outlined_objects(self):
        # use foreach to set vertext offset
        # self.outline_program["time"] = self.TIME

        # example of what to do when you want to draw an outlined object
        # gl_renderer.queue_outline_render_object(
        #    gl_renderer.create_outline_render_object(
        #    surf=Images.TEST_SHADER_0.load(),
        #    intensity=0.25,
        #    _z_index=2,
        #    offset=(0, 64),
        #    pixel_size=(64, 64),
        #    )
        # )

        # hahaha transform, like the werewolfs.
        transforms = array.array("f", [])

        prev_surface = self.mask_surface
        instances_of_texture = 0

        self.outline_render_list.sort(key=lambda x: x.z_index)
        for i in range(len(self.outline_render_list)):
            entry: OutlinedRenderObject = self.outline_render_list[i]
            surf = entry.surface
            if prev_surface == self.mask_surface:
                prev_surface = surf
            # only draw instances when there's a different surface
            if surf != prev_surface and instances_of_texture != 0:
                if prev_surface != self.mask_surface:
                    self.update_outline_render_pass(i, instances_of_texture, prev_surface, transforms)
                    transforms.clear()
                    instances_of_texture = 1
                    prev_surface = surf

            transforms.append(entry.offset[0])
            transforms.append(entry.offset[1])
            transforms.append(entry.scale[0])
            transforms.append(entry.scale[1])
            transforms.append(entry.highlight_intensity)
            instances_of_texture += 1
        # draw any remaining instances
        if instances_of_texture != 0:
            self.update_outline_render_pass(
                len(self.outline_render_list), instances_of_texture, prev_surface, transforms
            )
        self.outline_render_list.clear()

    # convert pixels into screen size units
    def pixel_to_screen_size(self, pixel_size: tuple[int, int]) -> tuple[int, int]:
        screen_size = constants.SCREEN_SIZE
        return (
            (pixel_size[0] / screen_size[0]) * self.RENDER_SCALE[0] / 2,
            (pixel_size[1] / screen_size[1]) * self.RENDER_SCALE[1] / 2,
        )

    # converts pygame's pixel offset to the renderer's screen offset
    def pixel_to_screen_offset(self, pixel_position: tuple[int, int], screen_size: tuple[int, int]) -> tuple[int, int]:
        scaled = list(self.pixel_to_screen_size(pixel_position))
        scaled[1] *= -1
        return (scaled[0] + (screen_size[0]) - 1, scaled[1] - screen_size[1] + 1)

    # set the light position of the lit shader.
    def set_light_position(self, index: int, x: float, y: float, z: float = 1):
        """Set the position of a light.

        Args:
            index (int): the index of a light to modify. 0-5 because we have 6 lights defined by the shader.
            x (float): x position of a light in screen space
            y (float): y position of light in screen space
            z (float): z position of a light in screen space. 0 is close, 1 is further away. 1 is default because normal map alphas are used for distance, and I want the lights to work if we don't have time to make a depth mask for every room.
        """
        radius = self.light_position_radius_array[index][3]
        self.light_position_radius_array[index] = (x, y, z, radius)

    def set_light_radius(self, index: int, radius: float):
        """Set the radius of a light.

        Args:
            index (int): the index of a light to modify. 0-5 because we have 6 lights defined by the shader.
            radius (float): radius of a light, in relation to the window height. set to 0 to disable.
        """
        x = self.light_position_radius_array[index][0]
        y = self.light_position_radius_array[index][1]
        z = self.light_position_radius_array[index][2]
        self.light_position_radius_array[index] = (x, y, z, radius)

    def set_light_flicker_intensity(self, index: int, flicker: float = 0.25):
        """Set the flicker amount of a light, which is a random modifier to the light's intensity. Intended to be used for flames.

        Args:
            index (int): the index of a light to modify. 0-5 because we have 6 lights defined by the shader.
            flicker (float): influence the flicker has over the intensity, higher numbers are more erratic.
        """
        self.light_flicker_intensity_array[index] = flicker

    def set_light_color_intensity(
        self, index: int, color: tuple[float, float, float] = DEFAULT_POINT_LIGHT_COLOR[:-1], intensity: float = 1
    ):
        """Set the color and intensity of a light.

        Args:
            index (int): the index of a light to modify. 0-5 because we have 6 lights defined by the shader.
            color (tuple): color of a light, the shader adds this color to the base lit surface.
            intensity (float): intensity of a light, multiplies the color by this before it's added to the lit surface.
        """
        self.light_color_intensity_array[index] = (color[0], color[1], color[2], intensity)

    def set_main_light_intensity(self, intensity: float = 1):
        """Set the intensity of the main light.

        Args:
            intensity (float): intensity of a light, multiplies the color by this before it's added to the lit surface.
        """
        self.lit_pipeline["main_light_intensity"] = intensity

    def set_main_light_position(self, x: float, y: float, z: float = 0):
        """Set the position of the main light. the main light is NOT an actual light and uses a bloom filter over a mask to make an effect that looks like a

        Args:
            x (float): x position of a light in screen space
            y (float): y position of light in screen space
            z (float): < 0 means this is a direction.
        """
        if z < 0:
            x /= 100.0
            y /= 100.0
            total = x + y
            x /= total
            y /= total
        self.lit_pipeline["main_light_position"] = (x, y, z)

    # draw a surface to the the unlit surface
    def blit_to_unlit(self, surf: pg.Surface, rect: pg.Rect):
        self.unlit_surface.blit(surf, rect)

    # draw a surface to the lit surface
    def blit_to_lit(self, surf: pg.Surface, rect: pg.Rect):
        self.lit_surface.blit(surf, rect)

    def blit_to_normals(self, surf: pg.Surface, rect: pg.Rect):
        self.normal_surface.blit(surf, rect)

    def blit_to_light_mask(self, surf: pg.Surface, rect: pg.Rect):
        self.mask_surface.blit(surf, rect)

    # changes the intensity of the lit shader
    def set_intensity(self, intensity: float):
        self.lit_pipeline["intensity"] = intensity

    # uses normalized value! 1 = screen size, 0.25 is 25% of the screen size, etc.
    # can be larger than 1
    def set_main_light_size(self, radius: float):
        self.lit_pipeline["light_size"] = radius

    # does the distance to a light influence the intensity of the lit effect?
    # setting light mode to DIRECTION effectively sets this to true
    def set_ignore_distance(self, *, do_ignore: bool):
        self.lit_pipeline["ignore_distance"] = do_ignore

    # changes behavior of the light.
    # POINT makes the light emit from the light_position
    # DIRECTION makes the light emit from every pixel
    def set_light_mode(self, light_mode: int):
        if light_mode == self.LIGHT_MODE_DIRECTION:
            self.lit_pipeline["static_direction"] = True
        elif light_mode == self.LIGHT_MODE_POINT:
            self.lit_pipeline["static_direction"] = False

    # px per sample is the distance in pixels the shader will check for each sample
    def set_pixel_per_sample(self, pixels: float):
        self.lit_pipeline["px_per_sample"] = pixels

    # sample count is the number of steps towards a light a pixel will check.
    def set_sample_count(self, samples: int):
        self.lit_pipeline["sample_count"] = samples

    # reset the lit material to default values
    def reset_lit_to_defaults(self):
        self.set_main_light_size(1)
        self.set_main_light_intensity(1)
        self.set_light_position(0, 0.5, 0.2, self.light_z)
        for i in range(6):
            self.set_light_radius(i, 0)
        # self.set_light_mode(self.LIGHT_MODE_POINT)
        self.set_pixel_per_sample(1)
        self.set_sample_count(128)
        self.set_ignore_distance(do_ignore=False)
        pass

    # scales a surface to fit based on current render scale and window scale
    def resize_surface_to_fit(self, surf: pg.Surface):
        raw_size = surf.get_rect()
        var_percent_size = [raw_size[2] / 480, raw_size[3] / 270]
        var_scale = [(var_percent_size[0] * constants.SCREEN_SIZE[0]), (var_percent_size[1] * constants.SCREEN_SIZE[1])]
        return pg.transform.scale(surface=surf, size=[var_scale[0], var_scale[1]])

    # returns a rect of where the ui should be based on screen size
    def get_ui_rect_side(self):
        var_percent_size = [0.75, 1]
        var_scale = [(var_percent_size[0] * constants.SCREEN_SIZE[0]), (var_percent_size[1] * constants.SCREEN_SIZE[1])]
        return pg.Rect(var_scale[0], 0, 480 * (0.25 * constants.SCREEN_SIZE[0]), 1080 * var_scale[1])

    def get_ui_rect(self):
        var_percent_size = [1, 0.359259259]
        var_scale = [(var_percent_size[0] * constants.SCREEN_SIZE[0]), (var_percent_size[1] * constants.SCREEN_SIZE[1])]
        return pg.Rect(
            0, (constants.SCREEN_SIZE[1] * (1 - var_percent_size[1])), 1920 * var_scale[0], 1080 * var_scale[1]
        )


# data class for an object to be drawn by the outline pass
class OutlinedRenderObject:
    surface: pg.Surface
    highlight_intensity: float
    z_index: int
    offset: tuple
    scale: tuple

    def __init__(self, surf: pg.Surface, intensity: float, _z_index: int, offset: tuple, scale: tuple):
        self.surface = surf
        self.highlight_intensity = intensity
        self.z_index = _z_index
        self.offset = offset
        self.scale = scale


# for multiple light sources in a scene
class SceneLight:
    size: float  # in pixels
    intensity: float  # intensity of the effect, lower number means softer influence
