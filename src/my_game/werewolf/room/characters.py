"""The player-controlled character that moves around rooms."""

from my_game.werewolf.assets import Images
from my_game.werewolf.room.loaders import CharacterData

PLAYER = CharacterData(
    description="The player character.",
    image=Images.MC_IDLE,
    position=(240, 75),
    walk_image=Images.MC_WALK,
    normal_walk_image=Images.MC_WALK_NORMAL,
    normal_image=Images.MC_IDLE_NORMAL,
    scale=1,
    id="player",
)


TEST_CHARACTER = CharacterData(
    description="A test character.",
    image=Images.MC_IDLE,
    position=(80, 60),
    walk_image=Images.MC_WALK,
    scale=1,
    id="test_character",
)
