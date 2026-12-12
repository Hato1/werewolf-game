"""Object representing a room in the game."""

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from functools import cache, partial
from typing import ClassVar, Self

import pygame as pg

from my_game.constants import SCREEN_SIZE
from my_game.core.gl_renderer import MainLight, PointLight
from my_game.core.input_manager import InputState
from my_game.core.logger import get_logger
from my_game.core.renderer import Renderer
from my_game.werewolf.assets import Images, Sounds
from my_game.werewolf.controllers.sound import SoundPlayer
from my_game.werewolf.inputs import Action
from my_game.werewolf.interactions.definitions import InteractionData, WalkDirection
from my_game.werewolf.room.geometry import Point, Polygon, point_in_polygon
from my_game.werewolf.room.loaders import (
    CharacterData,
    NamedPointData,
    PlayerVariant,
    PropData,
    RegionData,
    RoomData,
)
from my_game.werewolf.room.movement import MovementController

logger = get_logger(__name__)


def split_frames(sheet: pg.Surface, frame_width: int) -> list[pg.Surface]:
    """Split a horizontal sprite sheet into frames of the given width."""
    width = sheet.get_width()
    return [
        sheet.subsurface(pg.Rect(x, 0, frame_width, sheet.get_height())).copy() for x in range(0, width, frame_width)
    ]


def scale_image(image: pg.Surface, size: tuple[int, int] | None, scale: float) -> pg.Surface:
    if size is not None:
        return pg.transform.smoothscale(image, size)
    elif scale != 1.0:
        return pg.transform.smoothscale_by(image, scale)
    return image


def load_image(image: Images, size: tuple[int, int] | None, scale: float) -> pg.Surface:
    sprite = image.load()
    return scale_image(sprite, size, scale)


def load_spritesheet(image: Images, size: tuple[int, int] | None, scale: float, frame_width: int) -> list[pg.Surface]:
    sheet = image.load()
    frames = split_frames(sheet, frame_width)
    return [scale_image(frame, size, scale) for frame in frames]


@cache
def get_mask(image: pg.Surface) -> pg.Mask:
    """Return the mask used for pixel-perfect collision detection."""
    return pg.mask.from_surface(image)


def surface_contains_opaque_point(
    surface: pg.Surface,
    rect: pg.Rect,
    point: Point | pg.Vector2,
    *,
    flip_x: bool = False,
) -> bool:
    """Return whether a point lands on a non-transparent pixel of a surface."""
    x, y = (point.x, point.y) if isinstance(point, pg.Vector2) else point
    if not rect.collidepoint(x, y):
        return False

    local_x = round(x - rect.left)
    local_y = round(y - rect.top)
    if flip_x:
        local_x = surface.get_width() - 1 - local_x
    return get_mask(surface).get_at((local_x, local_y)) != 0


