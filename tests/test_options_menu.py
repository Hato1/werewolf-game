"""Tests for the options menu actions."""

from pathlib import Path
from typing import cast

import pygame as pg
import pytest

from my_game.core.renderer import Renderer
from my_game.werewolf import settings as settings_module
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

    assert button.value == "on"

    button.cycle_next()

    assert fake_renderer.calls == [False]
    assert button.value == "off"
    assert menu.settings.lighting is False
    assert Settings.from_persistent_storage().lighting is False
