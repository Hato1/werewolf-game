"""Shared state identifiers and transition payload for the werewolf game."""

from dataclasses import dataclass
from enum import StrEnum, auto

from my_game.core.state_manager import State, TransitionData
from my_game.werewolf.assets import DialogueFile
from my_game.werewolf.controllers.dialogue_return_code import DialogueReturnCode
from my_game.werewolf.interactions.flags import Flags
from my_game.werewolf.room.models import Room


class WerewolfState(StrEnum):
    MAIN_MENU = auto()
    CREDITS = auto()
    PROLOGUE = auto()
    TEST_ROOM = auto()
    ROOM = auto()
    RENDER_TEST = auto()
    OPTIONS_MENU = auto()
    DIALOGUE = auto()
    CUTSCENE = auto()
    GAME_OVER = auto()
    FADE_TRANSITION = auto()


@dataclass
class WerewolfTransitionData(TransitionData):
    flags: Flags | None = None
    current_room: Room | None = None
    # Set when a new playthrough starts so a cached RoomState replaces its player.
    reset_player: bool = False

    # Dialogue
    dialogue: DialogueFile | None = None
    dialogue_entry_point: str | None = None
    dialogue_return_code: DialogueReturnCode | None = None

    # Fade transition target state and reference to previous state for rendering
    fade_target_state: WerewolfState | None = None
    previous_state_reference: State | None = None
