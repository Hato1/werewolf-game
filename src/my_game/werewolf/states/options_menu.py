import random
import sys
from collections.abc import Callable, Sequence
from enum import Enum
from typing import Literal

import pygame as pg

from my_game.constants import MENU_ANTI_ALIAS, MENU_BUTTON_OFFSET_X, MENU_BUTTON_SPACING_Y, MENU_FONT_SIZE
from my_game.core.input_manager import InputState
from my_game.core.logger import get_logger
from my_game.core.renderer import Renderer, get_available_scales
from my_game.core.state_manager import State
from my_game.werewolf.assets import Fonts, Images, Sounds
from my_game.werewolf.controllers.sound import SoundPlayer
from my_game.werewolf.inputs import Action
from my_game.werewolf.settings import Settings
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData
from my_game.werewolf.states.menu_background import ParallaxBackground

logger = get_logger(__name__)
VOLUME_OPTIONS = tuple(range(0, 101, 10))
SELECTED_PREFIX = "> "
SELECTION_BOX_INFLATE = (12, 6)


def play_menu_sound() -> None:
    sound = random.choice(
        (
            Sounds.SFX_SELECT_ITEM_1,
            Sounds.SFX_SELECT_ITEM_2,
            Sounds.SFX_SELECT_ITEM_3,
        )
    )
    SoundPlayer.play_sound(sound)


class ExitButton:
    """Represents an exit button in the options menu."""

    FONT = Fonts.m5x7.load(MENU_FONT_SIZE)

    def __init__(self, text: str = "Back"):
        self.text = text
        self.pos = (0, 0)

        # Mouseclick hitbox.
        self.rect = pg.Rect()

    def draw(self, renderer: Renderer, *, selected: bool) -> None:
        color = pg.Color("yellow") if selected else pg.Color("white")
        text = f"{SELECTED_PREFIX}{self.text}" if selected else self.text
        surf = self.FONT.render(text, MENU_ANTI_ALIAS, color)
        self.rect = surf.get_rect(topleft=self.pos)
        renderer(surf, self.rect, unlit=True)

    @property
    def bounds(self) -> pg.Rect:
        return self.rect

    def set_pos(self, pos) -> None:
        self.pos = pos


class SelectorButton:
    """Represents a button that cycles through multiple options."""

    FONT = Fonts.m5x7.load(MENU_FONT_SIZE)
    MENU_BUTTON_OPTION_X = 260
    FONT_COLOR = pg.Color("white")
    FONT_HIGHLIGHT_COLOR = pg.Color("yellow")

    def __init__(
        self,
        name: str,
        *,
        options: Sequence[str | int],
        callback: Callable | None = None,
        value_suffix: str = "",
        settings_key: str | None = None,
    ):
        self.pos_key = (0, 0)
        self.pos_value = (self.MENU_BUTTON_OPTION_X, 0)

        self.name = name
        self.settings_key = settings_key or name.replace(" ", "_").lower()
        self.options = options
        self.selected_index: int = 0
        self.callback = callback
        self.value_suffix = value_suffix

        # Mouseclick hitboxes. Keep these updated as text changes.
        self.key_rect: pg.Rect = pg.Rect()
        self.value_rect: pg.Rect = pg.Rect()

    @property
    def text(self) -> str:
        return f"{self.options[self.selected_index]}{self.value_suffix}"

    @property
    def value(self):
        """Get the current selected value."""
        return self.options[self.selected_index]

    def cycle(self, n: int) -> None:
        play_menu_sound()
        self.selected_index = (self.selected_index + n) % len(self.options)
        if self.callback:
            self.callback(self.value)

    def cycle_next(self) -> None:
        """Move to the next option."""
        self.cycle(1)

    def cycle_prev(self) -> None:
        """Move to the previous option."""
        self.cycle(-1)

    def draw_key(self, renderer: Renderer, *, color: pg.Color) -> None:
        selected = color == self.FONT_HIGHLIGHT_COLOR
        text = f"{SELECTED_PREFIX}{self.name}" if selected else self.name

        surf = self.FONT.render(text, MENU_ANTI_ALIAS, color)
        self.key_rect = surf.get_rect(topleft=self.pos_key)

        renderer(surf, self.key_rect, unlit=True)

    def draw_value(self, renderer: Renderer, *, color: pg.Color) -> None:
        surf = self.FONT.render(self.text, MENU_ANTI_ALIAS, color)
        self.value_rect = surf.get_rect(topleft=self.pos_value)
        renderer(surf, self.value_rect, unlit=True)

    def draw(self, renderer: Renderer, *, selected: bool) -> None:
        color = self.FONT_HIGHLIGHT_COLOR if selected else self.FONT_COLOR
        self.draw_key(renderer, color=color)
        self.draw_value(renderer, color=color)

    @property
    def bounds(self) -> pg.Rect:
        return self.key_rect.union(self.value_rect)

    def set_pos(self, pos) -> None:
        self.pos_key = pos
        self.pos_value = (pos[0] + self.MENU_BUTTON_OPTION_X, pos[1])


