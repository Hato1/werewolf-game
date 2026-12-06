"""Tests for data-driven interactions with room objects."""

import ast
from dataclasses import replace
from enum import Enum

import pygame as pg
import pytest

from my_game.constants import SCREEN_SIZE
from my_game.core.input_manager import InputManager, InputState
from my_game.core.renderer import Renderer
from my_game.werewolf.assets import DialogueFile, Images, Sounds
from my_game.werewolf.inputs import Action
from my_game.werewolf.interactions.definitions import (
    AllOf,
    AnyOf,
    ChangeRoom,
    Describe,
    EnterCutscene,
    EnterDialogue,
    FlagIs,
    HasItem,
    HideObject,
    InteractionData,
    MakeWalkable,
    Not,
    ObjectKind,
    PickUp,
    PlaySound,
    RemoveItem,
    SelectedItemIs,
    SetFlag,
    ShowProp,
    Verb,
    WalkDirection,
    WalkTo,
)
from my_game.werewolf.interactions.flags import Flags
from my_game.werewolf.room import props, rooms
from my_game.werewolf.room.editor_data import update_room_source
from my_game.werewolf.room.geometry import point_in_polygon
from my_game.werewolf.room.loaders import CharacterData, NamedPointData, PropData, RegionData, RoomData
from my_game.werewolf.room.models import Character, Prop, Room
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.states.room_state import RoomState


def make_room_state(room: RoomData) -> RoomState:
    """Create a room state whose renderer hooks are available for room changes."""
    pg.init()
    pg.display.set_mode((1, 1))
    input_manager = InputManager(Enum)
    renderer = Renderer(input_manager=input_manager, open_gl=False, scale_factor=1, fullscreen=False)
    room_state = RoomState(room)
    room_state.enter(WerewolfTransitionData(), renderer)
    return room_state


def click(room_state: RoomState, position: tuple[int, int]) -> None:
    """Send a mouse-select event at ``position`` to the room state."""
    room_state.handle_event(
        {Action.MOUSE_SELECT},
        pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=position),
    )


def click_prop(room_state: RoomState, target: Prop | Character) -> None:
    """Click the first opaque, clickable pixel of a prop or character."""
    mask = pg.mask.from_surface(target.sprite)
    width, height = mask.get_size()
    for local_y in range(height):
        for local_x in range(width):
            if not mask.get_at((local_x, local_y)):
                continue
            position = (target.rect.left + local_x, target.rect.top + local_y)
            if target.contains_point(position):
                click(room_state, position)
                return
    raise AssertionError(f"Object {target.id!r} has no clickable opaque pixels.")


def finish_player_walk(room_state: RoomState) -> None:
    """Advance the room until a deferred interaction completes."""
    idle: InputState = InputState(frozenset(), {})
    assert room_state.player.target is not None
    for _ in range(300):
        room_state.update(0.05, idle)
        if room_state.player.target is None:
            break
    assert room_state.player.target is None


def test_chains_interaction_changes_room() -> None:
    prop = PropData(
        id="chains",
        description="Teleporting chains",
        image=props.GRAVEYARD_CHAINS.image,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(ChangeRoom(room_id="church_cemetary"),)),),
    )
    room_state = make_room_state(RoomData(id="chain_room", description="A room with chains.", props=(prop,)))

    click_prop(room_state, room_state.room.props[0])
    # finish_player_walk(room_state)

    assert room_state.room is Room.from_room_data(rooms.CHURCH_CEMETARY)


def test_highest_priority_interaction_is_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    prop = PropData(
        id="prop",
        description="A prop.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(
            InteractionData(verb=Verb.INTERACT, effects=(Describe("low priority"),), priority=0),
            InteractionData(verb=Verb.INTERACT, effects=(Describe("high priority"),), priority=10),
        ),
    )
    room_state = make_room_state(RoomData(id="priority_room", description="A room with a prop.", props=(prop,)))
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)

    click_prop(room_state, room_state.room.props[0])

    assert messages == ["high priority"]


def test_prop_without_interactions_uses_its_description(monkeypatch: pytest.MonkeyPatch) -> None:
    prop = PropData(id="prop", description="A plain prop.", image=props.STUDIO.image, position=(100, 100))
    room_state = make_room_state(RoomData(id="description_room", description="A room with a prop.", props=(prop,)))
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)

    click_prop(room_state, room_state.room.props[0])

    assert messages == ["A plain prop."]


