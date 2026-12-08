"""Run the program.
Asyncio is used for Pygbag (web) compatibility."""

import asyncio
import platform
import sys
import types
from pathlib import Path

import pygame as pg

# Hack for Pygbag to ensure the my_game package is correctly recognized.
if sys.platform == "emscripten":
    if "my_game" not in sys.modules:
        pkg = types.ModuleType("my_game")
        pkg.__path__ = [str(Path(__file__).parent)]
        sys.modules["my_game"] = pkg

    platform.window.canvas.style.imageRendering = "pixelated"

from my_game.constants import SCREEN_SIZE
from my_game.core import webgl_bootstrap
from my_game.core.logger import get_logger

logger = get_logger(__name__)


def create_window() -> None:
    """Create a pygame window with an OpenGL context."""
    pg.display.init()
    pg.display.gl_set_attribute(pg.GL_CONTEXT_MAJOR_VERSION, 3)

    if sys.platform == "emscripten":
        # WebGL2 is OpenGL ES 3.0.
        pg.display.gl_set_attribute(pg.GL_CONTEXT_MINOR_VERSION, 0)
        pg.display.gl_set_attribute(pg.GL_CONTEXT_PROFILE_MASK, pg.GL_CONTEXT_PROFILE_ES)
    else:
        pg.display.gl_set_attribute(pg.GL_CONTEXT_MINOR_VERSION, 3)
        pg.display.gl_set_attribute(pg.GL_CONTEXT_PROFILE_MASK, pg.GL_CONTEXT_PROFILE_CORE)
        pg.display.gl_set_attribute(pg.GL_CONTEXT_FORWARD_COMPATIBLE_FLAG, 1)

    pg.init()
    pg.display.set_caption("ModernGL 6 renderer test")
    pg.display.set_mode(SCREEN_SIZE, flags=pg.OPENGL | pg.DOUBLEBUF, vsync=True)


async def main():
    """Run the program."""
    import my_game.initialise_pygame  # noqa: F401

    if sys.platform == "emscripten":
        await webgl_bootstrap.setup(create_window)

    from my_game.core.logger import LogLevel, initialize_logger
    from my_game.core.state_manager import StateManager
    from my_game.werewolf import registry as werewolf

    initialize_logger(LogLevel.INFO)

    # TODO: Allow configuration via command line arguments or something.
    # GAMES = [bullet_hell, werewolf]
    default_game = werewolf

    initialize_logger(LogLevel.INFO)

    state_manager = StateManager(
        default_game.STATE_REGISTRY,
        default_game.input_manager,
    )

    # Run main loop.
    await state_manager.main()

    pg.quit()


def run() -> None:
    """Synchronous entry point for the console script."""
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.warning("Program interrupted by user.")


if __name__ == "__main__":
    run()
