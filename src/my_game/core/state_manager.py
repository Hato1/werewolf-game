"""This module contains the StateManager class and a abstract State class. :)"""

import asyncio
import sys
from abc import ABC, abstractmethod
from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass
from enum import Enum

import pygame as pg

from my_game.constants import DEFAULT_CAPTION
from my_game.core.input_manager import InputManager, InputState
from my_game.core.logger import get_logger
from my_game.core.renderer import Renderer
from my_game.werewolf.assets import Images
from my_game.werewolf.settings import Settings

logger = get_logger(__name__)


@dataclass
class TransitionData:
    """Data to be passed between states during a transition."""

    previous_state: Hashable | None = None
    # When set, the state manager draws a black overlay over the new state and
    # fades it out over this many seconds.
    fade_in_duration: float = 0.0


class State[StateKey: Hashable, Payload: TransitionData](ABC):
    """Abstract base class for program states.

    Attributes:
        done (bool): Leave this state and go to the next one.
        quit (bool): Exit the entire program.
        next_state (StateKey | None): Registered state to transition to when this one is done.
        transition_data (Payload): Data to be passed to the next state.
        start_time (float): Time in seconds since the State started.

        enter(surface_rect: pg.Rect, transition_data: Payload):
            Called when this state becomes the active state.

        exit():
            Called before leaving this state.
            Last chance to prepare persistent variables for the next state!

        handle_event(event: pg.Event):
            Abstract method to process a single Pygame event.
            Must be implemented by subclasses.

        update(surface_rect: pg.Rect, dt: float, input_state: InputState[Enum]):
            Abstract method to update program logic from one frame to the next.
            Don't draw anything to any surfaces here.
            Must be implemented by subclasses.

        draw(renderer: Renderer, dt: float):
            Abstract method to draw the program to the given surface.
            Don't update program logic here.
            Must be implemented by subclasses.
    """

    def __init__(self):
        self.done: bool = False
        self.quit: bool = False
        self.next_state: StateKey | None = None
        self.transition_data: Payload
        self.start_time: float = 0.0

    def enter(
        self,
        transition_data: Payload,
        renderer: Renderer,
    ) -> None:
        """Called every time this state becomes the active state.

        State instances are cached by the manager, so ``__init__`` only runs the
        first time a state is loaded. Reset any per-activation state here.

        transition_data: Data delivered from the previous state.
        renderer: The renderer instance.
        """
        self.done = False
        self.next_state = None
        self.transition_data = transition_data
        self.start_time = pg.time.get_ticks() / 1000.0

    def exit(self) -> Payload:
        """Called before leaving this state."""
        self.done = False
        return self.transition_data

    @abstractmethod
    def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
        """Handle one pygame event."""
        pass

    @abstractmethod
    def update(self, dt: float, input_state: InputState[Enum]) -> None:
        """Update game logic. Runs every frame.

        dt: Time in seconds since last frame.
        input_state: Frame-scoped held actions and action strengths.
        """
        pass

    @abstractmethod
    def draw(self, renderer: Renderer, dt: float) -> None:
        """Render to the given surface. Runs every frame.

        renderer: Callable renderer for the active display backend.
        dt: Time in seconds since last frame.
        """
        pass


@dataclass(frozen=True)
class StateRegistry[StateKey: Hashable, Payload: TransitionData]:
    """State factories and transition-data construction for one game."""

    factories: Mapping[StateKey, Callable[[], State[StateKey, Payload]]]
    initial_state: StateKey
    transition_data_factory: Callable[[], Payload]


