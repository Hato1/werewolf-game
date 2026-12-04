"""Tests for the renderer backend switching."""

from types import SimpleNamespace
from typing import Any, cast

import my_game.core.gl_renderer as gl_renderer_module
import my_game.core.renderer as renderer_module
from my_game.core.gl_renderer import _GL_PIXEL_STORE_DEFAULTS, reset_gl_pixel_store
from my_game.core.renderer import Renderer


def test_set_scale_factor_releases_old_gl_context(monkeypatch) -> None:
    """The stale moderngl context is released before the display is recreated."""
    events: list[str] = []

    class FakeGL:
        def release_context(self) -> None:
            events.append("release")

    class FakeGLRenderer:
        def __init__(self) -> None:
            self.framebuffer = SimpleNamespace(viewport=None)
            events.append("create")

    renderer = cast(Any, Renderer.__new__(Renderer))
    renderer.gl_renderer = FakeGL()
    renderer.fullscreen = False
    renderer.scale_factor = 1
    renderer.windowed_scale_factor = 1
    renderer.input_manager = SimpleNamespace(set_screen_scale_factor=lambda _scale: None)

    def make_screen() -> object:
        events.append("screen")
        return object()

    monkeypatch.setattr(renderer, "make_screen", make_screen)
    monkeypatch.setattr(renderer_module, "GLRenderer", FakeGLRenderer)

    renderer.set_scale_factor(2)

    assert events == ["release", "screen", "create"]
    assert renderer.scale_factor == 2
    assert renderer.windowed_scale_factor == 2


def test_reset_gl_pixel_store_restores_defaults(monkeypatch) -> None:
    """Texture uploads are not sheared by stale Pygame pixel-store state."""
    calls: list[tuple[int, int]] = []

    def fake_pixel_store(parameter: int, value: int) -> None:
        calls.append((parameter, value))

    monkeypatch.setattr(gl_renderer_module, "_gl_pixel_store", lambda: fake_pixel_store)

    reset_gl_pixel_store()

    assert calls == list(_GL_PIXEL_STORE_DEFAULTS)
