"""Tests for the CPU-side lighting state used by the OpenGL renderer."""

import pytest

from my_game.core.gl_renderer import LightingState, PointLight, _screen_to_normalised, _unit_direction


def test_screen_coordinates_are_normalised_for_the_main_light() -> None:
    assert _screen_to_normalised(240, 135) == (0.5, 0.5)
    assert _screen_to_normalised(480, 270) == (1.0, 1.0)


def test_directional_main_light_uses_a_unit_vector() -> None:
    assert _unit_direction(1, 0) == (1.0, 0.0)
    assert _unit_direction(0, -1) == (0.0, -1.0)
    assert _unit_direction(0, 0) == (0.0, 0.0)
    assert _unit_direction(1, 1) == pytest.approx((2**-0.5, 2**-0.5))


def test_point_light_packs_shader_uniforms() -> None:
    light = PointLight(position=(0.1, 0.2, 0.3), radius=0.4, color=(0.5, 0.6, 0.7), intensity=0.8)

    assert light.position_radius == (0.1, 0.2, 0.3, 0.4)
    assert light.color_intensity == (0.5, 0.6, 0.7, 0.8)


def test_lighting_reset_restores_defaults() -> None:
    lighting = LightingState()
    lighting.main_light_intensity = 0.2
    lighting.main_light_directional = True
    lighting.main_light_radius = 0.3
    lighting.main_light_ignore_distance = True
    lighting.main_light_pixel_per_sample = 0.4
    lighting.main_light_sample_count = 8
    lighting.point_lights[2].radius = 0.9
    lighting.point_lights[2].flicker = 0.7

    lighting.reset()

    assert lighting.main_light_intensity == 1.0
    assert not lighting.main_light_directional
    assert lighting.main_light_radius == 1.0
    assert not lighting.main_light_ignore_distance
    assert lighting.main_light_pixel_per_sample == 1.0
    assert lighting.main_light_sample_count == 128
    assert lighting.point_lights[0].position == (0.5, 0.2, 0.5)
    assert lighting.point_lights[2].radius == 0.0
    assert lighting.point_lights[2].flicker == 0.25
    assert len(lighting.point_light_position_radius_values) == 6
