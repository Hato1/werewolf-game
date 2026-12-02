"""Minimal ModernGL 6 rendering test.

Runs on the desktop with a normal pygame OpenGL window and in the browser
with pygbag/WebGL2. The same rendering code is used on both platforms.
"""

from __future__ import annotations

import asyncio
import importlib
import sys

import moderngl
import pygame

WIDTH = 990
HEIGHT = 540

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


def create_window() -> None:
    """Create a pygame window with an OpenGL context."""
    pygame.display.init()

    if sys.platform == "emscripten":
        # WebGL2 is OpenGL ES 3.0.
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 0)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_ES)
    else:
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_FORWARD_COMPATIBLE_FLAG, 1)

    pygame.init()
    pygame.display.set_caption("ModernGL 6 renderer test")
    pygame.display.set_mode((WIDTH, HEIGHT), flags=pygame.OPENGL | pygame.DOUBLEBUF, vsync=True)


def create_webgl_context() -> moderngl.Context:
    """Connect moderngl to the WebGL2 context created by SDL for pygbag."""
    # pygbag replaces the standard library platform module with its own shim.
    web_platform = importlib.import_module("platform")
    module = web_platform.window.Module

    # SDL creates its WebGL context on Module.canvas; the canvas3d fallback
    # covers pygbag builds that route the OpenGL window to the 3D canvas.
    canvases = (
        module.canvas,
        web_platform.window.document.getElementById("canvas"),
        web_platform.window.canvas3d,
        web_platform.window.document.getElementById("canvas3d"),
    )

    gl = None
    for canvas in canvases:
        if canvas:
            gl = canvas.getContext("webgl2")
            if gl:
                break

    if gl is None:
        msg = "Could not find the WebGL2 context created by pygame; make sure the window was created with the OPENGL flag."
        raise RuntimeError(msg)

    # Install the JavaScript bridge that moderngl uses to talk to WebGL2.
    make_bridge = web_platform.window.eval(moderngl._extern_gl)  # type: ignore[attr-defined]
    symbols = make_bridge(module, gl)

    merge_lib_symbols = module.mergeLibSymbols
    if not merge_lib_symbols:
        msg = "The Emscripten module does not expose mergeLibSymbols, so the moderngl WebGL bridge cannot be installed."
        raise RuntimeError(msg)
    merge_lib_symbols(symbols)

    return moderngl.get_context()


def create_context() -> moderngl.Context:
    """Create the moderngl context for the current platform."""
    if sys.platform == "emscripten":
        return create_webgl_context()
    return moderngl.get_context()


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
    create_window()

    ctx = create_context()
    print(f"ModernGL {moderngl.__version__}: {ctx.info['renderer']} ({ctx.info['version']})")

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
        await asyncio.sleep(0)  # You must include this statement in your main loop. Keep the argument at 0.

    pygame.quit()


asyncio.run(main())
