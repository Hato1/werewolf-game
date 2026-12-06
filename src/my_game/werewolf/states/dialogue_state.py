from enum import Enum

import pygame as pg

from my_game.constants import DIALOGUE_ANTI_ALIAS, DIALOGUE_FONT_SIZE, SCREEN_SIZE
from my_game.core.logger import get_logger
from my_game.core.renderer import DummyRenderer, Renderer
from my_game.core.state_manager import State
from my_game.werewolf.assets import DialogueFile, Fonts, Images, Sounds
from my_game.werewolf.controllers.dialogue import DialogueParser, Line
from my_game.werewolf.controllers.dialogue_return_code import DialogueReturnCode
from my_game.werewolf.controllers.dialogue_selector import DialogueSelector
from my_game.werewolf.controllers.sound import SoundPlayer
from my_game.werewolf.inputs import Action
from my_game.werewolf.interactions import registry
from my_game.werewolf.interactions.flags import Flags
from my_game.werewolf.state_data import WerewolfState, WerewolfTransitionData

logger = get_logger(__name__)


class Converser:
    BORDER = 4
    OUTLINE = "#b2972a"
    FILL = "#231509"
    FONT = Fonts.m5x7.load(DIALOGUE_FONT_SIZE)
    BUTTON_FONT = Fonts.m5x7.load(16)
    OPT_DISP_MAX = 2
    TEXTBOX_HEIGHT = 80

    def __init__(self, id, image, *, is_player: bool = False, flipx: bool = False, flipy: bool = False):
        self.outline_loc = (0, 0)
        self.pic_loc = (0, 0)
        self.id = id
        self.image = image

        if is_player:
            self.outline_loc = SCREEN_SIZE
            self.pic_loc = (SCREEN_SIZE[0] - self.BORDER, SCREEN_SIZE[1] - self.BORDER)
        else:
            self.pic_loc = (self.image.get_size()[0] + self.BORDER, self.image.get_size()[1] + self.BORDER)
            self.outline_loc = (self.pic_loc[0] + self.BORDER, self.pic_loc[1] + self.BORDER)

        self.surf = pg.transform.flip(self.image, flipx, flipy)
        self.rect = self.surf.get_rect(bottomright=self.pic_loc)

        self.outline_surf = pg.Surface(
            (self.surf.get_size()[0] + self.BORDER * 2, +self.surf.get_size()[1] + self.BORDER * 2)
        )
        self.outline_surf.fill(self.OUTLINE)
        self.outline_rect = self.outline_surf.get_rect(bottomright=self.outline_loc)

        self.background_surf = pg.Surface(self.surf.get_size())
        self.background_surf.fill(self.FILL)
        self.background_rect = self.background_surf.get_rect(bottomright=self.pic_loc)

        self.textbox_loc = (0, 0)
        self.text_loc = (0, 0)
        self.textbox_width = SCREEN_SIZE[0] - self.surf.get_size()[0] - self.BORDER * 2
        if is_player:
            self.textbox_loc = (0, SCREEN_SIZE[1])
        else:
            self.textbox_loc = (self.surf.get_size()[0] + self.BORDER * 2, self.TEXTBOX_HEIGHT)

        self.textbox_surf = pg.Surface((self.textbox_width, self.TEXTBOX_HEIGHT))
        self.textbox_surf.fill(self.FILL)
        self.textbox_rect = self.textbox_surf.get_rect(bottomleft=self.textbox_loc)

        self.line = Line("", 0, "", [])

        self.says = ""
        self.says_surf = pg.Surface((0, 0))
        self.says_rect = self.says_surf.get_rect()

        self.opt_1 = ""
        self.opt_1_surf = pg.Surface((0, 0))
        self.opt_1_rect = self.opt_1_surf.get_rect()

        self.opt_2 = ""
        self.opt_2_surf = pg.Surface((0, 0))
        self.opt_2_rect = self.opt_2_surf.get_rect()

        self.pos = -1

        self.count_surf = pg.Surface((0, 0))
        self.count_rect = self.count_surf.get_rect()

        self.up_surf = Images.ARROW_UP.load()
        self.up_rect = self.up_surf.get_rect(topright=(self.textbox_rect.topright))
        self.up_pressed = False

        self.down_surf = Images.ARROW_DOWN.load()
        self.down_rect = self.down_surf.get_rect(bottomright=(self.textbox_rect.bottomright))
        self.down_pressed = False

    def set_line(self, line: Line):
        self.line = line
        self.pos = 0

        if self.id.strip() == line.name.strip():
            self.says = line.dialogue
            self.play_dialogue_audio(len(line.dialogue))

        elif self.id == "player" and len(line.options) > 0:
            self.says = ""

        self.says_surf = pg.Font.render(
            self.FONT,
            self.says,
            DIALOGUE_ANTI_ALIAS,
            self.temp_determine_color(),
            None,
            self.textbox_width - self.BORDER * 2,
        )
        self.says_rect = self.says_surf.get_rect(
            topleft=(self.textbox_rect.topleft[0] + self.BORDER, self.textbox_rect.topleft[1] + self.BORDER)
        )

        self.display_option()

    def display_option(self):
        if self.id.strip() == "player" and len(self.line.options) > 0:
            o1_color = self.temp_determine_color()
            o2_color = self.temp_determine_color()
            o1_adder = ""
            o2_adder = ""
            top_pos = self.pos
            if self.pos % 2 == 0:
                o1_color = pg.Color("Yellow")
                o1_adder = "   "
            else:
                o2_color = pg.Color("Yellow")
                top_pos -= 1
                o2_adder = "   "

            self.opt_1 = self.line.options[top_pos].option
            if len(self.line.options) - 1 == top_pos:
                self.opt_2 = ""
            elif len(self.line.options) > top_pos:
                self.opt_2 = self.line.options[top_pos + 1].option

            textbox_topleft = self.textbox_rect.__getattribute__("topleft")

            self.opt_1_surf = pg.Font.render(
                self.FONT,
                o1_adder + "-> " + self.opt_1,
                DIALOGUE_ANTI_ALIAS,
                o1_color,
                None,
                self.textbox_width - self.BORDER * 2 - self.up_rect.width,
            )
            self.opt_1_rect = self.opt_1_surf.get_rect(
                topleft=(textbox_topleft[0] + self.BORDER, textbox_topleft[1] + self.BORDER),
                size=(
                    self.textbox_width - self.up_rect.width - self.BORDER * 2,
                    int(self.TEXTBOX_HEIGHT / 2) - self.BORDER * 2,
                ),
            )

            self.opt_2_surf = pg.Font.render(
                self.FONT,
                o2_adder + "-> " + self.opt_2,
                DIALOGUE_ANTI_ALIAS,
                o2_color,
                None,
                self.textbox_width - self.BORDER * 2 - self.down_rect.width,
            )
            self.opt_2_rect = self.opt_2_surf.get_rect(
                topleft=(
                    textbox_topleft[0] + self.BORDER,
                    int(textbox_topleft[1] + self.TEXTBOX_HEIGHT / 2 + self.BORDER),
                ),
                size=(
                    self.textbox_width - self.down_rect.width - self.BORDER * 2,
                    int(self.TEXTBOX_HEIGHT / 2) - self.BORDER * 2,
                ),
            )

            self.count_surf = pg.Font.render(
                self.BUTTON_FONT,
                str(self.pos + 1) + "/" + str(len(self.line.options)),
                DIALOGUE_ANTI_ALIAS,
                pg.Color("White"),
            )
            self.count_rect = self.count_surf.get_rect(
                center=(
                    int((self.up_rect.left + self.up_rect.right) / 2),
                    int((self.up_rect.bottom + self.down_rect.top) / 2),
                )
            )
        else:
            self.opt_1 = ""
            self.opt_2 = ""

    def temp_determine_color(self) -> pg.Color:
        color = "White"
        match self.id:
            case "innkeeper":
                color = "firebrick3"
            case "player":
                color = "cadetblue4"
            case "Nun":
                color = "aquamarine4"
            case "Mayor":
                color = "darkolivegreen"
            case "groundskeeper":
                color = "chocolate3"
            case "Peddler":
                color = "gainsboro"
        return pg.Color(color)

    def play_dialogue_audio(self, length: int):
        speaker_sound: Sounds | None = None
        match self.id:
            case "player":
                speaker_sound = Sounds.HEUG_DIALOGUE
            case "Mayor":
                speaker_sound = Sounds.MAYOR_DIALOGUE
            case "Peddler":
                speaker_sound = Sounds.MERCHANT_DIALOGUE
            case "Nun":
                speaker_sound = Sounds.NUN_DIALOGUE
            case "innkeeper":
                speaker_sound = Sounds.INNKEEPER_DIALOGUE
            case "groundskeeper":
                # Nun dialogue sound as a placeholder until groundskeeper sounds added
                speaker_sound = Sounds.NUN_DIALOGUE
            case "Beast":
                speaker_sound = Sounds.BEAST_DIALOGUE

        if speaker_sound is not None:
            SoundPlayer.play_dialogue_sound(speaker_sound, length)

    def change_option(self, *, down=True):

        if down:
            self.down_surf = Images.ARROW_DOWN_PRESSED.load()
            self.up_surf = Images.ARROW_UP.load()
            self.down_rect = self.down_surf.get_rect(bottomright=(self.textbox_rect.bottomright))
            self.up_rect = self.down_surf.get_rect(topright=(self.textbox_rect.topright))
            self.down_pressed = True
            self.up_pressed = False
        else:
            self.down_surf = Images.ARROW_DOWN.load()
            self.up_surf = Images.ARROW_UP_PRESSED.load()
            self.down_rect = self.down_surf.get_rect(bottomright=(self.textbox_rect.bottomright))
            self.up_rect = self.down_surf.get_rect(topright=(self.textbox_rect.topright))
            self.down_pressed = False
            self.up_pressed = True

        if not self.line or len(self.line.options) <= 0:
            return
        elif self.pos > 0 and not down:
            self.pos -= 1
        elif self.pos < len(self.line.options) - 1 and down:
            self.pos += 1
        self.display_option()

    def clear_buttons(self):
        self.down_surf = Images.ARROW_DOWN.load()
        self.up_surf = Images.ARROW_UP.load()
        self.down_rect = self.down_surf.get_rect(bottomright=(self.textbox_rect.bottomright))
        self.up_rect = self.down_surf.get_rect(topright=(self.textbox_rect.topright))
        self.down_pressed = False
        self.up_pressed = False

    def draw(self, renderer):
        renderer(self.outline_surf, self.outline_rect, unlit=True)
        renderer(self.background_surf, self.background_rect, unlit=True)
        renderer(self.surf, self.rect, unlit=True)
        renderer(self.textbox_surf, self.textbox_rect, unlit=True)
        if self.line:
            renderer(self.says_surf, self.says_rect, unlit=True)
        if self.opt_1:
            renderer(self.opt_1_surf, self.opt_1_rect, unlit=True)
        if self.opt_2:
            renderer(self.opt_2_surf, self.opt_2_rect, unlit=True)

        if len(self.line.options) > self.OPT_DISP_MAX and self.id == "player":
            renderer(self.up_surf, self.up_rect, unlit=True)
            renderer(self.down_surf, self.down_rect, unlit=True)
            renderer(self.count_surf, self.count_rect, unlit=True)


