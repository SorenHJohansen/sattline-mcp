"""show_source: bounded, numbered source windows from a pinned generation."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping

from ..contracts import ProjectView, ToolContext
from ..errors import InputError
from ..parser_api import split_source_lines
from ..render import clip_source_line, limit_argument, render
from ..tool_registry import ToolSpec, object_schema
from ._shared import (
    PROJECT_SCHEMA,
    optional_int,
    project_argument,
    required_int,
    required_string,
)

DESCRIPTION = (
    "Read numbered source lines around a location returned by locate, search, related, contract, or review. "
    "The file must be a loaded source in the project. Returns the exact original text the parser used, "
    "with the requested line marked. lines is the total window size (default 10, maximum 80), with "
    "before lines preceding the target (default 3)."
)


def _schema() -> dict[str, object]:
    return object_schema(
        {
            "project": PROJECT_SCHEMA,
            "file": {"type": "string", "description": "Absolute loaded source path."},
            "line": {"type": "integer", "minimum": 1, "description": "One-based target line."},
            "column": {"type": "integer", "minimum": 1, "description": "Optional target column from a location."},
            "lines": {"type": "integer", "minimum": 1, "maximum": 80, "default": 10},
            "before": {"type": "integer", "minimum": 0, "maximum": 40, "default": 3},
        },
        required=("file", "line"),
    )


def _run(
    view: ProjectView,
    *,
    file: str,
    line: int,
    column: int | None,
    count: int,
    before: int,
) -> str:
    canonical = view.resolve_loaded_file(file)
    source = view.read_source(canonical)
    source_lines = list(split_source_lines(source))
    total = len(source_lines)
    if line > total:
        raise InputError(f"line {line} is outside {canonical}; the file has {total} lines")
    start = max(1, line - before)
    end = min(total, start + count - 1)
    if end - start + 1 < count:
        start = max(1, end - count + 1)
    width = len(str(end))
    rows: list[str] = []
    for number in range(start, end + 1):
        marker = ">" if number == line else " "
        text = clip_source_line(source_lines[number - 1])
        rows.append(f"{marker} {number:>{width}} | {text}")
    target = f"{canonical}:{line}" + (f":{column}" if column is not None else "")
    header = [f"project={view.name}  source {target}  lines {start}-{end} of {total}"]
    return render(header, rows)


async def _handle(args: Mapping[str, object], context: ToolContext) -> str:
    project = project_argument(args)
    file = required_string(args, "file")
    line = required_int(args, "line")
    column = optional_int(args, "column")
    count = limit_argument(args, "lines", 10, 80)
    raw_before = args.get("before", 3)
    if type(raw_before) is not int:
        raise InputError("before must be an integer")
    before = raw_before
    if line < 1 or (column is not None and column < 1):
        raise InputError("line and column must be positive integers")
    if before < 0 or before > 40:
        raise InputError("before must be an integer from 0 to 40")

    async with context.sessions.use(project) as view:
        return await asyncio.to_thread(
            _run,
            view,
            file=file,
            line=line,
            column=column,
            count=count,
            before=before,
        )


TOOL = ToolSpec(
    name="show_source",
    title="Read source around a location",
    description=DESCRIPTION,
    input_schema=_schema(),
    handler=_handle,
)
