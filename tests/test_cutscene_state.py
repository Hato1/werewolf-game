"""Tests for the image-sequence cutscene state."""

from enum import Enum

import pygame as pg
import pytest

from my_game.core.input_manager import InputManager, InputState
from my_game.core.renderer import Renderer
from my_game.werewolf.assets import Images
from my_game.werewolf.inputs import Action
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.states.cutscene_state import TRANSFORMATION_TEXT, CutsceneState


@pytest.fixture
def idle() -> InputState:
    return InputState(frozenset(), {})


def make_cutscene(*, previous_state: WerewolfState | None = WerewolfState.ROOM) -> CutsceneState:
    pg.init()
    pg.display.set_mode((1, 1))
    renderer = Renderer(input_manager=InputManager(Enum), open_gl=False, scale_factor=1, fullscreen=False)
    cutscene = CutsceneState(
        frames=(Images.SEQUENCE_HEUG_TO_WEREWOLF_0, Images.SEQUENCE_HEUG_TO_WEREWOLF_1),
        fade_duration=1.0,
    )
    cutscene.enter(WerewolfTransitionData(previous_state=previous_state), renderer)
    return cutscene


def make_default_cutscene() -> CutsceneState:
    pg.init()
    pg.display.set_mode((1, 1))
    renderer = Renderer(input_manager=InputManager(Enum), open_gl=False, scale_factor=1, fullscreen=False)
    cutscene = CutsceneState(fade_duration=1.0)
    cutscene.enter(WerewolfTransitionData(previous_state=WerewolfState.ROOM), renderer)
    return cutscene


def press(cutscene: CutsceneState) -> None:
    event = pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN)
    cutscene.handle_event({Action.UI_SELECT}, event)


def test_cutscene_state_is_registered() -> None:
    pg.init()
    from my_game.werewolf.registry import STATE_FACTORIES

    assert STATE_FACTORIES[WerewolfState.CUTSCENE] is CutsceneState


def test_cutscene_uses_the_transformation_sequence() -> None:
    expected = tuple(getattr(Images, f"SEQUENCE_HEUG_TO_WEREWOLF_{index}") for index in range(8))

    assert CutsceneState.FRAMES == expected


def test_default_cutscene_inserts_text_after_the_first_image() -> None:
    cutscene = make_default_cutscene()

    assert cutscene.frame_index == 0
    assert cutscene.current_text is None

    cutscene.frame_elapsed = cutscene.fade_duration
    press(cutscene)

    assert cutscene.frame_index == 0
    assert cutscene.current_text == TRANSFORMATION_TEXT[0]

    press(cutscene)

    assert cutscene.frame_index == 0
    assert cutscene.current_text == TRANSFORMATION_TEXT[1]

    press(cutscene)

    assert cutscene.frame_index == 1
    assert cutscene.current_text is None


def test_cutscene_draws_translucent_text_over_the_image() -> None:
    cutscene = make_default_cutscene()
    cutscene.frame_elapsed = cutscene.fade_duration
    press(cutscene)
    renderer = RecordingRenderer()

    cutscene.draw(renderer, 0.0)  # type: ignore[arg-type]

    assert len(renderer.calls) == 2
    text_surface = renderer.calls[-1][0]
    assert text_surface.get_at((0, 0)).a == CutsceneState.TEXT_PANEL_ALPHA


def test_cutscene_waits_for_input_and_returns_to_previous_state(idle: InputState) -> None:
    cutscene = make_cutscene()
    event = pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN)

    cutscene.update(5.0, idle)
    assert cutscene.frame_index == 0
    assert not cutscene.done

    cutscene.handle_event({Action.UI_SELECT}, event)
    assert cutscene.frame_index == 1
    assert not cutscene.done

    cutscene.update(cutscene.fade_duration, idle)
    cutscene.handle_event({Action.UI_SELECT}, event)
    assert cutscene.done
    assert cutscene.next_state is WerewolfState.ROOM


def test_cutscene_ignores_confirm_until_fade_completes() -> None:
    cutscene = make_cutscene()
    event = pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN)
    cutscene.frame_elapsed = cutscene.fade_duration / 2

    cutscene.handle_event({Action.UI_SELECT}, event)

    assert cutscene.frame_index == 0
    assert not cutscene.done


def test_cutscene_can_be_advanced_with_confirm_after_fade() -> None:
    cutscene = make_cutscene()
    event = pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN)
    cutscene.frame_elapsed = cutscene.fade_duration

    cutscene.handle_event({Action.UI_SELECT}, event)
    assert cutscene.frame_index == 1
    assert not cutscene.done


def test_cutscene_without_previous_state_returns_to_main_menu() -> None:
    cutscene = make_cutscene(previous_state=None)
    event = pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN)

    cutscene.frame_elapsed = cutscene.fade_duration
    cutscene.handle_event({Action.UI_SELECT}, event)
    cutscene.frame_elapsed = cutscene.fade_duration
    cutscene.handle_event({Action.UI_SELECT}, event)

    assert cutscene.done
    assert cutscene.next_state is WerewolfState.MAIN_MENU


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


def test_cutscene_draws_the_current_frame_full_screen() -> None:
    cutscene = make_cutscene()
    cutscene.frame_elapsed = cutscene.fade_duration
    renderer = RecordingRenderer()

    cutscene.draw(renderer, 0.0)  # type: ignore[arg-type]

    surface, rect, fit, unlit = renderer.calls[0]
    assert surface is cutscene.frames[0]
    assert rect == renderer.rect
    assert fit
    assert unlit


def test_cutscene_fades_in_the_current_frame() -> None:
    cutscene = make_cutscene()
    cutscene.frame_elapsed = cutscene.fade_duration / 2
    renderer = RecordingRenderer()

    cutscene.draw(renderer, 0.0)  # type: ignore[arg-type]

    surface, _, _, _ = renderer.calls[0]
    assert surface is not cutscene.frames[0]
    assert surface.get_at((0, 0)).a == pytest.approx(128, abs=1)