def test_pick_up_moves_prop_into_inventory_and_hides_it() -> None:
    prop = PropData(
        id="coin",
        description="A coin.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(PickUp(),)),),
    )
    room_state = make_room_state(RoomData(id="pickup_room", description="A room.", props=(prop,)))
    picked_up = room_state.room.props[0]

    click_prop(room_state, picked_up)

    assert picked_up in room_state.ui.inventory.inventory
    assert not picked_up.visible
    assert not picked_up.clickable


def test_remove_item_removes_inventory_item() -> None:
    prop = PropData(
        id="remove",
        description="Removes an item.",
        image=Images.CHAINS_1,
        position=(100, 100),
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(RemoveItem(item_id="ammo"),)),),
    )
    room_state = make_room_state(RoomData(id="remove_room", description="A room.", props=(prop,)))
    room_state.ui.inventory.add_item(props.AMMO)

    click_prop(room_state, room_state.room.props[0])

    assert all(item.id != "ammo" for item in room_state.ui.inventory.inventory)
    assert all(item.id != "ammo" for item in room_state.room.props)


def test_hide_object_hides_the_target_prop() -> None:
    prop = PropData(
        id="hidden",
        description="A hidden prop.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(HideObject(),)),),
    )
    room_state = make_room_state(RoomData(id="hide_room", description="A room.", props=(prop,)))
    hidden = room_state.room.props[0]

    click_prop(room_state, hidden)

    assert not hidden.visible
    assert not hidden.clickable


def test_hide_object_hides_the_target_character() -> None:
    character = CharacterData(
        description="An NPC.",
        image=Images.MC_IDLE,
        position=(100, 100),
        id="npc",
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(HideObject(),)),),
    )
    room_state = make_room_state(
        RoomData(id="hide_character_room", description="A room with a character.", characters=(character,))
    )
    hidden = room_state.room.characters[0]

    click_prop(room_state, hidden)

    assert not hidden.visible
    assert not hidden.clickable


def test_hide_object_with_id_hides_the_named_prop() -> None:
    trigger = PropData(
        id="trigger",
        description="A trigger.",
        image=Images.CHAINS_1,
        position=(100, 100),
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(HideObject(object_id="target"),)),),
    )
    target = PropData(
        id="target",
        description="A target.",
        image=Images.CHAINS_1,
        position=(300, 100),
    )
    room_state = make_room_state(RoomData(id="hide_id_room", description="A room.", props=(trigger, target)))
    hidden = room_state.room.props[1]

    click_prop(room_state, room_state.room.props[0])

    assert not hidden.visible
    assert not hidden.clickable


def test_show_prop_with_id_shows_the_named_prop() -> None:
    trigger = PropData(
        id="trigger",
        description="A trigger.",
        image=Images.CHAINS_1,
        position=(100, 100),
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(ShowProp(object_id="target"),)),),
    )
    target = PropData(
        id="target",
        description="A target.",
        image=Images.CHAINS_1,
        position=(300, 100),
        visible=False,
        clickable=False,
    )
    room_state = make_room_state(RoomData(id="show_id_room", description="A room.", props=(trigger, target)))
    shown = room_state.room.props[1]

    click_prop(room_state, room_state.room.props[0])

    assert shown.visible
    assert shown.clickable


def test_show_prop_without_id_shows_the_interacted_object() -> None:
    prop = PropData(
        id="target",
        description="A target.",
        image=Images.CHAINS_1,
        position=(100, 100),
        visible=False,
        clickable=False,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(ShowProp(),)),),
    )
    room_state = make_room_state(RoomData(id="show_target_room", description="A room.", props=(prop,)))
    shown = room_state.room.props[0]

    room_state.show_object(shown, None)

    assert shown.visible
    assert shown.clickable


def test_enter_cutscene_switches_to_cutscene_state() -> None:
    prop = PropData(
        id="cutscene",
        description="A cutscene trigger.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(EnterCutscene(),)),),
    )
    room_state = make_room_state(RoomData(id="cutscene_room", description="A room.", props=(prop,)))

    click_prop(room_state, room_state.room.props[0])

    assert room_state.done
    assert room_state.next_state is WerewolfState.CUTSCENE


