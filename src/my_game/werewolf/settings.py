import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal, Self

if __import__("sys").platform == "emscripten":
    from platform import window  # type: ignore[attr-defined]

from my_game.core.renderer import suggest_resolution_scale

OPTIONS_FILE = Path("settings.json")


def _normalise_volume(value: Any) -> int:
    """Convert saved mute toggles or numeric volumes into a 10% step value."""
    if isinstance(value, bool):
        return 100 if value else 0
    if isinstance(value, int | float):
        return max(0, min(100, round(float(value) / 10) * 10))
    return 100


@dataclass
class Settings:
    """Represents the overall settings for the options menu."""

    lighting: bool = True
    graphics_backend: Literal["OpenGL", "Software"] = "OpenGL"
    fullscreen: bool = False
    resolution_scale: int = field(default_factory=suggest_resolution_scale)
    sound_effects_volume: int = 100
    music_volume: int = 100
    nudity: bool = True

    @classmethod
    def _from_saved_settings(cls, saved_settings: dict[str, Any]) -> Self:
        """Build settings from saved values, migrating the old mute toggles."""
        values = dict(saved_settings)
        if "sound_effects" in values:
            values["sound_effects_volume"] = _normalise_volume(values.pop("sound_effects"))
        if "music" in values:
            values["music_volume"] = _normalise_volume(values.pop("music"))
        for volume_key in ("sound_effects_volume", "music_volume"):
            if volume_key in values:
                values[volume_key] = _normalise_volume(values[volume_key])
        if "sfw" in values:
            values["nudity"] = not bool(values.pop("sfw"))
        return cls(**values)

    @classmethod
    def from_persistent_storage_desktop(cls) -> Self:
        try:
            with OPTIONS_FILE.open("r") as settings_file:
                saved_settings = json.loads(settings_file.read())
        except FileNotFoundError:
            return cls()
        except json.JSONDecodeError:
            return cls()
        else:
            s = saved_settings[0]
            return cls._from_saved_settings(s)

    @classmethod
    def from_persistent_storage_emscripten(cls) -> Self:
        settings = window.localStorage.getItem(OPTIONS_FILE.stem)  # pyright: ignore[reportAttributeAccessIssue, reportPossiblyUnboundVariable]
        if settings:
            try:
                saved_settings = json.loads(settings)
            except json.JSONDecodeError:
                return cls()
            else:
                return cls._from_saved_settings(saved_settings)
        return cls()

    @classmethod
    def from_persistent_storage(cls) -> Self:
        if sys.platform == "emscripten":
            return cls.from_persistent_storage_emscripten()
        else:
            return cls.from_persistent_storage_desktop()

    def to_persistent_storage_desktop(self) -> None:
        with OPTIONS_FILE.open("w") as settings_file:
            json.dump([asdict(self)], settings_file, indent=4)

    def to_persistent_storage_emscripten(self) -> None:
        window.localStorage.setItem(OPTIONS_FILE.stem, json.dumps(asdict(self)))  # pyright: ignore[reportAttributeAccessIssue, reportPossiblyUnboundVariable]

    def to_persistent_storage(self) -> None:
        if sys.platform == "emscripten":
            self.to_persistent_storage_emscripten()
        else:
            self.to_persistent_storage_desktop()