@dataclass
class Prop:
    """Props are objects within a room that the player can interact with.

    Attributes:
        description: Prop's description.
        sprite: Pygame surface containing the prop's visual representation.
        position: Top-left coordinate of the prop's sprite.
        visible: Whether the prop is drawn.
        clickable: Whether the prop can be interacted with.
        clickable_area: Optional interactive area within the prop.
        scale: Uniform scale factor applied to the image (ignored when size is set).
        size: Exact pixel size to stretch the image to.
        parallax: Parallax effect factor.
        draw_order: Draw order. Higher values are drawn earlier (further back).
        baseline: Reference point for prop positioning relative to its sprite.
        walk_to_interact: Whether the player walks up to the prop before its interaction triggers.
        id: Stable identifier for interaction references.
        interactions: Interaction rules attached to this prop.
        behind_area: Feet-space polygon whose occupants draw behind this prop's occluding pass.
    """

    id: str
    description: str
    sprite: pg.Surface
    normal_sprite: pg.Surface | None
    main_light_mask_sprite: pg.Surface | None
    position: Point
    visible: bool
    clickable: bool
    clickable_area: Polygon | None
    scale: float
    size: tuple[int, int] | None
    parallax: float
    draw_order: int
    baseline: int
    walk_to_interact: bool = False
    interactions: tuple[InteractionData, ...] = ()
    behind_area: Polygon | None = None

    @classmethod
    def from_prop_data(cls, data: PropData) -> Self:
        sprite = load_image(data.image, data.size, data.scale)
        normal_sprite = load_image(data.normal_image, data.size, data.scale) if data.normal_image else None
        if normal_sprite and sprite.get_size() != normal_sprite.get_size():
            logger.error(
                "Sprite size mismatch.", size=sprite.get_size(), normal_size=normal_sprite.get_size(), sprite=data.id
            )
            raise ValueError("Sprite size does not match normal sprite size (See above log for details).")
        main_light_mask_sprite = (
            load_image(data.main_light_image, data.size, data.scale) if data.main_light_image else None
        )

        prop = cls(
            id=data.id,
            description=data.description,
            sprite=sprite,
            normal_sprite=normal_sprite,
            position=data.position,
            visible=data.visible,
            clickable=data.clickable,
            clickable_area=data.clickable_area,
            scale=data.scale,
            size=data.size,
            parallax=data.parallax,
            draw_order=data.draw_order,
            baseline=data.baseline,
            walk_to_interact=data.walk_to_interact,
            interactions=data.interactions,
            main_light_mask_sprite=main_light_mask_sprite,
            behind_area=data.behind_area,
        )
        return prop

    @property
    def rect(self) -> pg.Rect:
        return self.sprite.get_rect(topleft=self.position)

    def hide(self):
        """Hide the prop from the room."""
        self.visible = False
        self.clickable = False

    def show(self) -> None:
        """Show the prop in the room."""
        self.visible = True
        self.clickable = True

    @property
    def has_foreground(self) -> bool:
        """Whether this prop has a side-dependent occluding pass."""
        return self.behind_area is not None

    def _draw_sprite(
        self,
        renderer: Renderer,
        sprite: pg.Surface,
        normal_sprite: pg.Surface | None,
        main_light_mask_sprite: pg.Surface | None,
    ) -> None:
        """Draw one sprite and its lighting layers at the prop's position."""
        rect = sprite.get_rect(topleft=self.position)
        renderer(sprite, rect)
        if normal_sprite:
            renderer(normal_sprite, rect, to_normal=True)
        if main_light_mask_sprite:
            renderer(main_light_mask_sprite, rect, to_mask=True)
        else:
            mask = pg.mask.from_surface(sprite)
            shadow = mask.to_surface(setcolor=(0, 0, 0, 255), unsetcolor=(0, 0, 0, 0))
            renderer(shadow, rect, to_mask=True)

    def draw(self, renderer: Renderer) -> None:
        """Draw the prop in the room."""
        if not self.visible:
            return
        else:
            self._draw_sprite(renderer, self.sprite, self.normal_sprite, self.main_light_mask_sprite)

    def is_behind_foreground(self, point: Point) -> bool:
        """Return whether a feet point should draw behind this prop's occluding pass."""
        return self.behind_area is not None and point_in_polygon(point, self.behind_area)

    def get_inventory_sprite(self) -> pg.Surface:
        """Return the sprite used for the inventory."""
        # TODO: Implement inventory-specific sprite handling if needed.
        return self.sprite

    def contains_point(self, point: Point) -> bool:
        """Check if the point is within the prop's clickable area."""
        if self.clickable_area:
            return point_in_polygon(point, self.clickable_area)
        return surface_contains_opaque_point(self.sprite, self.rect, point)


