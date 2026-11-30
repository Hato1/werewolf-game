from dataclasses import dataclass

from my_game.werewolf.assets import DialogueFile


@dataclass
class Option:
    option: str
    jump: str | None = None


@dataclass
class Line:
    name: str
    dialogue: str
    options: list[Option]
    done: bool = False
    jump: str | None = None


@dataclass
class Node:
    title: str
    lines: list


class DialogueParser:
    def __init__(self, dialogue: DialogueFile):
        self.pos = -1
        self.dialogue = dialogue
        self.node = self.__find_read_node(self.dialogue, "Start")

    def __read_option(self, node, line):
        split_index = 0
        if line.count(":") > 0:
            split_index = line.index(":")
        else:
            split_index = line.index(">")

        if len(node.lines) > 0 and len(node.lines[len(node.lines) - 1].options) > 0:
            node.lines[len(node.lines) - 1].options.append(Option(line[split_index + 1 :].strip()))
        else:
            line_node = Line("", "", [Option(line[split_index + 1 :].strip())])
            node.lines.append(line_node)

    def __read_jump(self, node, line):
        jump_to = line.lower().strip()[7:].strip().strip(">")
        if len(node.lines) == 0:
            node.lines.append(Line("", "", [], jump=jump_to))
        elif len(node.lines[len(node.lines) - 1].options) == 0:
            node.lines[len(node.lines) - 1].jump = jump_to
        else:
            node.lines[len(node.lines) - 1].options[len(node.lines[len(node.lines) - 1].options) - 1].jump = jump_to

    def __find_read_node(self, dialogue_file: DialogueFile, title: str) -> Node:

        # Loads the file and splits it
        dialogue = dialogue_file.load()
        lines = dialogue.split("\n")

        # Sets up necessary variables
        node = Node(title, [])
        in_text = False

        for line in lines:
            if line.strip() == "":  # Check for blank lines
                continue
            # Check for the beginning of a block
            elif not in_text and line.strip()[:7] == "title: " and line[7:].strip().lower() == title.lower():
                in_text = True
            # Checks text within a block
            elif in_text:
                if line.strip() == "---":  # Beginning of section
                    continue
                elif line.strip() == "===":  # End of section
                    break
                elif line.strip()[:2] == "->":  # Option
                    self.__read_option(node, line)
                elif line.strip().lower()[:7] == "<<jump ":  # Jump
                    self.__read_jump(node, line)
                # This should only be standard dialogue lines
                else:
                    colon_index = line.index(":")
                    line_node = Line(line[:colon_index].strip(), line[colon_index + 1 :].strip(), [])
                    node.lines.append(line_node)
        self.pos = -1
        return node

    def get_next_line(self, selected=-1) -> Line:

        prior_line = Line("", "", [])
        if self.pos >= 0:
            prior_line = self.node.lines[self.pos]

        if prior_line.jump:
            self.node = self.__find_read_node(self.dialogue, prior_line.jump)
            return self.get_next_line(-1)
        elif selected >= 0 and len(prior_line.options) > selected and prior_line.options[selected].jump:
            self.node = self.__find_read_node(self.dialogue, prior_line.options[selected].jump)
            return self.get_next_line(-1)

        self.pos += 1

        if self.pos >= len(self.node.lines):
            line = Line("", "", [], done=True)
            return line

        line = self.node.lines[self.pos]
        return line

    def get_talker(self) -> str:
        for line in self.node.lines:
            if line.name != "player":
                return line.name
        return "player"
