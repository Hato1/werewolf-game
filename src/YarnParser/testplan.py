"""Parse and run Yarn Spinner ``.testplan`` files against the VM.

Upstream's test suite pairs each ``.yarn`` source with a ``.testplan`` that
lists the expected interleaving of lines, options, commands and selections.
Running those plans is the differential oracle for this package.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .vm import CommandEvent, LineEvent, VirtualMachine

_PAYLOAD_RE = re.compile(r"^(line|option|command):\s*`(.*)`\s*$")
_SELECT_RE = re.compile(r"^select:\s*(\d+)\s*$")


@dataclass
class Step:
    kind: str
    value: str | int


def parse_testplan(text: str) -> list[Step]:
    """Turn a testplan into an ordered list of expected events/actions."""
    steps: list[Step] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        payload = _PAYLOAD_RE.match(line)
        if payload:
            steps.append(Step(payload.group(1), payload.group(2)))
            continue

        selection = _SELECT_RE.match(line)
        if selection:
            steps.append(Step("select", int(selection.group(1))))
            continue

        raise ValueError(f"Unrecognised testplan line: {raw_line!r}")
    return steps


def run_testplan(vm: VirtualMachine, steps: list[Step], *, start_node: str | None = None) -> list[str]:
    """Run ``steps`` against ``vm`` and return a list of mismatch messages.

    An empty list means the plan passed. The VM is expected to start at
    ``start_node`` (or the program's first node).
    """
    if start_node is not None:
        vm.start_node = start_node

    vm.events.clear()
    vm.run()

    errors: list[str] = []
    state = _RunState(vm)
    index = 0

    while index < len(steps):
        step = steps[index]

        if step.kind in ("line", "command"):
            state.check_output(step, errors)
            index += 1
        elif step.kind == "option":
            index = state.check_options(steps, index, errors)
        elif step.kind == "select":
            if not state.select(step, errors):
                break
            index += 1
        else:
            errors.append(f"unknown step kind {step.kind!r}")
            index += 1

    return errors


class _RunState:
    """Mutable cursor over the VM's output stream during a testplan run."""

    def __init__(self, vm: VirtualMachine) -> None:
        self.vm = vm
        self.events = vm.drain_events()
        self.cursor = 0

    def check_output(self, step: Step, errors: list[str]) -> None:
        if self.cursor >= len(self.events):
            errors.append(f"expected {step.kind} {step.value!r}, but no further output was produced")
            return

        event = self.events[self.cursor]
        self.cursor += 1
        expected_type = LineEvent if step.kind == "line" else CommandEvent
        if not isinstance(event, expected_type):
            errors.append(f"expected {step.kind} {step.value!r}, got {event!r}")
        elif event.text != step.value:
            errors.append(f"expected {step.kind} {step.value!r}, got {event.text!r}")

    def check_options(self, steps: list[Step], index: int, errors: list[str]) -> int:
        expected: list[str] = []
        while index < len(steps) and steps[index].kind == "option":
            expected.append(str(steps[index].value))
            index += 1

        actual = [option.text for option in self.vm.options]
        if actual != expected:
            errors.append(f"expected options {expected!r}, got {actual!r}")
        return index

    def select(self, step: Step, errors: list[str]) -> bool:
        # Upstream testplans are 1-based; the VM API is 0-based.
        try:
            self.vm.select(int(step.value) - 1)
        except Exception as error:  # noqa: BLE001 - surfaced as a testplan mismatch
            errors.append(f"select {step.value} failed: {error}")
            return False

        self.events = self.vm.drain_events()
        self.cursor = 0
        return True
