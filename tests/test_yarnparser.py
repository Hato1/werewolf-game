from __future__ import annotations

from pathlib import Path

from YarnParser.program import Program
from YarnParser.testplan import Step, parse_testplan, run_testplan
from YarnParser.vm import CommandEvent, Event, VirtualMachine
from YarnParser.yarn_spinner_pb2 import Header, Instruction, Node  # type: ignore[attr-defined]
from YarnParser.yarn_spinner_pb2 import Program as ProgramProto  # type: ignore[attr-defined]


def node(name: str, *instructions: Instruction) -> Node:
    compiled = Node(name=name, headers=[Header(key="title", value=name)])
    compiled.instructions.extend(instructions)
    return compiled


def program(*nodes: Node, string_table: dict[str, str] | None = None) -> Program:
    proto = ProgramProto(nodes={n.name: n for n in nodes})
    return Program(proto, string_table or {})


def line(line_id: str, count: int = 0) -> Instruction:
    return Instruction(runLine=Instruction.RunLineInstruction(lineID=line_id, substitutionCount=count))


def push_string(value: str) -> Instruction:
    return Instruction(pushString=Instruction.PushStringInstruction(value=value))


def push_bool(*, value: bool) -> Instruction:
    return Instruction(pushBool=Instruction.PushBoolInstruction(value=value))


def push_float(value: float) -> Instruction:
    return Instruction(pushFloat=Instruction.PushFloatInstruction(value=value))


def option(line_id: str, destination: int, *, has_condition: bool = False) -> Instruction:
    return Instruction(
        addOption=Instruction.AddOptionInstruction(
            lineID=line_id,
            destination=destination,
            substitutionCount=0,
            hasCondition=has_condition,
        )
    )


def show_options() -> Instruction:
    return Instruction(showOptions=Instruction.ShowOptionsInstruction())


def return_instruction() -> Instruction:
    instruction = Instruction()
    getattr(instruction, "return").SetInParent()
    return instruction


def stop() -> Instruction:
    return Instruction(stop=Instruction.StopInstruction())


def test_lines_and_peeked_jump() -> None:
    compiled = program(
        node(
            "Start",
            push_string("Ada"),
            line("greeting", count=1),
            push_bool(value=False),
            Instruction(jumpIfFalse=Instruction.JumpIfFalseInstruction(destination=5)),
            line("unreachable"),
            stop(),
        ),
        string_table={"greeting": "Hello {0}", "unreachable": "nope"},
    )

    vm = VirtualMachine(compiled).run()

    assert [event.text for event in vm.drain_events()] == ["Hello Ada"]
    assert vm.finished
    # jumpIfFalse peeks, so the condition is still on the stack.
    assert vm.stack == (False,)


def test_options_are_available_until_selected() -> None:
    compiled = program(
        node(
            "Start",
            option("yes", 3),
            option("no", 4),
            show_options(),
            line("chose_yes"),
            line("chose_no"),
            stop(),
        ),
        string_table={"yes": "Yes", "no": "No", "chose_yes": "picked yes", "chose_no": "picked no"},
    )

    vm = VirtualMachine(compiled).run()

    assert not vm.finished
    assert [o.text for o in vm.options] == ["Yes", "No"]
    assert vm.drain_events() == []

    vm.select(1)

    assert [event.text for event in vm.drain_events()] == ["picked no"]
    assert vm.finished


def test_unavailable_options_are_hidden() -> None:
    compiled = program(
        node(
            "Start",
            push_bool(value=False),
            option("hidden", 4, has_condition=True),
            option("shown", 5),
            show_options(),
            line("hidden_line"),
            line("shown_line"),
            stop(),
        ),
        string_table={"hidden": "Hidden", "shown": "Shown", "hidden_line": "x", "shown_line": "y"},
    )

    vm = VirtualMachine(compiled).run()

    assert [o.text for o in vm.options] == ["Shown"]
    vm.select(0)
    assert [event.text for event in vm.drain_events()] == ["y"]


