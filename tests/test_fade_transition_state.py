"""Tests for fade-to-black rendering."""

from typing import Any, cast

import pygame as pg

from my_game.core.input_manager import InputState
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.states.fade_transition_state import FadeTransitionState


class PreviousState:
    def draw(self, renderer: Any, dt: float) -> None:
        pass


class RecordingRenderer:
    rect = pg.Rect(0, 0, 480, 270)

    def __init__(self) -> None:
        self.calls: list[tuple[pg.Surface, pg.Rect, bool]] = []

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
        self.calls.append((surface, rect or surface.get_rect(), unlit))


def make_fade() -> tuple[FadeTransitionState, RecordingRenderer]:
    fade = FadeTransitionState()
    renderer = RecordingRenderer()
    fade.enter(
        WerewolfTransitionData(
            previous_state_reference=cast(Any, PreviousState()),
            fade_target_state=WerewolfState.ROOM,
        ),
        cast(Any, renderer),
    )
    return fade, renderer


def test_fade_reaches_full_black_in_the_unlit_layer() -> None:
    fade, renderer = make_fade()
    fade.elapsed_time = fade.FADE_DURATION

    fade.draw(cast(Any, renderer), 0.0)

    black_surface, _, unlit = renderer.calls[-1]
    assert unlit
    assert black_surface.get_at((0, 0)).a == fade.OPAQUE_ALPHA


def test_fade_requests_a_fade_in_for_the_target_state() -> None:
    fade, _ = make_fade()

    fade.update(fade.FADE_DURATION, InputState(frozenset(), {}))

    assert fade.done
    assert fade.transition_data.fade_in_duration == fade.FADE_DURATION