@dataclass
class Character:
    """Character represents an animated entity within the room.

    Characters move according to the direction returned by `get_direction`. By default that
    follows a preprogrammed path; subclasses (such as the player) can override it.

    Attributes:
        description: Character's description.
        idle_frames: Animation frames shown while standing still.
        walk_frames: Animation frames shown while moving.
        position: Point at the bottom-centre of the character's feet.
        speed: Movement speed in pixels per second.
        path: Waypoints the character walks through in order.
        loop: Whether to restart the path once the last waypoint is reached.
        facing_left: Whether the sprite is mirrored to face left.
        walking: Whether the character moved during the last update.
        id: Stable identifier for interaction references.
        interactions: Interaction rules attached to this character.
        base_draw_order: Constant to be added to the character's feet Y position to determine draw order.
    """

    SPEED = 200.0
    FRAME_DURATION = 0.1
    DRAW_DEBUG_COLLISION_BOX: ClassVar[bool] = False

    id: str
    description: str
    idle_frames: list[pg.Surface]
    normal_idle_frames: list[pg.Surface] | None
    walk_frames: list[pg.Surface]
    normal_walk_frames: list[pg.Surface] | None
    portrait: pg.Surface | None
    position: pg.Vector2
    base_draw_order: int
    speed: float
    path: tuple[Point, ...]
    loop: bool
    path_index: int = 0
    facing_left: bool = False
    walking: bool = False
    frame_index: int = 0
    frame_time: float = 0.0
    interactions: tuple[InteractionData, ...] = ()
    clickable: bool = True
    visible: bool = True
    # Collision margins to keep character sprite away from region boundaries
    collision_margin_horizontal: int = 8
    collision_margin_vertical: int = 4
    feet_horizontal_offset: float = 0.5
    feet_vertical_offset: float = 0.925
    movement_controller: MovementController = field(init=False, repr=False)

    def __post_init__(self) -> None:
        """Initialize movement controller after dataclass initialization."""
        self.movement_controller = MovementController(self)

    @staticmethod
    def _load_animation_frames(
        data: CharacterData,
    ) -> tuple[list[pg.Surface], list[pg.Surface] | None, list[pg.Surface], list[pg.Surface] | None]:
        """Load and validate a character's idle/walk frames from serialisable data."""
        # Walk sheets are made of frames the same size as the idle frame.
        frame_width = data.image.load().get_width()
        idle = load_spritesheet(data.image, data.size, data.scale, frame_width)
        normal_idle = (
            load_spritesheet(data.normal_image, data.size, data.scale, frame_width) if data.normal_image else None
        )
        walk = load_spritesheet(data.walk_image, data.size, data.scale, frame_width) if data.walk_image else idle
        normal_walk = (
            load_spritesheet(data.normal_walk_image, data.size, data.scale, frame_width)
            if data.normal_walk_image
            else None
        )

        if normal_idle and idle[0].get_size() != normal_idle[0].get_size():
            logger.error(
                "Idle sprite size mismatch.",
                size=idle[0].get_size(),
                normal_size=normal_idle[0].get_size(),
                sprite=data.id,
            )
            raise ValueError("Idle Sprite size does not match normal sprite size (See above log for details).")
        if normal_walk and walk[0].get_size() != normal_walk[0].get_size():
            logger.error(
                "Walk sprite size mismatch.",
                size=walk[0].get_size(),
                normal_size=normal_walk[0].get_size(),
                sprite=data.id,
            )
            raise ValueError("Walk Sprite size does not match normal sprite size (See above log for details).")

        return idle, normal_idle, walk, normal_walk

    @classmethod
    def from_character_data(cls, data: CharacterData) -> Self:
        idle, normal_idle, walk, normal_walk = cls._load_animation_frames(data)
        # Determine collision margins: use explicit values if provided, otherwise use defaults
        h_margin = data.collision_margin_horizontal if data.collision_margin_horizontal is not None else 0
        v_margin = data.collision_margin_vertical if data.collision_margin_vertical is not None else 0

        return cls(
            id=data.id,
            description=data.description,
            idle_frames=idle,
            normal_idle_frames=normal_idle,
            walk_frames=walk,
            normal_walk_frames=normal_walk,
            portrait=data.portrait.load() if data.portrait else None,
            position=pg.Vector2(data.position),
            speed=data.speed,
            path=data.path,
            loop=data.loop,
            interactions=data.interactions,
            clickable=data.clickable,
            base_draw_order=data.draw_order,
            collision_margin_horizontal=h_margin,
            collision_margin_vertical=v_margin,
        )

    def set_appearance(self, data: CharacterData) -> None:
        """Swap this character's variant frames and speed while preserving its current movement."""
        idle, normal_idle, walk, normal_walk = self._load_animation_frames(data)
        feet = self.feet_position

        self.idle_frames = idle
        self.normal_idle_frames = normal_idle
        self.walk_frames = walk
        self.normal_walk_frames = normal_walk
        self.speed = data.speed
        self.description = data.description
        self.portrait = data.portrait.load() if data.portrait else None
        # Update collision margins if explicitly provided in the new variant
        if data.collision_margin_horizontal is not None:
            self.collision_margin_horizontal = data.collision_margin_horizontal
        if data.collision_margin_vertical is not None:
            self.collision_margin_vertical = data.collision_margin_vertical
        self.feet_position = feet

    @property
    def frames(self) -> list[pg.Surface]:
        return self.walk_frames if self.walking else self.idle_frames

    @property
    def position_int(self) -> tuple[int, int]:
        return round(self.position.x), round(self.position.y)

    @property
    def draw_order(self) -> int:
        return self.base_draw_order + self.feet_position[1]

    def normal_frames(self) -> list[pg.Surface] | None:
        if self.walking:
            return self.normal_walk_frames if self.normal_walk_frames else self.normal_idle_frames
        return self.normal_idle_frames

    @property
    def sprite(self) -> pg.Surface:
        sprite = self.frames[self.frame_index % len(self.frames)]
        return pg.transform.flip(sprite, flip_x=True, flip_y=False) if self.facing_left else sprite

    @property
    def normal_sprite(self) -> pg.Surface | None:
        if frames := self.normal_frames():
            sprite = frames[self.frame_index % len(frames)]
            return pg.transform.flip(sprite, flip_x=True, flip_y=False) if self.facing_left else sprite
        return None

    @property
    def left_normal_sprite(self) -> pg.Surface | None:
        if frames := self.normal_frames():
            sprite = frames[self.frame_index % len(frames)]
            return pg.transform.flip(sprite, flip_x=True, flip_y=False) if self.facing_left else sprite
        return None

    @property
    def rect(self) -> pg.Rect:
        return self.sprite.get_rect(topleft=self.position)

    @property
    def _feet_vector(self) -> pg.Vector2:
        """Return the exact, unrounded feet point used for movement and clamping."""
        return pg.Vector2(
            self.position.x + self.rect.width * self.feet_horizontal_offset,
            self.position.y + self.rect.height * self.feet_vertical_offset,
        )

    @property
    def feet_position(self) -> tuple[int, int]:
        feet = self._feet_vector
        return round(feet.x), round(feet.y)

    @feet_position.setter
    def feet_position(self, value: tuple[float, float]) -> None:
        self.position = pg.Vector2(
            value[0] - self.rect.width * self.feet_horizontal_offset,
            value[1] - self.rect.height * self.feet_vertical_offset,
        )

    def hide(self) -> None:
        self.visible = False
        self.clickable = False

    def show(self) -> None:
        self.visible = True
        self.clickable = True

    def get_direction(self, dt: float, input_state: InputState) -> pg.Vector2:
        """Return this frame's movement as a vector of length at most 1 (a fraction of full speed).

        The default behaviour walks along `path`, scaling the final step so the character lands
        exactly on each waypoint.
        """
        if self.path_index >= len(self.path):
            if not (self.loop and self.path):
                return pg.Vector2()
            self.path_index = 0
        delta = pg.Vector2(self.path[self.path_index]) - self.feet_position
        step = self.speed * dt
        if delta.length() <= step:
            self.path_index += 1
            return delta / step if step else pg.Vector2()
        return delta.normalize()

    def _get_margin_offsets(self, movement: pg.Vector2 | None) -> list[tuple[int, int]]:
        """Delegate to movement controller."""
        return self.movement_controller.get_margin_offsets(movement)

    def _check_margin_collision(
        self, rounded_pos: pg.Vector2, offset: tuple[int, int], unwalkable_regions: list
    ) -> bool:
        """Delegate to movement controller."""
        return self.movement_controller.check_margin_collision(rounded_pos, offset, unwalkable_regions)

    def _can_move_to(
        self,
        feet_position: pg.Vector2,
        room: Room,
        *,
        keep_in_bounds: bool,
        apply_margin: bool = True,
        movement: pg.Vector2 | None = None,
    ) -> bool:
        """Delegate to movement controller."""
        return self.movement_controller.can_move_to(
            feet_position, room, keep_in_bounds=keep_in_bounds, apply_margin=apply_margin, movement=movement
        )

    def _find_max_axis_movement(
        self, start_feet: pg.Vector2, axis_movement: float, *, is_horizontal: bool, room: Room
    ) -> float:
        """Delegate to movement controller."""
        return self.movement_controller.find_max_axis_movement(
            start_feet, axis_movement, is_horizontal=is_horizontal, room=room
        )

    def _apply_axis_movement(self, movement: float, *, is_horizontal: bool, room: Room) -> pg.Vector2:
        """Delegate to movement controller."""
        return self.movement_controller.apply_axis_movement(movement, is_horizontal=is_horizontal, room=room)

    def _apply_movement_with_collision(self, movement: pg.Vector2, room: Room, *, keep_in_bounds: bool) -> pg.Vector2:
        """Delegate to movement controller."""
        return self.movement_controller.apply_movement_with_collision(movement, room, keep_in_bounds=keep_in_bounds)

    def update(self, dt: float, input_state: InputState, room: Room, *, keep_in_bounds: bool = True) -> None:
        direction = self.get_direction(dt, input_state)
        was_walking = self.walking
        self.walking = direction.length_squared() > 0
        if self.walking != was_walking:
            self.frame_index = 0
            self.frame_time = 0.0

        if self.walking:
            # restrict player movement to a specific area of the room, when applicable
            movement = direction * self.speed * dt
            self._apply_movement_with_collision(movement, room, keep_in_bounds=keep_in_bounds)

            if direction.x:
                self.facing_left = direction.x < 0
            # Clamp the unrounded feet point so slow diagonal movement is not lost to rounding.
            if keep_in_bounds:
                self.movement_controller.clamp_to_screen_bounds()
                SoundPlayer.play_sound(room.walk_sound)

        self.frame_time += dt
        while self.frame_time >= self.FRAME_DURATION:
            self.frame_time -= self.FRAME_DURATION
            self.frame_index = (self.frame_index + 1) % len(self.frames)

    def get_flipped_normals(self) -> pg.Surface:
        """Flips the character normal data on the x axis. Ideally only ran once during init."""
        assert self.normal_sprite is not None
        inverted_red_sprite = self.normal_sprite.copy()
        for x in range(self.normal_sprite.get_rect().size[0]):
            for y in range(self.normal_sprite.get_rect().size[1]):
                r = inverted_red_sprite.get_at((x, y))
                inverted_red_sprite.set_at((x, y), (255 - r.r, r.g, r.b, r.a))
        return inverted_red_sprite

    def draw(self, renderer: Renderer) -> None:
        """Draw the character in the room."""
        if not self.visible:
            return
        renderer(self.sprite, self.rect)

        if self.normal_sprite:
            if not self.facing_left:
                renderer(self.normal_sprite, self.rect, to_normal=True)
            else:
                renderer(self.get_flipped_normals(), self.rect, to_normal=True)

        # draw a shadow over any main light backgrounds
        mask = pg.mask.from_surface(self.sprite)
        shadow = mask.to_surface(setcolor=(0, 0, 0, 255), unsetcolor=(0, 0, 0, 0))
        renderer(shadow, self.rect, to_mask=True)

        # Draw debug points showing where collision checks happen.
        if self.DRAW_DEBUG_COLLISION_BOX:
            # Create a surface large enough to show all check points
            size = (self.collision_margin_horizontal * 2 + 2, self.collision_margin_vertical * 2 + 2)
            surface = pg.Surface(size, pg.SRCALPHA)
            center = (self.collision_margin_horizontal + 1, self.collision_margin_vertical + 1)

            # Draw center point (always checked)
            pg.draw.circle(surface, pg.Color("white"), (int(center[0]), int(center[1])), 2)

            # Draw margin check points (red)
            # Red dots show the extra margin points checked against unwalkable regions.
            margin_points = [
                (center[0] - self.collision_margin_horizontal, center[1]),  # Left
                (center[0] + self.collision_margin_horizontal, center[1]),  # Right
                (center[0], center[1] - self.collision_margin_vertical),  # Up
                (center[0], center[1] + self.collision_margin_vertical),  # Down
            ]
            for x, y in margin_points:
                pg.draw.circle(surface, pg.Color("red"), (int(x), int(y)), 2)

            rect = surface.get_rect(center=self.feet_position)
            renderer(surface, rect)

    def contains_point(self, point: Point) -> bool:
        """Check if the point lands on a visible pixel of the character."""
        frame = self.frames[self.frame_index % len(self.frames)]
        return surface_contains_opaque_point(frame, self.rect, point, flip_x=self.facing_left)