def test_make_walkable_with_id_makes_the_named_region_walkable() -> None:
    trigger = PropData(
        id="trigger",
        description="A trigger.",
        image=Images.CHAINS_1,
        position=(100, 100),
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(MakeWalkable(region_id="gate"),)),),
    )
    region = RegionData(
        id="gate",
        description="A gate.",
        polygon=((200, 100), (300, 100), (300, 200), (200, 200)),
        unwalkable_area=True,
    )
    room_state = make_room_state(
        RoomData(id="walkable_id_room", description="A room.", props=(trigger,), regions=(region,))
    )

    click_prop(room_state, room_state.room.props[0])

    assert not room_state.room.regions[0].unwalkable_area


def test_make_walkable_without_id_makes_the_interacted_region_walkable() -> None:
    region = RegionData(
        id="gate",
        description="A gate.",
        polygon=((200, 100), (300, 100), (300, 200), (200, 200)),
        unwalkable_area=True,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(MakeWalkable(),)),),
    )
    room_state = make_room_state(RoomData(id="walkable_target_room", description="A room.", regions=(region,)))
    target = room_state.room.regions[0]

    room_state.interactions.dispatch(target, ObjectKind.REGION, Verb.INTERACT, room_state)

    assert not target.unwalkable_area


def test_play_sound_effect_plays_the_selected_sound(monkeypatch: pytest.MonkeyPatch) -> None:
    from my_game.werewolf.controllers.sound import SoundPlayer

    played: list[tuple[Sounds, float]] = []

    def record_sound(sound: Sounds, *, volume: float = 1, loops: int = 0) -> None:
        played.append((sound, volume))

    monkeypatch.setattr(SoundPlayer, "play_sound", record_sound)
    prop = PropData(
        id="sound",
        description="A sound trigger.",
        image=Images.CHAINS_1,
        position=(100, 100),
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(PlaySound(sound=Sounds.SFX_DOOR_OPEN, volume=0.35),),
            ),
        ),
    )
    room_state = make_room_state(RoomData(id="sound_room", description="A room.", props=(prop,)))

    click_prop(room_state, room_state.room.props[0])

    assert played == [(Sounds.SFX_DOOR_OPEN, 0.35)]


def test_character_click_dispatches_its_interaction(monkeypatch: pytest.MonkeyPatch) -> None:
    character = CharacterData(
        description="An NPC.",
        image=Images.MC_IDLE,
        position=(100, 100),
        id="npc",
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(Describe("Hello!"),)),),
    )
    room_state = make_room_state(
        RoomData(id="character_room", description="A room with a character.", characters=(character,))
    )
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)

    click(room_state, room_state.room.characters[0].rect.center)

    assert messages == ["Hello!"]


def make_walk_to_room_state(monkeypatch: pytest.MonkeyPatch) -> tuple[RoomState, list[str]]:
    """Create a room whose prop walks to itself between two effects."""
    prop = PropData(
        id="far_prop",
        description="A far away prop.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(Describe("before"), WalkTo(), Describe("after")),
            ),
        ),
    )
    room_state = make_room_state(RoomData(id="walk_room", description="A room with a prop.", props=(prop,)))
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)
    return room_state, messages


def test_walk_to_defers_following_effects_until_arrival(monkeypatch: pytest.MonkeyPatch) -> None:
    room_state, messages = make_walk_to_room_state(monkeypatch)

    click_prop(room_state, room_state.room.props[0])

    assert messages == ["before"]
    assert room_state.player.target is not None
    finish_player_walk(room_state)
    assert messages == ["before", "after"]


def test_walk_to_point_id_walks_to_named_point(monkeypatch: pytest.MonkeyPatch) -> None:
    point = NamedPointData(id="spot", description="A spot.", position=(300, 100))
    prop = PropData(
        id="far_prop",
        description="A far away prop.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(WalkTo(point_id="spot"), Describe("after"))),),
    )
    room_state = make_room_state(
        RoomData(id="point_walk_room", description="A room with a point.", props=(prop,), points=(point,))
    )
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)

    click_prop(room_state, room_state.room.props[0])

    assert room_state.player.target == pg.Rect((300, 100), (0, 0))
    assert messages == []
    finish_player_walk(room_state)
    assert messages == ["after"]


def test_walk_to_unknown_point_id_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    prop = PropData(
        id="far_prop",
        description="A far away prop.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(WalkTo(point_id="missing"),)),),
    )
    room_state = make_room_state(RoomData(id="bad_point_walk_room", description="A room.", props=(prop,)))
    monkeypatch.setattr(room_state, "show_message", lambda _: None)

    with pytest.raises(KeyError, match="missing"):
        click_prop(room_state, room_state.room.props[0])


