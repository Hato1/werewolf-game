"""Asset catalog for the werewolf game."""

import re
from enum import Enum, EnumMeta, StrEnum, unique
from functools import cache
from importlib.resources import files
from pathlib import Path
from typing import Any, cast

import pygame as pg

from my_game.core.asset_manager import load_font, load_image, load_sound, read_text
from my_game.core.logger import get_logger

logger = get_logger(__name__)

ASSETS_PATH = files(__package__) / "assets"
IMAGES_PATH = ASSETS_PATH / "textures"
SOUNDS_PATH = ASSETS_PATH / "audio"
FONTS_PATH = ASSETS_PATH / "fonts"
DIALOGUE_PATH = ASSETS_PATH / "dialogue"
ROOMS_PATH = ASSETS_PATH / "rooms"
UI_PATH = ASSETS_PATH / "ui"
SHADERS_PATH = ASSETS_PATH / "shaders"


class _ImagesMeta(EnumMeta):
    """Tell static checkers that image members may be added from disk at runtime."""

    def __getattr__(cls, name: str) -> Any:
        raise AttributeError(name)


@unique
class Images(StrEnum, metaclass=_ImagesMeta):
    # Root level
    ARTEMIS_STAINED_GLASS = "artemis_stained_glass.png"
    BG2 = "bg2.png"
    BG3 = "bg3.png"
    CANDLE = "candle.png"
    FOREST_ENTRANCE = "forest_entrance.png"
    INNK_EYES1 = "innk_eyes1.png"
    INNK_MOUTH1 = "innk_mouth1.png"
    MOON_SCREENSHOT = "moon_screenshot.png"
    MOON_SCREENSHOT_TREES = "moon_screenshot_trees.png"
    ROOM_TEST = "room_test.png"
    SHADER_TEST_IMAGE = "shader_test_image.png"
    SHADER_TEST_IMAGE_0 = "shader_test_image_0.png"
    SPLASH_TF_0 = "splash_tf_0.png"
    SPLASH_TF_1 = "splash_tf_1.png"
    SPLASH_TF_END = "splash_tf_end.png"
    UI_TEST_ONLY = "ui_test_only.png"

    GAME_TITLE = "misc/title_black.png"

    # Backgrounds
    BACKGROUND_CLOUDS = "backgrounds/background_clouds.png"
    BACKGROUND_FULLMOON = "backgrounds/background_fullmoon.png"
    BACKGROUND_GEO = "backgrounds/background_geo.png"
    BACKGROUND_NIGHTSKY = "backgrounds/background_nightsky.png"
    BG_GEO2 = "backgrounds/bg_geo2.png"
    BG_GEO3 = "backgrounds/bg_geo3.png"
    BG_GRAVEYARD_1 = "backgrounds/bg_graveyard_1.png"
    BACKGROUNDTEST1 = "backgrounds/backgroundtest1.png"
    BACKGROUNDTEST2 = "backgrounds/backgroundtest2.png"
    BACKGROUNDTEST3 = "backgrounds/backgroundtest3.png"

    # Church - Cemetary
    CHURCH_CEMETARY = "backgrounds/church-cemetary/church_cemetary.png"
    CHURCH_CEMETARY_2 = "backgrounds/church-cemetary/church_cemetary_2.png"

    # Church - Inside
    BACKGROUND_CHURCH = "backgrounds/church-inside/background_church.png"
    BACKGROUND_CHURCH_NORMALS = "backgrounds/church-inside/background_church_normals.png"
    CHURCH = "backgrounds/church-inside/church.png"
    CHURCH_INSIDE_1 = "backgrounds/church-inside/church_inside_1.png"
    CHURCH_INSIDE_2 = "backgrounds/church-inside/church_inside_2.png"

    # Church - Outside
    BACKGROUND_TOWN_CHURCH1 = "backgrounds/church-outside/background_town_church1.png"

    # Inn - Inside
    BACKGROUND1_NORMALS = "backgrounds/inn-inside/background1_normals.png"
    BACKGROUND_INN_LIGHT_MASK = "backgrounds/inn-inside/background_inn-Light Mask.png"
    BACKGROUND_INN = "backgrounds/inn-inside/background_inn.png"
    BACKGROUND_INN_DEPTH_MASK = "backgrounds/inn-inside/background_inn_depth_mask.png"
    BACKGROUND_INN_NN = "backgrounds/inn-inside/background_inn_nn.png"
    BACKGROUND_INN_WEB = "backgrounds/inn-inside/background_inn_web.png"
    BACKGROUND_SHADOW = "backgrounds/inn-inside/background_shadow.png"
    INN = "backgrounds/inn-inside/inn.png"

    # Inn - Outside
    BACKGROUND_TOWN_INN1 = "backgrounds/inn-outside/background_town_inn1.png"

    # Shed
    BACKGROUND_SHED = "backgrounds/shed/background_shed.png"
    CEMETARY_SHED = "backgrounds/shed/cemetary_shed.png"
    DOORSTUCK = "backgrounds/shed/Doorstuck.png"

    # Town - Center
    BACKGROUND_TOWN_CENTER = "backgrounds/town-center/background_town_center.png"

    # Town - Entrance
    BACKGROUND_TOWN_ENTRANCE_COPY = "backgrounds/town-entrance/background_town_entrance (copy).png"
    BACKGROUND_TOWN_ENTRANCE = "backgrounds/town-entrance/background_town_entrance.png"
    BACKGROUND_TOWN_ENTRANCE2_COPY = "backgrounds/town-entrance/background_town_entrance2 (copy).png"
    BACKGROUND_TOWN_ENTRANCE2 = "backgrounds/town-entrance/background_town_entrance2.png"

    # Town - Hall
    BACKGROUND_HALL = "backgrounds/town-hall/background_hall.png"
    BACKGROUND_TOWN_HALL_1 = "backgrounds/town-hall/background_town_hall_1.png"
    BACKGROUND_TOWN_HALL_2 = "backgrounds/town-hall/background_town_hall_2.png"
    BG_HALL_NORMAL = "backgrounds/town-hall/bg_hall_normal.png"

    # Main menu
    PLAQUE1 = "backgrounds/main_menu/plaque1.png"
    PLAQUE2 = "backgrounds/main_menu/plaque2.png"
    PLAQUE_CREDITS = "backgrounds/main_menu/plaque_credits.png"
    PLAQUE_EXIT = "backgrounds/main_menu/plaque_exit.png"
    PLAQUE_LOAD = "backgrounds/main_menu/plaque_load.png"
    PLAQUE_OPTIONS = "backgrounds/main_menu/plaque_options.png"
    PLAQUE_START = "backgrounds/main_menu/plaque_start.png"
    TITLE_SCREEN = "backgrounds/main_menu/title_screen.png"
    TITLE_TEMEREV = "backgrounds/main_menu/title_temerev.png"
    TITLE_TREE = "backgrounds/main_menu/title_tree.png"

    # Background normals
    BGS_NORMALS_BACKGROUND1_NORMALS = "backgrounds/bgs_normals/background1_normals.png"
    BGS_NORMALS_BACKGROUND_INN_DEPTH_MASK = "backgrounds/bgs_normals/background_inn_depth_mask.png"
    BGS_NORMALS_BACKGROUND_INN_NN = "backgrounds/bgs_normals/background_inn_nn.png"
    BG_TOWN_CHURCH1_NORMAL = "backgrounds/bgs_normals/bg_town_church1-Normal.png"
    BG_TOWN_ENTRANCE_NORMAL = "backgrounds/bgs_normals/bg_town_entrance-Normal.png"
    BG_TOWN_ENTRANCE2_NORMAL = "backgrounds/bgs_normals/bg_town_entrance2-Normal.png"
    BG_TOWN_HALL_1_NORMAL = "backgrounds/bgs_normals/bg_town_hall_1-Normal.png"
    BG_TOWN_HALL_2_NORMAL = "backgrounds/bgs_normals/bg_town_hall_2-Normal.png"
    BG_TOWN_INN1_NORMAL = "backgrounds/bgs_normals/bg_town_inn1-Normal.png"
    CEMETARY_SHED_NORMAL = "backgrounds/bgs_normals/cemetary_shed-Normal.png"
    CHURCH_CEMETARY_NORMAL = "backgrounds/bgs_normals/church_cemetary-Normal.png"
    CHURCH_INSIDE_1_NORMAL = "backgrounds/bgs_normals/church_inside_1-Normal.png"
    CHURCH_INSIDE_2_NORMAL = "backgrounds/bgs_normals/church_inside_2-Normal.png"
    WOODS_1_NORMAL = "backgrounds/bgs_normals/woods_1-Normal.png"

    # background emissives
    CHURCH_INSIDE_1_EMISSION = "backgrounds/church-inside/church_inside_1_emission.png"
    CHURCH_INSIDE_2_EMISSION = "backgrounds/church-inside/church_inside_2_emission.png"

    # Woods
    WOODS = "backgrounds/woods/woods.png"
    WOODS_1 = "backgrounds/woods/woods_1.png"

    # Characters
    CHAR_ELDER_LIGHT_MASK = "characters/char_elder-Light Mask.png"
    CHAR_ELDER = "characters/char_elder.png"
    CHAR_ELDER_NORMAL = "characters/char_elder_Normal.png"
    CHAR_GRNDK_LIGHT_MASK = "characters/char_grndk-Light Mask.png"
    CHAR_GRNDK_NORMAL = "characters/char_grndk-Normal.png"
    CHAR_GRNDK_SMALL = "characters/char_grndk_small.png"
    CHAR_GRNDK = "characters/char_grndk.png"
    CHAR_INNK_LIGHT_MASK = "characters/char_innk-Light Mask.png"
    CHAR_INNK = "characters/char_innk.png"
    CHAR_INNK_NN = "characters/char_innk_nn.png"
    CHAR_INNK_WEB = "characters/char_innk_web.png"
    CHAR_MERCHANT = "characters/char_merchant.png"
    CHAR_NUN_LIGHT_MASK = "characters/char_nun-Light Mask.png"
    CHAR_NUN_NORMAL = "characters/char_nun-Normal.png"
    CHAR_NUN = "characters/char_nun.png"
    MC_IDLE = "characters/mc_idle.png"
    MC_IDLE_NORMAL = "characters/mc_idle-Normal.png"
    MC_IDLE_SMALL = "characters/mc_idle_small.png"
    MC_IDLE_SMALL_NORMAL = "characters/mc_idle_small-Normal.png"
    MC_IDLE_WEREWOLF = "characters/mc_idle_werewolf.png"
    MC_IDLE_WEREWOLF_SMALL = "characters/mc_idle_werewolf_small.png"
    MC_WALK_NORMAL = "characters/mc_walk-Normal.png"
    MC_WALK = "characters/mc_walk.png"
    MC_WALK_SMALL = "characters/mc_walk_small.png"
    MC_WALK_SMALL_NORMAL = "characters/mc_walk_small-Normal.png"
    MC_WALK_SMALL_WEREWOLF = "characters/mc_walk_small_werewolf.png"
    MC_WALK_WEREWOLF = "characters/mc_walk_werewolf.png"

    # Miscellaneous
    JAM_SPLASH = "misc/jam_splash.png"
    TEMEREV_ICON = "misc/temerev_icon.png"
    TITLE_WHITE = "misc/title_white.png"
    STUDIO_LIGHT = "misc/studio-light.png"
    STUDIO = "misc/studio.png"

    # Portraits
    ELDER_FACE1 = "portraits/elder_face1.png"
    GRNDK_FACE1 = "portraits/grndk_face1.png"
    INNK_FACE1 = "portraits/innk_face1.png"
    MC_FACE1 = "portraits/mc_face1.png"
    MC_FACE2 = "portraits/mc_face2.png"
    MERCHANT_FACE1 = "portraits/merchant_face1.png"
    NUN_FACE1 = "portraits/nun_face1.png"
    PLAYER_PORTRAIT_WOLF = "portraits/player_portrait_wolf.png"

    # Props
    AMMO_1 = "props/ammo_1.png"
    AMMO_2 = "props/ammo_2.png"
    BOOTS_1 = "props/boots_1.png"
    BOX_COINS = "props/box_coins.png"
    BRANCHES1 = "props/branches1.png"
    CANDLE_WALL = "props/candle_wall.png"
    CHAINS_1 = "props/chains_1.png"
    COIN_POUCH = "props/coin_pouch.png"
    CHEST_1 = "props/chest_1.png"
    CHURCH_BENCHES_1 = "props/church_benches_1.png"
    CHURCH_BENCHES_2 = "props/church_benches_2.png"
    CLOTHES_BASKET_1 = "props/clothes_basket_1.png"
    CLOTHES_BASKET_EMPTY = "props/clothes_basket_empty.png"
    CLOTHES_BASKET_FULL = "props/clothes_basket_full.png"
    DOOR_HANDLE1 = "props/door_handle1.png"
    DOOR_HANDLE2 = "props/door_handle2.png"
    DOOR_HANDLE3 = "props/door_handle3.png"
    DRAG_MARKS = "props/drag_marks.png"
    DRESSER_1 = "props/dresser_1.png"
    FLINTLOCK_1 = "props/flintlock_1.png"
    INN_LAMP = "props/inn_lamp.png"
    INN_TABLE = "props/inn_table.png"
    INN_TABLE_NORMALS = "props/inn_table_normals.png"
    INTERACTABLE_CHURCH_CLOTHES_BASKET = "props/interactable_church_clothes_basket.png"
    INTERACTABLE_GRAVEYARD_CHAINS = "props/interactable_graveyard_chains.png"
    INTERACTABLE_SHED_CHEST = "props/interactable_shed_chest.png"
    INTERACTABLE_SHED_HOOK = "props/interactable_shed_hook.png"
    INTERACTABLE_SHED_HOOK_HL = "props/interactable_shed_hook_HL.png"
    INTERACTABLE_SHED_HOOK_NN = "props/interactable_shed_hook_nn.png"
    INTERACTABLE_SHED_RAGS = "props/interactable_shed_rags.png"
    LAMP_POST = "props/lamp_post.png"
    LANTERN_1 = "props/lantern_1.png"
    LANTERN_2 = "props/lantern_2.png"
    MERCHANT_STALL1 = "props/merchant_stall1.png"
    OIL_JUG1 = "props/oil_jug1.png"
    PIE_TIN1 = "props/pie_tin1.png"
    PIE_TIN2 = "props/pie_tin2.png"
    RAGS_1 = "props/rags_1.png"
    SIGN1 = "props/sign1.png"
    SIGN2 = "props/sign2.png"
    SMALL_TREES = "props/small_trees.png"
    SUPPLIES1 = "props/supplies1.png"
    TANKARD_1 = "props/tankard_1.png"
    TANKARD_2 = "props/tankard_2.png"
    TAX_COLLECTOR_CORPSE = "props/tax_collector_corpse.png"
    TREE_LARGE_0 = "props/tree_large_0.png"
    TREE_LARGE_1 = "props/tree_large_1.png"
    TREE_LARGE_2 = "props/tree_large_2.png"
    TREE_TOPS_TILE = "props/tree_tops_tile.png"

    # Props - normals
    AMMO_2_NORMAL = "props/props_normals/ammo_2-Normal.png"
    BOOTS_1_NORMAL = "props/props_normals/boots_1-Normal.png"
    BOX_COINS_NORMAL = "props/props_normals/box_coins-Normal.png"
    BRANCHES1_NORMAL = "props/props_normals/branches1-Normal.png"
    CANDLE_WALL_NORMAL = "props/candle_wall_Normal.png"
    CHAINS_1_NORMAL = "props/props_normals/chains_1-Normal.png"
    CHEST_1_NORMAL = "props/props_normals/chest_1-Normal.png"
    CLOTHES_BASKET_FULL_NORMAL = "props/props_normals/clothes_basket_full-Normal.png"
    DRAG_MARKS_NORMAL = "props/props_normals/drag_marks-Normal.png"
    DRESSER_1_NORMAL = "props/props_normals/dresser_1-Normal.png"
    INN_LAMP_NORMAL = "props/props_normals/inn_lamp-Normal.png"
    INN_TABLE_NORMAL = "props/props_normals/inn_table-Normal.png"
    LAMP_POST_NORMALS = "props/lamp_post_Normals.png"
    PROPS_NORMALS_INN_TABLE_NORMALS = "props/props_normals/inn_table_normals.png"
    PROPS_NORMALS_INTERACTABLE_SHED_HOOK_NN = "props/props_normals/interactable_shed_hook_nn.png"
    RAGS_1_NORMAL = "props/props_normals/rags_1-Normal.png"
    SIGN1_NORMAL = "props/props_normals/sign1-Normal.png"
    SIGN2_NORMAL = "props/props_normals/sign2-Normal.png"
    TANKARD_2_NORMAL = "props/props_normals/tankard_2-Normal.png"

    # Sequences - Ending
    ENDING_IMAGE_0 = "sequences/ending/image_0.png"
    ENDING_IMAGE_0_SFW = "sequences/ending/image_0_sfw.png"

    # Sequences - Transformation
    SEQUENCE_HEUG_TO_WEREWOLF_0 = "sequences/heug_to_werewolf/image_0.png"
    SEQUENCE_HEUG_TO_WEREWOLF_1 = "sequences/heug_to_werewolf/image_1.png"
    SEQUENCE_HEUG_TO_WEREWOLF_2 = "sequences/heug_to_werewolf/image_2.png"
    SEQUENCE_HEUG_TO_WEREWOLF_3 = "sequences/heug_to_werewolf/image_3.png"
    SEQUENCE_HEUG_TO_WEREWOLF_4 = "sequences/heug_to_werewolf/image_4.png"
    SEQUENCE_HEUG_TO_WEREWOLF_5 = "sequences/heug_to_werewolf/image_5.png"
    SEQUENCE_HEUG_TO_WEREWOLF_6 = "sequences/heug_to_werewolf/image_6.png"
    SEQUENCE_HEUG_TO_WEREWOLF_7 = "sequences/heug_to_werewolf/image_7.png"
    SEQUENCE_HEUG_TO_WEREWOLF_5_SFW = "sequences/heug_to_werewolf/image_5_sfw.png"
    SEQUENCE_HEUG_TO_WEREWOLF_7_SFW = "sequences/heug_to_werewolf/image_7_sfw.png"

    # Interfaces
    ARROW_UP = "arrow_up.png"
    ARROW_DOWN = "arrow_down.png"
    ARROW_UP_PRESSED = "arrow_up_pressed.png"
    ARROW_DOWN_PRESSED = "arrow_down_pressed.png"

    @cache
    def load(self) -> pg.Surface:
        from my_game.werewolf.settings import Settings

        if not Settings.from_persistent_storage().nudity:
            variant = SFW_IMAGE_VARIANTS.get(self)
            if variant is not None:
                return variant.load()
        return load_image(IMAGES_PATH / self.value)

    def get_path(self) -> str:
        return str(IMAGES_PATH / self.value)

    @cache
    def load_custom(self, file_name) -> pg.Surface:
        logger.error(f"Debug image loader called with file_name: {file_name}")
        return load_image(IMAGES_PATH / file_name)


