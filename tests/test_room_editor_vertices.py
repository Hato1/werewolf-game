"""Tests for room-editor polygon vertex editing helpers."""

import importlib
import sys
from typing import Any

import pytest

from my_game.werewolf.assets import Sounds


@pytest.fixture
def room_editor(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Import the module with a clean CLI argument list."""
    monkeypatch.setattr(sys, "argv", ["room-editor"])
    return importlib.import_module("my_game.werewolf.room_editor")


def test_remove_polygon_vertex_rejects_invalid_deletions(room_editor: Any) -> None:
    triangle = ((0, 0), (10, 0), (5, 10))
    square = ((0, 0), (10, 0), (10, 10), (0, 10))

    assert room_editor.remove_polygon_vertex(triangle, 0) is None
    assert room_editor.remove_polygon_vertex(square, 9) is None
    assert room_editor.remove_polygon_vertex(square, 1) == ((0, 0), (10, 10), (0, 10))


def test_enum_type_from_annotation_finds_optional_sounds(room_editor: Any) -> None:
    assert room_editor.enum_type_from_annotation(Sounds) is Sounds
    assert room_editor.enum_type_from_annotation(Sounds | None) is Sounds
    assert room_editor.enum_type_from_annotation(str) is None


def test_enum_member_names_can_filter_to_music(room_editor: Any) -> None:
    names = room_editor.enum_member_names(Sounds, prefix="MUSIC")

    assert names
    assert all(name.startswith("MUSIC") for name in names)
    assert "BEAST_DIALOGUE" not in names


def test_enum_member_names_can_filter_to_sfx(room_editor: Any) -> None:
    names = room_editor.enum_member_names(Sounds, prefix="SFX")

    assert names
    assert all(name.startswith("SFX") for name in names)
    assert "MUSIC_CHURCH" not in names
