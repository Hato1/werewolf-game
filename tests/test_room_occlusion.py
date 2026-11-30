from enum import Enum

import pygame as pg

from my_game.core.input_manager import InputManager
from my_game.core.renderer import Renderer
from my_game.werewolf.assets import Images
from my_game.werewolf.room.editor_data import restore_value, update_room_source
from my_game.werewolf.room.loaders import PropData, RoomData
from my_game.werewolf.room.models import Player, Prop, Room


def make_renderer() -> Renderer:
    return Renderer(input_manager=InputManager(Enum), open_gl=False, scale_factor=1, fullscreen=False)


def make_player(feet_position: tuple[int, int], color: pg.Color, *, size: tuple[int, int] = (10, 10)) -> Player:
    sprite = pg.Surface(size, flags=pg.SRCALPHA)
    sprite.fill(color)
    player = Player(
        id="player",
        description="The player.",
        idle_frames=[sprite],
        normal_idle_frames=None,
        walk_frames=[sprite],
        normal_walk_frames=None,
        portrait=None,
        position=pg.Vector2(),
        base_draw_order=0,
        speed=0,
        path=(),
        loop=False,
    )
    player.feet_position = feet_position
    return player


def make_table(behind_area: tuple[tuple[int, int], ...]) -> Prop:
    sprite = pg.Surface((20, 20), flags=pg.SRCALPHA)
    sprite.fill(pg.Color("red"))
    # Transparent gap where an actor behind the table should remain visible.
    sprite.fill(pg.Color(0, 0, 0, 0), pg.Rect(8, 8, 4, 4))
    return Prop(
        id="table",
        description="A table.",
        sprite=sprite,
        normal_sprite=None,
        main_light_mask_sprite=None,
        position=(0, 0),
        visible=True,
        clickable=True,
        clickable_area=None,
        scale=1.0,
        size=None,
        parallax=0.0,
        draw_order=25,
        baseline=0,
        behind_area=behind_area,
    )


def test_player_render_depth_follows_feet_y() -> None:
    higher = make_player((50, 100), pg.Color("green"))
    lower = make_player((50, 400), pg.Color("green"))

    # Lower feet are closer to the camera, so they get the larger draw depth.
    assert lower.draw_order > higher.draw_order


def test_player_behind_table_is_visible_through_foreground_gap() -> None:
    renderer = make_renderer()
    room = Room("test", "A room.", props=[make_table(((0, 0), (12, 0), (12, 20), (0, 20)))])
    player = make_player((10, 10), pg.Color("green"))

    room.draw(renderer, extra_actors=(player,))

    assert renderer.surface.get_at((12, 8)) == pg.Color("red")
    assert renderer.surface.get_at((10, 8)) == pg.Color("green")


def test_player_outside_behind_area_draws_in_front_of_table() -> None:
    renderer = make_renderer()
    room = Room("test", "A room.", props=[make_table(((0, 0), (12, 0), (12, 20), (0, 20)))])
    # A lower feet position gives the player a larger depth, so they draw in front
    # of the table when they are outside its behind_area.
    player = make_player((15, 40), pg.Color("green"), size=(10, 40))

    room.draw(renderer, extra_actors=(player,))

    assert renderer.surface.get_at((12, 8)) == pg.Color("green")


def test_occluder_fields_survive_source_generation() -> None:
    prop = PropData(
        id="table",
        description="A table.",
        image=Images.INN_TABLE,
        position=(107, 131),
        draw_order=25,
        behind_area=((107, 120), (155, 120), (155, 225), (107, 225)),
    )
    room = RoomData(id="inn", description="The inn.", props=(prop,))

    updated = update_room_source("ROOM = None\n", {"ROOM": room})

    assert "behind_area=((107, 120), (155, 120), (155, 225), (107, 225))" in updated


def test_behind_area_form_value_restores() -> None:
    assert restore_value("[[0, 0], [10, 0], [10, 20]]", None, "behind_area") == (
        (0, 0),
        (10, 0),
        (10, 20),
    )


def test_prop_builds_occluder_from_data() -> None:
    pg.init()
    pg.display.set_mode((1, 1))
    data = PropData(
        id="table",
        description="A table.",
        image=Images.INN_TABLE,
        behind_area=((0, 0), (10, 0), (10, 10)),
    )

    prop = Prop.from_prop_data(data)

    assert prop.has_foreground
    assert prop.is_behind_foreground((5, 5))
    assert not prop.is_behind_foreground((80, 5))
