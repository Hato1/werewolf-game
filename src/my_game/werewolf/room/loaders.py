"""Serialisable room definitions.

Only plain data lives in the files; textures are referenced by their `Images` enum value (the filename).
"""

from dataclasses import dataclass, field
from typing import Literal

from my_game.werewolf.assets import Images, Sounds
from my_game.werewolf.interactions.definitions import InteractionData

Point = tuple[int, int]
Polygon = tuple[Point, ...]
PlayerVariant = Literal["default", "small"]


@dataclass(frozen=True)
class CharacterData:
    """Data representation of a character."""

    id: str
    description: str
    image: Images
    # Normal image for lighting engine.
    normal_image: Images | None = None
    position: Point = (0, 0)
    walk_image: Images | None = None
    normal_walk_image: Images | None = None
    portrait: Images | None = None
    scale: float = 1.0
    size: tuple[int, int] | None = None
    speed: float = 150.0
    draw_order: int = 0
    path: tuple[Point, ...] = ()
    loop: bool = False
    clickable: bool = True
    interactions: tuple[InteractionData, ...] = ()
    # Collision margins to keep character sprite away from region boundaries.
    # Use None to apply character-type defaults.
    collision_margin_horizontal: int | None = None
    collision_margin_vertical: int | None = None
    walk_sound: Sounds | None = None


@dataclass(frozen=True)
class PropData:
    """Data representation of a prop."""

    id: str
    description: str
    image: Images
    # Normal image for lighting engine.
    normal_image: Images | None = None
    position: Point = (0, 0)
    visible: bool = True
    clickable: bool = True
    clickable_area: Polygon | None = None
    scale: float = 1.0
    size: tuple[int, int] | None = None
    parallax: float = 0.0
    draw_order: int = 0
    baseline: int = 0
    walk_to_interact: bool = False
    interactions: tuple[InteractionData, ...] = ()
    # main light mask image for lighting engine
    main_light_image: Images | None = None
    background: bool = False  # For keeping the background during dialogue
    # Feet-space polygon. Characters whose feet are inside the polygon are drawn behind it.
    behind_area: Polygon | None = None


@dataclass(frozen=True)
class RegionData:
    """Data representation of a region."""

    id: str
    description: str
    polygon: Polygon = field(default_factory=tuple)
    draw_order: int = 0
    clickable: bool = True
    interactions: tuple[InteractionData, ...] = ()
    unwalkable_area: bool = False


@dataclass(frozen=True)
class NamedPointData:
    """Data representation of a point."""

    id: str
    description: str
    position: Point
    interactions: tuple[InteractionData, ...] = ()

    # Lighting properties for the point. Set light index to -1 to disable the light.
    light_index: int = -1  # 0-5 are valid
    light_z_position: float = 0.9  # z coordinate of the light. 0 means it's inside of the camera. higher number indicates that it's further away from the camera. supports any number, but you typically want it from 0-1.
    light_color: tuple[float, float, float] = (1.0, 0.7, 0.1)  # color
    light_intensity: float = 1  # color multiplier
    light_flicker_intensity: float = 0.1  # from 0 - 1. higher flickers more strongly
    light_radius: float = 0.5  # radius of the 3d sphere of the light's influence.
    # Treat the main light's position as a direction vector instead of a location.
    light_directional: bool = False


@dataclass(frozen=True)
class RoomData:
    """Data representation of a room."""

    id: str
    description: str
    props: tuple[PropData, ...] = field(default_factory=tuple)
    characters: tuple[CharacterData, ...] = field(default_factory=tuple)
    regions: tuple[RegionData, ...] = field(default_factory=tuple)
    points: tuple[NamedPointData, ...] = field(default_factory=tuple)
    walkable_areas: tuple[Polygon, ...] = field(default_factory=tuple)
    player_variant: PlayerVariant = "default"
    music: Sounds | None = None
    walk_sound: Sounds | None = None