class DialogueView(State[WerewolfState, WerewolfTransitionData]):
    def __init__(self) -> None:
        super().__init__()
        self.transition_data: WerewolfTransitionData
        self.renderer: Renderer

        self.bg_bg_surf = pg.Surface(SCREEN_SIZE)
        self.bg_bg_surf.fill("grey20")
        self.bg_bg_rect = self.bg_bg_surf.get_rect(topleft=(0, 0))
        self.bg_surf: pg.Surface
        self.bg_rect: pg.Rect

        self.player: Converser
        self.talker: Converser

        self.dialogue_parser: DialogueParser
        self.first_node: str | None

    def enter(self, transition_data: WerewolfTransitionData, renderer: Renderer):
        super().enter(transition_data, renderer)
        self.renderer = renderer

        # Set backdrop
        current_room = transition_data.current_room
        if current_room is None:
            raise ValueError("No current room provided in transition data to dialogue state")
        dummy_renderer = DummyRenderer()
        current_room.draw(dummy_renderer, draw_characters=False)
        self.bg_surf = dummy_renderer.surface.copy()
        self.bg_surf = pg.transform.box_blur(self.bg_surf, 2)
        self.bg_rect = self.bg_surf.get_rect(topleft=(0, 0))

        # dialogue
        if not self.transition_data.dialogue:
            raise ValueError("No dialogue provided in transition data to dialogue state")
        self.dialogue_parser = DialogueParser(self.transition_data.dialogue)
        talkers = self.dialogue_parser.get_talkers()
        talker = ""
        for t in talkers:
            if t != "player":
                talker = t

        # characters
        self.player = Converser("player", self.get_portrait("player"), is_player=True)
        self.talker = Converser(talker, self.get_portrait(talker), flipx=True)

        if not self.transition_data.flags:
            self.transition_data.flags = Flags()

        if self.transition_data.flags and "ch_1" not in self.transition_data.flags.values:
            self.transition_data.flags.set("ch_1", value=True)

        self.first_node = DialogueSelector.get_start(
            self.transition_data.dialogue, self.transition_data.flags, self.transition_data.dialogue_entry_point
        )

        self.dialogue_parser.set_node(self.first_node)
        self.next_line()

    def exit(self) -> WerewolfTransitionData:
        logger.info("Exiting dialogue state with entry point: %s", self.transition_data.dialogue_entry_point)
        if self.transition_data.dialogue_entry_point == "coins_offered":
            logger.info("Setting dialogue return code to PEDDLER_TRADE")
            self.transition_data.dialogue_return_code = DialogueReturnCode.PEDDLER_TRADE
        if self.transition_data.dialogue_entry_point == "found_body":
            logger.info("Setting dialogue return code to FOUND_BODY")
            self.transition_data.dialogue_return_code = DialogueReturnCode.FOUND_BODY
        if self.transition_data.dialogue_entry_point == "escaped_to_woods":
            logger.info("Setting dialogue return code to ESCAPED_TO_WOODS")
            self.transition_data.dialogue_return_code = DialogueReturnCode.ESCAPED_TO_WOODS
        return super().exit()

    def get_portrait(self, id):
        if id == "player":
            if self.transition_data.flags and self.transition_data.flags.get("transformed"):
                return Images.PLAYER_PORTRAIT_WOLF.load()
            else:
                return Images.MC_FACE1.load()
        if id == "Narrator":
            temp = Images.MC_FACE1.load()
            surf = pg.Surface(temp.get_size())
            return surf
        character = registry.get_character(id)
        portrait = character.portrait
        if not portrait:
            raise ValueError()
        return portrait.load()

    def get_flag(self, flag):
        if not self.transition_data.flags or flag not in self.transition_data.flags.values:
            return False
        else:
            return self.transition_data.flags.get(flag)

    def next_line(self, pos=-1):
        if self.done:
            return
        if not self.dialogue_parser:
            logger.error("No dialogue object")
            return
        line = self.dialogue_parser.get_next_line(selected=pos)
        if self.dialogue_parser._node.title in ("incorrect", "correct") and self.transition_data.flags:
            self.transition_data.dialogue_return_code = DialogueReturnCode.SENT_TO_SHED

        if not line:
            logger.error("No line returned")
            return
        elif line.done:
            self.done = True

            if self.transition_data.dialogue in {DialogueFile.PROLOGUE}:
                self.next_state = WerewolfState.ROOM
            else:
                self.next_state = WerewolfState(str(self.transition_data.previous_state))
            return

        if line.dialogue[:7] == "[I feel":
            self.player = Converser("player", Images.MC_FACE2.load(), is_player=True)

        self.player.set_line(line)
        self.talker.set_line(line)

    def handle_keyboard(self, actions: set[Enum]) -> None:
        if Action.UI_SELECT in actions or Action.RIGHT in actions:
            self.next_line(self.player.pos)
        elif Action.UP in actions:
            self.player.change_option(down=False)
        elif Action.DOWN in actions:
            self.player.change_option(down=True)

    def handle_mouse_dialogue(self, event):
        if self.player.opt_1_rect.collidepoint(event.pos):
            if self.player.pos % 2 == 0:
                self.next_line(self.player.pos)
            else:
                self.next_line(self.player.pos - 1)
        elif self.player.opt_2_rect.collidepoint(event.pos):
            if self.player.pos % 2 == 0:
                self.next_line(self.player.pos + 1)
            else:
                self.next_line(self.player.pos)
        elif self.player.up_rect.collidepoint(event.pos):
            self.player.change_option(down=False)
        elif self.player.down_rect.collidepoint(event.pos):
            self.player.change_option(down=True)

    def handle_mouse(self, actions: set[Enum], event: pg.Event) -> None:
        if Action.MOUSE_SELECT in actions:
            if len(self.player.line.options) > 0:
                self.handle_mouse_dialogue(event)
            elif len(self.player.line.options) == 0 and (
                self.talker.textbox_rect.collidepoint(event.pos) or self.player.textbox_rect.collidepoint(event.pos)
            ):
                self.next_line()
        elif self.player.up_pressed or self.player.down_pressed:
            self.player.clear_buttons()

    def handle_event(self, actions, event):
        self.handle_keyboard(actions)
        self.handle_mouse(actions, event)

    def update(self, dt, input_state):
        pass

    def draw(self, renderer, dt):
        renderer(self.bg_bg_surf, self.bg_bg_rect, unlit=True)
        renderer(self.bg_surf, self.bg_rect, unlit=True)
        self.player.draw(renderer)
        self.talker.draw(renderer)
