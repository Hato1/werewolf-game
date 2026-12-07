"""Tests for renderer lifecycle management."""

from enum import Enum
from typing import cast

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

    monkeypatch.setattr(renderer, "make_screen", make_screen)
    monkeypatch.setattr("my_game.core.renderer.GLRenderer", ReplacementGLRenderer)

    renderer.set_scale_factor(2)

    assert events == ["release", "screen", "create"]
    assert isinstance(renderer.gl_renderer, ReplacementGLRenderer)
