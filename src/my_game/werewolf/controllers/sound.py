import math

import pygame as pg

from my_game.werewolf.assets import Sounds
from my_game.werewolf.settings import Settings


class _SoundPlayer:
    """Track that is currently playing"""

    now_playing: Sounds | None = None

    def __init__(self):
        pg.mixer.init()
        self.current_track: pg.Sound | None = None

    def play_sound(self, sound: Sounds, *, override_mute=False) -> None:
        if self.sound_enabled or override_mute:
            sound.load().play()

    def play_dialogue_sound(self, sound: Sounds, length: int) -> None:
        dialogue_cadence = 15
        repetitions: int = 1
        if length >= dialogue_cadence:
            repetitions = math.ceil(length / dialogue_cadence)

        if self.sound_enabled:
            sound.load().play(loops=repetitions)

    def play_music(self, sound: Sounds, *, override_mute=False) -> None:
        if self.music_enabled or override_mute:
            """We shouldn't restart the same track that is already playing"""
            if self.now_playing != sound:
                self.stop_music()
                self.current_track = sound.load()
                self.now_playing = sound
                self.current_track.play(loops=-1, fade_ms=20000)

    def stop_music(self) -> None:
        if self.current_track:
            self.current_track.fadeout(3000)
            self.current_track = None
            """So if we ever intentionally stop playback, we can restart the same track later"""
            self.now_playing = None

    def change_music_volume(self, new_volume: float):
        if self.current_track is not None:
            self.current_track.set_volume(new_volume)

    def check_init(self):
        pg.mixer.init()

    @property
    def sound_enabled(self) -> bool:
        return self.check_settings("sound_effects")

    @property
    def music_enabled(self) -> bool:
        return self.check_settings("music")

    def check_settings(self, check):
        settings = Settings.from_persistent_storage()
        return getattr(settings, check)


SoundPlayer = _SoundPlayer()
