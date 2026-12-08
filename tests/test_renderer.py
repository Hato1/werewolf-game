"""Tests for renderer lifecycle management."""

from enum import Enum
from typing import Any, cast

import pygame as pg

from my_game.core.gl_renderer import GLRenderer
from my_game.core.input_manager import InputManager
from my_game.core.renderer import Renderer


def test_set_scale_factor_releases_and_recreates_gl_renderer(monkeypatch) -> None:
    renderer = Renderer(input_manager=InputManager(Enum), open_gl=False, scale_factor=1, fullscreen=False)
    events: list[str] = []

    class FakeGLRenderer:
        def release(self) -> None:
            events.append("release")

    class ReplacementGLRenderer:
        def __init__(self) -> None:
            events.append("create")

    renderer.gl_renderer = cast(GLRenderer, FakeGLRenderer())

    def make_screen() -> pg.Surface:
        events.append("screen")
        return pg.Surface((960, 540))

    monkeypatch.setattr(pg.display, "quit", lambda: events.append("quit"))
    monkeypatch.setattr(pg.display, "init", lambda: events.append("init"))
    monkeypatch.setattr(renderer, "make_screen", make_screen)
    monkeypatch.setattr("my_game.core.renderer.GLRenderer", ReplacementGLRenderer)

    renderer.set_scale_factor(2)

    assert events == ["release", "quit", "init", "screen", "create"]
    assert isinstance(renderer.gl_renderer, ReplacementGLRenderer)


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


def test_gl_renderer_binds_screen_before_presenting() -> None:
    """The window framebuffer must be active when the frame is presented."""
    events: list[str] = []

    class FakeScreen:
        def use(self) -> None:
            events.append("screen.use")

    class FakeContext:
        screen = FakeScreen()

        def start_frame(self) -> None:
            events.append("start_frame")

        def present(self, texture: object) -> None:
            events.append("present")

    class FakeFramebuffer:
        def clear(self) -> None:
            events.append("clear")

    class FakeGLRenderer(GLRenderer):
        def __init__(self) -> None:
            self.ctx = cast(Any, FakeContext())
            self._lit_framebuffer = cast(Any, FakeFramebuffer())
            self._screen_texture = cast(Any, object())
            self._time = 0.0

        def draw_lit(self) -> None:
            events.append("draw_lit")

        def draw_unlit(self) -> None:
            events.append("draw_unlit")

    renderer = FakeGLRenderer()
    renderer.update(0.016)

    assert events == ["start_frame", "clear", "draw_lit", "draw_unlit", "screen.use", "present"]
    assert renderer._time == 0.016
