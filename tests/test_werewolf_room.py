import ast
from dataclasses import replace
from enum import Enum
from types import SimpleNamespace
from typing import cast

import pygame as pg
import pytest

from my_game.constants import ROOM_SIZE
from my_game.core.gl_renderer import MainLight, PointLight
from my_game.core.input_manager import InputManager, InputState
from my_game.core.renderer import Renderer
from my_game.werewolf.assets import Images
from my_game.werewolf.controllers.dialogue_return_code import DialogueReturnCode
from my_game.werewolf.inputs import Action
from my_game.werewolf.room import props, rooms
from my_game.werewolf.room.characters import PLAYER, PLAYER_SMALL
from my_game.werewolf.room.editor_data import update_room_source
from my_game.werewolf.room.loaders import CharacterData, NamedPointData, PropData, RegionData, RoomData
from my_game.werewolf.room.models import Character, NamedPoint, Player, Prop, Room
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.states.main_menu import MainMenu
from my_game.werewolf.states.room_state import RoomState
from my_game.werewolf.states.room_test import RoomTest


def finish_player_walk(room_state: RoomState) -> None:
    idle: InputState = InputState(frozenset(), {})
    assert room_state.player.target is not None
    for _ in range(300):
        room_state.update(0.05, idle)
        if room_state.player.target is None:
            break
    assert room_state.player.target is None


def test_room_draws_visible_props_at_their_positions() -> None:
    input_manager = InputManager(Enum)
    renderer = Renderer(input_manager=input_manager, open_gl=False, scale_factor=1, fullscreen=False)
    sprite = pg.Surface((2, 2))
    sprite.fill(pg.Color("red"))
    prop = Prop(
        id="test",
        description="A test prop.",
        sprite=sprite,
        normal_sprite=None,
        position=(3, 4),
        visible=True,
        clickable=True,
        clickable_area=None,
        scale=1.0,
        size=None,
        parallax=0.0,
        draw_order=0,
        baseline=0,
        walk_to_interact=False,
        main_light_mask_sprite=None,
    )
    room = Room("test", "A test room.", props=[prop], characters=[])

    room.draw(renderer)

    assert renderer.surface.get_at((3, 4)) == pg.Color("red")
    assert renderer.surface.get_at((0, 0)) == pg.Color("black")


def test_hidden_props_are_not_drawn() -> None:
    input_manager = InputManager(Enum)
    renderer = Renderer(input_manager=input_manager, open_gl=False, scale_factor=1, fullscreen=False)
    sprite = pg.Surface((2, 2))
    sprite.fill(pg.Color("red"))
    prop = Prop(
        id="test",
        description="A test prop.",
        sprite=sprite,
        normal_sprite=None,
        position=(0, 0),
        visible=False,
        clickable=False,
        clickable_area=None,
        scale=1.0,
        size=None,
        parallax=0.0,
        draw_order=0,
        baseline=0,
        walk_to_interact=False,
        main_light_mask_sprite=None,
    )
    room = Room("test", "A test room.", props=[prop], characters=[])

    room.draw(renderer)

    assert renderer.surface.get_at((0, 0)) == pg.Color("black")


def test_main_menu_opens_registered_room() -> None:
    pg.init()
    pg.display.set_mode((1, 1))

    menu = MainMenu()
    room_state = RoomTest()

    assert menu.buttons[0].next_state is WerewolfState.DIALOGUE

    room_state.handle_event({Action.UI_CANCEL}, pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE))

    assert room_state.done
    assert room_state.next_state is WerewolfState.MAIN_MENU


def test_player_moves_with_held_input_and_animates() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    room_state = RoomState(RoomData("test room", "A test room."))
    player = room_state.player
    start_feet = (100, 50)
    player.feet_position = start_feet

    assert len(player.walk_frames) == 10
    room_state.update(0.5, InputState(frozenset({Action.LEFT}), {}))

    assert player.walking
    assert player.facing_left
    assert player.feet_position == (start_feet[0] - player.speed * 0.5, start_feet[1])
    assert player.frame_index == 5

    room_state.update(0.0, InputState(frozenset(), {}))
    assert not player.walking
    assert player.frame_index == 0


