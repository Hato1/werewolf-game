from my_game.core.logger import get_logger
from my_game.werewolf.assets import DialogueFile
from my_game.werewolf.interactions.flags import Flags

logger = get_logger(__name__)


class DialogueSelector:
    @classmethod
    def get_start(cls, dialogue: DialogueFile, flags: Flags, node: str | None = None) -> str | None:
        start = node

        if node is None:
            if flags.get("ch_1"):
                start = "default_act_1"
            elif flags.get("ch_2"):
                if dialogue == DialogueFile.NUN and flags.get("clothes_seen"):
                    if flags.get("innkeeper_ch2"):
                        start = "default_act_2_rebuttal"
                    else:
                        start = "default_act_2_clothes"
                else:
                    start = "default_act_2"

        # Mark this character as being 'talked to' in chapter 2.
        # if flags.get("ch_2"):
        #     flags.set((str(dialogue.name) + "_ch2"), value=True)

        # if (
        #     flags.get("INNKEEPER_ch2")
        #     and flags.get("GROUNDSKEEPER_ch2")
        #     and flags.get("NUN_ch2")
        #     and flags.get("MAYOR_ch2")
        # ):
        #     flags.set("talked_all_ch2", value=True)

        return start