@dataclass
class Player(Character):
    """A character whose movement is driven by player input.

    The player can also be sent to walk up to a target rect, calling `on_arrive` once within
    `INTERACT_DISTANCE` of it. Directional input cancels the walk unless it is locked.
    """

    # How close (in pixels) the player's feet get to a target before stopping.
    INTERACT_DISTANCE: ClassVar[int] = 20

    target: pg.Rect | None = None
    on_arrive: Callable[[], None] | None = None
    can_cancel_walk: bool = True
    ignore_bounds: bool = False

    def walk_to(
        self,
        target: pg.Rect,
        on_arrive: Callable[[], None],
        *,
        can_cancel_walk: bool = True,
        ignore_bounds: bool = False,
    ) -> None:
        """Walk towards the target rect, then call `on_arrive`."""
        self.target = target
        self.on_arrive = on_arrive
        self.can_cancel_walk = can_cancel_walk
        self.ignore_bounds = ignore_bounds

    def cancel_walk(self) -> None:
        self.target = None
        self.on_arrive = None
        self.can_cancel_walk = True
        self.ignore_bounds = False

    def is_busy(self) -> bool:
        """Return whether the player is currently walking to a target and can't cancel the walk."""
        if self.can_cancel_walk:
            return False
        return self.target is not None

    def offscreen_target(self, direction: WalkDirection) -> pg.Rect:
        """Return a target just beyond the screen edge so the sprite becomes invisible."""
        rect = self.rect
        margin = self.INTERACT_DISTANCE + 1
        feet_x, feet_y = self.feet_position
        point: tuple[float, float]
        if direction is WalkDirection.LEFT:
            point = (-rect.width * self.feet_horizontal_offset - margin, feet_y)
        elif direction is WalkDirection.RIGHT:
            point = (SCREEN_SIZE[0] + rect.width * (1 - self.feet_horizontal_offset) + margin, feet_y)
        elif direction is WalkDirection.UP:
            point = (feet_x, -rect.height * (1 - self.feet_vertical_offset) - margin)
        else:
            point = (feet_x, SCREEN_SIZE[1] + rect.height * self.feet_vertical_offset + margin)
        return pg.Rect(round(point[0]), round(point[1]), 0, 0)

    def vector_to_target(self) -> pg.Vector2:
        """Return the vector from the player's feet to the nearest point on the target."""
        if self.target is None:
            return pg.Vector2()
        nearest = pg.Vector2(
            min(max(self.feet_position[0], self.target.left), self.target.right),
            min(max(self.feet_position[1], self.target.top), self.target.bottom),
        )
        return nearest - self.feet_position

    def get_direction(self, dt: float, input_state: InputState) -> pg.Vector2:
        direction = pg.Vector2(
            (Action.RIGHT in input_state) - (Action.LEFT in input_state),
            (Action.DOWN in input_state) - (Action.UP in input_state),
        )
        if direction:
            if not self.is_busy():
                self.cancel_walk()
                return direction.normalize()
        to_target = self.vector_to_target()
        if self.target is None or to_target.length() <= self.INTERACT_DISTANCE:
            return pg.Vector2()
        return to_target.normalize()

    def _can_move_to(
        self,
        feet_position: pg.Vector2,
        room: Room,
        *,
        keep_in_bounds: bool,
        apply_margin: bool = True,
        movement: pg.Vector2 | None = None,
    ) -> bool:
        """Override to disable margin when walking to a target."""
        # Disable collision margin when player is walking to a specific target
        # This allows reaching targets that are at region edges
        if self.target is not None:
            apply_margin = False
        return super()._can_move_to(
            feet_position, room, keep_in_bounds=keep_in_bounds, apply_margin=apply_margin, movement=movement
        )

    def update(self, dt: float, input_state: InputState, room: Room, *, keep_in_bounds: bool = True) -> None:
        super().update(dt, input_state, room, keep_in_bounds=keep_in_bounds and not self.ignore_bounds)
        if self.target is not None and self.vector_to_target().length() <= self.INTERACT_DISTANCE:
            on_arrive = self.on_arrive
            self.cancel_walk()
            if on_arrive is not None:
                on_arrive()

        if not self.walking:
            SoundPlayer.stop_sound(room.walk_sound)


