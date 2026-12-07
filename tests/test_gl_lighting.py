"""Tests for the CPU-side lighting state used by the OpenGL renderer."""

import re

import pytest

from my_game.core.gl_renderer import (
    LightingState,
    MainLight,
    PointLight,
    _screen_to_normalised,
    _unit_direction,
)
from my_game.werewolf.assets import Shaders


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


def test_main_light_extends_point_light_state() -> None:
    light = MainLight(position=(0.1, 0.2, 0.3), radius=0.4, intensity=0.5, color=(0.6, 0.7, 0.8), flicker=0.9)

    assert light.position == (0.1, 0.2, 0.3)
    assert light.radius == 0.4
    assert light.intensity == 0.5
    assert light.color == (0.6, 0.7, 0.8)
    assert light.flicker == 0.9
    assert light.position_radius == (0.1, 0.2, 0.3, 0.4)
    assert light.color_intensity == (0.6, 0.7, 0.8, 0.5)


def test_lighting_reset_restores_defaults() -> None:
    lighting = LightingState()
    lighting.main_light.intensity = 0.2
    lighting.main_light.directional = True
    lighting.main_light.radius = 0.3
    lighting.main_light.ignore_distance = True
    lighting.main_light.pixel_per_sample = 0.4
    lighting.main_light.sample_count = 8
    lighting.point_lights[2].radius = 0.9
    lighting.point_lights[2].flicker = 0.7

    lighting.reset()

    assert lighting.main_light.intensity == 1.0
    assert not lighting.main_light.directional
    assert lighting.main_light.radius == 1.0
    assert not lighting.main_light.ignore_distance
    assert lighting.main_light.pixel_per_sample == 1.0
    assert lighting.main_light.sample_count == 128
    assert lighting.point_lights[0].position == (0, 0, 0)
    assert lighting.point_lights[2].radius == 0.0
    assert lighting.point_lights[2].flicker == 0.25
    assert len(lighting.point_light_position_radius_values) == 6


def _shader_declarations(source: str, keyword: str) -> list[str]:
    return re.findall(rf"^\s*(?:layout\s*\([^)]*\)\s*)?{keyword}\s+\w+[^;]*;", source, re.MULTILINE)


@pytest.mark.parametrize("shader", [Shaders.STANDARD_VERT, Shaders.OUTLINE_VERT])
def test_vertex_shader_attributes_have_explicit_locations(shader: Shaders) -> None:
    """ModernGL 6 matches vertex data by explicit layout location, not by name."""
    declarations = _shader_declarations(shader.load(), "in")

    assert declarations
    for declaration in declarations:
        assert "layout" in declaration, f"{shader.value} is missing an explicit attribute location: {declaration!r}"


@pytest.mark.parametrize(
    "shader",
    [Shaders.POINT_LIGHTS_FRAG, Shaders.UNLIT_FRAG, Shaders.LIT_FRAG, Shaders.OUTLINE_FRAG],
)
def test_fragment_shader_outputs_have_explicit_locations(shader: Shaders) -> None:
    """ModernGL 6 matches fragment outputs by explicit layout location."""
    declarations = _shader_declarations(shader.load(), "out")

    assert declarations
    for declaration in declarations:
        assert "layout" in declaration, f"{shader.value} is missing an explicit output location: {declaration!r}"