@pytest.mark.parametrize("direction", list(WalkDirection))
def test_walk_to_direction_leaves_the_screen(direction: WalkDirection, monkeypatch: pytest.MonkeyPatch) -> None:
    prop = PropData(
        id="exit",
        description="An exit.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(WalkTo(direction=direction, can_cancel_walk=False), Describe("after")),
            ),
        ),
    )
    room_state = make_room_state(RoomData(id=f"walk_{direction.value}_room", description="A room.", props=(prop,)))
    room_state.player.feet_position = (SCREEN_SIZE[0] / 2, SCREEN_SIZE[1] / 2)
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)

    click_prop(room_state, room_state.room.props[0])

    assert room_state.player.target is not None
    assert room_state.player.ignore_bounds
    finish_player_walk(room_state)
    assert not room_state.player.rect.colliderect(pg.Rect((0, 0), SCREEN_SIZE))
    assert messages == ["after"]


def test_cancelling_walk_to_skips_following_effects(monkeypatch: pytest.MonkeyPatch) -> None:
    room_state, messages = make_walk_to_room_state(monkeypatch)

    click_prop(room_state, room_state.room.props[0])
    room_state.update(0.05, InputState(frozenset({Action.RIGHT}), {}))

    assert room_state.player.target is None
    idle: InputState = InputState(frozenset(), {})
    for _ in range(300):
        room_state.update(0.05, idle)
    assert messages == ["before"]


def test_walk_to_can_ignore_cancellation_input(monkeypatch: pytest.MonkeyPatch) -> None:
    prop = PropData(
        id="far_prop",
        description="A far away prop.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(WalkTo(can_cancel_walk=False), Describe("after")),
            ),
        ),
    )
    room_state = make_room_state(RoomData(id="locked_walk_room", description="A room.", props=(prop,)))
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)

    click_prop(room_state, room_state.room.props[0])
    room_state.update(0.05, InputState(frozenset({Action.RIGHT}), {}))

    assert room_state.player.target is not None
    finish_player_walk(room_state)
    assert messages == ["after"]


def test_locked_walk_cannot_be_cancelled_by_clicking(monkeypatch: pytest.MonkeyPatch) -> None:
    prop = PropData(
        id="far_prop",
        description="A far away prop.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(WalkTo(can_cancel_walk=False), Describe("after")),
            ),
        ),
    )
    room_state = make_room_state(RoomData(id="locked_click_room", description="A room.", props=(prop,)))
    monkeypatch.setattr(room_state, "show_message", lambda _: None)

    click_prop(room_state, room_state.room.props[0])
    click(room_state, (200, 200))

    assert room_state.player.target is not None


def test_point_in_polygon_identifies_inside_and_outside() -> None:
    polygon = ((0, 0), (10, 0), (10, 10), (0, 10))

    assert point_in_polygon((5, 5), polygon)
    assert not point_in_polygon((15, 5), polygon)


def test_region_enter_and_exit_dispatch_interactions(monkeypatch: pytest.MonkeyPatch) -> None:
    region = RegionData(
        id="region",
        description="A region.",
        polygon=((2, 50), (180, 50), (180, 300), (2, 300)),
        interactions=(
            InteractionData(verb=Verb.ENTER, effects=(Describe("entered"),)),
            InteractionData(verb=Verb.EXIT, effects=(Describe("exited"),)),
        ),
    )
    room_state = make_room_state(RoomData(id="region_room", description="A room with a region.", regions=(region,)))
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)
    idle: InputState = InputState(frozenset(), {})

    room_state.update(0.0, idle)
    assert messages == []

    room_state.update(3.0, InputState(frozenset({Action.RIGHT}), {}))
    assert messages == ["entered"]

    room_state.update(0.0, idle)
    assert messages == ["entered"]

    room_state.update(3.0, InputState(frozenset({Action.RIGHT}), {}))
    assert messages == ["entered", "exited"]

    room_state.update(0.0, idle)
    assert messages == ["entered", "exited"]