@dataclass
class Region:
    """Region represents a distinct area within a room that may have specific properties or rules.

    Attributes:
        description: Region's description.
        polygon: List of coordinate tuples defining the region's shape.
        id: Stable identifier for interaction references.
        interactions: Interaction rules attached to this region.
    """

    id: str
    description: str
    polygon: Polygon
    draw_order: int
    clickable: bool
    interactions: tuple[InteractionData, ...]
    unwalkable_area: bool = False

    def enter(self):
        """Called when the player enters the region."""
        pass

    def exit(self):
        """Called when the player exits the region."""
        pass

    def contains_point(self, point: Point | pg.Vector2) -> bool:
        """Check if the given point is within the region's polygon."""
        return point_in_polygon(point, self.polygon)

    @classmethod
    def from_region_data(cls, data: RegionData) -> Self:
        values = asdict(data)
        values["interactions"] = data.interactions
        return cls(**values)


@dataclass(frozen=True)
class NamedPoint:
    """A named location in a room.


    Attributes:
        name: Point's display name.
        description: Point's description.
        position: Coordinates of the point.
        id: Stable identifier for interaction references.
        interactions: Interaction rules attached to this point.
        light_z_position: 0 means inside of the camera, 1 means max depth value of the scene(determined by the normal map's opacity). supports numbers outside that range.
        light_radius: the radius of the 3d sphere used for light calculation. 1 is the height of the window. supports any positive number, negative numbers and 0 will disable lights.
    """

    id: str
    description: str
    position: tuple[int, int]
    interactions: tuple[InteractionData, ...]

    # Lighting properties for the point. Set light index to -1 to disable the light.
    light_index: int
    light_z_position: float
    light_color: tuple[float, float, float]
    light_intensity: float
    light_flicker_intensity: float
    light_radius: float
    light_directional: bool = False

    @classmethod
    def from_point_data(cls, data: NamedPointData) -> Self:
        values = asdict(data)
        values["interactions"] = data.interactions
        return cls(**values)

    def get_normalised_position(self) -> tuple[float, float]:
        """Return the position of the point normalised to the range [0, 1]."""
        # Assuming the room's coordinate system is known and has width and height
        # Replace ROOM_WIDTH and ROOM_HEIGHT with actual values or parameters
        room_size = SCREEN_SIZE
        x, y = self.position
        return (x / room_size[0], y / room_size[1])

    def get_light_position(self) -> tuple[float, float, float]:
        """Return the point's light position in normalized shader coordinates."""
        if self.light_directional:
            direction = pg.Vector2(self.position)
            if direction.length_squared():
                direction.normalize_ip()
            return direction.x, direction.y, self.light_z_position
        return (*self.get_normalised_position(), self.light_z_position)


