"""Install and initialise ModernGL for pygbag's WebGL2 runtime.

pygbag does not include ModernGL 6, and moderngl's WebAssembly extension must be
instantiated after its JavaScript WebGL bridge is registered. This module keeps
that ordering in one place so the application only needs to call ``setup()``.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

# The wheel is downloaded from the ModernGL release page and kept next to this
# module so pygbag includes it in the web build.
WHEEL = Path(__file__).with_name("moderngl-6.0.1b3-cp314-cp314-pyemscripten_2026_0_wasm32.whl")


def _read_bridge(extension: Path) -> str:
    """Read moderngl's JavaScript WebGL bridge from the extension module.

    pygbag instantiates the extension while preloading it, so the bridge must be
    registered first. Importing moderngl to read ``_extern_gl`` would therefore
    be too late; the bridge is embedded as a plain string in the shared object.
    """
    marker = b"(wasm, gl) => {"
    data = extension.read_bytes()
    start = data.find(marker)
    end = data.find(b"\x00", start) if start >= 0 else -1
    if start < 0 or end < 0:
        msg = f"Could not find moderngl's WebGL bridge in {extension}."
        raise RuntimeError(msg)
    return data[start:end].decode()


def _install_bridge(extension: Path) -> None:
    """Register moderngl's bridge with the running Emscripten module."""
    window = importlib.import_module("platform").window
    module = window.Module

    gl = module.canvas.getContext("webgl2")
    if gl is None:
        msg = "Could not find the WebGL2 context created by pygame."
        raise RuntimeError(msg)

    make_bridge = window.eval(_read_bridge(extension))
    window.mergeLibSymbols(make_bridge(module, gl))


async def setup(create_window: Callable[[], None]) -> None:
    """Install the bundled wheel and connect moderngl to pygbag's canvas.

    ``create_window`` must create the pygame OpenGL window. The bridge needs
    that canvas, and it has to be installed before pygbag preloads the
    extension.
    """
    pep0723: Any = importlib.import_module("aio.pep0723")
    print(f"Installing {WHEEL.name}")
    pep0723.install(str(WHEEL), pep0723.sconf)

    extension = next(pep0723.env.glob("moderngl*.so"), None)
    if extension is None:
        msg = f"{WHEEL.name} did not provide a moderngl extension."
        raise RuntimeError(msg)

    create_window()
    _install_bridge(extension)
    await pep0723.compile()
