"""Tests for the image-sequence cutscene state."""

from enum import Enum

import pygame as pg
import pytest

from my_game.core.input_manager import InputManager, InputState
from my_game.core.renderer import Renderer
from my_game.werewolf.assets import Images
from my_game.werewolf.inputs import Action
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.states.cutscene_state import CutsceneState


@pytest.fixture
def idle() -> InputState:
    return InputState(frozenset(), {})


def make_cutscene(*, previous_state: WerewolfState | None = WerewolfState.ROOM) -> CutsceneState:
    pg.init()
    pg.display.set_mode((1, 1))
    renderer = Renderer(input_manager=InputManager(Enum), open_gl=False, scale_factor=1, fullscreen=False)
    cutscene = CutsceneState(
        frames=(Images.SEQUENCE_HEUG_TO_WEREWOLF_0, Images.SEQUENCE_HEUG_TO_WEREWOLF_1),
        frame_duration=1.0,
    )
    cutscene.enter(WerewolfTransitionData(previous_state=previous_state), renderer)
    return cutscene


def test_cutscene_state_is_registered() -> None:
    pg.init()
    from my_game.werewolf.registry import STATE_FACTORIES

    assert STATE_FACTORIES[WerewolfState.CUTSCENE] is CutsceneState


def test_cutscene_uses_the_transformation_sequence() -> None:
    expected = tuple(getattr(Images, f"SEQUENCE_HEUG_TO_WEREWOLF_{index}") for index in range(8))

    assert CutsceneState.FRAMES == expected


def test_cutscene_advances_automatically_and_returns_to_previous_state(idle: InputState) -> None:
    cutscene = make_cutscene()

    cutscene.update(0.99, idle)
    assert cutscene.frame_index == 0
    assert not cutscene.done

    cutscene.update(0.01, idle)
    assert cutscene.frame_index == 1
    assert not cutscene.done

    cutscene.update(1.0, idle)
    assert cutscene.frame_index == 1
    assert cutscene.done
    assert cutscene.next_state is WerewolfState.ROOM


def test_cutscene_can_be_advanced_with_confirm_and_skipped_with_cancel() -> None:
    cutscene = make_cutscene()
    event = pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN)

    cutscene.handle_event({Action.UI_SELECT}, event)
    assert cutscene.frame_index == 1
    assert not cutscene.done

    cutscene.handle_event({Action.UI_CANCEL}, event)
    assert cutscene.done
    assert cutscene.next_state is WerewolfState.ROOM


def test_cutscene_without_previous_state_returns_to_main_menu(idle: InputState) -> None:
    cutscene = make_cutscene(previous_state=None)

    cutscene.update(2.0, idle)

    assert cutscene.done
    assert cutscene.next_state is WerewolfState.MAIN_MENU


def test_cutscene_draws_the_current_frame_full_screen() -> None:
    class RecordingRenderer:
        rect = pg.Rect(0, 0, 480, 270)

        def __init__(self) -> None:
            self.calls: list[tuple[pg.Surface, pg.Rect, bool, bool]] = []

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
            self.calls.append((surface, rect or surface.get_rect(), fit, unlit))

    cutscene = make_cutscene()
    renderer = RecordingRenderer()

    cutscene.draw(renderer, 0.0)  # type: ignore[arg-type]

    surface, rect, fit, unlit = renderer.calls[0]
    assert surface is cutscene.frames[0]
    assert rect == renderer.rect
    assert fit
    assert unlit
