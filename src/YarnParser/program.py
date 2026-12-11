"""Loading and querying compiled Yarn Spinner programs (``.yarnc``)."""

from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path
from typing import IO

from .yarn_spinner_pb2 import Node as NodeProto  # type: ignore[attr-defined]
from .yarn_spinner_pb2 import Operand  # type: ignore[attr-defined]
from .yarn_spinner_pb2 import Program as ProgramProto  # type: ignore[attr-defined]


class ProgramError(RuntimeError):
    """Raised when a compiled program or its string table cannot be resolved."""


class Program:
    """A compiled Yarn program plus the string table used to resolve line IDs."""

    def __init__(
        self,
        proto: ProgramProto,
        string_table: dict[str, str] | None = None,
    ) -> None:
        self.proto = proto
        self.string_table: dict[str, str] = dict(string_table or {})

    # -- construction -----------------------------------------------------

    @classmethod
    def from_file(
        cls,
        yarnc: str | Path | IO[bytes],
        strings: str | Path | IO[str] | None = None,
    ) -> Program:
        """Load a ``.yarnc`` file and, optionally, a generated ``.csv`` table.

        Both arguments accept paths or already-open file objects. The compiled
        program must be read as bytes and the string table as text.
        """
        proto = ProgramProto()
        if isinstance(yarnc, (str, Path)):
            proto.ParseFromString(Path(yarnc).read_bytes())
        else:
            proto.ParseFromString(yarnc.read())

        table = load_string_table(strings) if strings is not None else {}
        return cls(proto, table)

    # -- program queries --------------------------------------------------

    @property
    def name(self) -> str:
        return self.proto.name

    @property
    def language_version(self) -> int:
        return self.proto.language_version

    @property
    def nodes(self) -> dict[str, NodeProto]:
        return self.proto.nodes

    def has_node(self, name: str) -> bool:
        return name in self.proto.nodes

    def node(self, name: str) -> NodeProto:
        try:
            return self.proto.nodes[name]
        except KeyError:
            raise ProgramError(f"Yarn program has no node named {name!r}") from None

    def start_node(self) -> str:
        """Return the node to run when none is given.

        Yarn itself leaves this to the game; ``Start`` is the conventional
        entry point, and protobuf map iteration order is not stable, so prefer
        it explicitly before falling back to the first node.
        """
        if "Start" in self.proto.nodes:
            return "Start"
        try:
            return next(iter(self.proto.nodes))
        except StopIteration:
            raise ProgramError("Yarn program contains no nodes") from None

    def header(self, node_name: str, key: str, default: str | None = None) -> str | None:
        for header in self.node(node_name).headers:
            if header.key == key:
                return header.value
        return default

    def tags(self, node_name: str) -> list[str]:
        value = self.header(node_name, "tags", "") or ""
        return [tag.strip() for tag in value.split() if tag.strip()]

    # -- string table -----------------------------------------------------

    def line_text(self, line_id: str) -> str:
        try:
            return self.string_table[line_id]
        except KeyError:
            raise ProgramError(
                f"No string table entry for line ID {line_id!r}. Pass a generated .csv file when loading the program."
            ) from None


def load_string_table(strings: str | Path | IO[str]) -> dict[str, str]:
    """Read the ``id,text,...`` CSV emitted by the Yarn Spinner compiler."""
    if isinstance(strings, (str, Path)):
        with Path(strings).open(newline="", encoding="utf-8-sig") as handle:
            return _read_string_table(handle)
    return _read_string_table(strings)


def _read_string_table(handle: IO[str]) -> dict[str, str]:
    reader = csv.DictReader(handle)
    if reader.fieldnames is None:
        raise ProgramError("String table CSV has no header row")
    missing = {"id", "text"} - set(reader.fieldnames)
    if missing:
        raise ProgramError(f"String table CSV is missing column(s): {', '.join(sorted(missing))}")
    return {row["id"]: row["text"] for row in reader if row.get("id")}


def operand_value(operand: Operand) -> str | bool | float | None:
    """Convert a protobuf ``Operand`` into a Python value."""
    kind = operand.WhichOneof("value")
    if kind is None:
        return None
    return getattr(operand, kind)


def initial_values(proto: ProgramProto) -> Iterable[tuple[str, str | bool | float | None]]:
    for name, operand in proto.initial_values.items():
        yield name, operand_value(operand)