class OptionsMenu(State[WerewolfState, WerewolfTransitionData]):
    TITLE_FONT = Fonts.m5x7.load(48)
    TITLE = "Options"
    TITLE_COLOR = pg.Color("white")
    TITLE_OFFSET = (25, 25)

    MENU_BUTTON_OFFSET_Y = 75

    def __init__(self) -> None:
        super().__init__()

        self.background = ParallaxBackground()

        # title
        self.title_surface = self.TITLE_FONT.render(self.TITLE, MENU_ANTI_ALIAS, self.TITLE_COLOR)
        self.title_rect = self.title_surface.get_rect(topleft=self.TITLE_OFFSET)

        self.settings = Settings.from_persistent_storage()

        self.renderer: Renderer | None = None

        # buttons
        self.buttons: list[SelectorButton | ExitButton] = []
        self.add_button(
            "Music volume",
            options=VOLUME_OPTIONS,
            callback=self._on_music_volume_change,
            value_suffix="%",
        )
        self.add_button(
            "Sound effects volume",
            options=VOLUME_OPTIONS,
            callback=self._on_sound_effects_volume_change,
            value_suffix="%",
        )
        self.add_button("Nudity", callback=self._on_nudity_change)
        if sys.platform != "emscripten":
            self.add_button("Fullscreen", callback=self._on_fullscreen_change)
            self.add_button("Resolution scale", get_available_scales(), callback=self._on_resolution_scale_change)
            self.add_button(
                "Graphics backend",
                options=("OpenGL", "Software"),
                callback=self._on_backend_change,
                settings_key="graphics_backend",
            )

        self.add_button(
            "Fancy lighting",
            callback=self._on_lighting_change,
            settings_key="lighting",
        )
        self.buttons.append(ExitButton())

        self.highlighted_button_index = 0
        self.load()

    def enter(self, transition_data, renderer: Renderer) -> None:
        """Reload settings and reset transient menu state."""
        super().enter(transition_data, renderer)
        self.renderer = renderer
        self.load()
        self.highlighted_button_index = 0
        self.background.reset(renderer.input_manager.mouse_position)

    def _on_fullscreen_change(self, value) -> None:
        """Toggle fullscreen mode immediately."""
        if self.renderer is not None:
            self.renderer.toggle_fullscreen()

    def _on_resolution_scale_change(self, value: int) -> None:
        """Apply resolution scale change immediately."""
        if self.renderer is not None:
            self.renderer.set_scale_factor(value)

    def _on_lighting_change(self, value: Literal["Off", "On"]) -> None:
        """Persist and switch the renderer immediately."""
        self.save()
        if self.renderer is not None:
            self.renderer.set_lighting(enabled=value == "On")

    def _on_backend_change(self, value: Literal["OpenGL", "Software"]) -> None:
        """Persist and switch the graphics backend immediately."""
        self.save()
        if self.renderer is not None:
            self.renderer.set_backend(open_gl=value == "OpenGL")

    def _on_music_volume_change(self, value: int) -> None:
        """Persist and apply the music volume immediately."""
        self.save()
        SoundPlayer.update_music_volume()

    def _on_sound_effects_volume_change(self, _value: int) -> None:
        """Persist the sound-effects volume immediately."""
        self.save()

    def _on_nudity_change(self, _value: Literal["Off", "On"]) -> None:
        """Persist the setting and reload images using the selected variants."""
        self.save()
        Images.load.cache_clear()

    def add_button(
        self,
        text: str,
        options: Sequence[str | int] = ("Off", "On"),
        *,
        callback: Callable | None = None,
        value_suffix: str = "",
        settings_key: str | None = None,
    ) -> None:
        button = SelectorButton(
            text,
            options=options,
            callback=callback,
            value_suffix=value_suffix,
            settings_key=settings_key,
        )
        self.buttons.append(button)

    @property
    def highlighted_button(self) -> SelectorButton | ExitButton:
        return self.buttons[self.highlighted_button_index]

    def next_button(self) -> None:
        self.highlighted_button_index = (self.highlighted_button_index + 1) % len(self.buttons)

    def prev_button(self) -> None:
        self.highlighted_button_index = (self.highlighted_button_index - 1) % len(self.buttons)

    def save(self) -> None:
        # Either update self.settings with the current button values here or when button values change.
        for button in self.buttons:
            if isinstance(button, SelectorButton):
                value = button.options[button.selected_index]
                if value == "On":
                    value = True
                elif value == "Off":
                    value = False
                setattr(self.settings, button.settings_key, value)

        self.settings.to_persistent_storage()

    def load(self) -> None:
        """Load saved settings and apply them to the buttons."""
        self.settings = Settings.from_persistent_storage()

        for button in self.buttons:
            if isinstance(button, SelectorButton):
                value = getattr(self.settings, button.settings_key, None)
                if value is not None:
                    if isinstance(value, bool):
                        value = "On" if value else "Off"
                    try:
                        button.selected_index = button.options.index(value)
                    except ValueError:
                        # A saved value may not be available on this display
                        # (for example, a resolution scale the current monitor
                        # cannot show). Keep the default instead of crashing.
                        logger.warning(
                            "Saved option %r=%r is unavailable; keeping %r.",
                            button.name,
                            value,
                            button.value,
                        )

    def handle_keyboard(self, actions: set[Enum]) -> None:
        button = self.highlighted_button

        if Action.UP in actions:
            self.prev_button()

        if Action.DOWN in actions:
            self.next_button()

        elif Action.RIGHT in actions:
            if isinstance(button, SelectorButton):
                button.cycle_next()

        if Action.LEFT in actions:
            if isinstance(button, SelectorButton):
                button.cycle_prev()

        if Action.UI_SELECT in actions:
            if isinstance(button, ExitButton):
                self.done = True
                self.next_state = WerewolfState.MAIN_MENU
                play_menu_sound()
                self.save()
            if isinstance(button, SelectorButton):
                button.cycle_next()

    def handle_mouse(self, actions: set[Enum], event: pg.Event) -> None:
        if event.type == pg.MOUSEMOTION:
            hovered_index = self._button_index_at(event.pos)
            if hovered_index is not None:
                self.highlighted_button_index = hovered_index

        if Action.MOUSE_SELECT in actions:
            clicked_index = self._button_index_at(event.pos)
            if clicked_index is None:
                return

            self.highlighted_button_index = clicked_index
            button = self.buttons[clicked_index]
            if isinstance(button, SelectorButton):
                button.cycle_next()
            if isinstance(button, ExitButton):
                self.done = True
                self.next_state = WerewolfState.MAIN_MENU
                self.save()

    def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
        if event.type == pg.MOUSEMOTION:
            self.background.set_mouse_position(event.pos)
        self.handle_keyboard(actions)
        self.handle_mouse(actions, event)

    def update(self, dt: float, input_state: InputState) -> None:
        self.background.update(dt)

    def draw(self, renderer: Renderer, dt: float) -> None:
        self.background.draw(renderer)
        renderer(self.title_surface, self.title_rect, unlit=True)

        for i, button in enumerate(self.buttons):
            x = MENU_BUTTON_OFFSET_X
            y = self.MENU_BUTTON_OFFSET_Y + (i * MENU_BUTTON_SPACING_Y)
            button.set_pos((x, y))
            button.draw(renderer, selected=self.highlighted_button_index == i)

        self._draw_selection_box(renderer)

    def _selection_box_rect(self, button: SelectorButton | ExitButton) -> pg.Rect:
        """Return the interactive/visual box for a menu row."""
        return button.bounds.inflate(*SELECTION_BOX_INFLATE)

    def _button_index_at(self, pos: tuple[int, int]) -> int | None:
        """Return the row whose selection box contains ``pos``."""
        for index, button in enumerate(self.buttons):
            if self._selection_box_rect(button).collidepoint(pos):
                return index
        return None

    def _draw_selection_box(self, renderer: Renderer) -> None:
        """Draw an outline around the highlighted menu option."""
        bounds = self._selection_box_rect(self.highlighted_button)
        if bounds.width <= 0 or bounds.height <= 0:
            return
        box = pg.Surface(bounds.size, pg.SRCALPHA)
        pg.draw.rect(box, pg.Color("yellow"), box.get_rect(), width=1)
        renderer(box, bounds, unlit=True)
