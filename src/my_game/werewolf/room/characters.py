"""The player-controlled character that moves around rooms."""

from dataclasses import replace

from my_game.werewolf.assets import Images
from my_game.werewolf.room.loaders import CharacterData

PLAYER = CharacterData(
    id="player",
    description="The player character.",
    image=Images.MC_IDLE,
    position=(-300, 60),
    walk_image=Images.MC_WALK,
    normal_walk_image=Images.MC_WALK_NORMAL,
    normal_image=Images.MC_IDLE_NORMAL,
    scale=1,
    speed=110.0,
    # Normal player has larger sprite, so needs larger margins
    collision_margin_horizontal=19,
    collision_margin_vertical=7,
)

PLAYER_SMALL = replace(
    PLAYER,
    image=Images.MC_IDLE_SMALL,
    walk_image=Images.MC_WALK_SMALL,
    normal_image=Images.MC_IDLE_SMALL_NORMAL,
    normal_walk_image=Images.MC_WALK_SMALL_NORMAL,
    # The mini player moves at 60% of the normal speed.
    speed=PLAYER.speed * 0.6,
    # Smaller sprite is 50% of normal size, so margins scale by 50%
    collision_margin_horizontal=10,  # 19 * 0.5 ≈ 10
    collision_margin_vertical=4,  # 7 * 0.5 ≈ 4
)

PLAYER_WEREWOLF = replace(
    PLAYER_SMALL,
    image=Images.MC_IDLE_WEREWOLF_SMALL,
    walk_image=Images.MC_WALK_SMALL_WEREWOLF,
    speed=PLAYER_SMALL.speed * 1.5,
)

PLAYER_VARIANTS: dict[str, CharacterData] = {
    "default": PLAYER,
    "small": PLAYER_SMALL,
    "werewolf": PLAYER_WEREWOLF,
}


TEST_CHARACTER = CharacterData(
    description="A test character.",
    image=Images.MC_IDLE,
    position=(80, 60),
    walk_image=Images.MC_WALK,
    scale=1,
    id="test_character",
)
