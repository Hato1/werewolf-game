"""State representing rooms in the game.

This state handles displaying a room, responding to prop clicks,
showing timed messages, and handling room transitions.
"""

import random
from collections.abc import Callable
from enum import Enum

import pygame as pg

from my_game.core.input_manager import InputState
from my_game.core.logger import get_logger
from my_game.core.renderer import Renderer
from my_game.core.state_manager import State
from my_game.werewolf.assets import DialogueFile, Fonts, Sounds
from my_game.werewolf.controllers.dialogue_return_code import DialogueReturnCode
from my_game.werewolf.controllers.sound import SoundPlayer
from my_game.werewolf.inputs import Action
from my_game.werewolf.interactions.definitions import ChangeRoom, ObjectKind, Verb, WalkDirection
from my_game.werewolf.interactions.executor import InteractionSystem, InteractionTarget
from my_game.werewolf.interactions.flags import Flags
from my_game.werewolf.room import props, rooms
from my_game.werewolf.room.characters import PLAYER, PLAYER_VARIANTS
from my_game.werewolf.room.geometry import Point, get_polygon_centroid
from my_game.werewolf.room.loaders import RoomData
from my_game.werewolf.room.models import Character, Player, Prop, Region, Room
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.ui.player_ui import UIPanel

logger = get_logger(__name__)


def get_object_kind(target: object) -> ObjectKind:
    if isinstance(target, Prop):
        return ObjectKind.PROP
    elif isinstance(target, Character):
        return ObjectKind.CHARACTER
    elif isinstance(target, Region):
        return ObjectKind.REGION
    else:
        raise TypeError(f"Unsupported type {type(target)} from given target: {target}")


def find_object_in_room(room: Room, object_id: str) -> Prop | Character | None:
    """Return the room prop or character with the given stable ID."""
    for prop in room.props:
        if prop.id == object_id:
            return prop
    for character in room.characters:
        if character.id == object_id:
            return character
    return None


def hide_object_in_room(room: Room, object_id: str) -> None:
    """Hide the prop or character with the given stable ID."""
    candidate = find_object_in_room(room, object_id)
    if candidate is None:
        logger.error("Failed to hide object", object_id=object_id, room_id=room.id)
        return
    candidate.hide()


def show_object_in_room(room: Room, object_id: str) -> None:
    """Show the prop or character with the given stable ID."""
    candidate = find_object_in_room(room, object_id)
    if candidate is None:
        logger.error("Failed to show object", object_id=object_id, room_id=room.id)
        return
    candidate.show()


def find_region_in_room(room: Room, region_id: str) -> Region | None:
    """Return the room region with the given stable ID."""
    return next((region for region in room.regions if region.id == region_id), None)


def make_region_walkable_in_room(room: Room, region_id: str) -> None:
    """Make the region with the given stable ID walkable."""
    region = find_region_in_room(room, region_id)
    if region is None:
        logger.error("Failed to make region walkable", region_id=region_id, room_id=room.id)
        return
    region.unwalkable_area = False


