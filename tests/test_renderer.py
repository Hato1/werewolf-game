"""Tests for renderer lifecycle management."""

import platform as platform_module
from enum import Enum
from types import SimpleNamespace
from typing import Any, cast

import pygame as pg
import pytest

import my_game.core.renderer as renderer_module
from my_game.core.gl_renderer import GLRenderer
from my_game.core.input_manager import InputManager
from my_game.core.renderer import Renderer


def test_set_scale_factor_resizes_without_recreating_the_window(monkeypatch) -> None:
    renderer = Renderer(input_manager=InputManager(Enum), open_gl=False, scale_factor=1, fullscreen=False)
    events: list[object] = []

    class FakeGLRenderer:
        def has_current_context(self) -> bool:
            return True

        def release(self) -> None:
            events.append("release")

    class ReplacementGLRenderer:
        def __init__(self) -> None:
            events.append("create")

    def make_screen() -> pg.Surface:
        events.append("screen")
        return pg.Surface((960, 540))

    renderer.gl_renderer = cast(GLRenderer, FakeGLRenderer())
    monkeypatch.setattr(renderer, "make_screen", make_screen)
    monkeypatch.setattr("my_game.core.renderer.GLRenderer", ReplacementGLRenderer)
    monkeypatch.setattr(pg.display, "quit", lambda: pytest.fail("The window must stay open."))
    monkeypatch.setattr(pg.display, "init", lambda: pytest.fail("The window must stay open."))
    monkeypatch.setattr(renderer.input_manager, "refresh_mouse_scale", lambda: events.append("scale"))

    renderer.set_scale_factor(2)

    assert events == ["screen", "release", "create", "scale"]


def test_toggle_fullscreen_resizes_without_recreating_the_window(monkeypatch) -> None:
    renderer = Renderer(input_manager=InputManager(Enum), open_gl=False, scale_factor=1, fullscreen=False)
    events: list[object] = []

    class FakeGLRenderer:
        def has_current_context(self) -> bool:
            return True

        def release(self) -> None:
            events.append("release")

    class ReplacementGLRenderer:
        def __init__(self) -> None:
            events.append("create")

    def make_screen() -> pg.Surface:
        events.append("screen")
        return pg.Surface((960, 540))

    renderer.gl_renderer = cast(GLRenderer, FakeGLRenderer())
    monkeypatch.setattr(renderer_module, "get_available_scales", lambda: [1, 2])
    monkeypatch.setattr(renderer, "make_screen", make_screen)
    monkeypatch.setattr("my_game.core.renderer.GLRenderer", ReplacementGLRenderer)
    monkeypatch.setattr(pg.display, "quit", lambda: pytest.fail("The window must stay open."))
    monkeypatch.setattr(pg.display, "init", lambda: pytest.fail("The window must stay open."))
    monkeypatch.setattr(renderer.input_manager, "refresh_mouse_scale", lambda: events.append("scale"))

    renderer.toggle_fullscreen()

    assert events == ["screen", "release", "create", "scale"]
    assert renderer.fullscreen
    assert renderer.scale_factor == 2


def test_set_lighting_switches_renderers_without_restart(monkeypatch) -> None:
    renderer = Renderer(input_manager=InputManager(Enum), open_gl=False, scale_factor=1, fullscreen=False)
    events: list[str] = []

    class ReplacementGLRenderer:
        def __init__(self) -> None:
            events.append("create")

        def release(self) -> None:
            events.append("release")

    def make_screen() -> pg.Surface:
        events.append("screen")
        return pg.Surface((480, 270))

    def set_opengl_flags() -> None:
        events.append("flags")

    monkeypatch.setattr(pg.display, "quit", lambda: events.append("quit"))
    monkeypatch.setattr(pg.display, "init", lambda: events.append("init"))
    monkeypatch.setattr(renderer, "make_screen", make_screen)
    monkeypatch.setattr("my_game.core.renderer.set_opengl_flags", set_opengl_flags)
    monkeypatch.setattr("my_game.core.renderer.GLRenderer", ReplacementGLRenderer)

    renderer.set_lighting(enabled=True)

    assert events == ["quit", "init", "flags", "screen", "create"]
    assert renderer.gl_renderer is not None
    assert renderer.options & pg.OPENGL

    events.clear()
    renderer.set_lighting(enabled=False)

    assert events == ["release", "quit", "init", "screen"]
    assert renderer.gl_renderer is None
    assert not renderer.options & pg.OPENGL


