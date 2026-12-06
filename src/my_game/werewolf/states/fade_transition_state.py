"""State for smooth fade-to-black transitions between game states.

Usage:
    To use a fade transition, any state can:
    1. Set transition_data.fade_target_state to the target state
    2. Set self.next_state = WerewolfState.FADE_TRANSITION
    3. Set self.done = True

    Example:
        self.transition_data.fade_target_state = WerewolfState.MAIN_MENU
        self.next_state = WerewolfState.FADE_TRANSITION
        self.done = True
"""

from enum import Enum

import pygame as pg

from my_game.core.input_manager import InputState
from my_game.core.renderer import Renderer
from my_game.core.state_manager import State
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData


class FadeTransitionState(State[WerewolfState, WerewolfTransitionData]):
    """Fade to black, transition to target state, then fade in from black."""

    FADE_DURATION = 3
    OPAQUE_ALPHA = 255

    def __init__(self) -> None:
        super().__init__()
        self.elapsed_time = 0.0
        self.transitioned = False
        self.previous_alphas = 0

    def enter(self, transition_data: WerewolfTransitionData, renderer: Renderer) -> None:
        """Reset timer and transition state on entry."""
        super().enter(transition_data, renderer)
        self.elapsed_time = 0.0
        self.transitioned = False
        self.previous_alphas = 0

    def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
        """No input handling during fade transition."""
        pass

    def update(self, dt: float, input_state: InputState) -> None:
        """Track fade time and transition halfway through."""
        if self.done:
            return

        self.elapsed_time += dt

        if not self.transitioned and self.elapsed_time >= self.FADE_DURATION:
            self.transitioned = True
            target_state = self.transition_data.fade_target_state
            if target_state is None:
                target_state = WerewolfState.MAIN_MENU
            self.next_state = target_state
            self.done = True

    def draw(self, renderer: Renderer, dt: float) -> None:
        """Draw black overlay with fade effect."""
        alpha = round(self.OPAQUE_ALPHA * min(1.0, self.elapsed_time / self.FADE_DURATION))
        delta_alpha = alpha - self.previous_alphas

        if delta_alpha > 0:
            black_surface = pg.Surface((renderer.rect.width, renderer.rect.height), pg.SRCALPHA)
            black_surface.fill((0, 0, 0, delta_alpha))
            renderer(black_surface, renderer.rect)
            self.previous_alphas = alpha
