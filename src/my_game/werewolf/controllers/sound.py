import math
import sys

import pygame as pg

from my_game.constants import DEFAULT_MIXER_BUFFER, EMSCRIPTEN_MIXER_BUFFER
from my_game.core.logger import get_logger
from my_game.werewolf.assets import Sounds
from my_game.werewolf.settings import Settings

logger = get_logger(__name__)


def mixer_init_kwargs(platform: str) -> dict[str, int]:
    """Return mixer options for the current platform."""
    buffer = EMSCRIPTEN_MIXER_BUFFER if platform == "emscripten" else DEFAULT_MIXER_BUFFER
    return {"buffer": buffer}


class _SoundPlayer:
    """Track that is currently playing"""

    def __init__(self):
        if pg.mixer.get_init() is None:
            mixer_options = mixer_init_kwargs(sys.platform)
            if "buffer" in mixer_options:
                pg.mixer.init(buffer=mixer_options["buffer"])
            else:
                pg.mixer.init()
        self.current_track: pg.Sound | None = None

        # Preload all sounds to cache them before use.
        # Stops glitchy sound playback the first time a sound is played.
        for sound in Sounds:
            if sound.name.startswith("MUSIC"):
                sound.load()

    def play_sound(self, sound: Sounds, *, volume: float = 1, loops: int = 0, allowed_overlaps: int = 0) -> None:
        volume = self.sound_effects_volume * max(0.0, min(1.0, volume))
        if volume <= 0:
            return

        if sound is not None:
            sound_surface: pg.Sound = sound.load()
            # Don't: allow most sounds (walk sfx, enter/exit riff) to overlap
            # Do: allow certain sounds (player clicks a bell, etc.) to overlap
            if sound_surface.get_num_channels() <= allowed_overlaps:
                sound_surface.set_volume(volume)
                sound_surface.play(loops=loops)

    def stop_sound(self, sound: Sounds | None):
        if sound is not None:
            cur_sound = sound.load()
            cur_sound.stop()

    def play_dialogue_sound(self, sound: Sounds, length: int) -> None:
        dialogue_cadence = 15
        repetitions: int = 1
        if length >= dialogue_cadence:
            repetitions = math.ceil(length / dialogue_cadence)
        self.play_sound(sound, volume=0.4, loops=repetitions)

    def play_music(self, sound: Sounds) -> None:
        new_music = sound.load()
        if self.current_track == new_music:
            return
        elif self.current_track:
            self.stop_music(fade_ms=2000)
            fade_ms = 20000
        else:
            fade_ms = 0

        self.current_track = new_music
        self.current_track.set_volume(self.music_volume)
        self.current_track.play(loops=-1, fade_ms=fade_ms)

    def stop_music(self, *, fade_ms: int = 0) -> None:
        if self.current_track:
            if fade_ms > 0:
                self.current_track.fadeout(fade_ms)
            else:
                self.current_track.stop()
            self.current_track = None

    def update_music_volume(self) -> None:
        if self.current_track is not None:
            self.current_track.set_volume(self.music_volume)

    @property
    def sound_effects_volume(self) -> float:
        return max(0.0, min(1.0, self.check_settings("sound_effects_volume") / 100))

    @property
    def music_volume(self) -> float:
        return max(0.0, min(1.0, self.check_settings("music_volume") / 100))

    def check_settings(self, check):
        settings = Settings.from_persistent_storage()
        return getattr(settings, check)


SoundPlayer = _SoundPlayer()