def test_region_without_interactions_is_silent(monkeypatch: pytest.MonkeyPatch) -> None:
    region = RegionData(
        id="region",
        description="A region.",
        polygon=((200, 50), (280, 50), (280, 100), (200, 100)),
    )
    room_state = make_room_state(
        RoomData(id="silent_region_room", description="A room with a region.", regions=(region,))
    )
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)

    room_state.update(0.0, InputState(frozenset(), {}))

    assert messages == []


def test_set_flag_enables_conditional_interaction(monkeypatch: pytest.MonkeyPatch) -> None:
    setter = PropData(
        id="setter",
        description="Sets a flag.",
        image=props.STUDIO.image,
        position=(50, 50),
        size=(20, 20),
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(SetFlag(flag="unlocked", value=True),)),),
    )
    gated = PropData(
        id="gated",
        description="A gated prop.",
        image=props.STUDIO.image,
        position=(300, 50),
        size=(20, 20),
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(Describe("unlocked"),),
                priority=10,
                conditions=(FlagIs(flag="unlocked"),),
            ),
            InteractionData(verb=Verb.INTERACT, effects=(Describe("locked"),), priority=0),
        ),
    )
    room_state = make_room_state(RoomData(id="flags_room", description="A room.", props=(setter, gated)))
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)

    click_prop(room_state, room_state.room.props[1])
    click_prop(room_state, room_state.room.props[0])
    click_prop(room_state, room_state.room.props[1])

    assert messages == ["locked", "unlocked"]
    assert room_state.get_flag("unlocked")


def test_composite_conditions_gate_an_interaction(monkeypatch: pytest.MonkeyPatch) -> None:
    prop = PropData(
        id="conditional",
        description="A conditional prop.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(Describe("allowed"),),
                priority=10,
                conditions=(
                    AllOf((FlagIs(flag="ready"), Not(FlagIs(flag="blocked")))),
                    AnyOf((FlagIs(flag="a"), FlagIs(flag="b"))),
                ),
            ),
            InteractionData(verb=Verb.INTERACT, effects=(Describe("denied"),), priority=0),
        ),
    )
    room_state = make_room_state(RoomData(id="conditions_room", description="A room.", props=(prop,)))
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)

    click_prop(room_state, room_state.room.props[0])
    room_state.set_flag("ready", value=True)
    room_state.set_flag("a", value=True)
    click_prop(room_state, room_state.room.props[0])
    room_state.set_flag("blocked", value=True)
    click_prop(room_state, room_state.room.props[0])

    assert messages == ["denied", "allowed", "denied"]


def test_once_interaction_falls_back_after_first_use(monkeypatch: pytest.MonkeyPatch) -> None:
    prop = PropData(
        id="once_prop",
        description="A prop with a one-shot interaction.",
        image=props.STUDIO.image,
        position=(100, 100),
        interactions=(
            InteractionData(verb=Verb.INTERACT, effects=(Describe("once"),), priority=10, once=True),
            InteractionData(verb=Verb.INTERACT, effects=(Describe("again"),), priority=0),
        ),
    )
    room_state = make_room_state(RoomData(id="once_room", description="A room.", props=(prop,)))
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)

    click_prop(room_state, room_state.room.props[0])
    click_prop(room_state, room_state.room.props[0])

    assert messages == ["once", "again"]


def test_flags_are_loaded_and_saved_with_transition_data() -> None:
    room_state = make_room_state(RoomData(id="flags_room", description="A room."))
    flags = Flags.from_mapping({"from_previous": True})
    transition_data = WerewolfTransitionData(flags=flags)

    room_state.enter(transition_data, room_state.renderer)
    assert room_state.get_flag("from_previous")

    room_state.set_flag("set_here", value=True)
    returned = room_state.exit()

    assert returned is transition_data
    assert returned.flags
    assert returned.flags.as_dict() == {"from_previous": True, "set_here": True}


def test_flag_interaction_definitions_survive_editor_source_generation() -> None:
    prop = PropData(
        id="flags",
        description="Flags.",
        image=Images.CHAINS_1,
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(SetFlag(flag="seen", value=True),),
                conditions=(FlagIs(flag="ready"), Not(FlagIs(flag="blocked"))),
                once=True,
            ),
        ),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})
    ast.parse(updated)

    assert "SetFlag(" in updated
    assert "FlagIs(" in updated
    assert "Not(" in updated
    assert "once=True" in updated
    assert (
        "from my_game.werewolf.interactions.definitions import FlagIs, InteractionData, Not, SetFlag, Verb" in updated
    )