def test_player_stays_within_bounds() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    room_state = RoomState(RoomData(id="bounds_room", description="A room without walkable regions."))

    room_state.update(100.0, InputState(frozenset({Action.RIGHT, Action.DOWN}), {}))

    assert room_state.player.feet_position == (ROOM_SIZE[0] - 2, ROOM_SIZE[1] - 2)


def make_obstacle_room_state() -> RoomState:
    pg.init()
    pg.display.set_mode((1, 1))
    region = RegionData(
        id="obstacle",
        description="An unwalkable area.",
        polygon=((300, 0), (480, 0), (480, 270), (300, 270)),
        clickable=False,
        unwalkable_area=True,
    )
    room_state = RoomState(RoomData(id="obstacle room", description="A room.", regions=(region,)))
    room_state.player.collision_margin_horizontal = 0
    room_state.player.collision_margin_vertical = 0
    return room_state


def test_player_stops_at_unwalkable_boundary() -> None:
    room_state = make_obstacle_room_state()
    room_state.player.feet_position = (295, 150)

    room_state.update(0.1, InputState(frozenset({Action.RIGHT}), {}))

    feet_x, feet_y = room_state.player.feet_position
    assert 295 < feet_x <= 300
    assert feet_y == 150


def test_diagonal_movement_slides_along_unwalkable_geometry() -> None:
    room_state = make_obstacle_room_state()
    room_state.player.feet_position = (295, 150)

    room_state.update(0.1, InputState(frozenset({Action.RIGHT, Action.DOWN}), {}))

    feet_x, feet_y = room_state.player.feet_position
    assert 295 < feet_x <= 300
    assert 150 < feet_y < 270


def test_prop_click_uses_opaque_pixels_not_bounding_box() -> None:
    sprite = pg.Surface((10, 10), pg.SRCALPHA)
    sprite.fill(pg.Color("red"), pg.Rect(5, 0, 5, 10))
    prop = Prop(
        id="prop",
        description="A prop.",
        sprite=sprite,
        normal_sprite=None,
        main_light_mask_sprite=None,
        position=(10, 10),
        visible=True,
        clickable=True,
        clickable_area=None,
        scale=1.0,
        size=None,
        parallax=0.0,
        draw_order=0,
        baseline=0,
    )

    assert not prop.contains_point((11, 11))
    assert prop.contains_point((16, 11))


def test_character_click_uses_opaque_pixels_not_bounding_box() -> None:
    sprite = pg.Surface((10, 10), pg.SRCALPHA)
    sprite.fill(pg.Color("green"), pg.Rect(5, 0, 5, 10))
    character = Character(
        id="character",
        description="A character.",
        idle_frames=[sprite],
        normal_idle_frames=None,
        walk_frames=[sprite],
        normal_walk_frames=None,
        portrait=None,
        position=pg.Vector2(10, 10),
        base_draw_order=0,
        speed=0,
        path=(),
        loop=False,
    )

    assert not character.contains_point((11, 11))
    assert character.contains_point((16, 11))


def test_player_is_a_character() -> None:
    pg.init()
    pg.display.set_mode((1, 1))

    assert isinstance(RoomState(rooms.INN_INTERIOR).player, Character)


def make_npc(
    feet_position: tuple[int, int], path: tuple[tuple[int, int], ...], *, speed: float, loop: bool = False
) -> Character:
    pg.init()
    pg.display.set_mode((1, 1))
    data = CharacterData(
        id="npc",
        description="An NPC.",
        image=Images.MC_IDLE,
        walk_image=Images.MC_WALK,
        speed=speed,
        path=path,
        loop=loop,
    )
    npc = Character.from_character_data(data)
    npc.feet_position = feet_position
    return npc


def test_character_follows_path_and_stops_on_waypoints() -> None:
    idle: InputState = InputState(frozenset(), {})
    npc = make_npc((0, 100), ((100, 100), (100, 150)), speed=100)
    room = Room("test", "A test room.")

    npc.update(0.5, idle, room)
    assert npc.walking
    assert npc.feet_position == (50, 100)

    npc.update(0.75, idle, room)
    assert npc.feet_position == (100, 100)

    npc.update(1.0, idle, room)
    assert npc.feet_position == (100, 150)

    npc.update(1.0, idle, room)
    assert not npc.walking
    assert npc.feet_position == (100, 150)


