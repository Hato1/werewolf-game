"""Tests for the options menu actions."""

from pathlib import Path
from typing import cast

import pygame as pg
import pytest

from my_game.core.renderer import Renderer
from my_game.werewolf import settings as settings_module
from my_game.werewolf.inputs import Action
from my_game.werewolf.settings import Settings


def use_settings_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(settings_module, "OPTIONS_FILE", tmp_path / "settings.json")


def test_lighting_option_switches_renderer_without_restart(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    use_settings_file(monkeypatch, tmp_path)
    Settings(lighting=True).to_persistent_storage()
    pg.init()
    pg.display.set_mode((1, 1))

    from my_game.werewolf.states.options_menu import OptionsMenu, SelectorButton

    menu = OptionsMenu()
    button = next(
        button for button in menu.buttons if isinstance(button, SelectorButton) and button.settings_key == "lighting"
    )

    class FakeRenderer:
        def __init__(self) -> None:
            self.calls: list[bool] = []

        def set_lighting(self, *, enabled: bool) -> None:
            self.calls.append(enabled)

    fake_renderer = FakeRenderer()
    menu.renderer = cast(Renderer, fake_renderer)

    assert button.value == "On"

    button.cycle_next()

    assert fake_renderer.calls == [False]
    assert button.value == "Off"
    assert menu.settings.lighting is False
    assert Settings.from_persistent_storage().lighting is False


def test_mouse_hover_and_selection_box_click(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    use_settings_file(monkeypatch, tmp_path)
    pg.init()
    pg.display.set_mode((1, 1))

    from my_game.werewolf.states.options_menu import OptionsMenu, SelectorButton

    menu = OptionsMenu()

    class FakeRenderer:
        gl_renderer = None

        def __call__(self, surface: pg.Surface, rect: pg.Rect | None = None, **kwargs: object) -> None:
            pass

    menu.draw(cast(Renderer, FakeRenderer()), 0.0)
    button = next(
        button
        for button in menu.buttons
        if isinstance(button, SelectorButton) and button.settings_key == "sound_effects_volume"
    )
    button_index = menu.buttons.index(button)

    menu.handle_event(set(), pg.event.Event(pg.MOUSEMOTION, pos=button.value_rect.center))
    assert menu.highlighted_button_index == button_index

    initial_value = button.value
    box = menu._selection_box_rect(button)
    menu.handle_event(
        {Action.MOUSE_SELECT},
        pg.event.Event(pg.MOUSEBUTTONDOWN, pos=(box.left + 2, box.centery)),
    )

    assert button.value != initial_value


def test_backend_option_switches_the_renderer(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    use_settings_file(monkeypatch, tmp_path)
    Settings(graphics_backend="OpenGL").to_persistent_storage()
    pg.init()
    pg.display.set_mode((1, 1))

    from my_game.werewolf.states.options_menu import OptionsMenu, SelectorButton

    menu = OptionsMenu()
    button = next(
        button
        for button in menu.buttons
        if isinstance(button, SelectorButton) and button.settings_key == "graphics_backend"
    )

    class FakeRenderer:
        def __init__(self) -> None:
            self.calls: list[bool] = []

        def set_backend(self, *, open_gl: bool) -> None:
            self.calls.append(open_gl)

    fake_renderer = FakeRenderer()
    menu.renderer = cast(Renderer, fake_renderer)

    assert button.value == "OpenGL"

    button.cycle_next()

    assert fake_renderer.calls == [False]
    assert button.value == "Software"
    assert Settings.from_persistent_storage().graphics_backend == "Software"
