"""Movement system for characters with collision detection and sliding."""

from typing import TYPE_CHECKING

import pygame as pg

from my_game.constants import SCREEN_SIZE

if TYPE_CHECKING:
    from my_game.werewolf.room.models import Character, Room


class MovementController:
    """Handles collision detection and movement with collision response.

    Provides intelligent movement along walkable regions with:
    - Collision detection against region boundaries
    - Smart collision margins to prevent clipping
    - Component-wise sliding when blocked (move X then Y)
    - Binary search for maximum valid movement distance
    """

    MIN_MOVEMENT_STEP = 0.1

    def __init__(self, character: Character) -> None:
        """Initialize movement controller for a character.

        Args:
            character: The character this controller manages movement for.
        """
        self.character = character

    @property
    def _collision_margin_horizontal(self) -> int:
        """Horizontal collision margin from the character."""
        return self.character.collision_margin_horizontal

    @property
    def _collision_margin_vertical(self) -> int:
        """Vertical collision margin from the character."""
        return self.character.collision_margin_vertical

    @property
    def _feet_vector(self) -> pg.Vector2:
        """Get the character's exact feet position."""
        return self.character._feet_vector

    def get_margin_offsets(self, movement: pg.Vector2 | None) -> list[tuple[int, int]]:
        """Get the margin offsets to check based on movement direction.

        Only checks margins in directions we're actually moving toward.
        If movement is None, checks all margins (backward compatibility).

        Args:
            movement: The movement vector, or None to check all margins.

        Returns:
            List of (offset_x, offset_y) tuples to check.
        """
        offsets = []
        if movement is None or movement.x < 0:
            offsets.append((-self._collision_margin_horizontal, 0))  # Left
        if movement is None or movement.x > 0:
            offsets.append((self._collision_margin_horizontal, 0))  # Right
        if movement is None or movement.y < 0:
            offsets.append((0, -self._collision_margin_vertical))  # Up
        if movement is None or movement.y > 0:
            offsets.append((0, self._collision_margin_vertical))  # Down
        return offsets

    def check_margin_collision(self, rounded_pos: pg.Vector2, offset: tuple[int, int], walkable_regions: list) -> bool:
        """Check if a margin offset causes a collision.

        Returns True if movement is blocked by this margin check.

        Args:
            rounded_pos: The character's rounded feet position.
            offset: The (offset_x, offset_y) margin offset to check.
            walkable_regions: List of walkable region objects.

        Returns:
            True if movement is blocked by geometry at this margin.
        """
        offset_x, offset_y = offset
        offset_point = pg.Vector2(rounded_pos.x + offset_x, rounded_pos.y + offset_y)

        # If offset point is in a walkable region, margin check passes
        if any(region.contains_point(offset_point) for region in walkable_regions):
            return False

        # Offset point is outside walkable area. Check if this is a natural boundary
        # or blocked geometry by checking a point halfway to the margin.
        half_offset_x = (offset_x // 2) if offset_x != 0 else 0
        half_offset_y = (offset_y // 2) if offset_y != 0 else 0

        # If both are zero (margin is 1), use a direction indicator
        if half_offset_x == 0 and half_offset_y == 0:
            half_offset_x = 1 if offset_x > 0 else (-1 if offset_x < 0 else 0)
            half_offset_y = 1 if offset_y > 0 else (-1 if offset_y < 0 else 0)

        half_point = pg.Vector2(rounded_pos.x + half_offset_x, rounded_pos.y + half_offset_y)

        # If walkable area exists partway but not at full margin, we're blocked by geometry
        return any(region.contains_point(half_point) for region in walkable_regions)

    def can_move_to(
        self,
        feet_position: pg.Vector2,
        room: Room,
        *,
        keep_in_bounds: bool,
        apply_margin: bool = True,
        movement: pg.Vector2 | None = None,
    ) -> bool:
        """Check if a position is valid for movement using rounded coordinates.

        Uses rounded feet position to match what's actually rendered on screen.
        Optionally applies inward collision margins to keep the character sprite away from boundaries.
        Only checks margins in the direction of movement (if provided).

        Args:
            feet_position: The proposed feet position to check.
            room: The room to check walkable regions against.
            keep_in_bounds: Whether to enforce boundary checking.
            apply_margin: Whether to apply collision margins.
            movement: Optional movement vector to filter margin checks.

        Returns:
            True if the position is valid for movement.
        """
        if not keep_in_bounds:
            return True

        walkable_regions = [r for r in room.regions if r.walkable_area]
        if not walkable_regions:
            return True

        # Round to match the rendered position
        rounded_pos = pg.Vector2(round(feet_position.x), round(feet_position.y))

        # Center point must be in a walkable region
        if not any(region.contains_point(rounded_pos) for region in walkable_regions):
            return False

        # Check collision margins if applicable
        if apply_margin and (self._collision_margin_horizontal > 0 or self._collision_margin_vertical > 0):
            margin_offsets = self.get_margin_offsets(movement)
            for offset in margin_offsets:
                if self.check_margin_collision(rounded_pos, offset, walkable_regions):
                    return False

        return True

    def find_max_axis_movement(
        self, start_feet: pg.Vector2, axis_movement: float, *, is_horizontal: bool, room: Room
    ) -> float:
        """Binary search for maximum valid movement along one axis.

        Returns the maximum distance that can be moved without leaving walkable regions.

        Args:
            start_feet: Starting feet position.
            axis_movement: Desired movement distance (positive or negative).
            is_horizontal: Whether to move horizontally (True) or vertically (False).
            room: The room to check collisions against.

        Returns:
            The maximum distance that can be moved along the axis.
        """
        if axis_movement == 0:
            return 0.0

        direction = 1.0 if axis_movement > 0 else -1.0
        min_dist = 0.0
        max_dist = abs(axis_movement)

        for _ in range(10):
            mid_dist = (min_dist + max_dist) / 2
            # Create test position and movement vector
            if is_horizontal:
                offset = pg.Vector2(mid_dist * direction, 0)
            else:
                offset = pg.Vector2(0, mid_dist * direction)

            test_point = start_feet + offset

            if self.can_move_to(test_point, room, keep_in_bounds=True, movement=offset):
                min_dist = mid_dist
            else:
                max_dist = mid_dist

            if max_dist - min_dist < self.MIN_MOVEMENT_STEP:
                break

        return min_dist * direction

    def apply_axis_movement(self, movement: float, *, is_horizontal: bool, room: Room) -> pg.Vector2:
        """Apply movement along one axis, returning actual movement applied.

        Args:
            movement: The desired movement distance.
            is_horizontal: Whether to move horizontally (True) or vertically (False).
            room: The room to check collisions against.

        Returns:
            The actual movement applied as a vector.
        """
        dist = self.find_max_axis_movement(self._feet_vector, movement, is_horizontal=is_horizontal, room=room)
        if dist == 0:
            return pg.Vector2()

        applied = pg.Vector2(dist, 0) if is_horizontal else pg.Vector2(0, dist)
        self.character.position += applied
        return applied

    def apply_movement_with_collision(self, movement: pg.Vector2, room: Room, *, keep_in_bounds: bool) -> pg.Vector2:
        """Apply movement with collision detection, sliding along obstacles if blocked.

        Returns the actual movement applied.

        Args:
            movement: The desired movement vector.
            room: The room to check collisions against.
            keep_in_bounds: Whether to enforce boundary checking.

        Returns:
            The actual movement applied to the character.
        """
        if not keep_in_bounds or movement.length_squared() == 0:
            self.character.position += movement
            return movement

        current_feet = self._feet_vector

        # Try the full desired movement first
        test_feet = current_feet + movement
        if self.can_move_to(test_feet, room, keep_in_bounds=keep_in_bounds, movement=movement):
            self.character.position += movement
            return movement

        # Full movement is blocked; try component-wise with binary search
        applied = pg.Vector2()

        # Try X component, then Y component from the new position
        if movement.x != 0:
            applied += self.apply_axis_movement(movement.x, is_horizontal=True, room=room)

        if movement.y != 0:
            applied += self.apply_axis_movement(movement.y, is_horizontal=False, room=room)

        return applied

    def clamp_to_screen_bounds(self) -> None:
        """Clamp character position to stay within screen bounds.

        This is called after movement to ensure slow diagonal movement
        isn't lost to rounding errors.
        """
        feet = self._feet_vector
        feet.x = min(max(feet.x, 0), SCREEN_SIZE[0])
        feet.y = min(max(feet.y, 0), SCREEN_SIZE[1])
        self.character.position.x = feet.x - self.character.rect.width * self.character.feet_horizontal_offset
        self.character.position.y = feet.y - self.character.rect.height * self.character.feet_vertical_offset
