"""State for displaying the "to be continued" ending screen."""

from enum import Enum

import pygame as pg

from my_game.constants import MENU_ANTI_ALIAS, SCREEN_SIZE
from my_game.core.input_manager import InputState
from my_game.core.renderer import Renderer
from my_game.core.state_manager import State
from my_game.werewolf.assets import Fonts, Images
from my_game.werewolf.inputs import Action
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData


class GameOverState(State[WerewolfState, WerewolfTransitionData]):
    """Display "to be continued..." on a black screen, then return to main menu."""

    TEXT_FONT_SIZE = 48

    def __init__(self) -> None:
        super().__init__()
        self.elapsed_time = 0.0
        self.font = Fonts.m5x7.load(self.TEXT_FONT_SIZE)
        self.text_surface = self.font.render("TO BE CONTINUED...", MENU_ANTI_ALIAS, pg.Color("white"))
        self.text_rect = self.text_surface.get_rect(center=(SCREEN_SIZE[0] / 2, SCREEN_SIZE[1] / 2))

    def enter(self, transition_data: WerewolfTransitionData, renderer: Renderer) -> None:
        """Reset the timer when entering the state."""
        super().enter(transition_data, renderer)
        self.elapsed_time = 0.0

    def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
        """Allow skipping by pressing the cancel button."""
        if Action.UI_CANCEL in actions:
            self._finish()
        seconds_to_block_leaving = 4
        if Action.UI_SELECT in actions and self.elapsed_time > seconds_to_block_leaving:
            self._finish()

    def update(self, dt: float, input_state: InputState) -> None:
        """Track elapsed time and auto-transition after the display duration."""
        if self.done:
            return

        self.elapsed_time += dt

    def draw(self, renderer: Renderer, dt: float) -> None:
        """Draw black background with centered text."""
        renderer(Images.ENDING_IMAGE_0.load())
        renderer(self.text_surface, self.text_rect)

    def _finish(self) -> None:
        """Return to the main menu."""
        self.done = True
        self.transition_data.fade_target_state = WerewolfState.CREDITS
        self.transition_data.previous_state_reference = self
        self.next_state = WerewolfState.FADE_TRANSITION
