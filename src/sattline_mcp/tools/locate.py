"""locate: deterministic lookup of declarations, positions, and module paths."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping

from ..contracts import ProjectView, ToolContext
from ..errors import InputError
from ..parser_api import (
    PatternSyntaxError,
    ResolvedDefinition,
    SymbolKind,
    parse_structural_pattern,
    search_structural,
)
from ..render import clip_cell, enum_value, limit_argument, render
from ..tool_registry import ToolSpec, object_schema
from ._shared import (
    PROJECT_SCHEMA,
    optional_int,
    optional_string,
    program_location,
    project_argument,
    structural_row,
)

DESCRIPTION = (
    "Locate a declaration or module by a deterministic lookup. Use match=name for an exact identifier "
    "(the language fold applies), match=suffix for names ending with query, match=module for a parser "
    "module selector, or match=position with file, line, and optional column. Returns location-first "
    "rows in parser order. It does not fuzzy-match prose; use search with an AST node and field pattern "
    "for structure. Default 5 rows, maximum 25."
)


def _schema() -> dict[str, object]:
    return object_schema(
        {
            "project": PROJECT_SCHEMA,
            "match": {
                "type": "string",
                "enum": ["name", "suffix", "module", "position"],
                "default": "name",
            },
            "query": {
                "type": "string",
                "minLength": 1,
                "description": "Identifier, suffix, or module selector for name, suffix, and module modes.",
            },
            "file": {"type": "string", "description": "Absolute loaded source path for position mode."},
            "line": {"type": "integer", "minimum": 1, "description": "One-based source line for position mode."},
            "column": {"type": "integer", "minimum": 1, "description": "Optional one-based column for position mode."},
            "kind": {
                "type": "string",
                "enum": [member.value for member in SymbolKind],
                "description": "Optional declaration kind filter for name and suffix modes.",
            },
            "limit": {"type": "integer", "minimum": 1, "maximum": 25, "default": 5},
        }
    )


def _definition_row(view: ProjectView, definition: ResolvedDefinition) -> str:
    span = definition.span
    line = span.line if span is not None else None
    column = span.column if span is not None else None
    parts = [
        program_location(view, definition.program, line, column),
        enum_value(definition.kind),
        clip_cell(definition.name),
    ]
    if definition.module_path:
        parts.append("module=" + ".".join(definition.module_path))
    if definition.field_path:
        parts.append("field=" + ".".join(definition.field_path))
    return "  ".join(parts)


def _position_run(
    view: ProjectView,
    *,
    file: str | None,
    line: int | None,
    column: int | None,
    limit: int,
) -> str:
    if file is None or line is None:
        raise InputError("match=position requires file and line")
    if line < 1 or (column is not None and column < 1):
        raise InputError("line and column must be positive integers")
    file_key = view.parser_file_key(file)
    try:
        found = view.index.definitions_at(file_key, line, column)
    except ValueError as exc:
        raise InputError(str(exc)) from None
    total = len(found)
    shown = found[:limit]
    rows = [_definition_row(view, item) for item in shown]
    notes: list[str] = []
    if total > limit:
        notes.append(f"Showing {limit} of {total} matches; raise limit (maximum 25) or narrow the query.")
    if not total:
        notes.append("No declaration covers this position. Use related for references at the position.")
    header = [
        f"project={view.name}  locate position {clip_cell(file)}:{line}: {total} match" + ("" if total == 1 else "es")
    ]
    return render(header, rows, notes=notes)


def _run(
    view: ProjectView,
    *,
    mode: str,
    query: str | None,
    file: str | None,
    line: int | None,
    column: int | None,
    kind: SymbolKind | None,
    limit: int,
) -> str:
    if mode == "position":
        return _position_run(view, file=file, line=line, column=column, limit=limit)

    if query is None:
        raise InputError(f"match={mode} requires query")
    if mode == "module":
        pattern_json = json.dumps({"node": "ModuleDef"})
        try:
            pattern = parse_structural_pattern(pattern_json)
            found = search_structural(
                view.project,
                pattern,
                module=query,
                limit=limit + 1,
                resolve=False,
            )
        except (PatternSyntaxError, ValueError) as exc:
            raise InputError(str(exc)) from None
        matches = list(found.matches)
        has_more = len(matches) > limit
        shapes = matches[:limit]
        rows = [structural_row(view, match) for match in shapes]
        notes: list[str] = []
        if has_more:
            notes.append(f"Showing {limit} module definition matches; raise limit (maximum 25) or narrow the selector.")
        if not shapes:
            notes.append("No loaded module definition matches this module selector.")
        header = [
            f"project={view.name}  locate module {clip_cell(query)!s}: "
            + ("more than " if has_more else "")
            + f"{len(shapes) if not has_more else limit} match"
            + ("" if len(shapes) == 1 and not has_more else "es")
        ]
        return render(header, rows, notes=notes)

    try:
        if mode == "name":
            found = view.index.definitions_of(query, kind=kind)
        else:
            found = view.index.definitions_by_suffix(query, kind=kind)
    except ValueError as exc:
        raise InputError(str(exc)) from None
    total = len(found)
    shown = found[:limit]
    rows = [_definition_row(view, item) for item in shown]
    notes: list[str] = []
    if total > limit:
        notes.append(f"Showing {limit} of {total} matches; raise limit (maximum 25) or narrow the query.")
    if not total:
        notes.append("No declaration matches. Check the spelling or use search with a structural pattern.")
    header = [f"project={view.name}  locate {mode} {clip_cell(query)}: {total} match" + ("" if total == 1 else "es")]
    return render(header, rows, notes=notes)


async def _handle(args: Mapping[str, object], context: ToolContext) -> str:
    project = project_argument(args)
    mode = args.get("match", "name")
    if not isinstance(mode, str) or mode not in {"name", "suffix", "module", "position"}:
        raise InputError("match must be one of name, suffix, module, position")
    limit = limit_argument(args, "limit", 5, 25)
    kind_value = optional_string(args, "kind")
    kind: SymbolKind | None = None
    if kind_value is not None:
        try:
            kind = SymbolKind(kind_value)
        except ValueError:
            raise InputError("kind must be one of " + ", ".join(member.value for member in SymbolKind)) from None

    query = optional_string(args, "query")
    file = optional_string(args, "file")
    line = optional_int(args, "line")
    column = optional_int(args, "column")

    async with context.sessions.use(project) as view:
        return await asyncio.to_thread(
            _run,
            view,
            mode=mode,
            query=query,
            file=file,
            line=line,
            column=column,
            kind=kind,
            limit=limit,
        )


TOOL = ToolSpec(
    name="locate",
    title="Locate a declaration, position, or module",
    description=DESCRIPTION,
    input_schema=_schema(),
    handler=_handle,
)
