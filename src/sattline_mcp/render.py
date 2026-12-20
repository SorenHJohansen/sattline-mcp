"""Shared, low-level agent-facing text rendering."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import cast

from .errors import InputError

DEFAULT_BUDGET = 12000
CELL_WIDTH = 180
SOURCE_LINE_WIDTH = 600


def clip_cell(value: object, width: int = CELL_WIDTH) -> str:
    text = " ".join(str(value).split())
    text = text.replace("|", "/")
    if len(text) > width:
        return text[: max(0, width - 16)].rstrip() + " [shortened]"
    return text


def clip_source_line(text: str, width: int = SOURCE_LINE_WIDTH) -> str:
    if len(text) > width:
        return text[: max(0, width - 18)].rstrip() + " [line shortened]"
    return text.replace("\t", "    ")


def inline_source(text: str | None) -> str:
    if text is None:
        return ""
    return clip_cell(text.replace("\r", "\\r").replace("\n", "\\n"), width=CELL_WIDTH)


def location(path: str | None, line: int | None, column: int | None = None) -> str:
    if not path:
        return "-"
    if line is None:
        return path
    if column is None:
        return f"{path}:{line}"
    return f"{path}:{line}:{column}"


def enum_value(value: object) -> str:
    raw = getattr(value, "value", value)
    return str(raw)


def outcome_label(outcome: object | None) -> str:
    if outcome is None:
        return ""
    kind = enum_value(getattr(outcome, "kind", ""))
    reason = enum_value(getattr(outcome, "reason", ""))
    if kind in {"", "resolved"} and reason in {"", "none"}:
        return ""
    if reason in {"", "none"}:
        return kind
    return f"{kind}/{reason}"


def compact_value(value: object, *, width: int = 100) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float, str)):
        return clip_cell(value, width=width)
    if isinstance(value, (tuple, list)):
        if not value:
            return None
        return clip_cell("/".join(str(part) for part in cast("Sequence[object]", value)), width=width)
    if isinstance(value, dict):
        if not value:
            return None
        return clip_cell(
            ",".join(
                f"{key}={compact_value(item, width=50)}" for key, item in cast("Mapping[object, object]", value).items()
            ),
            width=width,
        )
    return clip_cell(value, width=width)


def fit_rows(
    rows: Iterable[str],
    *,
    budget: int = DEFAULT_BUDGET,
    overhead: int = 0,
) -> tuple[list[str], int, int]:
    """Keep whole rows until the character budget is reached."""
    kept: list[str] = []
    used = overhead
    all_rows = list(rows)
    dropped = 0
    for index, row in enumerate(all_rows):
        cost = len(row) + 1
        if used + cost > budget:
            dropped = len(all_rows) - index
            break
        kept.append(row)
        used += cost
    return kept, used, dropped


def render(
    header: Sequence[str],
    rows: Sequence[str],
    *,
    notes: Sequence[str] = (),
    budget: int = DEFAULT_BUDGET,
) -> str:
    head = list(header)
    overhead = sum(len(line) + 1 for line in head) + sum(len(line) + 1 for line in notes)
    kept, _, dropped = fit_rows(rows, budget=budget, overhead=overhead)
    footer = list(notes)
    if dropped:
        footer.append(f"[response budget reached: omitted {dropped} rendered rows; narrow the query or raise limit]")
    lines = [*head, *kept, *footer]
    return "\n".join(lines).rstrip() + "\n"


def limit_argument(args: Mapping[str, object], name: str, default: int, maximum: int) -> int:
    value = args.get(name, default)
    if type(value) is not int or value < 1 or value > maximum:
        raise InputError(f"{name} must be an integer from 1 to {maximum}")
    return value


def split_words(value: str) -> tuple[str, ...]:
    return tuple(part for part in re.split(r"[,/]", value) if part.strip())
