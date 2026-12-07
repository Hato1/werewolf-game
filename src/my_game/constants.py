"""Constants for the game placed here for easy access."""

DEBUG = False

DEFAULT_CAPTION = "The Beast of Temerev"
SCREEN_SIZE = 1920 // 4, 1080 // 4
ROOM_SIZE = 480, 209
DEFAULT_MIXER_BUFFER = 512
EMSCRIPTEN_MIXER_BUFFER = 2048

# Main and Options menu values
MENU_FONT_SIZE = 24 // 2
MENU_BUTTON_OFFSET_X = 75 // 2
MENU_BUTTON_SPACING_Y = 50 // 2  # Distance between buttons
MENU_ANTI_ALIAS = True

DIALOGUE_FONT_SIZE = 16
DIALOGUE_ANTI_ALIAS = False
# Current version of game. Moved here to prevent circular import
CURRENT_VERSION = 1
