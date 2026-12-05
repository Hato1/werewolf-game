from my_game.werewolf.assets import DialogueFile
from my_game.werewolf.interactions.flags import Flags
from my_game.werewolf.room.models import Prop


class DialogueSelector:
    @classmethod
    def get_start(cls, dialogue: DialogueFile, flags: Flags, item: Prop | None, node: str | None = None) -> str | None:
        start = node

        if node is None:
            start = "default_act_1"
            if dialogue == DialogueFile.PEDDLER and flags.get("coins_offered"):
                start = "coins_offered"
            elif dialogue == DialogueFile.MAYOR and flags.get("talked_all_ch2"):
                start = "mayor_accuse"
            elif flags.get("item_offered"):
                start = "generic_item_offered"
            elif flags.get("ch_1"):
                start = "default_act_1"
            elif flags.get("ch_2"):
                start = "default_act_2"

        flags.set("item_offered", value=False)
        flags.set("coins_offered", value=False)

        if flags.get("ch_2"):
            flags.set((str(dialogue.name) + "_ch2"), value=True)

        if (
            flags.get("INNKEEPER_ch2")
            and flags.get("GROUNDSKEEPER_ch2")
            and flags.get("NUN_ch2")
            and flags.get("MAYOR_ch2")
        ):
            flags.set("talked_all_ch2", value=True)

        if start == "coins_offered":
            flags.set("get_wares", value=True)

        return start
