import pygame as pg

from my_game.werewolf.assets import Sounds
from my_game.werewolf.settings import Settings


class SoundPlayer:
    @classmethod
    def play_sound(cls, sound: Sounds) -> None:
        if cls.check_settings("sound_effects"):
            cls.check_init()
            sound.load().play()

    @classmethod
    def play_music(cls, sound: Sounds) -> None:
        if cls.check_settings("music"):
            cls.check_init()
            sound.load().play(loops=-1)

    @classmethod
    def stop_music(cls) -> None:
        if pg.mixer.get_init():
            pg.mixer.stop()

    @classmethod
    def check_init(cls):
        if not pg.mixer.get_init():
            pg.mixer.init()

    @classmethod
    def check_settings(cls, check):
        settings = Settings.from_persistent_storage()
        return getattr(settings, check)


GLOBAL_SOUND_PLAYER = SoundPlayer()