def apply_special_logic_after_dialogue(room_state: RoomState, code: DialogueReturnCode | None) -> None:  # noqa: C901
    """Apply any special logic needed after returning from a dialogue state."""
    match code:
        case DialogueReturnCode.NEW_GAME:
            room_state.ui.inventory.add_item(props.COINS)
            room_state.ui.inventory.add_item(props.GUN)
        case DialogueReturnCode.PEDDLER_TRADE:
            room_state.ui.inventory.remove_item(props.COINS)
            room_state.ui.inventory.add_item(props.AMMO)
            room_state.ui.inventory.add_item(props.SUPPLIES)
            hide_object_in_room(room_state.room, "ammo")
            hide_object_in_room(room_state.room, "supplies")
        case DialogueReturnCode.FOUND_BODY:
            if room_state.transition_data.flags:
                room_state.transition_data.flags.set("ch_1", value=False)
                room_state.transition_data.flags.set("ch_2", value=True)
            town_entrance = Room.from_room_data(rooms.TOWN_ENTRANCE)
            hide_object_in_room(town_entrance, "peddler stall")
            hide_object_in_room(town_entrance, "oil jug")
            hide_object_in_room(town_entrance, "Peddler")
            for region in town_entrance.regions:
                if region.id == "cart_floorspace":
                    region.unwalkable_area = False
        case DialogueReturnCode.SENT_TO_SHED:
            if room_state.transition_data.flags:
                room_state.transition_data.flags.set("ch_1", value=False)
                room_state.transition_data.flags.set("ch_2", value=False)
                room_state.transition_data.flags.set("ch_3", value=True)
            room_state.ui.inventory.clear()
            room_state.change_room(rooms.CHURCH_SHED, entry_point="from_cemetary_to_shed")
            SoundPlayer.play_sound(Sounds.SFX_THWACK)
            room_state.enter_dialogue_state(DialogueFile.PROLOGUE, "shed", fade_in=2)
        case DialogueReturnCode.TRANSFORMATION:
            if room_state.transition_data.flags:
                room_state.transition_data.flags.set("transformed", value=True)
                # Technically redundant since "ch_3" is already set, but included for clarity.
                # And it's helpful for debugging purposes.
                room_state.transition_data.flags.set("ch_3", value=True)
            room_state.change_room(rooms.CHURCH_CEMETARY, entry_point="from_shed_to_cemetary")
            hide_object_in_room(room_state.room, "groundskeeper")
            room_state.player.facing_left = True
            room_state.player.set_appearance(PLAYER_VARIANTS["werewolf"])
        case DialogueReturnCode.ESCAPED_TO_WOODS:
            room_state.done = True
            room_state.transition_data.fade_target_state = WerewolfState.GAME_OVER
            room_state.transition_data.previous_state_reference = room_state
            room_state.next_state = WerewolfState.FADE_TRANSITION

    room_state.transition_data.dialogue_return_code = None