class StateManager[StateKey: Hashable, Payload: TransitionData]:
    """Responsible for managing the different states/scenes of a Pygame application.

    Methods:
        change_state(new_state: StateKey):
            Cleans up the current state and transitions to the next state, passing persistent variables.

        toggle_show_fps():
            Toggles the display of FPS in the window caption when F5 is pressed.

        handle_events():
            Processes all Pygame events and passes them to the current state. Handles global toggling of FPS display.

        update(dt: float):
            Updates the current state, checks for state changes, and manages quitting.

        main():
            Runs the main loop, handling events, updating states, rendering, and updating the window caption.
    """

    def __init__(
        self,
        registry: StateRegistry[StateKey, Payload],
        input_manager: InputManager,
        *,
        force_cpu_renderer: bool = False,
    ):
        """Initialize the manager from a state's registry."""

        settings = Settings.from_persistent_storage()

        self.factories = dict(registry.factories)
        # Each state is constructed once, the first time it is loaded. Later
        # transitions reuse the instance and only call its ``enter`` hook.
        self.states: dict[StateKey, State[StateKey, Payload]] = {}
        self.current_state_id = registry.initial_state
        self.current_state = self._get_state(registry.initial_state)
        self.input_manager: InputManager = input_manager
        self.caption: str = DEFAULT_CAPTION  # Caption for the window.
        self.transition_data_factory = registry.transition_data_factory
        self.renderer = Renderer(
            input_manager=self.input_manager,
            open_gl=(settings.lighting and not force_cpu_renderer) or sys.platform == "emscripten",
            scale_factor=settings.resolution_scale,
            fullscreen=settings.fullscreen,
            icon=Images.TEMEREV_ICON.load(),
        )
        if sys.platform == "emscripten" and self.renderer.gl_renderer is not None:
            # WebGL is required for presentation; the setting only controls
            # whether the expensive lit pass runs.
            self.renderer.set_lighting(enabled=settings.lighting)
        self._fade_surface = pg.Surface(self.renderer.rect.size, pg.SRCALPHA)
        self._fade_in_duration = 0.0
        self._fade_in_elapsed = 0.0

        self.quit: bool = False  # Set to True to exit program.
        self.clock: pg.Clock = pg.time.Clock()
        self.fps: float = 60.0  # Used to limit the framerate.
        self.show_fps: bool = True  # Display the framerate in the caption.

        self.current_state.enter(self.transition_data_factory(), self.renderer)

    def _get_state(self, state_key: StateKey) -> State[StateKey, Payload]:
        """Return the cached state for ``state_key``, constructing it on first use."""
        state = self.states.get(state_key)
        if state is not None:
            return state

        try:
            factory = self.factories[state_key]
        except KeyError as error:
            raise KeyError(f"State is not registered: {state_key!r}") from error

        state = factory()
        self.states[state_key] = state
        return state

    def change_state(self, next_state: StateKey | None) -> None:
        """Exit the current state, enter the next one."""
        logger.info("Changing state.", old=self.current_state_id, new=next_state)
        if next_state is None:
            raise ValueError("Attempted to change state but next_state not set.")

        transition_data = self.current_state.exit()
        transition_data.previous_state = self.current_state_id
        self._fade_in_duration = transition_data.fade_in_duration
        self._fade_in_elapsed = 0.0
        transition_data.fade_in_duration = 0.0
        self.current_state_id = next_state
        self.current_state = self._get_state(next_state)
        self.current_state.enter(
            transition_data=transition_data,
            renderer=self.renderer,
        )

    def toggle_show_fps(self) -> None:
        """Toggle displaying the framerate in the window caption."""
        self.show_fps = not self.show_fps
        if not self.show_fps:
            pg.display.set_caption(self.caption)

    def handle_events(self) -> None:
        """Process all events and pass them down to current State."""
        for event in pg.event.get():
            if event.type == pg.QUIT:
                self.quit = True
            else:
                actions = self.input_manager.process_pygame_event(event)
                fixed_event = self.input_manager.fix_mouse_coordinates(event)
                self.current_state.handle_event(actions, fixed_event)

    def update(self, dt: float):
        """Checks for state change and updates the current state.

        dt: Time in seconds since last frame.
        """
        if self.current_state.quit:
            self.quit = True
            return

        if self.current_state.done:
            self.change_state(self.current_state.next_state)

        input_state = self.input_manager.get_input_state()
        self.current_state.update(dt, input_state)
        self.current_state.draw(self.renderer, dt)
        self._draw_fade_in(dt)

    def _draw_fade_in(self, dt: float) -> None:
        """Overlay the new state with a black screen that fades out."""
        if self._fade_in_duration <= 0:
            return

        progress = min(1.0, self._fade_in_elapsed / self._fade_in_duration)
        alpha = round(255 * (1.0 - progress))
        if alpha > 0:
            self._fade_surface.fill((0, 0, 0, alpha))
            self.renderer(self._fade_surface, self.renderer.rect, unlit=True)

        self._fade_in_elapsed += dt
        if self._fade_in_elapsed >= self._fade_in_duration:
            self._fade_in_duration = 0.0
            self._fade_in_elapsed = 0.0

    async def main(self):
        """Main loop for entire program.

        async is used for pygbag (web) compatibility."""

        while not self.quit:
            dt = self.clock.tick(self.fps) / 1000.0
            self.handle_events()
            self.update(dt)
            self.renderer.update(dt)
            await asyncio.sleep(0)

            if self.show_fps:
                fps = self.clock.get_fps()
                pg.display.set_caption(f"{self.caption} - {fps:.2f} FPS")
