import random
import sys
from enum import Enum

import pygame as pg

from my_game import constants
from my_game.constants import MENU_FONT_SIZE
from my_game.core.input_manager import InputState
from my_game.core.renderer import Renderer
from my_game.core.state_manager import State
from my_game.werewolf.assets import DialogueFile, Fonts, Images, Sounds
from my_game.werewolf.controllers.sound import SoundPlayer
from my_game.werewolf.inputs import Action
from my_game.werewolf.room import rooms
from my_game.werewolf.room.models import Room
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.states.menu_background import ParallaxBackground


def play_menu_sound() -> None:
    sound = random.choice(
        (
            Sounds.SFX_SELECT_ITEM_1,
            Sounds.SFX_SELECT_ITEM_2,
            Sounds.SFX_SELECT_ITEM_3,
        )
    )
    SoundPlayer.play_sound(sound)


class MainMenuButton:
    def __init__(self, font, image: Images, next_state: WerewolfState | None) -> None:
        self.image = image.load()
        self.selected_image = self.image.copy()
        self.selected_image.fill((255, 255, 0), special_flags=pg.BLEND_RGB_ADD)
        self.rect = self.image.get_rect()
        mask_rects = pg.mask.from_surface(self.image).get_bounding_rects()
        self.hitbox = mask_rects[0].copy() if mask_rects else pg.Rect(0, 0, 0, 0)
        for mask_rect in mask_rects[1:]:
            self.hitbox = self.hitbox.union(mask_rect)
        self.font = font
        self.next_state = next_state

    def draw(self, renderer: Renderer, *, x_offset: int = 0, y_offset: int = 0, selected: bool) -> None:
        self.rect = self.image.get_rect(topleft=(x_offset, y_offset))
        renderer(self.selected_image if selected else self.image, self.rect, unlit=True)

    def collidepoint(self, pos) -> bool:
        """Use the smallest rect containing the visible pixels as the click area."""
        local_pos = (pos[0] - self.rect.x, pos[1] - self.rect.y)
        return bool(self.hitbox.collidepoint(local_pos))


class MainMenu(State[WerewolfState, WerewolfTransitionData]):
    TITLE_FONT_SIZE = 64
    PLAQUE_PARALLAX = (24.0, 14.0)
    TITLE_PARALLAX = 2.0

    def __init__(self) -> None:
        super().__init__()

        self.FONT = Fonts.PICO8.load(MENU_FONT_SIZE)
        self.TITLE_FONT = Fonts.BITMGOTHIC.load(self.TITLE_FONT_SIZE)

        self.background = ParallaxBackground()
        self.plaque = Images.PLAQUE1.load()

        self.title_surface = Images.GAME_TITLE.load()
        self.title_rect = self.title_surface.get_rect(topleft=(5, 5))

        # buttons
        self.buttons = [
            MainMenuButton(self.FONT, Images.PLAQUE_START, WerewolfState.DIALOGUE),
            MainMenuButton(
                self.FONT, Images.PLAQUE_LOAD, WerewolfState.ROOM if constants.DEBUG else WerewolfState.DIALOGUE
            ),
            MainMenuButton(self.FONT, Images.PLAQUE_OPTIONS, WerewolfState.OPTIONS_MENU),
            MainMenuButton(self.FONT, Images.PLAQUE_CREDITS, WerewolfState.CREDITS),
        ]
        if sys.platform != "emscripten":
            self.buttons.append(MainMenuButton(self.FONT, Images.PLAQUE_EXIT, None))
        self.button_index = 0

    def enter(self, transition_data: WerewolfTransitionData, renderer: Renderer) -> None:
        """Start the menu music and reset transient menu state."""
        super().enter(transition_data, renderer)
        SoundPlayer.play_music(Sounds.MUSIC_MAIN_MENU)
        self.background.reset(renderer.input_manager.mouse_position)
        self.button_index = 0

    def press_button(self) -> None:
        """Switch to the state of the currently selected button.

        If the button has no next state, quit the game. For game start, use fade transition.
        """
        self.done = True
        button_next_state = self.buttons[self.button_index].next_state

        if button_next_state == WerewolfState.DIALOGUE:
            SoundPlayer.play_sound(Sounds.SFX_START_END_RIFF)
            SoundPlayer.play_music(Sounds.MUSIC_INTRO)
            self.transition_data.fade_target_state = button_next_state
            self.transition_data.previous_state_reference = self
            self.next_state = WerewolfState.FADE_TRANSITION
        else:
            self.next_state = button_next_state
            if self.next_state:
                play_menu_sound()

        if not self.next_state:
            self.quit = True

    def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
        if Action.UI_SELECT in actions:
            self.press_button()

        if Action.UP in actions:
            self.button_index = (self.button_index - 1) % len(self.buttons)

        if Action.DOWN in actions:
            self.button_index = (self.button_index + 1) % len(self.buttons)

        if Action.MOUSE_SELECT in actions:
            for button in self.buttons:
                if button.collidepoint(event.pos):
                    self.button_index = self.buttons.index(button)
                    self.press_button()

        if event.type == pg.MOUSEMOTION:
            self.background.set_mouse_position(event.pos)
            for i, button in enumerate(self.buttons):
                if button.collidepoint(event.pos):
                    self.button_index = i

    def exit(self) -> WerewolfTransitionData:
        if WerewolfState.DIALOGUE in (self.next_state, self.transition_data.fade_target_state):
            self.transition_data.dialogue = DialogueFile.PROLOGUE
            self.transition_data.current_room = Room.from_room_data(rooms.TOWN_ENTRANCE, overwrite=True)
            self.transition_data.reset_player = True
        return super().exit()

    def update(self, dt: float, input_state: InputState) -> None:
        self.background.update(dt)

    def draw(self, renderer: Renderer, dt: float) -> None:
        self.background.draw(renderer)

        plaque_x = round(350 + self.background.parallax.x * self.PLAQUE_PARALLAX[0])
        plaque_y = round(self.background.parallax.y * self.PLAQUE_PARALLAX[1])
        renderer(self.plaque, self.plaque.get_rect(topleft=(plaque_x, plaque_y)))

        title_x = round(2 + self.background.parallax.x * self.TITLE_PARALLAX)
        title_y = round(2 + self.background.parallax.y * self.TITLE_PARALLAX)
        renderer(self.title_surface, self.title_surface.get_rect(topleft=(title_x, title_y)), unlit=True)

        for i, button in enumerate(self.buttons):
            button.draw(renderer, x_offset=plaque_x, y_offset=plaque_y, selected=self.button_index == i)