def test_character_path_can_loop() -> None:
    idle: InputState = InputState(frozenset(), {})
    npc = make_npc((1, 1), ((100, 1), (1, 1)), speed=100, loop=True)
    room = Room("test", "A test room.")

    for _ in range(4):
        npc.update(1.0, idle, room)

    assert npc.feet_position == (1, 1)
    assert npc.path_index == 2


def test_room_updates_its_characters() -> None:
    npc = make_npc((0, 1), ((10, 1),), speed=10)
    room = Room("test", "A test room.", characters=[npc])

    room.update(1.0, InputState(frozenset(), {}))

    assert npc.feet_position == (10, 1)


def test_room_builds_characters_from_room_data() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    npc = CharacterData(id="npc", description="An NPC.", image=Images.MC_IDLE, position=(5, 6))

    room = Room.from_room_data(RoomData("char room", "A room with a character.", characters=(npc,)), overwrite=True)

    assert room.characters[0].id == npc.id
    assert room.characters[0].position == pg.Vector2(5, 6)


def test_character_scale_applies_to_all_frames() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    base_data = CharacterData(id="npc", description="An NPC.", image=Images.MC_IDLE, walk_image=Images.MC_WALK)
    scaled_data = CharacterData(
        id="npc", description="An NPC.", image=Images.MC_IDLE, walk_image=Images.MC_WALK, scale=2
    )
    base = Character.from_character_data(base_data)
    scaled = Character.from_character_data(scaled_data)

    width, height = base.idle_frames[0].get_size()
    assert scaled.idle_frames[0].get_size() == (width * 2, height * 2)
    assert scaled.walk_frames[0].get_size() == (width * 2, height * 2)
    assert len(scaled.walk_frames) == len(base.walk_frames)


def make_walk_to_room_state(*, walk_to_interact: bool) -> tuple[RoomState, Prop]:
    pg.init()
    pg.display.set_mode((1, 1))
    prop_data = PropData(
        id="far_prop",
        description="A far away prop.",
        image=Images.INTERACTABLE_GRAVEYARD_CHAINS,
        position=(100, 100),
        walk_to_interact=walk_to_interact,
    )
    room_state = RoomState(RoomData("walk room", "A room for walking.", props=(prop_data,)))
    return room_state, room_state.room.props[0]


def click(room_state: RoomState, prop: Prop) -> None:
    room_state.handle_event(
        {Action.MOUSE_SELECT},
        pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=prop.rect.center),
    )


def test_prop_data_walk_to_interact_defaults_to_false() -> None:
    _, prop = make_walk_to_room_state(walk_to_interact=False)
    assert not prop.walk_to_interact
    _, prop = make_walk_to_room_state(walk_to_interact=True)
    assert prop.walk_to_interact


def test_prop_without_walk_to_interact_triggers_immediately() -> None:
    room_state, prop = make_walk_to_room_state(walk_to_interact=False)

    click(room_state, prop)

    assert room_state.message_surface is not None
    assert room_state.player.target is None


def test_player_set_appearance_swaps_sprites_and_preserves_runtime_state() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    player = Player.from_character_data(PLAYER)
    player.feet_position = (100, 150)
    player.facing_left = True
    player.walking = True
    player.frame_index = 3

    player.set_appearance(PLAYER_SMALL)

    assert player.sprite.get_size() == Images.MC_IDLE_SMALL.load().get_size()
    assert player.sprite.get_size() != PLAYER.image.load().get_size()
    assert player.normal_sprite is not None
    assert player.normal_sprite.get_size() == Images.MC_IDLE_SMALL_NORMAL.load().get_size()
    assert player.speed == PLAYER_SMALL.speed
    assert player.speed < PLAYER.speed
    assert player.feet_position == (100, 150)
    assert player.facing_left
    assert player.walking
    assert player.frame_index == 3


