"""State for playing a sequence of full-screen cutscene images."""

from collections.abc import Sequence
from enum import Enum

import pygame as pg

from my_game.core.input_manager import InputState
from my_game.core.renderer import Renderer
from my_game.core.state_manager import State
from my_game.werewolf.assets import Images
from my_game.werewolf.controllers.dialogue_return_code import DialogueReturnCode
from my_game.werewolf.inputs import Action
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData


class CutsceneState(State[WerewolfState, WerewolfTransitionData]):
    """Display a sequence of images, advancing automatically or on input."""

    FRAMES: tuple[Images, ...] = (
        Images.SEQUENCE_HEUG_TO_WEREWOLF_0,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_1,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_2,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_3,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_4,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_5,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_6,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_7,
    )
    FRAME_DURATION = 2

    def __init__(
        self,
        frames: Sequence[Images] | None = None,
        *,
        frame_duration: float | None = None,
    ) -> None:
        """Load the cutscene frames and configure playback."""
        super().__init__()
        self.frame_images = tuple(frames) if frames is not None else self.FRAMES
        if not self.frame_images:
            raise ValueError("A cutscene requires at least one frame.")
        self.frames = tuple(image.load() for image in self.frame_images)
        self.frame_duration = frame_duration or self.FRAME_DURATION
        if self.frame_duration <= 0:
            raise ValueError("Cutscene frame duration must be positive.")
        self.frame_index = 0
        self.frame_elapsed = 0.0

    def enter(self, transition_data: WerewolfTransitionData, renderer: Renderer) -> None:
        """Restart the sequence whenever the cutscene becomes active."""
        super().enter(transition_data, renderer)
        self.frames = tuple(image.load() for image in self.frame_images)
        self.frame_index = 0
        self.frame_elapsed = 0.0

    def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
        """Advance on confirm, or skip the whole cutscene on cancel."""
        # if Action.UI_CANCEL in actions:
        #     self._finish()
        if Action.UI_SELECT in actions or Action.MOUSE_SELECT in actions:
            self._advance_frame()

    def update(self, dt: float, input_state: InputState) -> None:
        """Advance the sequence after each frame's display duration."""
        if self.done:
            return

        self.frame_elapsed += dt
        while not self.done and self.frame_elapsed >= self.frame_duration:
            self.frame_elapsed -= self.frame_duration
            self._advance_frame(reset_elapsed=False)

    def draw(self, renderer: Renderer, dt: float) -> None:
        """Draw the current cutscene frame across the full screen."""
        for i in range(self.frame_index + 1):
            renderer(self.frames[i], renderer.rect, fit=True, unlit=True)

    def _advance_frame(self, *, reset_elapsed: bool = True) -> None:
        """Show the next frame, or finish after the final frame."""
        if self.frame_index >= len(self.frames) - 1:
            self._finish()
            return

        self.frame_index += 1
        if reset_elapsed:
            self.frame_elapsed = 0.0

    def _finish(self) -> None:
        """Return to the state that started the cutscene."""
        self.done = True
        previous_state = self.transition_data.previous_state
        self.next_state = WerewolfState(str(previous_state)) if previous_state is not None else WerewolfState.MAIN_MENU
        self.transition_data.dialogue_return_code = DialogueReturnCode.TRANSFORMATION
