"""A small, iterative Yarn Spinner 3.x virtual machine.

This is deliberately a *scaffold*: the instruction loop, value stack and
dispatch table are complete, and the core instruction set is implemented.
Instructions whose exact upstream semantics need a ground-truth fixture are
marked with ``TODO(verify)``.

The ``Instruction`` message in the vendored proto is a ``oneof``; each case is
dispatched to a method named after it (see ``_build_dispatch``).
"""

from __future__ import annotations

import inspect
import math
import random
import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .program import Program, initial_values
from .values import YarnValue, format_line, is_truthy, normalise_variable_name

_VISIT_PATTERNS = (
    re.compile(r"^\$Yarn\.Internal\.Visits?\.(.+)$"),
    re.compile(r"^\$visits_(.+)$"),
)

#: Functions provided by the reference runtime that this scaffold approximates.
_BUILTIN_ARITY: dict[str, int] = {
    "visited": 1,
    "visited_count": 1,
    "dice": 1,
    "round": 1,
    "floor": 1,
    "ceil": 1,
    "int": 1,
    "decimal": 1,
    "string": 1,
    "bool": 1,
    "random": 0,
    "random_range": 2,
}


class ExecutionError(RuntimeError):
    """Raised when the VM cannot continue executing a program."""


@dataclass
class LineEvent:
    text: str
    line_id: str


@dataclass
class CommandEvent:
    text: str


@dataclass
class OptionEvent:
    index: int
    text: str
    line_id: str
    available: bool = True


Event = LineEvent | CommandEvent


@dataclass
class _Option:
    text: str
    line_id: str
    destination: int
    available: bool


@dataclass
class _Frame:
    node: str
    pc: int


@dataclass
class _Candidate:
    content_id: str
    complexity: int
    destination: int