SFW_IMAGE_VARIANTS: dict[Images, Images] = {
    Images.ENDING_IMAGE_0: Images.ENDING_IMAGE_0_SFW,
    Images.SEQUENCE_HEUG_TO_WEREWOLF_5: Images.SEQUENCE_HEUG_TO_WEREWOLF_5_SFW,
    Images.SEQUENCE_HEUG_TO_WEREWOLF_7: Images.SEQUENCE_HEUG_TO_WEREWOLF_7_SFW,
}

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


def _identifier(text: str) -> str:
    """Convert a filename fragment into a safe enum member fragment."""
    cleaned = re.sub(r"[^0-9A-Za-z]+", "_", text).strip("_").upper()
    if not cleaned:
        return "IMAGE"
    if cleaned[0].isdigit():
        return f"IMAGE_{cleaned}"
    return cleaned


def _member_name(path: Path, used_names: set[str]) -> str:
    """Choose a unique, readable enum member name for an image path."""
    stem = _identifier(path.stem)
    prefix = ""
    candidates = [stem]
    for part in reversed(path.parent.parts):
        prefix = f"{_identifier(part)}_{prefix}" if prefix else _identifier(part)
        candidates.append(f"{prefix}_{stem}")
    for candidate in candidates:
        if candidate not in used_names:
            return candidate

    base = candidates[-1]
    suffix = 1
    while f"{base}_{suffix}" in used_names:
        suffix += 1
    return f"{base}_{suffix}"


