"""Tests for music and sound-effect volume settings."""

import json
from pathlib import Path

import pygame as pg
import pytest

from my_game.werewolf import settings as settings_module
from my_game.werewolf.settings import Settings


def use_settings_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "settings.json"
    monkeypatch.setattr(settings_module, "OPTIONS_FILE", path)
    return path


def test_old_mute_toggles_migrate_to_volume_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = use_settings_file(monkeypatch, tmp_path)
    path.write_text(json.dumps([{"music": False, "sound_effects": True}]), encoding="utf-8")

    settings = Settings.from_persistent_storage()

    assert settings.music_volume == 0
    assert settings.sound_effects_volume == 100


def test_volume_settings_snap_to_ten_percent_steps(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    use_settings_file(monkeypatch, tmp_path)
    Settings(music_volume=73, sound_effects_volume=28).to_persistent_storage()

    settings = Settings.from_persistent_storage()

    assert settings.music_volume == 70
    assert settings.sound_effects_volume == 30


def test_mixer_buffer_differs_between_emscripten_and_desktop() -> None:
    from my_game.werewolf.controllers import sound

    emscripten = sound.mixer_init_kwargs("emscripten")
    desktop = sound.mixer_init_kwargs("linux")

    assert emscripten == {"buffer": sound.EMSCRIPTEN_MIXER_BUFFER}
    assert desktop == {"buffer": sound.DEFAULT_MIXER_BUFFER}
    assert emscripten["buffer"] != desktop["buffer"]


def test_sound_player_reads_music_and_sfx_volumes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    use_settings_file(monkeypatch, tmp_path)
    Settings(music_volume=30, sound_effects_volume=70).to_persistent_storage()

    from my_game.werewolf.controllers.sound import SoundPlayer

    assert SoundPlayer.music_volume == pytest.approx(0.3)
    assert SoundPlayer.sound_effects_volume == pytest.approx(0.7)


def test_options_menu_exposes_volume_controls_in_ten_percent_steps(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    use_settings_file(monkeypatch, tmp_path)
    pg.init()
    pg.display.set_mode((1, 1))

    from my_game.werewolf.states.options_menu import VOLUME_OPTIONS, OptionsMenu, SelectorButton

    menu = OptionsMenu()
    music = next(
        button for button in menu.buttons if isinstance(button, SelectorButton) and button.name == "Music volume"
    )
    sound = next(
        button
        for button in menu.buttons
        if isinstance(button, SelectorButton) and button.name == "Sound effects volume"
    )

    assert music.options == VOLUME_OPTIONS == tuple(range(0, 101, 10))
    assert music.text == "100%"
    assert sound.text == "100%"

    music.selected_index = music.options.index(60)
    sound.selected_index = sound.options.index(30)
    menu.save()
    menu.load()

    settings = Settings.from_persistent_storage()
    assert settings.music_volume == 60
    assert settings.sound_effects_volume == 30
    assert music.value == 60
    assert sound.value == 30
