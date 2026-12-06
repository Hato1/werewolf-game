from dataclasses import dataclass

from my_game.werewolf.assets import DialogueFile

# todo: Implement escape characters
# todo: Handle indentation properly


class YarnFormatError(Exception):
    def __init__(self, message):
        self.message = message
        super().__init__(self.message)


@dataclass
class Option:
    option: str
    jump: str | None = None
    detour = bool = False
    name: str = ""


@dataclass
class Line:
    name: str
    number: int
    dialogue: str
    options: list[Option]
    done: bool = False
    jump: str | None = None
    detour: bool = False


@dataclass
class Node:
    title: str
    lines: list[Line]


@dataclass
class Script:
    nodes: dict[str, Node]


class DialogueParser:
    def __init__(self, dialogue: DialogueFile, *, load_unvalidated=False):
        self._pos = -1
        self._dialogue = dialogue
        self._script: Script
        self._node: Node
        self._detour: list[tuple[str, int]] = []  # Holds a node title and line number
        if load_unvalidated:
            self.unvalidated_load_file()
        else:
            self.load_file()

    def __load_title(self, line_text) -> str:
        title = line_text[7:].strip()
        self._script.nodes[title] = Node(title, [])
        return title

    def __read_option(self, line_text, title, index) -> None:
        lines = self._script.nodes[title].lines
        name = ""
        text = ""

        if line_text.count(":") > 0:
            text = line_text[line_text.index(":") + 1 :].strip()
            name = line_text[line_text.index(">") : line_text.index(":")].strip()
        else:
            text = line_text[line_text.index(">") + 1 :].strip()

        if len(lines) > 0 and len(lines[len(lines) - 1].options) > 0:
            lines[len(lines) - 1].options.append(Option(text))
        else:
            line_node = Line("", index, "", [Option(text, name=name)])
            lines.append(line_node)

    def __read_jump(self, line_text, title, index, *, detour=False) -> None:
        lines = self._script.nodes[title].lines
        jump_to = line_text.strip()[line_text.index(" ") :].strip("> ")

        if (
            len(lines) == 0
            or lines[-1].jump is not None
            or (len(lines[-1].options) > 0 and lines[-1].options[-1].jump is not None)
        ):
            lines.append(Line("", index, "", [], jump=jump_to, detour=detour))
        elif len(lines[-1].options) == 0:
            lines[-1].jump = jump_to
            lines[-1].detour = detour
        else:
            lines[-1].options[-1].jump = jump_to
            lines[-1].options[-1].detour = detour

    def __read_dialogue(self, line_text, title, index) -> None:
        lines = self._script.nodes[title].lines

        if ":" in line_text:
            colon_index = line_text.index(":")
            line_node = Line(line_text[:colon_index].strip(), index, line_text[colon_index + 1 :].strip(), [])
            lines.append(line_node)
        else:
            line_node = Line("", index, line_text.strip(), [])
            lines.append(line_node)

    def load_file(self) -> None:
        self.validate_file()
        self.unvalidated_load_file()

    def unvalidated_load_file(self) -> None:
        # Loads the file and splits it
        dialogue = self._dialogue.load()
        lines_text = dialogue.split("\n")
        self._script = Script({})
        self._node = Node("", [])

        title = ""
        i = 0

        for line_text in lines_text:
            if (
                line_text.strip() == "" or line_text.strip()[:2] == "//"
            ):  # Check for blank lines and comments (and do not number line)
                continue
            # Check for the beginning of a block
            elif line_text.strip()[:7] == "title: ":
                title = self.__load_title(line_text)
                if len(self._script.nodes) == 1:  # Sets the first node as the starting point
                    self._node = self._script.nodes[title]
            elif line_text.strip() == "---":  # Beginning of section
                pass
            elif line_text.strip() == "===":  # End of section
                title = ""
            elif line_text.strip()[:2] == "->":  # Option
                self.__read_option(line_text, title, i)
            elif line_text.strip()[:7] == "<<jump ":  # Jump
                self.__read_jump(line_text, title, i)
            elif line_text.strip()[:9] == "<<detour ":  # Detour
                self.__read_jump(line_text, title, i, detour=True)
            # This should only be standard dialogue lines
            else:
                self.__read_dialogue(line_text, title, i)
            i += 1

    def set_node(self, title):
        if title not in self._script.nodes:
            YarnFormatError("Title " + title + " missing from yarn file")
        else:
            self._pos = -1
            self._node = self._script.nodes[title]

    def get_next_line(self, selected=-1) -> Line:
        cur_line = Line("", 0, "", [])
        if self._pos >= 0:
            cur_line = self._node.lines[self._pos]

        if cur_line.jump:
            if cur_line.detour:
                self._detour.append((self._node.title, cur_line.number))
            else:  # Jumping breaks off any open detours
                self._detour = []

            self.set_node(cur_line.jump)
            return self.get_next_line(-1)

        elif selected >= 0 and len(cur_line.options) > selected and cur_line.options[selected].jump:
            if cur_line.options[selected].detour:
                self._detour.append((self._node.title, cur_line.number))
            else:  # Jumping breaks off any open detours
                self._detour = []

            self.set_node(cur_line.options[selected].jump)
            return self.get_next_line(-1)

        self._pos += 1

        if self._pos >= len(self._node.lines):
            if len(self._detour) > 0:
                detour_loc = self._detour.pop()
                self.set_node(detour_loc[0])
                return self.get_next_line(detour_loc[1])
            else:
                next_line = Line("", 0, "", [], done=True)
                return next_line

        next_line = self._node.lines[self._pos]
        return next_line

    def validate_file(self):
        dialogue = self._dialogue.load()
        lines_text = dialogue.split("\n")

        row = 0
        title = ""
        just_in_title = False
        titles = [str]
        jump_tos = [(str, int)]

        for line_text in lines_text:
            row += 1

            if line_text.strip() == "":  # Check for blank lines
                continue
            elif line_text.strip()[:7] == "title: ":
                self.__validate_title(line_text, title, row, titles)
                just_in_title = True
            elif title == "" and line_text.strip()[:7] != "title: ":
                YarnFormatError("Expected title on line " + str(row))
            elif just_in_title and line_text.strip() != "---":
                YarnFormatError("--- required after title " + title)
            elif not just_in_title and line_text.strip() == "---":
                YarnFormatError("Improper --- placement on line " + str(row))
            elif just_in_title and line_text.strip() == "---":
                just_in_title = False
                continue
            elif line_text.strip() == "===":
                title = ""
            elif line_text.strip()[:6] == "<<jump" or line_text.strip()[:8] == "<<detour":
                self.__validate_jump(line_text, row)

        # Jumptos not actually being filled?
        self.__validate_jump_locations(jump_tos, titles)

    def __validate_title(self, line_text, title, row, titles):
        if title != "":
            YarnFormatError(
                "Previous title "
                + title
                + " not closed. Cannot parse title "
                + line_text[7:].strip()
                + " on line "
                + str(row)
            )
        else:
            title = line_text[7:].strip()
            titles.append(title)

    def __validate_jump(self, line_text, row):
        if ">" not in line_text:
            YarnFormatError("jump / detour command not closed on line " + str(row))
        jump_to = line_text.strip()[7:].strip("> ")
        if " " in jump_to or "\t" in jump_to:
            YarnFormatError("Invalid blank character in jump / detour to title on line " + str(row))

    def __validate_jump_locations(self, jump_tos, titles):
        for jump, row in jump_tos:
            for title in titles:
                if jump == title:
                    break
            YarnFormatError("Jump to unknown title " + str(jump) + " on line " + str(row))

    def get_talkers(self) -> list[str]:
        dialogue_parsed = self._dialogue.load()
        lines = dialogue_parsed.split("\n")
        talkers = []
        for line in lines:
            if ":" in line and line.strip()[:7] != "title: ":
                talker = line[: line.index(":")].strip()
                talker = talker.strip("-> ")
                if talker:
                    talkers.append(talker)
        return talkers