def populate_images_enum(
    root: Path | None = None,
    *,
    image_enum: type[StrEnum] = Images,
) -> tuple[str, ...]:
    """Register image files that are not already members of an image enum."""
    directory = root if root is not None else Path(str(IMAGES_PATH))
    if not directory.is_dir():
        logger.warning("Image directory does not exist: %s", directory)
        return ()

    enum_type = cast(Any, image_enum)
    known_values = {member.value for member in image_enum}
    used_names = set(enum_type._member_map_)
    added: list[str] = []

    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        value = path.relative_to(directory).as_posix()
        if value in known_values:
            continue

        name = _member_name(path.relative_to(directory), used_names)
        member = cast(Any, str.__new__(image_enum, value))
        member._name_ = name  # pylint: disable=attribute-defined-outside-init
        member._value_ = value
        setattr(image_enum, name, member)
        enum_type._member_map_[name] = member
        enum_type._value2member_map_[value] = member
        enum_type._member_names_.append(name)

        known_values.add(value)
        used_names.add(name)
        added.append(name)

    if added:
        logger.error("Registered %d missing image(s): %s", len(added), ", ".join(added))
    return tuple(added)


@unique
class Sounds(Enum):
    BEAST_DIALOGUE = "dialogue/beast dialogue.ogg"
    GROUNDSKEEPER_DIALOGUE = "dialogue/groundskeeper dialogue.ogg"
    HEUG_DIALOGUE = "dialogue/heug dialogue.ogg"
    INNKEEPER_DIALOGUE = "dialogue/innkeeper dialogue.ogg"
    MAYOR_DIALOGUE = "dialogue/mayor dialogue.ogg"
    MERCHANT_DIALOGUE = "dialogue/merchant dialogue.ogg"
    NUN_DIALOGUE = "dialogue/nun dialogue.ogg"

    AMBIENT_CHURCH_BELL = "ambient/ambient church bell.ogg"
    AMBIENT_HOW = "ambient/ambient how.ogg"
    AMBIENT_OWL = "ambient/ambient owl.ogg"
    AMBIENT_RAVEN = "ambient/ambient raven.ogg"
    AMBIENT_STICK_SNAP = "ambient/ambient stick snap.ogg"
    AMBIENT_WIND = "ambient/ambient wind.ogg"
    AMBIENT_WIND_FOREST = "ambient/ambient wind forest.ogg"
    AMBIENT_WIND_TAVERN = "ambient/ambient wind tavern.ogg"
    AMBIENT_WIND_TOWN_CENTER = "ambient/ambient wind town center.ogg"
    AMBIENT_WOODPECKER = "ambient/ambient woodpecker.ogg"

    MUSIC_CHURCH = "music/church.ogg"
    MUSIC_INTRO = "music/intro.ogg"
    MUSIC_MAIN_MENU = "music/main menu.ogg"
    MUSIC_MINIGAME = "music/minigame.ogg"
    MUSIC_OUTRO = "music/outro.ogg"
    MUSIC_TAVERN = "music/tavern.ogg"
    MUSIC_TOWN_HALL_POST = "music/town hall post-reveal.ogg"
    MUSIC_TOWN_HALL_PRE = "music/town hall.ogg"
    MUSIC_TRANSFORMATION = "music/transformation.ogg"

    SFX_DOOR_CLOSE = "sfx/door close.ogg"
    SFX_DOOR_OPEN = "sfx/door open.ogg"
    SFX_EQUIP_ITEM_1 = "sfx/equip item 1.ogg"
    SFX_EQUIP_ITEM_2 = "sfx/equip item 2.ogg"
    SFX_EQUIP_ITEM_3 = "sfx/equip item 3.ogg"
    SFX_HEUG_HOWL = "sfx/heug howl.ogg"
    SFX_SELECT_ITEM_1 = "sfx/select item 1.ogg"
    SFX_SELECT_ITEM_2 = "sfx/select item 2.ogg"
    SFX_SELECT_ITEM_3 = "sfx/select item 3.ogg"
    SFX_START_END_RIFF = "sfx/start_end game riff.ogg"
    SFX_WALK_CONCRETE = "sfx/walking concrete.ogg"
    SFX_WALK_GRASS = "sfx/walking grass.ogg"
    SFX_WALK_INDOORS = "sfx/walking indoors.ogg"
    SFX_THWACK = "sfx/thwack and tumble.ogg"

    @cache
    def load(self) -> pg.Sound:
        return load_sound(SOUNDS_PATH / self.value)