def test_generated_source_uses_double_quoted_strings() -> None:
    room = RoomData(id="quotes", description='Says "hello".')

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert 'id="quotes"' in updated
    assert 'description="Says \\"hello\\"."' in updated
    assert "'quotes'" not in updated


def test_interaction_definitions_survive_editor_source_generation() -> None:
    prop = PropData(
        id="chains",
        description="Chains.",
        image=Images.CHAINS_1,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(WalkTo(), ChangeRoom(room_id="church_cemetary"))),),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})
    ast.parse(updated)

    assert "Verb.INTERACT" in updated
    assert "WalkTo()" in updated
    assert "ChangeRoom(" in updated
    assert "from my_game.werewolf.interactions.definitions import ChangeRoom, InteractionData, Verb, WalkTo" in updated


def test_walk_to_point_id_survives_editor_source_generation() -> None:
    prop = PropData(
        id="chains",
        description="Chains.",
        image=Images.CHAINS_1,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(WalkTo(point_id="spot"),)),),
    )
    room = replace(
        RoomData(id="test_room", description="Test room."),
        props=(prop,),
        points=(NamedPointData(id="spot", description="A spot.", position=(10, 20)),),
    )

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert 'point_id="spot"' in updated
    assert "can_cancel_walk=True" in updated


def test_walk_to_direction_survives_editor_source_generation() -> None:
    prop = PropData(
        id="exit",
        description="An exit.",
        image=Images.CHAINS_1,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(WalkTo(direction=WalkDirection.LEFT),)),),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert "direction=WalkDirection.LEFT" in updated
    assert "can_cancel_walk=True" in updated
    assert any(
        line.startswith("from my_game.werewolf.interactions.definitions import") and "WalkDirection" in line
        for line in updated.splitlines()
    )


def test_walk_to_can_cancel_flag_survives_editor_source_generation() -> None:
    prop = PropData(
        id="chains",
        description="Chains.",
        image=Images.CHAINS_1,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(WalkTo(can_cancel_walk=False),)),),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert "WalkTo(" in updated
    assert "can_cancel_walk=False" in updated


def test_pick_up_definition_survives_editor_source_generation() -> None:
    prop = PropData(
        id="coin",
        description="A coin.",
        image=Images.CHAINS_1,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(PickUp(),)),),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert "PickUp()" in updated
    assert "from my_game.werewolf.interactions.definitions import InteractionData, PickUp, Verb" in updated


def test_hide_object_definition_survives_editor_source_generation() -> None:
    prop = PropData(
        id="hidden",
        description="A hidden prop.",
        image=Images.CHAINS_1,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(HideObject(),)),),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert "HideObject()" in updated
    assert "from my_game.werewolf.interactions.definitions import HideObject, InteractionData, Verb" in updated


def test_show_prop_definition_survives_editor_source_generation() -> None:
    prop = PropData(
        id="trigger",
        description="A trigger.",
        image=Images.CHAINS_1,
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(HideObject(object_id="old"), ShowProp(), ShowProp(object_id="new")),
            ),
        ),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert "HideObject(\n" in updated
    assert 'object_id="old"' in updated
    assert "ShowProp()" in updated
    assert 'object_id="new"' in updated
    assert "HideObject" in updated
    assert "ShowProp" in updated
    assert "from my_game.werewolf.interactions.definitions import" in updated


def test_enter_cutscene_definition_survives_editor_source_generation() -> None:
    prop = PropData(
        id="cutscene",
        description="A cutscene trigger.",
        image=Images.CHAINS_1,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(EnterCutscene(),)),),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert "EnterCutscene()" in updated
    assert "from my_game.werewolf.interactions.definitions import EnterCutscene, InteractionData, Verb" in updated


def test_make_walkable_definition_survives_editor_source_generation() -> None:
    prop = PropData(
        id="trigger",
        description="A trigger.",
        image=Images.CHAINS_1,
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(MakeWalkable(), MakeWalkable(region_id="gate")),
            ),
        ),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert "MakeWalkable()" in updated
    assert 'region_id="gate"' in updated
    assert "MakeWalkable" in updated
    assert "from my_game.werewolf.interactions.definitions import" in updated


