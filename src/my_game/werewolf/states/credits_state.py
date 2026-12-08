from enum import Enum

import pygame as pg

from my_game.constants import MENU_ANTI_ALIAS, SCREEN_SIZE
from my_game.core.input_manager import InputState
from my_game.core.renderer import Renderer
from my_game.core.state_manager import State
from my_game.werewolf.assets import Fonts
from my_game.werewolf.inputs import Action
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.states.menu_background import ParallaxBackground


def add_outline_to_image(
    image: pg.Surface, thickness: int, color: pg.Color, color_key: tuple = (255, 0, 255)
) -> pg.Surface:
    mask = pg.mask.from_surface(image)
    mask_surf = mask.to_surface(setcolor=color)
    mask_surf.set_colorkey((0, 0, 0))

    new_img = pg.Surface((image.get_width() + 2 * thickness, image.get_height() + 2 * thickness))
    new_img.fill(color_key)
    new_img.set_colorkey(color_key)

    for i in range(-thickness, thickness + 1):
        new_img.blit(mask_surf, (i + thickness, thickness))
        new_img.blit(mask_surf, (thickness, i + thickness))
    new_img.blit(image, (thickness, thickness))

    return new_img


class CreditsState(State[WerewolfState, WerewolfTransitionData]):
    TITLE_FONT_SIZE = 64

    def __init__(self) -> None:
        super().__init__()

        self.FONT = Fonts.m5x7.load(16)
        # self.FONT = Fonts.BITMGOTHIC.load(16)
        self.TITLE_FONT = Fonts.BITMGOTHIC.load(self.TITLE_FONT_SIZE)

        self.background = ParallaxBackground()

        # buttons
        self.credits = (
            ("ArcticSphinx", "Programmer"),
            ("Cal_Cat", "Programmer"),
            ("Hato1", "Project Lead / Programmer"),
            ("Horvy", "Composer / Sound Designer"),
            ("pneumana", "Technical Artist"),
            ("Prios", "Copyeditor"),
            ("Pviewer", "Project Lead / Writer"),
            ("Sophie Silveira [Sofrizine]", "Lead Artist"),
            ("TFurfrou", "Writer / Editor"),
        )

        self.leave_button = self.FONT.render("Return to Main Menu", MENU_ANTI_ALIAS, pg.Color("white"))
        self.hovered_leave_button = self.FONT.render("Return to Main Menu", MENU_ANTI_ALIAS, pg.Color("yellow"))
        self.leave_button_rect = self.leave_button.get_rect(center=(SCREEN_SIZE[0] / 2, SCREEN_SIZE[1] - 35))
        self.leave_button_hover: bool = False

    def enter(self, transition_data: WerewolfTransitionData, renderer: Renderer) -> None:
        """Reset transient scroll and hover state when the credits reopen."""
        super().enter(transition_data, renderer)
        self.background.reset(renderer.input_manager.mouse_position)
        self.leave_button_hover = False

    def leave_state(self) -> None:
        """Switch to the state of the currently selected button.

        If the button has no next state, quit the game.
        """
        self.done = True
        self.next_state = WerewolfState.MAIN_MENU
        if not self.next_state:
            self.quit = True

    def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
        if Action.UI_CANCEL in actions:
            self.leave_state()

        if Action.MOUSE_SELECT in actions:
            if self.leave_button_rect.collidepoint(event.pos):
                self.leave_state()

        if event.type == pg.MOUSEMOTION:
            self.background.set_mouse_position(event.pos)
            self.leave_button_hover = self.leave_button_rect.collidepoint(event.pos)

    def update(self, dt: float, input_state: InputState) -> None:
        self.background.update(dt)

    def draw(self, renderer: Renderer, dt: float) -> None:
        self.background.draw(renderer)

        if self.leave_button_hover:
            renderer(self.hovered_leave_button, self.leave_button_rect)
        else:
            renderer(self.leave_button, self.leave_button_rect)

        for i, (name, role) in enumerate(self.credits):
            name_surf = self.FONT.render(name, MENU_ANTI_ALIAS, pg.Color("white"))
            role_surf = self.FONT.render(role, MENU_ANTI_ALIAS, pg.Color("white"))
            name_surf = add_outline_to_image(name_surf, 1, pg.Color("gray1"))
            role_surf = add_outline_to_image(role_surf, 1, pg.Color("gray1"))
            renderer(name_surf, name_surf.get_rect(midright=(SCREEN_SIZE[0] / 2 - 20, 20 + i * 20)))
            renderer(role_surf, role_surf.get_rect(midleft=(SCREEN_SIZE[0] / 2 + 20, 20 + i * 20)))