class RoomState(State[WerewolfState, WerewolfTransitionData]):
    MESSAGE_DURATION_MS = 3000
    MESSAGE_FONT_SIZE = 16
    MESSAGE_COLOR = pg.Color("white")
    # Distance from bottom of the screen to display the message in pixels.
    MESSAGE_DISPLAY_OFFSET = 8

    def __init__(self, room: RoomData | None = None) -> None:
        super().__init__()
        self.default_room = rooms.TOWN_ENTRANCE
        self.room = Room.from_room_data(room or self.default_room)
        self.message_font = Fonts.m5x7.load(self.MESSAGE_FONT_SIZE)
        # By having only one message surface, we ensure that only one message is shown at a time.
        self.message_surface: pg.Surface | None = None
        self.message_expires_at = 0
        self.player = Player.from_character_data(PLAYER)
        self._player_variant: str | None = None
        self.ui = UIPanel()
        self.interactions = InteractionSystem()
        self.renderer: Renderer
        self.flags = Flags()
        self.active_region_ids: set[str] = set()
        self._apply_player_variant()
        self._reset_proximity_state()
        self.player.walk_sound = self.room.walk_sound
        logger.info(f"Room walk: {self.room.walk_sound} | Player walk: {self.player.walk_sound}")

    def _apply_player_variant(self) -> None:
        """Match the player's sprites to the active room's requested variant."""
        variant = self.room.player_variant
        if variant == self._player_variant:
            return

        data = PLAYER_VARIANTS.get(variant)
        if data is None:
            logger.warning("Unknown player variant %r in room %r; using default.", variant, self.room.id)
            data = PLAYER_VARIANTS["default"]

        self.player.set_appearance(data)
        self._player_variant = variant

    def _reset_player(self) -> None:
        """Reset the player, rooms, inventory, and story flags for a new playthrough."""
        Room.registry.clear()
        self.room = Room.from_room_data(self.default_room)
        self.player = Player.from_character_data(PLAYER)
        self._player_variant = None
        self.flags = Flags()
        self.ui = UIPanel()
        self.transition_data.reset_player = False
        self.transition_data.dialogue_return_code = DialogueReturnCode.NEW_GAME

    def enter(self, transition_data: WerewolfTransitionData, renderer: Renderer) -> None:
        super().enter(transition_data, renderer)
        self.renderer = renderer
        self.message_surface = None
        self.message_expires_at = 0
        if transition_data.flags is not None:
            self.flags = transition_data.flags
        if transition_data.current_room is not None:
            self.room = transition_data.current_room
        reset_player = transition_data.reset_player
        if reset_player:
            self._reset_player()
        apply_special_logic_after_dialogue(self, self.transition_data.dialogue_return_code)
        self._apply_player_variant()
        self.room.on_enter(renderer)
        self._reset_proximity_state()
        self.player.walk_sound = self.room.walk_sound
        if self.room.music:
            SoundPlayer.play_music(self.room.music)

    def exit(self) -> WerewolfTransitionData:
        """Persist flags before leaving this state."""
        self.transition_data.flags = self.flags
        self.transition_data.current_room = self.room
        self.room.on_exit(self.renderer)
        return super().exit()

    def guess_entry_point(self, next_room: RoomData) -> Point | None:
        """Try to get the center of the corresponding change_room region for the incoming room, if any."""
        for region in next_room.regions:
            for interaction in region.interactions:
                for effect in interaction.effects:
                    if isinstance(effect, ChangeRoom):
                        if effect.room_id == self.room.id:
                            return get_polygon_centroid(region.polygon)
        return None

    def _place_player_at_entry(self, entry_point: str | Point | None) -> None:
        if entry_point is None:
            return
        elif isinstance(entry_point, tuple):
            self.player.feet_position = entry_point
            return
        else:
            point = next((p for p in self.room.points if p.id == entry_point), None)
            if point is None:
                raise KeyError(f"Room {self.room.id!r} has no entry point {entry_point!r}.")
            self.player.feet_position = point.position

    def change_room(self, room: RoomData, *, entry_point: str | Point | None = None) -> None:
        self.cleanup_previous_audio()
        self.player.cancel_walk()
        if not entry_point:
            entry_point = self.guess_entry_point(room)
        self.room.on_exit(self.renderer)
        self.room = Room.from_room_data(room)
        self._apply_player_variant()
        self.room.on_enter(self.renderer)
        self._place_player_at_entry(entry_point)
        self._reset_proximity_state()
        if self.room.music:
            SoundPlayer.play_music(self.room.music)
        self.player.walk_sound = self.room.walk_sound

    def _reset_proximity_state(self) -> None:
        """Forget transient proximity state, treating points at the player's feet as occupied."""
        # Reset active regions based on the player's current position.
        # This skips any ENTER/EXIT interactions for regions the player is already in.
        # This is useful for changing rooms without immediately triggering another changeroom interaction.
        self.active_region_ids = {
            region.id for region in self.room.regions if region.contains_point(self.player.feet_position)
        }

    def _dispatch_proximity(self, target: InteractionTarget, verb: Verb) -> None:
        """Dispatch a non-click interaction without falling back to a description."""
        self.interactions.dispatch(target, get_object_kind(target), verb, self)

    def _update_proximity_interactions(self) -> None:
        """Fire ENTER/EXIT interactions as the player moves between regions.

        TODO: Add priority handling for overlapping regions.
        """
        room = self.room
        regions = tuple(room.regions)
        position = self.player.feet_position

        current_regions = {region.id for region in regions if region.contains_point(position)}
        for region in regions:
            # If the room has changed during iteration, stop processing.
            if self.room is not room:
                return
            if region.id in current_regions and region.id not in self.active_region_ids:
                region.enter()
                self._dispatch_proximity(region, Verb.ENTER)
            elif region.id not in current_regions and region.id in self.active_region_ids:
                region.exit()
                self._dispatch_proximity(region, Verb.EXIT)
        if self.room is not room:
            return
        self.active_region_ids = current_regions

    def cleanup_previous_audio(self):
        """Stop any lingering audio from the previous room/state."""

        # stop player walk sfx
        SoundPlayer.stop_sound(self.player.walk_sound)

    def enter_dialogue_state(
        self, dialogue: DialogueFile, dialogue_entry_point: str | None, *, fade_in: int | None = None
    ) -> None:
        """Enter a dialogue state with the given dialogue."""
        self.cleanup_previous_audio()

        # Add to transition data here.
        self.transition_data.dialogue = dialogue
        self.transition_data.dialogue_entry_point = dialogue_entry_point

        self.next_state = WerewolfState.DIALOGUE
        if fade_in is not None:
            self.transition_data.fade_in_duration = fade_in
        self.done = True

    def enter_cutscene_state(self) -> None:
        self.cleanup_previous_audio()

        """Enter the cutscene state."""
        self.next_state = WerewolfState.CUTSCENE
        self.done = True

    def show_message(self, text: str) -> None:
        self.message_surface = self.message_font.render(text, antialias=True, color=self.MESSAGE_COLOR)
        self.message_expires_at = pg.time.get_ticks() + self.MESSAGE_DURATION_MS

    def failed_combine(self, target: InteractionTarget) -> None:
        """Handle a failed combine attempt with the given target."""
        msg = random.choice(
            (
                "That would be most unwise.",
                "They don't go together.",
                "I can't combine them.",
            )
        )
        self.show_message(msg)
        self.ui.inventory.clear_selection()

    def get_flag(self, flag: str) -> bool:
        """Return whether a runtime flag is set."""
        return self.flags.get(flag)

    def set_flag(self, flag: str, *, value: bool) -> None:
        """Set a runtime flag."""
        self.flags.set(flag, value=value)

    def selected_item_id(self) -> str | None:
        """Return the ID of the selected inventory item, if any."""
        item = self.ui.inventory.get_selected_item()
        return item.id if item is not None else None

    def has_item(self, item_id: str) -> bool:
        """Return whether the player's inventory contains an item with the given ID."""
        return any(item.id == item_id for item in self.ui.inventory.inventory)

    def walk_to(
        self,
        target: InteractionTarget,
        on_arrive: Callable[[], None],
        *,
        point_id: str | None = None,
        can_cancel_walk: bool = True,
        direction: WalkDirection | None = None,
    ) -> None:
        """Walk the player before continuing its effects.

        When ``direction`` is given, walk straight out of view in that direction.
        Otherwise, ``point_id`` selects a named point in the current room, or the
        target's rect is used when omitted. ``can_cancel_walk`` controls whether
        directional input interrupts the walk.
        """
        ignore_bounds = direction is not None
        rect: pg.Rect
        if direction is not None:
            rect = self.player.offscreen_target(direction)
        elif point_id is None:
            target_rect = getattr(target, "rect", None)
            if not isinstance(target_rect, pg.Rect):
                raise TypeError(f"Interaction target {target!r} has no walkable rect.")
            rect = target_rect
        else:
            point = next((point for point in self.room.points if point.id == point_id), None)
            if point is None:
                raise KeyError(f"Room {self.room.id!r} has no point {point_id!r}.")
            rect = pg.Rect(point.position, (0, 0))
        self.player.walk_to(rect, on_arrive, can_cancel_walk=can_cancel_walk, ignore_bounds=ignore_bounds)

    def interact_with(self, target: InteractionTarget) -> None:
        """Dispatch an INTERACT interaction on a room object."""
        kind = get_object_kind(target)
        if self.ui.inventory.get_selected_item():
            self.interactions.dispatch(target, kind, Verb.COMBINE, self)
            self.ui.inventory.clear_selection()
        else:
            self.interactions.dispatch(target, kind, Verb.INTERACT, self)

    def pick_up(self, target: InteractionTarget) -> None:
        """Move a prop from the room into the player's inventory."""
        if not isinstance(target, Prop):
            raise TypeError(f"Only props can be picked up, got {type(target).__name__}.")
        self.ui.inventory.add_item(target)
        target.hide()

    def remove_item(self, item_id: str) -> None:
        """Remove the matching item from the player's inventory."""
        item = next((candidate for candidate in self.ui.inventory.inventory if candidate.id == item_id), None)
        if item is None:
            logger.error("Tried to remove item not found in inventory", item=item_id)
            return

        if self.ui.inventory.get_selected_item() is item:
            self.ui.inventory.clear_selection()
        self.ui.inventory.remove_item(item)

    def hide_object(self, target: InteractionTarget, object_id: str | None) -> None:
        """Hide the target or the current-room object matching ``object_id``."""
        if object_id is not None:
            hide_object_in_room(self.room, object_id)
            return
        if not isinstance(target, (Prop, Character)):
            raise TypeError(f"Only props and characters can be hidden, got {type(target).__name__}.")
        target.hide()

    def show_object(self, target: InteractionTarget, object_id: str | None) -> None:
        """Show the target or the current-room object matching ``object_id``."""
        if object_id is not None:
            show_object_in_room(self.room, object_id)
            return
        if not isinstance(target, (Prop, Character)):
            raise TypeError(f"Only props and characters can be shown, got {type(target).__name__}.")
        target.show()

    def make_walkable(self, target: InteractionTarget, region_id: str | None) -> None:
        """Make the target or matching current-room region walkable."""
        if region_id is not None:
            make_region_walkable_in_room(self.room, region_id)
            return
        if not isinstance(target, Region):
            raise TypeError(f"Only regions can be made walkable, got {type(target).__name__}.")
        target.unwalkable_area = False

    def play_sound(self, sound: Sounds, volume: float) -> None:
        """Play a sound effect at a multiplier of the user's SFX volume."""
        SoundPlayer.play_sound(sound, volume=volume)

    def handle_mouse_select(self, pos: tuple[int, int]) -> None:
        if self.player.is_busy():
            return
        self.player.cancel_walk()
        if clicked_object := self.room.get_clicked(pos):
            self.interact_with(clicked_object)

    def handle_event(self, actions: set[Enum], event: pg.Event) -> None:  # noqa: C901, PLR0912
        """Can also have custom functions passed in, if we want to do that later for some reason"""
        self.ui.handle_mouse(actions, event)

        if Action.MOUSE_SELECT in actions:
            self.handle_mouse_select(event.pos)
        elif Action.DEBUG_ROOM_1 in actions:
            self.change_room(rooms.TOWN_ENTRANCE)
        elif Action.DEBUG_ROOM_2 in actions:
            self.change_room(rooms.TOWN_HALL_EXTERIOR)
        elif Action.DEBUG_ROOM_3 in actions:
            self.change_room(rooms.TOWN_HALL_INTERIOR)
        elif Action.DEBUG_ROOM_4 in actions:
            self.change_room(rooms.INN_EXTERIOR)
        elif Action.DEBUG_ROOM_5 in actions:
            self.change_room(rooms.INN_INTERIOR)
        elif Action.DEBUG_ROOM_6 in actions:
            self.change_room(rooms.CHURCH_EXTERIOR)
        elif Action.DEBUG_ROOM_7 in actions:
            self.change_room(rooms.CHURCH_INTERIOR)
        elif Action.DEBUG_ROOM_8 in actions:
            self.change_room(rooms.CHURCH_INTERIOR_2)
        elif Action.DEBUG_ROOM_9 in actions:
            self.change_room(rooms.CHURCH_CEMETARY)
        elif Action.DEBUG_ROOM_10 in actions:
            self.change_room(rooms.CHURCH_SHED)
        elif Action.DEBUG_ROOM_11 in actions:
            self.change_room(rooms.WOODS)
        elif Action.DEBUG_ROOM_12 in actions:
            self.done = True
            self.next_state = WerewolfState.CUTSCENE
        elif Action.DEBUG_SET_CH2 in actions:
            apply_special_logic_after_dialogue(self, DialogueReturnCode.FOUND_BODY)
        elif Action.UI_CANCEL in actions:
            self.done = True
            self.next_state = WerewolfState.MAIN_MENU

    def update(self, dt: float, input_state: InputState) -> None:
        self.player.update(dt, input_state, self.room)
        self.room.update(dt, input_state)
        self._update_proximity_interactions()
        if self.message_surface is not None and pg.time.get_ticks() >= self.message_expires_at:
            self.message_surface = None

    def draw(self, renderer: Renderer, dt: float) -> None:
        if self.done:
            return
        self.room.draw(renderer, extra_actors=(self.player,))
        # Render UI before message so messages can appear in text area, rather than behind it
        self.ui.draw(renderer)
        if self.message_surface is not None:
            message_rect = self.message_surface.get_rect(
                midbottom=(renderer.rect.centerx, renderer.rect.bottom - self.MESSAGE_DISPLAY_OFFSET)
            )
            renderer(self.message_surface, message_rect, unlit=True)