@unique
class Fonts(Enum):
    # This monospace font looks best in lowercase at pt size multiples of 6.
    PICO8 = "pico-8.ttf"
    m5x7 = "m5x7.ttf"
    BITMGOTHIC = "bitmgothic.ttf"
    MICROBOY = "microboy.ttf"
    STYLISHBOY = "stylishboy.ttf"

    @cache
    def load(self, size: int = 20) -> pg.Font:
        return load_font(FONTS_PATH / self.value, size)


@unique
class DialogueFile(Enum):
    # Is this a sane way to handle storing/retrieving passages of text?
    GROUNDSKEEPER = "groundskeeper.yarn"
    INNKEEPER = "innkeeper.yarn"
    PEDDLER = "peddler.yarn"
    MAYOR = "mayor.yarn"
    NUN = "nun.yarn"
    PROLOGUE = "prologue.yarn"

    @cache
    def load(self) -> str:
        """Return the text."""
        return read_text(DIALOGUE_PATH / self.value)


@unique
class Shaders(Enum):
    """GLSL shader files to use with OpenGL."""

    UNLIT_FRAG = "unlit_fragment.shader"
    OUTLINE_FRAG = "outline_fragment.shader"
    LIT_FRAG = "lit_fragment.shader"
    POINT_LIGHTS_FRAG = "point_light_fragment.shader"

    STANDARD_VERT = "standard_vertex.shader"
    OUTLINE_VERT = "outline_vertex.shader"

    @cache
    def load(self) -> str:
        """Return the text."""
        return read_text(SHADERS_PATH / self.value)


@unique
class UIElements(Enum):
    UI_THEME = "ui_theme.json"

    @cache
    def load(self) -> pg.Surface:
        return load_image(UI_PATH / self.value)


# Populate before room modules import so saved definitions can reference new images.
populate_images_enum()