def test_small_player_walks_slower_than_default() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    right = InputState(frozenset({Action.RIGHT}), {})
    room = Room("test", "A test room.")

    default = Player.from_character_data(PLAYER)
    small = Player.from_character_data(PLAYER_SMALL)
    starting_position = (100, 50)
    default.feet_position = starting_position
    small.feet_position = starting_position
    default.update(1.0, right, room)
    small.update(1.0, right, room)

    assert small.feet_position[0] - starting_position[0] < default.feet_position[0] - starting_position[0]


def test_small_player_moves_diagonally_upward() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    player = Player.from_character_data(PLAYER_SMALL)
    player.feet_position = (240, 180)
    start = player.feet_position
    up_right = InputState(frozenset({Action.UP, Action.RIGHT}), {})
    room = Room("test", "A test room.")

    for _ in range(10):
        player.update(1 / 60, up_right, room)

    assert player.feet_position[0] > start[0]
    assert player.feet_position[1] < start[1]


def test_room_state_applies_player_variant_from_initial_room() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    room = RoomData("small room", "A room with a small player.", player_variant="small")

    room_state = RoomState(room)

    assert room_state.player.idle_frames[0].get_size() == Images.MC_IDLE_SMALL.load().get_size()
    assert room_state.player.walk_frames[0].get_size() == Images.MC_IDLE_SMALL.load().get_size()
    assert room_state.player.speed == PLAYER_SMALL.speed


def test_change_room_switches_player_variant_and_uses_entry_point() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    input_manager = InputManager(Enum)
    renderer = Renderer(input_manager=input_manager, open_gl=False, scale_factor=1, fullscreen=False)
    room_state = RoomState(RoomData("default room", "A room with a default-sized player."))
    room_state.enter(WerewolfTransitionData(), renderer)

    room_state.change_room(
        RoomData("small room", "A room with a small player.", player_variant="small"),
        entry_point=(120, 200),
    )

    assert room_state.room.player_variant == "small"
    assert room_state.player.idle_frames[0].get_size() == Images.MC_IDLE_SMALL.load().get_size()
    assert room_state.player.speed == PLAYER_SMALL.speed
    assert room_state.player.feet_position == (120, 200)

    room_state.change_room(
        RoomData("default room", "A room with a default-sized player."),
        entry_point=(40, 80),
    )

    assert room_state.room.player_variant == "default"
    assert room_state.player.idle_frames[0].get_size() == Images.MC_IDLE.load().get_size()
    assert room_state.player.speed == PLAYER.speed
    assert room_state.player.feet_position == (40, 80)


def test_room_state_preserves_player_between_entries_unless_reset_requested() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    input_manager = InputManager(Enum)
    renderer = Renderer(input_manager=input_manager, open_gl=False, scale_factor=1, fullscreen=False)
    room_state = RoomState(RoomData("default room", "A room with a default-sized player."))
    room_state.enter(WerewolfTransitionData(), renderer)
    room_state.player.feet_position = (150, 120)
    player = room_state.player
    ui = room_state.ui
    room_state.ui.inventory.add_item(props.AMMO)
    room_state.flags.set("test", value=True)

    room_state.enter(WerewolfTransitionData(), renderer)

    assert room_state.player is player
    assert room_state.player.feet_position == (150, 120)
    assert room_state.ui is ui
    assert room_state.flags.get("test")

    room_state.enter(WerewolfTransitionData(reset_player=True), renderer)

    assert room_state.player is not player
    assert room_state.ui is not ui
    assert not room_state.flags.get("test")
    assert [item.id for item in room_state.ui.inventory.inventory] == ["coins", "gun"]


def test_reset_player_resets_rooms_props_and_characters() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    input_manager = InputManager(Enum)
    renderer = Renderer(input_manager=input_manager, open_gl=False, scale_factor=1, fullscreen=False)
    room_data = RoomData(
        id="reset room",
        description="A room to reset.",
        props=(PropData(id="prop", description="A prop.", image=Images.CHAINS_1),),
        characters=(CharacterData(id="npc", description="An NPC.", image=Images.MC_IDLE),),
    )
    other_data = RoomData(
        id="other room",
        description="Another room.",
        props=(PropData(id="other prop", description="Another prop.", image=Images.CHAINS_1),),
    )
    room_state = RoomState(room_data)
    room_state.default_room = room_data
    room_state.enter(WerewolfTransitionData(), renderer)
    old_room = room_state.room
    old_room.props[0].hide()
    old_room.characters[0].hide()
    other_room = Room.from_room_data(other_data)
    other_room.props[0].hide()

    room_state.enter(WerewolfTransitionData(reset_player=True), renderer)

    assert room_state.room is not old_room
    assert room_state.room.props[0].visible
    assert room_state.room.characters[0].visible
    fresh_other_room = Room.from_room_data(other_data)
    assert fresh_other_room is not other_room
    assert fresh_other_room.props[0].visible


