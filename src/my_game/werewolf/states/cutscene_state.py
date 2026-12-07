"""State for playing full-screen cutscene images and text phases."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar

import pygame as pg

from my_game.core.input_manager import InputState
from my_game.core.renderer import Renderer
from my_game.core.state_manager import State
from my_game.werewolf.assets import Fonts, Images, Sounds
from my_game.werewolf.controllers.dialogue_return_code import DialogueReturnCode
from my_game.werewolf.controllers.sound import SoundPlayer
from my_game.werewolf.inputs import Action
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData

START = (
    "Something in my body itches as I reach for the door handle. Itching from my shoulder down to my heart, "
    "the wound hardly showing anymore in the dim moonlight shining through the slats in the shed door. But as "
    "I stand there, unmoving, I feel the itch grow in intensity and spread across my form. I stumble through "
    "the door into the cemetery and feel burning underneath my skin. I try to let out a scream in pain but "
    "make no noise."
)
CLAWS = (
    "The burning feeling in my chest begins to surge as I see my chest hair begin to thicken and burst out of "
    "the many openings in my now ragged shirt. I go to take my shirt off and see my hands are longer."
)
SNOUT = (
    "My jaw juts forward as my mustache loses its shape, giving way to a full covering of fur upon my face. "
    "Ears shift on my skull, letting me hear sounds never known to me before. "
    "I taste blood as my teeth shunt out of my forward-shifted jaw."
)
FUR = (
    "My hands catch on the garment as I panic at the revelation, my nails ripping it asunder. "
    "A blink shifts all colors for a second before returning. A smell makes my nose twitch."
)
TAIL = (
    "I feel a pop echo in my bones as I fall to my knees. "
    "Another pop and a rip from my pants as something pierces the pants and rips them in twain. "
    "A now-clawed hand goes to grab what tore through but only seizes something connected to me, "
    "making a high-pitched yelp of pain escape."
)
LEGS = (
    "Fur sprouts between my clothes as they are ripped asunder; I try to stand but stumble, launching my shoes "
    "away as my ankle shifts inward. I find it easier to stand on the tips of my feet as they lengthen more, "
    "making me stand even taller. A series of cracks and pops send my back arching as I fall back down again, "
    "fur crawling up my back to connect to the fur on my head."
)
AWOO = (
    "A growling noise echoes off the back of the church wall for a good moment before I realize: that's coming "
    "from me. As it shifts higher. I catch my breath before... AWOOOOOOOOOOOOO!"
)
END = (
    "A howl escapes as the itch stops and I find myself alone in the darkness of the cemetery once more."
    "Only one route out of this place I can see: towards the woods."
)

TEXT = [START, CLAWS, SNOUT, FUR, TAIL, LEGS, AWOO, END]


@dataclass(frozen=True)
class _ImagePhase:
    """One image in the cutscene sequence."""

    image_index: int


@dataclass(frozen=True)
class _TextPhase:
    """Text overlaid on the preceding image."""

    text: str
    image_index: int


def _wrap_text(text: str, font: pg.font.Font, max_width: int) -> list[str]:
    """Wrap text to the available pixel width."""
    lines: list[str] = []
    for paragraph in text.splitlines() or [text]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue

        line = words[0]
        for word in words[1:]:
            candidate = f"{line} {word}"
            if font.size(candidate)[0] <= max_width:
                line = candidate
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


class CutsceneState(State[WerewolfState, WerewolfTransitionData]):
    """Display full-screen images and text phases, advancing on input."""

    FRAMES: tuple[Images, ...] = (
        Images.SEQUENCE_HEUG_TO_WEREWOLF_0,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_1,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_2,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_3,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_4,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_5,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_6,
        Images.SEQUENCE_HEUG_TO_WEREWOLF_7,
    )
    TEXT_AFTER_FRAME: ClassVar[dict[int, str]] = {
        0: TEXT[0],
        1: TEXT[1],
        2: TEXT[2],
        3: TEXT[3],
        4: TEXT[4],
        5: TEXT[5],
        6: TEXT[6],
        7: TEXT[7],
    }
    FADE_DURATION = 0.5
    OPAQUE_ALPHA = 255
    TEXT_FONT_SIZE = 16
    TEXT_PANEL_ALPHA = 175
    TEXT_PADDING = 10

    def __init__(
        self,
        frames: Sequence[Images] | None = None,
        *,
        text_after_frame: Mapping[int, str] | None = None,
        fade_duration: float | None = None,
    ) -> None:
        """Load the cutscene frames and configure playback."""
        super().__init__()
        default_frames = frames is None
        self.frame_images = tuple(frames) if frames is not None else self.FRAMES
        if not self.frame_images:
            raise ValueError("A cutscene requires at least one frame.")
        self.frames = tuple(image.load() for image in self.frame_images)
        self.fade_duration = fade_duration if fade_duration is not None else self.FADE_DURATION
        if self.fade_duration <= 0:
            raise ValueError("Cutscene fade duration must be positive.")
        if text_after_frame is None:
            text_after_frame = self.TEXT_AFTER_FRAME if default_frames else {}
        self.text_after_frame = dict(text_after_frame)
        self.text_font = Fonts.m5x7.load(self.TEXT_FONT_SIZE)
        self._text_surface_cache: dict[tuple[str, int], pg.Surface] = {}
        self.phases = self._build_phases()
        self.phase_index = 0
        self.frame_elapsed = 0.0

    def enter(self, transition_data: WerewolfTransitionData, renderer: Renderer) -> None:
        """Restart the sequence whenever the cutscene becomes active."""
        super().enter(transition_data, renderer)
        SoundPlayer.play_music(Sounds.MUSIC_TRANSFORMATION)
        self.frames = tuple(image.load() for image in self.frame_images)
        self.phases = self._build_phases()
        self.phase_index = 0
        self.frame_elapsed = 0.0

    @property
    def current_phase(self) -> _ImagePhase | _TextPhase:
        """Return the active image or text phase."""
        return self.phases[self.phase_index]

    @property
    def frame_index(self) -> int:
        """Return the image currently visible behind the active phase."""
        return self.current_phase.image_index

    @property
    def current_text(self) -> str | None:
        """Return the active text, or ``None`` during image phases."""
        phase = self.current_phase
        return phase.text if isinstance(phase, _TextPhase) else None

    def handle_event(self, actions: set[Enum], event: pg.Event) -> None:
        """Advance on confirm once the current image has finished fading in."""
        if Action.UI_SELECT in actions or Action.MOUSE_SELECT in actions:
            if self.frame_elapsed >= self.fade_duration:
                self._advance_phase()
        if Action.UI_CANCEL in actions:
            self._finish()

    def update(self, dt: float, input_state: InputState) -> None:
        """Track fade time; phases advance only from player input."""
        if self.done:
            return

        self.frame_elapsed += dt

    def draw(self, renderer: Renderer, dt: float) -> None:
        """Draw previous images, the active image, and any text overlay."""
        phase = self.current_phase
        for index in range(phase.image_index):
            renderer(self.frames[index], renderer.rect, fit=True, unlit=True)

        current = self.frames[phase.image_index]
        if isinstance(phase, _ImagePhase):
            alpha = round(self.OPAQUE_ALPHA * min(1.0, self.frame_elapsed / self.fade_duration))
        else:
            alpha = self.OPAQUE_ALPHA

        if alpha < self.OPAQUE_ALPHA:
            current = current.copy()
            current.fill(
                (self.OPAQUE_ALPHA, self.OPAQUE_ALPHA, self.OPAQUE_ALPHA, alpha),
                special_flags=pg.BLEND_RGBA_MULT,
            )
        renderer(current, renderer.rect, fit=True, unlit=True)

        if isinstance(phase, _TextPhase):
            text_surface = self._text_surface(phase.text, renderer.rect.width)
            renderer(text_surface, text_surface.get_rect(center=renderer.rect.center), unlit=True)

    def _build_phases(self) -> tuple[_ImagePhase | _TextPhase, ...]:
        """Interleave configured text pages after their image frames."""
        phases: list[_ImagePhase | _TextPhase] = []
        for image_index in range(len(self.frames)):
            phases.append(_ImagePhase(image_index))
            text = self.text_after_frame.get(image_index)
            if text is not None:
                for sentence in text.split(". "):
                    processed_sentence = sentence
                    if not (processed_sentence.endswith((".", "!"))):
                        processed_sentence += "."
                    phases.append(_TextPhase(processed_sentence, image_index))
        return tuple(phases)

    def _text_surface(self, text: str, screen_width: int) -> pg.Surface:
        """Render a translucent, wrapped text panel."""
        panel_width = max(120, screen_width - 40)
        cache_key = (text, panel_width)
        cached = self._text_surface_cache.get(cache_key)
        if cached is not None:
            return cached

        inner_width = panel_width - self.TEXT_PADDING * 2
        lines = _wrap_text(text, self.text_font, inner_width)
        line_height = self.text_font.get_linesize() + 1
        panel_height = len(lines) * line_height + self.TEXT_PADDING * 2
        panel = pg.Surface((panel_width, panel_height), pg.SRCALPHA)
        panel.fill((0, 0, 0, self.TEXT_PANEL_ALPHA))

        y = self.TEXT_PADDING
        for line in lines:
            line_surface = self.text_font.render(line, antialias=True, color=pg.Color("white"))
            panel.blit(line_surface, (self.TEXT_PADDING, y))
            y += line_height

        self._text_surface_cache[cache_key] = panel
        return panel

    def _advance_phase(self) -> None:
        """Show the next phase, or finish after the final phase."""
        if self.phase_index >= len(self.phases) - 1:
            self._finish()
            return

        self.phase_index += 1
        self.frame_elapsed = self.fade_duration if isinstance(self.current_phase, _TextPhase) else 0.0

        howl_image_index = 6
        if self.phases[self.phase_index].image_index == howl_image_index:
            if self.phases[self.phase_index - 1].image_index == howl_image_index - 1:
                SoundPlayer.play_sound(Sounds.SFX_HEUG_HOWL)

    def _finish(self) -> None:
        """Return to the state that started the cutscene."""
        self.done = True
        previous_state = self.transition_data.previous_state
        self.next_state = WerewolfState(str(previous_state)) if previous_state is not None else WerewolfState.MAIN_MENU
        self.transition_data.dialogue_return_code = DialogueReturnCode.TRANSFORMATION
