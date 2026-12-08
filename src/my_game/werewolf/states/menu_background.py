"""Shared animated night-sky background for menu-style states."""

import pygame as pg

from my_game.constants import SCREEN_SIZE
from my_game.core.renderer import Renderer
from my_game.werewolf.assets import Images


def _extend_surface_edges(surface: pg.Surface, margin_x: int, margin_y: int | None = None) -> pg.Surface:
    """Add a margin by repeating edge pixels, keeping the original artwork unscaled."""
    if margin_y is None:
        margin_y = margin_x
    width, height = surface.get_size()
    extended = pg.Surface((width + 2 * margin_x, height + 2 * margin_y), pg.SRCALPHA)
    extended.blit(surface, (margin_x, margin_y))

    if margin_x:
        left = pg.transform.scale(surface.subsurface((0, 0, 1, height)), (margin_x, height))
        right = pg.transform.scale(surface.subsurface((width - 1, 0, 1, height)), (margin_x, height))
        extended.blit(left, (0, margin_y))
        extended.blit(right, (margin_x + width, margin_y))

    if margin_y:
        top = pg.transform.scale(surface.subsurface((0, 0, width, 1)), (width, margin_y))
        bottom = pg.transform.scale(surface.subsurface((0, height - 1, width, 1)), (width, margin_y))
        extended.blit(top, (margin_x, 0))
        extended.blit(bottom, (margin_x, margin_y + height))

    if margin_x and margin_y:
        corners = (
            ((0, 0), (0, 0)),
            ((width - 1, 0), (margin_x + width, 0)),
            ((0, height - 1), (0, margin_y + height)),
            ((width - 1, height - 1), (margin_x + width, margin_y + height)),
        )
        for source_pos, target_pos in corners:
            corner = pg.transform.scale(surface.subsurface((*source_pos, 1, 1)), (margin_x, margin_y))
            extended.blit(corner, target_pos)

    return extended


def _shadow_for(surface: pg.Surface) -> pg.Surface:
    """Return the black emission-mask silhouette for a background layer."""
    return pg.mask.from_surface(surface).to_surface(setcolor=(0, 0, 0, 255), unsetcolor=(0, 0, 0, 0))


