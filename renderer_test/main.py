"""Minimal ModernGL 6 rendering test.

Runs on the desktop with a normal pygame OpenGL window and in the browser
with pygbag/WebGL2. The same rendering code is used on both platforms.

For the web build, pygbag's Python runtime does not bundle ModernGL 6, so the
matching WebAssembly wheel is kept next to this script and installed before
``moderngl`` is imported. Build with the same Python version as the wheel, e.g.
``pygbag --PYBUILD=3.14 renderer_test``.
"""

from __future__ import annotations

import asyncio
import functools
import importlib
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pygame

if TYPE_CHECKING:
    import moderngl

WIDTH = 990
HEIGHT = 540

# The wheel is downloaded from the ModernGL release page and bundled in the app
# folder so pygbag includes it in the web build.
WHEEL = Path("moderngl-6.0.1b3-cp314-cp314-pyemscripten_2026_0_wasm32.whl")

VERTEX_SHADER = """
    #version 330 core

    uniform float time;

    vec2 vertices[3] = vec2[](
        vec2(0.0, 0.8),
        vec2(-0.866, -0.7),
        vec2(0.866, -0.7)
    );

    void main() {
        float c = cos(time);
        float s = sin(time);
        mat2 rotation = mat2(c, s, -s, c);
        gl_Position = vec4(rotation * vertices[gl_VertexID], 0.0, 1.0);
    }
"""

FRAGMENT_SHADER = """
    #version 330 core

    layout (location = 0) out vec4 out_color;

    void main() {
        out_color = vec4(1.0, 0.5, 0.0, 1.0);
    }
"""


@functools.cache
def get_moderngl() -> Any:
    """Import moderngl after the browser wheel has been installed."""
    return importlib.import_module("moderngl")


def read_webgl_bridge(extension: Path) -> str:
    """Read moderngl's JavaScript WebGL bridge out of the extension module.

    pygbag instantiates the extension during preloading, so the bridge must be
    registered before that happens. Importing moderngl first would be too late,
    hence reading the bridge string directly from the shared object.
    """
    marker = b"(wasm, gl) => {"
    data = extension.read_bytes()
    start = data.find(marker)
    end = data.find(b"\x00", start) if start >= 0 else -1
    if start < 0 or end < 0:
        msg = f"Could not find moderngl's WebGL bridge in {extension}."
        raise RuntimeError(msg)
    return data[start:end].decode()


def install_webgl_bridge(extension: Path) -> None:
    """Register moderngl's WebGL bridge with the running Emscripten module."""
    window = importlib.import_module("platform").window
    module = window.Module

    gl = module.canvas.getContext("webgl2")
    if gl is None:
        msg = "Could not find the WebGL2 context created by pygame."
        raise RuntimeError(msg)

    make_bridge = window.eval(read_webgl_bridge(extension))
    window.mergeLibSymbols(make_bridge(module, gl))


async def setup_browser() -> None:
    """Install the wheel and connect moderngl to pygbag's WebGL2 canvas."""
    pep0723: Any = importlib.import_module("aio.pep0723")
    print(f"Installing {WHEEL.name}")
    pep0723.install(str(WHEEL), pep0723.sconf)

    extension = next(pep0723.env.glob("moderngl*.so"), None)
    if extension is None:
        msg = f"{WHEEL.name} did not provide a moderngl extension."
        raise RuntimeError(msg)

    create_window()
    install_webgl_bridge(extension)
    await pep0723.compile()


def create_window() -> None:
    """Create a pygame window with an OpenGL context."""
    pygame.display.init()
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)

    if sys.platform == "emscripten":
        # WebGL2 is OpenGL ES 3.0.
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 0)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_ES)
    else:
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_FORWARD_COMPATIBLE_FLAG, 1)

    pygame.init()
    pygame.display.set_caption("ModernGL 6 renderer test")
    pygame.display.set_mode((WIDTH, HEIGHT), flags=pygame.OPENGL | pygame.DOUBLEBUF, vsync=True)


def create_pipeline(ctx: moderngl.Context) -> moderngl.Pipeline:
    """Create the rotating triangle pipeline."""
    ctx.shaders["triangle.vert"] = VERTEX_SHADER
    ctx.shaders["triangle.frag"] = FRAGMENT_SHADER
    return ctx.pipeline(
        "triangle.vert",
        "triangle.frag",
        uniforms={"time": "float"},
        vertex_array=ctx.empty_vertex_array,
        vertices=3,
        framebuffer=ctx.screen,
    )


async def main() -> None:
    if sys.platform == "emscripten":
        await setup_browser()
    else:
        create_window()

    ctx = get_moderngl().get_context()
    print(f"ModernGL {get_moderngl().__version__}: {ctx.info['renderer']} ({ctx.info['version']})")

    ctx.screen.size = pygame.display.get_window_size()
    ctx.screen.clear_color = (0.05, 0.05, 0.05, 1.0)
    pipeline = create_pipeline(ctx)

    clock = pygame.time.Clock()
    start = pygame.time.get_ticks()
    running = True

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        pipeline["time"] = (pygame.time.get_ticks() - start) / 1000.0

        ctx.start_frame()
        ctx.screen.clear()
        pipeline.run()
        ctx.end_frame()

        pygame.display.flip()
        clock.tick(60)
        await asyncio.sleep(0)

    pygame.quit()


asyncio.run(main())