def test_store_peeks_and_push_variable_reads_it() -> None:
    compiled = program(
        node(
            "Start",
            push_float(3.5),
            Instruction(storeVariable=Instruction.StoreVariableInstruction(variableName="$x")),
            Instruction(pop=Instruction.PopInstruction()),
            Instruction(pushVariable=Instruction.PushVariableInstruction(variableName="$x")),
            stop(),
        )
    )

    vm = VirtualMachine(compiled).run()

    assert vm.stack == (3.5,)
    assert vm.get_variable("x") == 3.5


def test_detour_returns_to_caller() -> None:
    compiled = program(
        node(
            "Start",
            Instruction(detourToNode=Instruction.DetourToNodeInstruction(nodeName="Sub")),
            line("after"),
            stop(),
        ),
        node("Sub", line("inside"), return_instruction()),
        string_table={"after": "after", "inside": "inside"},
    )

    vm = VirtualMachine(compiled, start_node="Start").run()

    assert [event.text for event in vm.drain_events()] == ["inside", "after"]


def test_run_node_implicitly_returns_at_end_of_node() -> None:
    compiled = program(
        node(
            "Start",
            Instruction(runNode=Instruction.RunNodeInstruction(nodeName="Sub")),
            line("after"),
            stop(),
        ),
        node("Sub", line("inside")),
        string_table={"after": "after", "inside": "inside"},
    )

    vm = VirtualMachine(compiled, start_node="Start").run()

    assert [event.text for event in vm.drain_events()] == ["inside", "after"]


def test_commands_are_emitted_and_dispatched() -> None:
    seen: list[tuple[str, ...]] = []
    compiled = program(
        node(
            "Start",
            Instruction(runCommand=Instruction.RunCommandInstruction(commandText="greet Ada", substitutionCount=0)),
            stop(),
        )
    )

    vm = VirtualMachine(compiled)
    vm.add_command_handler("greet", lambda *args: seen.append(args))
    vm.run()

    assert isinstance(vm.drain_events()[0], CommandEvent)
    assert seen == [("Ada",)]


def test_parse_example_testplan() -> None:
    plan = """line: `A: Hey, I'm a character in a script!`
line: `B: And I am too! You are talking to me!`
option: `What's going on`
option: `Um ok`
select: 1
line: `A: Why this is a demo of the script system!`
"""

    assert parse_testplan(plan) == [
        Step("line", "A: Hey, I'm a character in a script!"),
        Step("line", "B: And I am too! You are talking to me!"),
        Step("option", "What's going on"),
        Step("option", "Um ok"),
        Step("select", 1),
        Step("line", "A: Why this is a demo of the script system!"),
    ]


def test_run_testplan_uses_one_based_selection() -> None:
    compiled = program(
        node(
            "Start",
            line("hello"),
            option("a", 5),
            option("b", 6),
            show_options(),
            stop(),
            line("chose_a"),
            line("chose_b"),
            stop(),
        ),
        string_table={
            "hello": "hello",
            "a": "A",
            "b": "B",
            "chose_a": "chose a",
            "chose_b": "chose b",
        },
    )

    plan = parse_testplan(
        """line: `hello`
option: `A`
option: `B`
select: 2
line: `chose b`
"""
    )

    errors = run_testplan(VirtualMachine(compiled), plan)

    assert errors == []
    assert [event.text for event in vm_events(compiled)] == ["hello", "chose b"]


def vm_events(compiled: Program) -> list[Event]:
    vm = VirtualMachine(compiled).run()
    events = list(vm.drain_events())
    if vm.options:
        vm.select(1)
        events.extend(vm.drain_events())
    return events


def test_load_yarnc_and_string_table(tmp_path: Path) -> None:
    compiled = node("Start", line("hello"), stop())
    proto = ProgramProto(name="demo", language_version=3, nodes={"Start": compiled})

    yarnc_path = tmp_path / "story.yarnc"
    yarnc_path.write_bytes(proto.SerializeToString())
    csv_path = tmp_path / "story.csv"
    csv_path.write_text(
        "id,text,file,node,lineNumber\nhello,Hello there,story.yarn,Start,2\n",
        encoding="utf-8",
    )

    program = Program.from_file(yarnc_path, csv_path)

    assert program.name == "demo"
    assert program.language_version == 3
    assert program.line_text("hello") == "Hello there"
    assert program.tags("Start") == []