def test_play_sound_definition_survives_editor_source_generation() -> None:
    prop = PropData(
        id="sound",
        description="A sound trigger.",
        image=Images.CHAINS_1,
        interactions=(
            InteractionData(
                verb=Verb.INTERACT,
                effects=(PlaySound(sound=Sounds.SFX_DOOR_OPEN, volume=0.5),),
            ),
        ),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert "PlaySound(" in updated
    assert "Sounds.SFX_DOOR_OPEN" in updated
    assert "volume=0.5" in updated
    assert any(
        line.startswith("from my_game.werewolf.assets import") and "Sounds" in line for line in updated.splitlines()
    )


def test_remove_item_definition_survives_editor_source_generation() -> None:
    prop = PropData(
        id="remove",
        description="Removes an item.",
        image=Images.CHAINS_1,
        interactions=(InteractionData(verb=Verb.INTERACT, effects=(RemoveItem(item_id="ammo"),)),),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert "RemoveItem(" in updated
    assert 'item_id="ammo"' in updated
    assert "from my_game.werewolf.interactions.definitions import" in updated


def test_selected_item_condition_routes_merchant_coin_offer() -> None:
    room_state = make_room_state(rooms.TOWN_ENTRANCE)
    room_state.ui.inventory.add_item(props.COINS)
    peddler = next(character for character in room_state.room.characters if character.id == "Peddler")
    coins = next(item for item in room_state.ui.inventory.inventory if item.id == "coins")
    room_state.ui.inventory.selected = coins

    click(room_state, peddler.rect.center)

    assert room_state.next_state == WerewolfState.DIALOGUE
    assert room_state.transition_data.dialogue == DialogueFile.PEDDLER
    assert room_state.transition_data.dialogue_entry_point == "coins_offered"
    assert room_state.ui.inventory.get_selected_item() is None


def test_selected_item_condition_routes_generic_item_offer() -> None:
    room_state = make_room_state(rooms.TOWN_ENTRANCE)
    room_state.ui.inventory.add_item(props.GUN)
    peddler = next(character for character in room_state.room.characters if character.id == "Peddler")
    gun = next(item for item in room_state.ui.inventory.inventory if item.id == "gun")
    room_state.ui.inventory.selected = gun

    click(room_state, peddler.rect.center)

    assert room_state.next_state == WerewolfState.DIALOGUE
    assert room_state.transition_data.dialogue == DialogueFile.PEDDLER
    assert room_state.transition_data.dialogue_entry_point == "generic_item_offered"
    assert room_state.ui.inventory.get_selected_item() is None


def test_town_entrance_peddler_has_coin_and_generic_combine_interactions() -> None:
    peddler = next(character for character in rooms.TOWN_ENTRANCE.characters if character.id == "Peddler")

    assert (
        InteractionData(
            verb=Verb.COMBINE,
            effects=(EnterDialogue(dialogue=DialogueFile.PEDDLER, dialogue_entry_point="coins_offered"),),
            priority=10,
            conditions=(SelectedItemIs(item_id="coins"),),
        )
        in peddler.interactions
    )
    assert (
        InteractionData(
            verb=Verb.COMBINE,
            effects=(EnterDialogue(dialogue=DialogueFile.PEDDLER, dialogue_entry_point="generic_item_offered"),),
            priority=0,
            conditions=(),
        )
        in peddler.interactions
    )


def test_selected_item_condition_survives_editor_source_generation() -> None:
    prop = PropData(
        id="merchant",
        description="Merchant.",
        image=Images.CHAINS_1,
        interactions=(
            InteractionData(
                verb=Verb.COMBINE,
                effects=(Describe("coins"),),
                conditions=(SelectedItemIs(item_id="coins"),),
            ),
        ),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})
    ast.parse(updated)

    assert "SelectedItemIs(" in updated
    assert 'item_id="coins"' in updated
    assert "SelectedItemIs" in updated


def make_woods_gate_room_state(monkeypatch: pytest.MonkeyPatch) -> tuple[RoomState, list[str]]:
    region = next(r for r in rooms.INN_EXTERIOR.regions if r.id == "to_woods_from_inn")
    room_state = make_room_state(RoomData(id="woods_gate_room", description="A room.", regions=(region,)))
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)
    return room_state, messages


def test_woods_gate_blocks_unprepared_player(monkeypatch: pytest.MonkeyPatch) -> None:
    room_state, messages = make_woods_gate_room_state(monkeypatch)

    room_state.player.feet_position = (5.0, 200.0)
    room_state.update(0.0, InputState(frozenset(), {}))

    assert messages == ["I shouldn't head into the woods unprepared"]
    assert room_state.player.target is None
    assert room_state.room.id == "woods_gate_room"