def test_web_set_lighting_toggles_the_lit_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    renderer = Renderer(input_manager=InputManager(Enum), open_gl=False, scale_factor=1, fullscreen=False)
    calls: list[bool] = []

    class FakeGLRenderer:
        def set_lighting_enabled(self, *, enabled: bool) -> None:
            calls.append(enabled)

    renderer.gl_renderer = cast(GLRenderer, FakeGLRenderer())
    monkeypatch.setattr(renderer_module.sys, "platform", "emscripten")

    renderer.set_lighting(enabled=False)
    renderer.set_lighting(enabled=True)

    assert calls == [False, True]


def test_gl_renderer_draws_directly_to_the_window_framebuffer() -> None:
    """The unlit pass renders to the window, then the frame is ended."""
    events: list[str] = []

    class FakeContext:
        screen = object()

        def start_frame(self) -> None:
            events.append("start_frame")

        def end_frame(self) -> None:
            events.append("end_frame")

    class FakeFramebuffer:
        def clear(self) -> None:
            events.append("clear")

    class FakeGLRenderer(GLRenderer):
        def __init__(self) -> None:
            self.ctx = cast(Any, FakeContext())
            self._lit_framebuffer = cast(Any, FakeFramebuffer())
            self._time = 0.0

        def draw_lit(self) -> None:
            events.append("draw_lit")

        def draw_unlit(self) -> None:
            events.append("draw_unlit")

    renderer = FakeGLRenderer()
    renderer.update(0.016)

    assert events == ["start_frame", "clear", "draw_lit", "draw_unlit", "end_frame"]
    assert renderer._time == 0.016


def test_set_opengl_flags_uses_gles_on_emscripten(monkeypatch: pytest.MonkeyPatch) -> None:
    attributes: list[tuple[int, int]] = []
    monkeypatch.setattr(renderer_module.sys, "platform", "emscripten")
    monkeypatch.setattr(
        renderer_module.pg.display,
        "gl_set_attribute",
        lambda attribute, value: attributes.append((attribute, value)),
    )

    renderer_module.set_opengl_flags()

    assert attributes == [
        (pg.GL_CONTEXT_MAJOR_VERSION, 3),
        (pg.GL_CONTEXT_MINOR_VERSION, 0),
        (pg.GL_CONTEXT_PROFILE_MASK, pg.GL_CONTEXT_PROFILE_ES),
    ]


def test_web_renderer_reuses_the_bootstrapped_gl_display(monkeypatch: pytest.MonkeyPatch) -> None:
    display = pg.Surface((480, 270))
    created: list[object] = []

    class FakeCanvas:
        width = 480
        height = 270

        @staticmethod
        def getBoundingClientRect() -> Any:  # noqa: N802
            return SimpleNamespace(width=800.0, height=450.0)

    class FakeWindow:
        canvas = FakeCanvas()

    def create_fake_gl_renderer() -> object:
        gl_renderer = object()
        created.append(gl_renderer)
        return gl_renderer

    monkeypatch.setattr(renderer_module.sys, "platform", "emscripten")
    monkeypatch.setattr(platform_module, "window", FakeWindow(), raising=False)
    monkeypatch.setattr(renderer_module.pg.display, "get_surface", lambda: display)
    monkeypatch.setattr(
        renderer_module.pg.display,
        "set_mode",
        lambda *args, **kwargs: pytest.fail("The web renderer must reuse the bootstrapped display."),
    )
    monkeypatch.setattr(
        renderer_module.pg.display,
        "set_icon",
        lambda icon: pytest.fail("Window icons are not supported with the WebGL display."),
    )
    monkeypatch.setattr(renderer_module, "GLRenderer", create_fake_gl_renderer)

    renderer = renderer_module.Renderer(
        input_manager=InputManager(Enum),
        open_gl=True,
        scale_factor=1,
        fullscreen=False,
        icon=pg.Surface((16, 16)),
    )

    assert renderer.screen is display
    assert renderer.gl_renderer is created[-1]
    assert renderer.input_manager.mouse_scale_x == pytest.approx(0.6)
    assert renderer.input_manager.mouse_scale_y == pytest.approx(0.6)
