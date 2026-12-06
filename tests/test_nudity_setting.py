"""Tests for the nudity image setting."""

from enum import Enum
from pathlib import Path

import pygame as pg
import pytest

from my_game.core.input_manager import InputManager
from my_game.core.renderer import Renderer
from my_game.werewolf import settings as settings_module
from my_game.werewolf.assets import Images
from my_game.werewolf.settings import Settings
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.states.cutscene_state import CutsceneState


@pytest.fixture(autouse=True)
def clear_image_cache():
    Images.load.cache_clear()
    yield
    Images.load.cache_clear()


def use_settings_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "settings.json"
    monkeypatch.setattr(settings_module, "OPTIONS_FILE", path)
    return path


def test_nudity_defaults_to_on_and_persists(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    use_settings_file(monkeypatch, tmp_path)

    assert Settings().nudity is True

    Settings(nudity=False).to_persistent_storage()

    assert Settings.from_persistent_storage().nudity is False


def test_nudity_off_loads_sfw_image_variants(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    use_settings_file(monkeypatch, tmp_path)
    Settings(nudity=False).to_persistent_storage()

    safe = Images.SEQUENCE_HEUG_TO_WEREWOLF_5.load()

    assert safe is Images.SEQUENCE_HEUG_TO_WEREWOLF_5_SFW.load()
    assert Images.SEQUENCE_HEUG_TO_WEREWOLF_7.load() is Images.SEQUENCE_HEUG_TO_WEREWOLF_7_SFW.load()
    assert Images.ENDING_IMAGE_0.load() is Images.ENDING_IMAGE_0_SFW.load()

    Settings(nudity=True).to_persistent_storage()
    Images.load.cache_clear()
    normal = Images.SEQUENCE_HEUG_TO_WEREWOLF_5.load()

    assert normal is not safe


def test_cutscene_reloads_frames_to_apply_nudity_setting(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    use_settings_file(monkeypatch, tmp_path)
    Settings(nudity=True).to_persistent_storage()
    pg.init()
    pg.display.set_mode((1, 1))
    renderer = Renderer(input_manager=InputManager(Enum), open_gl=False, scale_factor=1, fullscreen=False)
    cutscene = CutsceneState(frames=(Images.SEQUENCE_HEUG_TO_WEREWOLF_5, Images.SEQUENCE_HEUG_TO_WEREWOLF_7))
    cutscene.enter(WerewolfTransitionData(previous_state=WerewolfState.ROOM), renderer)

    normal = cutscene.frames[0]

    Settings(nudity=False).to_persistent_storage()
    Images.load.cache_clear()
    cutscene.enter(WerewolfTransitionData(previous_state=WerewolfState.ROOM), renderer)

    assert cutscene.frames[0] is Images.SEQUENCE_HEUG_TO_WEREWOLF_5_SFW.load()
    assert cutscene.frames[0] is not normal


def test_options_menu_exposes_nudity_switch_and_persists_it(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    use_settings_file(monkeypatch, tmp_path)
    pg.init()
    pg.display.set_mode((1, 1))

    from my_game.werewolf.states.options_menu import OptionsMenu, SelectorButton

    menu = OptionsMenu()
    button = next(button for button in menu.buttons if isinstance(button, SelectorButton) and button.name == "nudity")

    assert button.value == "on"

    button.cycle_next(menu.need_restart)

    assert button.value == "off"
    assert menu.settings.nudity is False
    assert Settings.from_persistent_storage().nudity is False