@dataclass
class Room:
    """Room represents a location in the game that contains props the player can interact with.

    Attributes:
        id: Room's stable identifier.
        description: Room's description.
        props: Objects within the room, including the background.
        characters: Entities within the room that the player can converse with.
        regions: Distinct areas within the room with specific properties or rules.
        points: Specific coordinates within the room of interest.
        walkable_areas: Regions where the player can move freely.
        player_variant: Player sprite variant used in this room.
        music: Background music played while in this room, if any.
    """

    registry: ClassVar[dict[RoomData, Self]] = {}

    id: str
    description: str
    props: list[Prop] = field(default_factory=list)
    characters: list[Character] = field(default_factory=list)
    regions: list[Region] = field(default_factory=list)
    points: list[NamedPoint] = field(default_factory=list)
    walkable_areas: list[Polygon] = field(default_factory=list)
    player_variant: PlayerVariant = "default"
    music: Sounds | None = None
    walk_sound: Sounds = Sounds.SFX_WALK_INDOORS

    @classmethod
    def from_room_data(cls, data: RoomData, *, overwrite=False) -> Self:
        if data in cls.registry and not overwrite:
            return cls.registry[data]
        room = cls(
            id=data.id,
            description=data.description,
            props=[Prop.from_prop_data(prop) for prop in data.props],
            characters=[Character.from_character_data(ch) for ch in data.characters],
            regions=[Region.from_region_data(r) for r in data.regions],
            points=[NamedPoint.from_point_data(p) for p in data.points],
            walkable_areas=list(data.walkable_areas),
            player_variant=data.player_variant,
            music=data.music,
            walk_sound=data.walk_sound,
        )
        cls.registry[data] = room
        return room

    def update(self, dt: float, input_state: InputState) -> None:
        """Advance the room's characters."""
        for character in self.characters:
            character.update(dt, input_state, self)

    @staticmethod
    def _actor_draw_draw_order(actor: Character, props: list[Prop]) -> int:
        """Return an actor's draw order, pulling it behind occluders when appropriate."""
        feet = actor.feet_position
        draw_order = actor.draw_order
        for prop in props:
            if prop.has_foreground and prop.is_behind_foreground(feet):
                draw_order = min(draw_order, prop.draw_order - 1)
        return draw_order

    def draw(
        self, renderer: Renderer, *, extra_actors: tuple[Character, ...] = (), draw_characters: bool = True
    ) -> None:
        """Draw the room and its contents, including any actors passing through it."""
        draw_events: list[tuple[int, int, Callable[[], None]]] = []

        for prop in self.props:
            draw_events.append((prop.draw_order, 0, partial(prop.draw, renderer)))

        if draw_characters:
            for actor in (*self.characters, *extra_actors):
                draw_order = self._actor_draw_draw_order(actor, self.props)
                draw_events.append((draw_order, 1, partial(actor.draw, renderer)))

        # Draw all events in order of their draw order and layer.
        for _draw_order, _layer, draw in sorted(draw_events, key=lambda event: (event[0], event[1])):
            draw()

    def get_clicked(self, point: Point) -> Prop | Character | Region | None:
        """Return the topmost clickable object at the given point."""
        clickable_things: list[Prop | Character | Region] = [*self.props, *self.characters, *self.regions]
        clickable_things = [thing for thing in clickable_things if thing.clickable and getattr(thing, "visible", True)]

        clickable_things.sort(key=lambda obj: obj.draw_order, reverse=True)
        for thing in clickable_things:
            if thing.contains_point(point):
                return thing
        return None

    def on_enter(self, renderer: Renderer) -> None:
        """Hook for when the player enters the room."""
        self.point_setup(renderer)

    def point_setup(self, renderer: Renderer) -> None:
        if renderer.gl_renderer is None:
            return
        light_limit = 6
        for point in self.points:
            light_position = point.get_light_position()
            if 0 <= point.light_index < light_limit:
                renderer.gl_renderer.set_point_light(
                    point.light_index,
                    PointLight(
                        position=light_position,
                        radius=point.light_radius,
                        color=point.light_color,
                        intensity=point.light_intensity,
                        flicker=point.light_flicker_intensity,
                    ),
                )
            elif point.light_index >= light_limit:
                renderer.gl_renderer.set_main_light(
                    MainLight(
                        position=light_position,
                        intensity=point.light_intensity,
                        directional=point.light_directional,
                    )
                )

    def on_exit(self, renderer: Renderer) -> None:
        """Hook for when the player exits the room."""
        # clear light data
        if renderer.gl_renderer is not None:
            renderer.gl_renderer.reset_lit_to_defaults()
        # clear sound data
        self.cleanup_previous_audio()

    def cleanup_previous_audio(self):
        """Stop any lingering audio from the previous room/state."""
        # stop player walk sfx
        SoundPlayer.stop_sound(self.walk_sound)
