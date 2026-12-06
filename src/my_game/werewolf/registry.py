"""State factories and defaults for the werewolf game."""

from collections.abc import Callable

from my_game.core.state_manager import State, StateRegistry
from my_game.werewolf.inputs import input_manager
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.states.credits_state import CreditsState
from my_game.werewolf.states.cutscene_state import CutsceneState
from my_game.werewolf.states.dialogue_state import DialogueView
from my_game.werewolf.states.fade_transition_state import FadeTransitionState
from my_game.werewolf.states.game_over_state import GameOverState
from my_game.werewolf.states.main_menu import MainMenu
from my_game.werewolf.states.options_menu import OptionsMenu
from my_game.werewolf.states.render_test import RenderTest
from my_game.werewolf.states.room_state import RoomState
from my_game.werewolf.states.room_test import RoomTest

STATE_FACTORIES: dict[
    WerewolfState,
    Callable[[], State[WerewolfState, WerewolfTransitionData]],
] = {
    WerewolfState.MAIN_MENU: MainMenu,
    WerewolfState.TEST_ROOM: RoomTest,
    WerewolfState.ROOM: RoomState,
    WerewolfState.RENDER_TEST: RenderTest,
    WerewolfState.OPTIONS_MENU: OptionsMenu,
    WerewolfState.DIALOGUE: DialogueView,
    WerewolfState.CUTSCENE: CutsceneState,
    WerewolfState.CREDITS: CreditsState,
    WerewolfState.GAME_OVER: GameOverState,
    WerewolfState.FADE_TRANSITION: FadeTransitionState,
}
STATE_REGISTRY = StateRegistry(STATE_FACTORIES, WerewolfState.MAIN_MENU, WerewolfTransitionData)
__all__ = ["STATE_REGISTRY", "input_manager"]
