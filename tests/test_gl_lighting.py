"""Tests for the CPU-side lighting state used by the OpenGL renderer."""

from my_game.core.gl_renderer import LightingState, PointLight


def test_point_light_packs_shader_uniforms() -> None:
    light = PointLight(position=(0.1, 0.2, 0.3), radius=0.4, color=(0.5, 0.6, 0.7), intensity=0.8)

    assert light.position_radius == (0.1, 0.2, 0.3, 0.4)
    assert light.color_intensity == (0.5, 0.6, 0.7, 0.8)


def test_lighting_reset_restores_defaults() -> None:
    lighting = LightingState()
    lighting.main_light_intensity = 0.2
    lighting.light_size = 0.3
    lighting.ignore_distance = True
    lighting.pixel_per_sample = 0.4
    lighting.sample_count = 8
    lighting.lights[2].radius = 0.9
    lighting.lights[2].flicker = 0.7

    lighting.reset(light_z=0.6)

    assert lighting.main_light_intensity == 1.0
    assert lighting.light_size == 1.0
    assert not lighting.ignore_distance
    assert lighting.pixel_per_sample == 1.0
    assert lighting.sample_count == 128
    assert lighting.lights[0].position == (0.5, 0.2, 0.6)
    assert lighting.lights[2].radius == 0.0
    assert lighting.lights[2].flicker == 0.25
    assert len(lighting.position_radius_values) == 6
