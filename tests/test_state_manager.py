from dataclasses import dataclass
from enum import Enum

import pytest

from my_game.core.input_manager import InputManager, InputState
from my_game.core.renderer import Renderer
from my_game.core.state_manager import State, StateManager, StateRegistry, TransitionData


def test_state_transition_uses_explicit_enter_exit_and_payload() -> None:
    """State transitions should pass payloads through an explicit lifecycle."""
    import pygame as pg

    class StateKey(Enum):
        ALPHA = 1
        BETA = 2

    @dataclass
    class TestTransitionData(TransitionData):
        score: int = 0

    class Alpha(State[StateKey, TestTransitionData]):
        def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
            pass

        def update(self, dt: float, input_state: InputState) -> None:
            pass

        def draw(self, renderer: Renderer, dt: float) -> None:
            pass

    class Beta(State[StateKey, TestTransitionData]):
        def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
            pass

        def update(self, dt: float, input_state: InputState) -> None:
            pass

        def draw(self, renderer: Renderer, dt: float) -> None:
            pass

        def enter(self, transition_data: TestTransitionData, renderer: Renderer) -> None:
            super().enter(transition_data, renderer=renderer)
            assert transition_data.previous_state is StateKey.ALPHA
            assert transition_data.score == 42

    registry = StateRegistry(
        {StateKey.ALPHA: Alpha, StateKey.BETA: Beta},
        StateKey.ALPHA,
        TestTransitionData,
    )
    manager = StateManager(registry, InputManager(Enum), force_cpu_renderer=True)

    alpha = manager.current_state
    alpha.done = True
    alpha.transition_data.score = 42

    manager.change_state(StateKey.BETA)

    assert isinstance(manager.current_state, Beta)
    assert manager.current_state is not alpha
    assert manager.current_state_id is StateKey.BETA


def test_state_instances_are_reused_and_enter_runs_each_transition() -> None:
    """Constructing a state happens once; entering happens on every activation."""
    import pygame as pg

    class StateKey(Enum):
        ALPHA = 1
        BETA = 2

    class Alpha(State[StateKey, TransitionData]):
        init_count = 0
        enter_count = 0

        def __init__(self) -> None:
            super().__init__()
            type(self).init_count += 1

        def enter(self, transition_data: TransitionData, renderer: Renderer) -> None:
            super().enter(transition_data, renderer)
            type(self).enter_count += 1

        def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
            pass

        def update(self, dt: float, input_state: InputState) -> None:
            pass

        def draw(self, renderer: Renderer, dt: float) -> None:
            pass

    class Beta(Alpha):
        def enter(self, transition_data: TransitionData, renderer: Renderer) -> None:
            super().enter(transition_data, renderer)

    registry = StateRegistry(
        {StateKey.ALPHA: Alpha, StateKey.BETA: Beta},
        StateKey.ALPHA,
        TransitionData,
    )
    manager = StateManager(registry, InputManager(Enum), force_cpu_renderer=True)
    alpha = manager.current_state

    assert isinstance(alpha, Alpha)
    assert Alpha.init_count == 1
    assert Alpha.enter_count == 1

    manager.change_state(StateKey.BETA)
    manager.change_state(StateKey.ALPHA)

    assert manager.current_state is alpha
    assert Alpha.init_count == 1
    assert Alpha.enter_count == 2


def test_state_manager_fades_in_the_new_state() -> None:
    from typing import Any, cast

    import pygame as pg

    class StateKey(Enum):
        ALPHA = 1
        BETA = 2

    class PlainState(State[StateKey, TransitionData]):
        def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
            pass

        def update(self, dt: float, input_state: InputState) -> None:
            pass

        def draw(self, renderer: Renderer, dt: float) -> None:
            pass

    class FakeRenderer:
        rect = pg.Rect(0, 0, 480, 270)

        def __init__(self) -> None:
            self.overlays: list[tuple[int, bool]] = []

        def __call__(  # noqa: PLR0913
            self,
            surface: pg.Surface,
            rect: pg.Rect | None = None,
            *,
            fit: bool = False,
            unlit: bool = False,
            to_normal: bool = False,
            to_mask: bool = False,
        ) -> None:
            self.overlays.append((surface.get_at((0, 0)).a, unlit))

    manager = StateManager(
        StateRegistry({StateKey.ALPHA: PlainState, StateKey.BETA: PlainState}, StateKey.ALPHA, TransitionData),
        InputManager(Enum),
        force_cpu_renderer=True,
    )
    fake_renderer = FakeRenderer()
    manager.renderer = cast(Any, fake_renderer)

    alpha = manager.current_state
    alpha.transition_data.fade_in_duration = 1.0
    alpha.done = True
    alpha.next_state = StateKey.BETA
    manager.update(0.0)

    assert manager.current_state_id is StateKey.BETA
    assert fake_renderer.overlays[-1] == (255, True)


def test_state_manager_passes_held_actions_to_update(monkeypatch) -> None:
    import pygame as pg

    from my_game.core.input_manager import AXIS_MAX_VALUE, InputEvent
    from my_game.core.state_manager import StateRegistry

    class StateKey(Enum):
        TEST = 1

    @dataclass
    class TestTransitionData(TransitionData):
        pass

    class Action(Enum):
        MOVE = 1
        ANALOG_MOVE = 2

    class TestState(State[StateKey, TestTransitionData]):
        def __init__(self) -> None:
            super().__init__()
            self.input_state: InputState | None = None

        def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
            pass

        def update(self, dt: float, input_state: InputState) -> None:
            self.input_state = input_state

        def draw(self, renderer: Renderer, dt: float) -> None:
            pass

    input_manager = InputManager(Action)
    input_manager.bind(Action.MOVE, InputEvent.keyboard(pg.K_w))
    input_manager.bind(Action.ANALOG_MOVE, InputEvent.controller_axis(pg.CONTROLLER_AXIS_LEFTX))
    manager = StateManager(
        StateRegistry({StateKey.TEST: TestState}, StateKey.TEST, TestTransitionData),
        input_manager,
        force_cpu_renderer=True,
    )
    monkeypatch.setattr(
        pg.event,
        "get",
        lambda: [
            pg.event.Event(pg.KEYDOWN, key=pg.K_w),
            pg.event.Event(
                pg.CONTROLLERAXISMOTION,
                axis=pg.CONTROLLER_AXIS_LEFTX,
                value=int(0.6 * AXIS_MAX_VALUE),
                instance_id=1,
            ),
        ],
    )

    manager.handle_events()
    manager.update(1 / 60)

    assert isinstance(manager.current_state, TestState)
    input_state = manager.current_state.input_state
    assert input_state is not None
    assert input_state.held_actions == {Action.MOVE}
    assert Action.MOVE in input_state
    assert Action.ANALOG_MOVE not in input_state
    assert input_state.get_action_strength(Action.MOVE) == 1.0
    assert input_state.get_action_strength(Action.ANALOG_MOVE) == pytest.approx(0.5, rel=1e-4)
