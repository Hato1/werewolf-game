import pygame as pg

from my_game.werewolf.assets import Sounds
from my_game.werewolf.settings import Settings


class _SoundPlayer:
    def __init__(self):
        pg.mixer.init()
        self.current_track: pg.Sound | None = None

    def play_sound(self, sound: Sounds, *, override_mute=False) -> None:
        if self.sound_enabled or override_mute:
            sound.load().play()

    def play_music(self, sound: Sounds, *, override_mute=False) -> None:
        if self.music_enabled or override_mute:
            self.stop_music()
            self.current_track = sound.load()
            self.current_track.play(loops=-1)

    def stop_music(self) -> None:
        if self.current_track:
            self.current_track.stop()
            self.current_track = None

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