def test_reset_player_ignores_stale_dialogue_side_effects() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    input_manager = InputManager(Enum)
    renderer = Renderer(input_manager=input_manager, open_gl=False, scale_factor=1, fullscreen=False)
    room_state = RoomState(RoomData("default room", "A room with a default-sized player."))

    room_state.enter(
        WerewolfTransitionData(
            previous_state=WerewolfState.DIALOGUE,
            reset_player=True,
            dialogue_return_code=DialogueReturnCode.PEDDLER_TRADE,
        ),
        renderer,
    )

    assert [item.id for item in room_state.ui.inventory.inventory] == ["coins", "gun"]


def test_church_cemetary_uses_small_player_variant() -> None:
    assert rooms.CHURCH_CEMETARY.player_variant == "small"


def test_main_light_points_use_direction_vectors() -> None:
    room_definitions = [value for value in vars(rooms).values() if isinstance(value, RoomData)]
    main_lights = [point for room in room_definitions for point in room.points if point.light_index >= 6]

    assert main_lights
    assert all(point.position == (3, 16) for point in main_lights)
    assert all(point.light_directional for point in main_lights)


def test_point_setup_builds_and_passes_light_objects() -> None:
    point = NamedPoint(
        id="lamp",
        description="A lamp.",
        position=(120, 135),
        interactions=(),
        light_index=0,
        light_z_position=0.3,
        light_color=(1.0, 0.5, 0.25),
        light_intensity=0.75,
        light_flicker_intensity=0.2,
        light_radius=0.4,
    )
    main_point = NamedPoint(
        id="main_light",
        description="The main light.",
        position=(3, 16),
        interactions=(),
        light_index=99,
        light_z_position=0.0,
        light_color=(0.5, 0.6, 0.7),
        light_intensity=0.8,
        light_flicker_intensity=0.1,
        light_radius=0.9,
        light_directional=True,
    )

    class RecordingGLRenderer:
        def __init__(self) -> None:
            self.point_lights: dict[int, PointLight] = {}
            self.main_light: MainLight | None = None

        def set_point_light(self, index: int, light: PointLight) -> None:
            self.point_lights[index] = light

        def set_main_light(self, light: MainLight) -> None:
            self.main_light = light

    recorder = RecordingGLRenderer()
    renderer = cast(Renderer, SimpleNamespace(gl_renderer=recorder))
    room = Room(id="lights", description="A room.", points=[point, main_point])

    room.point_setup(renderer)

    point_light = recorder.point_lights[0]
    assert point_light.position == (0.25, 0.5, 0.3)
    assert point_light.radius == 0.4
    assert point_light.color == (1.0, 0.5, 0.25)
    assert point_light.intensity == 0.75
    assert point_light.flicker == 0.2

    main_light = recorder.main_light
    assert isinstance(main_light, MainLight)
    assert main_light.position == pytest.approx((3 / 265**0.5, 16 / 265**0.5, 0.0))
    assert main_light.radius == 1.0
    assert main_light.intensity == 0.8
    assert main_light.directional


def test_directional_light_round_trips_through_room_source() -> None:
    point = NamedPointData(
        id="main_light",
        description="A directional light.",
        position=(3, 16),
        light_index=99,
        light_z_position=0.0,
        light_directional=True,
    )
    room = replace(RoomData(id="directional_light_room", description="A room."), points=(point,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    assert "light_directional=True" in updated


def test_player_variant_round_trips_through_room_source() -> None:
    room = RoomData("small room", "A room with a small player.", player_variant="small")

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    ast.parse(updated)
    assert 'player_variant="small"' in updated
