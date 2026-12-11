"""Command-line entry point: ``python -m YarnParser``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .program import Program
from .testplan import parse_testplan, run_testplan
from .vm import VirtualMachine


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="YarnParser")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Play a compiled program interactively")
    run_parser.add_argument("yarnc", help="Path to a .yarnc file")
    run_parser.add_argument("--strings", help="Path to the generated .csv string table")
    run_parser.add_argument("--node", help="Node to start at (defaults to the first node)")

    plan_parser = subparsers.add_parser("testplan", help="Run a .testplan against a program")
    plan_parser.add_argument("yarnc")
    plan_parser.add_argument("testplan")
    plan_parser.add_argument("--strings")
    plan_parser.add_argument("--node")

    dump_parser = subparsers.add_parser("dump", help="Print the decoded program")
    dump_parser.add_argument("yarnc")

    args = parser.parse_args(argv)

    if args.command == "dump":
        print(Program.from_file(args.yarnc).proto)
        return 0

    if args.command == "run":
        program = Program.from_file(args.yarnc, args.strings)
        return _run_interactive(program, args.node)

    program = Program.from_file(args.yarnc, args.strings)
    steps = parse_testplan(Path(args.testplan).read_text(encoding="utf-8"))
    vm = VirtualMachine(program)
    errors = run_testplan(vm, steps, start_node=args.node)
    if errors:
        print(f"{len(errors)} mismatch(es):")
        for error in errors:
            print(f"  - {error}")
        return 1
    print("testplan passed")
    return 0


def _run_interactive(program: Program, start_node: str | None) -> int:
    vm = VirtualMachine(program, start_node=start_node)
    vm.run()

    while True:
        for event in vm.drain_events():
            print(event.text)

        if vm.finished:
            return 0

        options = vm.options
        if not options:
            return 0

        for option in options:
            print(f"[{option.index}] {option.text}")

        try:
            choice = int(input("> "))
        except EOFError, KeyboardInterrupt:
            return 0
        except ValueError:
            print("Please enter a number.")
            continue

        try:
            vm.select(choice)
        except Exception as error:  # noqa: BLE001 - interactive CLI
            print(f"Could not select option: {error}")


if __name__ == "__main__":
    sys.exit(main())
