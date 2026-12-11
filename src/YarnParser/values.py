"""Runtime value helpers shared by the Yarn program loader and the VM."""

from __future__ import annotations

import re

# Yarn's dynamic values are strings, numbers, booleans or null.
YarnValue = str | bool | float | int | None

_FORMAT_RE = re.compile(r"\{(\d+)(?::([^}]*))?\}")


def is_truthy(value: YarnValue) -> bool:
    """Return Yarn's notion of truthiness.

    The compiled instruction docs describe ``JUMP_IF_FALSE`` as jumping when
    the value is "not null, zero or false", so this deliberately treats an
    empty string as truthy.
    """
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return True


def normalise_variable_name(name: str) -> str:
    """Variable names in compiled programs are conventionally ``$name``."""
    return name if name.startswith("$") else f"${name}"


def format_line(text: str, substitutions: list[YarnValue]) -> str:
    """Substitute ``{0}``/``{0:N2}`` placeholders in a Yarn line.

    We intentionally do not use :meth:`str.format` directly because Yarn
    lines routinely contain literal braces that are not placeholders.
    """

    def replace(match: re.Match[str]) -> str:
        index = int(match.group(1))
        if index >= len(substitutions):
            return match.group(0)
        value = substitutions[index]
        spec = match.group(2) or ""
        return format(value, spec)

    return _FORMAT_RE.sub(replace, text)
