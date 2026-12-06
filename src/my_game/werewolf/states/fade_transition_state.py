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

from my_game.constants import SCREEN_SIZE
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
        self.previous_state: State

    def enter(self, transition_data: WerewolfTransitionData, renderer: Renderer) -> None:
        """Reset timer and store reference to previous state on entry."""
        super().enter(transition_data, renderer)
        self.elapsed_time = 0.0
        # Store reference to previous state via transition data
        if not transition_data.previous_state_reference:
            raise ValueError("Previous state reference is required for fade transition.")
        self.previous_state = transition_data.previous_state_reference
        self.next_state = transition_data.fade_target_state
        self.transition_data.previous_state_reference = None
        self.transition_data.fade_target_state = None

    def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
        """No input handling during fade transition."""
        pass

    def update(self, dt: float, input_state: InputState) -> None:
        """Track fade time and transition halfway through."""
        self.elapsed_time += dt

        if self.elapsed_time >= self.FADE_DURATION:
            self.transition_data.fade_in_duration = self.FADE_DURATION
            self.done = True

    def draw(self, renderer: Renderer, dt: float) -> None:
        """Draw previous state, then fade to black by gradually overlaying a black layer."""
        # Draw the previous state's content first
        self.previous_state.draw(renderer, dt)

        # Calculate current alpha (0 to 255 as we fade in)
        progress = min(1.0, self.elapsed_time / self.FADE_DURATION)
        target_alpha = round(self.OPAQUE_ALPHA * progress)

        # Draw through the unlit layer so the fade also covers UI/text that the
        # previous state drew outside the lit layer.
        black_surface = pg.Surface(SCREEN_SIZE, pg.SRCALPHA)
        black_surface.fill((0, 0, 0, target_alpha))
        renderer(black_surface, renderer.rect, unlit=True)