class VirtualMachine:
    """Executes compiled Yarn programs.

    Typical use::

        vm = VirtualMachine(program, start_node="Start")
        vm.run()
        for line in vm.drain_events():
            ...
        vm.select(0)          # choose the first currently shown option
    """

    def __init__(
        self,
        program: Program,
        *,
        start_node: str | None = None,
        max_steps: int = 1_000_000,
    ) -> None:
        self.program = program
        self.start_node = start_node
        self.max_steps = max_steps

        self._stack: list[YarnValue] = []
        self.variables: dict[str, YarnValue] = {}
        self.visits: dict[str, int] = {}

        self.current_node: str | None = None
        self.pc = 0

        self.paused = True
        self.finished = False

        self.events: list[Event] = []
        self._options: list[_Option] = []
        self._visible_options: list[_Option] = []
        self._saliency: list[_Candidate] = []

        self._node_stack: list[_Frame] = []
        self._detour_stack: list[_Frame] = []

        self._command_handlers: dict[str, Callable[..., Any]] = {}
        self._function_handlers: dict[str, tuple[Callable[..., Any], int]] = {}
        self._builtin_functions: dict[str, tuple[Callable[..., Any], int]] = {}
        self._install_builtins()

        self._dispatch = self._build_dispatch()

        for name, value in initial_values(program.proto):
            self.variables[normalise_variable_name(name)] = value

    # -- public API -------------------------------------------------------

    @property
    def stack(self) -> tuple[YarnValue, ...]:
        return tuple(self._stack)

    @property
    def options(self) -> list[OptionEvent]:
        return [
            OptionEvent(index=i, text=o.text, line_id=o.line_id, available=o.available)
            for i, o in enumerate(self._visible_options)
        ]

    def add_command_handler(self, command: str, handler: Callable[..., Any]) -> None:
        self._command_handlers[command] = handler

    def add_function_handler(
        self,
        name: str,
        handler: Callable[..., Any],
        arity: int | None = None,
    ) -> None:
        if arity is None:
            parameters = inspect.signature(handler).parameters.values()
            arity = len(
                [
                    parameter
                    for parameter in parameters
                    if parameter.default is inspect.Parameter.empty
                    and parameter.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                ]
            )
        self._function_handlers[name] = (handler, arity)

    def get_variable(self, name: str, default: YarnValue = None) -> YarnValue:
        return self.variables.get(normalise_variable_name(name), default)

    def set_variable(self, name: str, value: YarnValue) -> None:
        self.variables[normalise_variable_name(name)] = value

    def drain_events(self) -> list[Event]:
        events, self.events = self.events, []
        return events

    def run(self) -> VirtualMachine:
        """Run until execution is paused at options or the program finishes."""
        if self.finished:
            return self

        self.paused = False
        if self.current_node is None:
            self._start_node(self.start_node or self.program.start_node())

        steps = 0
        while not self.paused and not self.finished:
            node = self.program.node(self.current_node or "")
            if self.pc >= len(node.instructions):
                self._return_from_call()
                continue

            instruction = node.instructions[self.pc]
            self.pc += 1
            self._execute(instruction)

            steps += 1
            if steps > self.max_steps:
                raise ExecutionError(f"Exceeded {self.max_steps} instructions; the program may be stuck in a loop.")

        return self

    def select(self, index: int) -> VirtualMachine:
        """Pick the option at ``index`` from the currently shown options."""
        if not self.paused or not self._visible_options:
            raise ExecutionError("select() called while no options are being shown")
        if not 0 <= index < len(self._visible_options):
            raise ExecutionError(f"Option index {index} out of range (0-{len(self._visible_options) - 1})")

        option = self._visible_options[index]
        if not option.available:
            raise ExecutionError(f"Option {index} is not available")
        if option.destination < 0:
            # Yarn uses -1 for options that simply continue without jumping.
            self._options = []
            self._visible_options = []
            self.paused = False
            return self.run()

        self.pc = option.destination
        self._options = []
        self._visible_options = []
        return self.run()

    # -- instruction dispatch --------------------------------------------

    def _build_dispatch(self) -> dict[str, Callable[[Any], None]]:
        return {
            "jumpTo": self._jump_to,
            "peekAndJump": self._peek_and_jump,
            "runLine": self._run_line,
            "runCommand": self._run_command,
            "addOption": self._add_option,
            "showOptions": self._show_options,
            "pushString": self._push_string,
            "pushFloat": self._push_float,
            "pushBool": self._push_bool,
            "jumpIfFalse": self._jump_if_false,
            "pop": self._pop_instruction,
            "callFunc": self._call_func,
            "pushVariable": self._push_variable,
            "storeVariable": self._store_variable,
            "stop": self._stop,
            "runNode": self._run_node,
            "peekAndRunNode": self._peek_and_run_node,
            "detourToNode": self._detour_to_node,
            "peekAndDetourToNode": self._peek_and_detour_to_node,
            "return": self._return,
            "addSaliencyCandidate": self._add_saliency_candidate,
            "addSaliencyCandidateFromNode": self._add_saliency_candidate_from_node,
            "selectSaliencyCandidate": self._select_saliency_candidate,
        }

    def _execute(self, instruction: Any) -> None:
        case = instruction.WhichOneof("InstructionType")
        if case is None:
            raise ExecutionError("Encountered an empty instruction")
        handler = self._dispatch.get(case)
        if handler is None:
            raise ExecutionError(f"Instruction {case!r} is not implemented")
        handler(getattr(instruction, case))

    # -- stack helpers ----------------------------------------------------

    def _peek(self) -> YarnValue:
        if not self._stack:
            raise ExecutionError("Value stack underflow")
        return self._stack[-1]

    def _pop(self) -> YarnValue:
        if not self._stack:
            raise ExecutionError("Value stack underflow")
        return self._stack.pop()

    def _pop_substitutions(self, count: int) -> list[YarnValue]:
        if count < 0:
            raise ExecutionError(f"Invalid substitution count {count}")
        if count == 0:
            return []
        # TODO(verify): confirm push/pop order against an upstream fixture.
        values = [self._pop() for _ in range(count)]
        values.reverse()
        return values

    # -- node handling ----------------------------------------------------

    def _start_node(self, name: str) -> None:
        if not self.program.has_node(name):
            raise ExecutionError(f"Cannot run unknown node {name!r}")
        self.current_node = name
        self.pc = 0
        self.visits[name] = self.visits.get(name, 0) + 1

    def _restore_frame(self, frame: _Frame) -> None:
        self.current_node = frame.node
        self.pc = frame.pc

    def _return_from_call(self) -> None:
        if self._detour_stack:
            self._restore_frame(self._detour_stack.pop())
        elif self._node_stack:
            self._restore_frame(self._node_stack.pop())
        else:
            self.finished = True

    # -- instruction implementations -------------------------------------

    def _jump_to(self, message: Any) -> None:
        self.pc = message.destination

    def _peek_and_jump(self, _message: Any) -> None:
        value = self._peek()
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ExecutionError(f"peekAndJump expected a number, got {value!r}")
        self.pc = int(value)

    def _run_line(self, message: Any) -> None:
        substitutions = self._pop_substitutions(message.substitutionCount)
        text = format_line(self.program.line_text(message.lineID), substitutions)
        self.events.append(LineEvent(text=text, line_id=message.lineID))

    def _run_command(self, message: Any) -> None:
        substitutions = self._pop_substitutions(message.substitutionCount)
        text = format_line(message.commandText, substitutions)
        self.events.append(CommandEvent(text=text))
        handler = self._command_handlers.get(_command_name(text))
        if handler is None:
            return
        result = handler(*_command_args(text))
        if isinstance(result, str):
            self.events.append(LineEvent(text=result, line_id=""))

    def _add_option(self, message: Any) -> None:
        substitutions = self._pop_substitutions(message.substitutionCount)
        available = is_truthy(self._pop()) if message.hasCondition else True
        text = format_line(self.program.line_text(message.lineID), substitutions)
        self._options.append(
            _Option(
                text=text,
                line_id=message.lineID,
                destination=message.destination,
                available=available,
            )
        )

    def _show_options(self, _message: Any) -> None:
        # The dialogue runner only presents options whose condition passed;
        # unavailable options are dropped rather than shown greyed out.
        self._visible_options = [option for option in self._options if option.available]
        self._options = []
        self.paused = True

    def _push_string(self, message: Any) -> None:
        self._stack.append(message.value)

    def _push_float(self, message: Any) -> None:
        self._stack.append(message.value)

    def _push_bool(self, message: Any) -> None:
        self._stack.append(message.value)

    def _jump_if_false(self, message: Any) -> None:
        # The proto says "peeks", so the value is intentionally not popped.
        if not is_truthy(self._peek()):
            self.pc = message.destination

    def _pop_instruction(self, _message: Any) -> None:
        self._pop()

    def _call_func(self, message: Any) -> None:
        function = self._resolve_function(message.functionName)
        arguments = self._pop_substitutions(function[1])
        self._stack.append(function[0](*arguments))

    def _push_variable(self, message: Any) -> None:
        self._stack.append(self._lookup_variable(message.variableName))

    def _store_variable(self, message: Any) -> None:
        # The proto says "peeks ... and stores" for StoreVariableInstruction.
        self.variables[normalise_variable_name(message.variableName)] = self._peek()

    def _stop(self, _message: Any) -> None:
        self.finished = True

    def _run_node(self, message: Any) -> None:
        self._node_stack.append(_Frame(self.current_node or "", self.pc))
        self._start_node(message.nodeName)

    def _peek_and_run_node(self, _message: Any) -> None:
        node_name = self._peek()
        if not isinstance(node_name, str):
            raise ExecutionError(f"peekAndRunNode expected a string, got {node_name!r}")
        self._node_stack.append(_Frame(self.current_node or "", self.pc))
        self._start_node(node_name)

    def _detour_to_node(self, message: Any) -> None:
        self._detour_stack.append(_Frame(self.current_node or "", self.pc))
        self._start_node(message.nodeName)

    def _peek_and_detour_to_node(self, _message: Any) -> None:
        node_name = self._peek()
        if not isinstance(node_name, str):
            raise ExecutionError(f"peekAndDetourToNode expected a string, got {node_name!r}")
        self._detour_stack.append(_Frame(self.current_node or "", self.pc))
        self._start_node(node_name)

    def _return(self, _message: Any) -> None:
        if not self._detour_stack and not self._node_stack:
            raise ExecutionError("return instruction with an empty call stack")
        self._return_from_call()

    def _add_saliency_candidate(self, message: Any) -> None:
        condition = self._pop()
        if is_truthy(condition):
            self._saliency.append(_Candidate(message.contentID, message.complexityScore, message.destination))

    def _add_saliency_candidate_from_node(self, message: Any) -> None:
        # TODO(verify): complexity is derived from the node's headers upstream.
        self._saliency.append(_Candidate(message.nodeName, 0, message.destination))

    def _select_saliency_candidate(self, _message: Any) -> None:
        candidates, self._saliency = self._saliency, []
        if not candidates:
            self._stack.append(False)
            return
        best = max(candidates, key=lambda candidate: candidate.complexity)
        # TODO(verify): push order against the C# SelectSaliencyCandidate handler.
        self._stack.append(float(best.destination))
        self._stack.append(True)

    # -- variable and function resolution --------------------------------

    def _lookup_variable(self, name: str) -> YarnValue:
        key = normalise_variable_name(name)
        if key in self.variables:
            return self.variables[key]
        for pattern in _VISIT_PATTERNS:
            match = pattern.match(key)
            if match:
                return self.visits.get(match.group(1), 0)
        raise ExecutionError(f"Variable {name!r} has not been declared or assigned")

    def _resolve_function(self, name: str) -> tuple[Callable[..., Any], int]:
        if name in self._function_handlers:
            return self._function_handlers[name]
        if name in self._builtin_functions:
            return self._builtin_functions[name]
        raise ExecutionError(f"Function {name!r} is not registered")

    def _install_builtins(self) -> None:
        def visited(node_name: Any) -> int:
            return self.visits.get(str(node_name), 0)

        def dice(sides: Any) -> int:
            return random.randint(1, int(sides))

        def joined(name: str, func: Callable[..., Any]) -> None:
            self._builtin_functions[name] = (func, _BUILTIN_ARITY[name])

        joined("visited", visited)
        joined("visited_count", visited)
        joined("dice", dice)
        joined("round", lambda value: float(round(float(value))))
        joined("floor", lambda value: float(math.floor(float(value))))
        joined("ceil", lambda value: float(math.ceil(float(value))))
        joined("int", lambda value: int(float(value)))
        joined("decimal", float)
        joined("string", str)
        joined("bool", bool)
        joined("random", random.random)
        joined("random_range", lambda low, high: random.uniform(float(low), float(high)))


def _command_name(text: str) -> str:
    parts = _split_command(text)
    return parts[0] if parts else ""


def _command_args(text: str) -> list[str]:
    parts = _split_command(text)
    return parts[1:]


def _split_command(text: str) -> list[str]:
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()
