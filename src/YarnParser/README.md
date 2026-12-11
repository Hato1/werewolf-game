# YarnParser

Python scaffolding for loading and running **compiled Yarn Spinner 3.x programs**
(`.yarnc`), plus a runner for upstream's `.testplan` conformance files.

> **Status: scaffold.** The loader, iterative instruction loop, value stack and
> dispatch table are complete. The common instruction set works; a few
> semantics that only exist in Yarn Spinner's C# runtime are marked
> `TODO(verify)` in `vm.py`. Treat this as a foundation to finish against a
> ground-truth corpus, not a drop-in replacement for the official runtime.

This package does **not** parse `.yarn` source. Compile it with the official
[Yarn Spinner Console](https://github.com/YarnSpinnerTool/YarnSpinner-Console):

```sh
ysc compile story.yarn -n story.yarnc -t story.csv
```

## Layout

| File | Purpose |
| --- | --- |
| `yarn_spinner.proto` | Vendored proto (see pinned commit below). |
| `yarn_spinner_pb2.py` | Generated bindings (`protoc`). Do not edit. |
| `program.py` | `Program`: load `.yarnc`, resolve line IDs from the CSV. |
| `vm.py` | `VirtualMachine`: iterative oneof dispatch, stack, variables, options, detours. |
| `values.py` | Value helpers: truthiness, `$variable` normalisation, `{0}` formatting. |
| `testplan.py` | Parse/run upstream `.testplan` files. |
| `__main__.py` | `python -m YarnParser` CLI. |

## Pinned upstream

`yarn_spinner.proto` is copied from `YarnSpinnerTool/YarnSpinner` at commit
[`96a0e53835d6224cedeacb29f893fc9f8c293138`](https://github.com/YarnSpinnerTool/YarnSpinner/blob/96a0e53835d6224cedeacb29f893fc9f8c293138/YarnSpinner/yarn_spinner.proto)
(`YarnSpinner/yarn_spinner.proto`). Pin this commit when comparing behaviour.

Regenerate the bindings after changing the proto:

```sh
uv run python -m grpc_tools.protoc \
  -I src/YarnParser \
  --python_out=src/YarnParser \
  src/YarnParser/yarn_spinner.proto
```

`protobuf` is a runtime dependency; `grpcio-tools` is a dev dependency.

## Usage

```python
from YarnParser import Program, VirtualMachine

program = Program.from_file("story.yarnc", "story.csv")
vm = VirtualMachine(program, start_node="Start")

vm.run()
for event in vm.drain_events():
    print(event.text)

if vm.options:
    for option in vm.options:
        print(f"[{option.index}] {option.text}")
    vm.select(0)
```

Command and function handlers mirror the upstream API:

```python
vm.add_command_handler("walk", lambda character, place: ...)
vm.add_function_handler("luck", lambda: 7, arity=0)
```

### CLI

```sh
uv run python -m YarnParser run story.yarnc --strings story.csv --node Start
uv run python -m YarnParser testplan story.yarnc Tests/Example.testplan --strings story.csv
uv run python -m YarnParser dump story.yarnc
```

## Instruction status

| Instruction | Status |
| --- | --- |
| `jumpTo`, `peekAndJump`, `jumpIfFalse`, `pop` | Implemented |
| `pushString`, `pushFloat`, `pushBool` | Implemented |
| `pushVariable`, `storeVariable`, `callFunc` | Implemented (small builtin set) |
| `runLine`, `runCommand`, `addOption`, `showOptions` | Implemented |
| `stop`, `runNode`, `peekAndRunNode` | Implemented |
| `detourToNode`, `peekAndDetourToNode`, `return` | Implemented (verify frame semantics) |
| `addSaliencyCandidate`, `addSaliencyCandidateFromNode`, `selectSaliencyCandidate` | **Approximate** — needs upstream tie-breaking/frame details |
| `InstructionV1` (legacy flat opcodes) | **Not handled** — convert/compile to the typed format |

## Semantics worth knowing

These follow the proto comments and are easy to get wrong:

- **`jumpIfFalse` peeks**, it does not pop the condition.
- **`storeVariable` peeks**, it does not pop the value.
- **Substitutions** are popped and then reversed before `{0}`-style formatting.
- **Testplan `select:` indices are 1-based**; the Python VM API is 0-based
  (`run_testplan` converts for you).
- **Unavailable options are hidden** at `showOptions`; the upstream runtime can
  optionally show them greyed out.
- **`Program.start_node` prefers a node titled `Start`**, because protobuf map
  iteration order is not stable.

## Roadmap

1. Wire the upstream `Tests/*.testplan` corpus through `ysc` and make it the CI
   oracle.
2. Finish saliency selection (complexity scoring, tie-breaking, node headers).
3. Node groups / `$Yarn.Internal.*` visit tracking and `visited()` parity.
4. Localisation: line-ID generation, tags, and string-table variants.
5. Enums, `<<once>>`, line groups, and markup parsing.
6. Async command handlers (the `<<wait>>` / coroutine distinction).