def test_woods_gate_allows_player_with_supplies_and_ammo(monkeypatch: pytest.MonkeyPatch) -> None:
    room_state, messages = make_woods_gate_room_state(monkeypatch)
    room_state.ui.inventory.add_item(PropData(id="supplies", description="Supplies", image=Images.SUPPLIES1))
    room_state.ui.inventory.add_item(PropData(id="ammo", description="Ammo", image=Images.AMMO_2))

    room_state.player.feet_position = (5.0, 200.0)
    room_state.update(0.0, InputState(frozenset(), {}))

    assert messages == []
    assert room_state.player.target is not None
    finish_player_walk(room_state)
    assert room_state.room.id == "Woods Room"


def test_has_item_condition_survives_editor_source_generation() -> None:
    prop = PropData(
        id="gate",
        description="Gate.",
        image=Images.CHAINS_1,
        interactions=(
            InteractionData(
                verb=Verb.ENTER,
                effects=(Describe("blocked"),),
                conditions=(HasItem(item_id="supplies"),),
            ),
        ),
    )
    room = replace(RoomData(id="test_room", description="Test room."), props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})
    ast.parse(updated)

    assert "HasItem(" in updated
    assert 'item_id="supplies"' in updated


def test_clicking_tax_collector_corpse_sets_body_found_flag() -> None:
    room_state = make_room_state(rooms.WOODS)
    corpse = next(prop for prop in room_state.room.props if prop.id == "tax collector corpse")

    click(room_state, (50, 180))
    finish_player_walk(room_state)

    assert corpse.visible
    assert room_state.get_flag("woods_body_found")


def make_woods_exit_room_state(monkeypatch: pytest.MonkeyPatch) -> tuple[RoomState, list[str]]:
    region = next(region for region in rooms.WOODS.regions if region.id == "to_inn_from_woods")
    room_state = make_room_state(RoomData(id="woods_exit_room", description="A room.", regions=(region,)))
    messages: list[str] = []
    monkeypatch.setattr(room_state, "show_message", messages.append)
    return room_state, messages


def enter_woods_exit(room_state: RoomState) -> None:
    room_state.player.feet_position = (475.0, 190.0)
    room_state.update(0.0, InputState(frozenset(), {}))


def add_woods_exit_items(room_state: RoomState, *, pie_tin: bool, box_of_coins: bool) -> None:
    if pie_tin:
        room_state.ui.inventory.add_item(PropData(id="pie tin", description="A pie tin.", image=Images.PIE_TIN2))
    if box_of_coins:
        room_state.ui.inventory.add_item(PropData(id="box of coins", description="A box.", image=Images.BOX_COINS))


@pytest.mark.parametrize(
    ("body_found", "pie_tin", "box_of_coins"),
    [
        (False, True, True),
        (True, False, True),
        (True, True, False),
        (False, False, False),
    ],
)
def test_woods_exit_requires_corpse_pie_tin_and_coins(
    monkeypatch: pytest.MonkeyPatch,
    *,
    body_found: bool,
    pie_tin: bool,
    box_of_coins: bool,
) -> None:
    room_state, messages = make_woods_exit_room_state(monkeypatch)
    room_state.set_flag("woods_body_found", value=body_found)
    add_woods_exit_items(room_state, pie_tin=pie_tin, box_of_coins=box_of_coins)

    enter_woods_exit(room_state)

    assert messages == ["I should look around more before leaving"]
    assert room_state.player.target is None
    assert room_state.room.id == "woods_exit_room"
    assert room_state.next_state is None


def test_woods_exit_takes_prepared_player_to_mayor_confrontation(monkeypatch: pytest.MonkeyPatch) -> None:
    room_state, messages = make_woods_exit_room_state(monkeypatch)
    room_state.set_flag("woods_body_found", value=True)
    add_woods_exit_items(room_state, pie_tin=True, box_of_coins=True)

    enter_woods_exit(room_state)

    assert messages == []
    assert room_state.player.target is not None
    finish_player_walk(room_state)

    assert room_state.room.id == "town_hall_interior"
    assert room_state.next_state == WerewolfState.DIALOGUE
    assert room_state.transition_data.dialogue == DialogueFile.MAYOR
    assert room_state.transition_data.dialogue_entry_point == "found_body"