class ParallaxBackground:
    """Cursor-reactive night sky shared by the main menu, credits, and options."""

    CLOUD_SPEED = 5
    PARALLAX_RESPONSE = 6.0
    CLOUD_PARALLAX = 8.0
    MOON_DEPTH = 4.0
    # (image, maximum offset in pixels when the cursor is at a screen edge)
    PARALLAX_LAYERS_BEFORE_CLOUDS: tuple[tuple[Images, float], ...] = (
        (Images.BACKGROUND_NIGHTSKY, 2.0),
        (Images.BACKGROUND_FULLMOON, 4.0),
    )
    PARALLAX_LAYERS_AFTER_CLOUDS: tuple[tuple[Images, float], ...] = (
        (Images.BG_GEO2, 10.0),
        (Images.BG_GEO3, 14.0),
        (Images.TITLE_TEMEREV, 14.0),
        (Images.TITLE_TREE, 28.0),
    )
    PARALLAX_LAYERS = PARALLAX_LAYERS_BEFORE_CLOUDS + PARALLAX_LAYERS_AFTER_CLOUDS

    def __init__(self) -> None:
        self.mouse_pos = (SCREEN_SIZE[0] / 2, SCREEN_SIZE[1] / 2)
        self.parallax = pg.Vector2()
        self.parallax_target = pg.Vector2()
        self.total_dt = 0.0

        # Extend full-screen layers so shifting them never exposes the screen edges.
        margin = round(max(depth for _, depth in self.PARALLAX_LAYERS) + 2)
        self.parallax_surfaces = {
            image: _extend_surface_edges(image.load(), margin) for image, _ in self.PARALLAX_LAYERS
        }

        # Clouds tile horizontally, so only their vertical edges need extending.
        self.clouds = _extend_surface_edges(Images.BACKGROUND_CLOUDS.load(), 0, margin_y=margin)
        self.cloud_margin = margin
        self.clouds_rect = self.clouds.get_rect(topleft=(0, -margin))
        self._cloud_shadow = _shadow_for(self.clouds)
        self._layer_shadows = {
            image: _shadow_for(self.parallax_surfaces[image]) for image, _ in self.PARALLAX_LAYERS_AFTER_CLOUDS
        }
        self.reset()

    def reset(self, mouse_pos: tuple[float, float] | None = None) -> None:
        """Restore the initial scroll state and align parallax with the cursor."""
        self.total_dt = 0.0
        self.clouds_rect.topleft = (0, -self.cloud_margin)

        if mouse_pos is None:
            mouse_pos = (SCREEN_SIZE[0] / 2, SCREEN_SIZE[1] / 2)
        self.set_mouse_position(mouse_pos)
        # Start at the target instead of easing in from the centre when a menu opens.
        self.parallax.update(self.parallax_target)

    def set_mouse_position(self, mouse_pos: tuple[float, float]) -> None:
        """Convert a screen position into a normalized parallax target."""
        self.mouse_pos = mouse_pos
        center_x, center_y = SCREEN_SIZE[0] / 2, SCREEN_SIZE[1] / 2
        self.parallax_target.update(
            max(-1.0, min(1.0, (center_x - mouse_pos[0]) / center_x)),
            max(-1.0, min(1.0, (center_y - mouse_pos[1]) / center_y)),
        )

    def update(self, dt: float) -> None:
        """Advance the cloud scroll and ease the parallax toward the cursor."""
        self.total_dt += dt

        blend = min(1.0, dt * self.PARALLAX_RESPONSE)
        self.parallax += (self.parallax_target - self.parallax) * blend

        scroll = (-self.total_dt * self.CLOUD_SPEED + self.parallax.x * self.CLOUD_PARALLAX) % self.clouds.get_width()
        self.clouds_rect.x = round(scroll)
        self.clouds_rect.y = round(self.parallax.y * self.CLOUD_PARALLAX - self.cloud_margin)

    def _parallax_rect(self, surface: pg.Surface, depth: float) -> pg.Rect:
        center = (
            SCREEN_SIZE[0] / 2 + self.parallax.x * depth,
            SCREEN_SIZE[1] / 2 + self.parallax.y * depth,
        )
        return surface.get_rect(center=center)

    def _draw_layer(self, renderer: Renderer, image: Images, depth: float, *, do_shadow: bool) -> None:
        surface = self.parallax_surfaces[image]
        rect = self._parallax_rect(surface, depth)
        renderer(surface, rect)
        if do_shadow:
            renderer(self._layer_shadows[image], rect, to_mask=True)
        if depth == self.MOON_DEPTH:
            # The moon also feeds the main-light emission mask.
            renderer(surface, rect, to_mask=True)

    def draw(self, renderer: Renderer) -> None:
        """Draw the full background in its established layer order."""
        second_clouds_rect = self.clouds_rect.copy()
        second_clouds_rect.x -= self.clouds.get_width()

        for image, depth in self.PARALLAX_LAYERS_BEFORE_CLOUDS:
            self._draw_layer(renderer, image, depth, do_shadow=False)
            if depth == self.MOON_DEPTH and renderer.gl_renderer is not None:
                renderer.gl_renderer.set_main_light_position(
                    int(SCREEN_SIZE[0] * 0.66),
                    int(SCREEN_SIZE[1] * 0.1),
                    1,
                )
                renderer.gl_renderer.set_main_light_intensity(0.01)

        renderer(self.clouds, self.clouds_rect)
        renderer(self._cloud_shadow, self.clouds_rect, to_mask=True)

        renderer(self.clouds, second_clouds_rect)
        renderer(self._cloud_shadow, second_clouds_rect, to_mask=True)

        for image, depth in self.PARALLAX_LAYERS_AFTER_CLOUDS:
            self._draw_layer(renderer, image, depth, do_shadow=True)
