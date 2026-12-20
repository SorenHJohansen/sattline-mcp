"""search: conservative structural patterns over loaded AST nodes."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from typing import cast

from ..contracts import ProjectView, ToolContext
from ..errors import InputError
from ..parser_api import (
    PatternSyntaxError,
    parse_structural_pattern,
    search_structural,
    structural_node_catalog,
)
from ..render import clip_cell, limit_argument, render
from ..tool_registry import ToolSpec, object_schema
from ._shared import (
    PROJECT_SCHEMA,
    bool_argument,
    optional_string,
    project_argument,
    required_string,
    structural_row,
)

DESCRIPTION = (
    "Search loaded ASTs for one conservative structural pattern. Give node (an AST node kind) and optional "
    "fields (nested field constraints, {'length': N}, or {'items': [...]}); this is not natural-language "
    "or regex search. Optional unit, module selector, and name filters apply. Set catalog=true to list node "
    "kinds and their allowed fields, optionally filtered by node. resolve=false skips resolution evidence. "
    "Default 10 rows, maximum 50."
)


def _schema() -> dict[str, object]:
    return object_schema(
        {
            "project": PROJECT_SCHEMA,
            "catalog": {
                "type": "boolean",
                "default": False,
                "description": "List node kinds and fields instead of searching.",
            },
            "node": {
                "type": "string",
                "minLength": 1,
                "description": "AST node kind, or a node kind to inspect with catalog=true.",
            },
            "fields": {
                "type": "object",
                "description": "Optional mapping from field name to a nested pattern, scalar, length, or items constraint.",
                "additionalProperties": True,
            },
            "unit": {"type": "string", "minLength": 1, "description": "Optional loaded unit key or name."},
            "module": {"type": "string", "minLength": 1, "description": "Optional parser module selector."},
            "name": {"type": "string", "minLength": 1, "description": "Optional parser name filter."},
            "resolve": {
                "type": "boolean",
                "default": True,
                "description": "Include resolved targets and outcomes when the pattern needs them.",
            },
            "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
        }
    )


def _run_catalog(view: ProjectView, node_filter: str | None) -> str:
    catalog_rows = structural_node_catalog()
    selected = [node_filter] if node_filter is not None else sorted(catalog_rows)
    unknown = [name for name in selected if name not in catalog_rows]
    if unknown:
        raise InputError(f"Unknown AST node {unknown[0]!r}. Use catalog=true without node to list all node kinds.")
    rows = [f"{name}: {', '.join(catalog_rows[name]) if catalog_rows[name] else '(no fields)'}" for name in selected]
    header = [f"project={view.name}  search catalog: {len(rows)} node kind" + ("" if len(rows) == 1 else "s")]
    return render(header, rows, budget=40000)


def _run_search(
    view: ProjectView,
    *,
    node: str,
    fields: dict[str, object] | None,
    unit: str | None,
    module: str | None,
    name: str | None,
    resolve: bool,
    limit: int,
) -> str:
    pattern_data: dict[str, object] = {"node": node}
    if fields is not None:
        pattern_data["fields"] = fields
    try:
        pattern = parse_structural_pattern(json.dumps(pattern_data, allow_nan=False))
        result = search_structural(
            view.project,
            pattern,
            unit=unit,
            module=module,
            name=name,
            limit=limit + 1,
            resolve=resolve,
        )
    except (PatternSyntaxError, ValueError) as exc:
        raise InputError(str(exc)) from None
    matches = list(result.matches)
    has_more = len(matches) > limit
    shown = matches[:limit]
    rows = [structural_row(view, match) for match in shown]
    filters: list[str] = []
    if unit is not None:
        filters.append(f"unit={clip_cell(unit)}")
    if module is not None:
        filters.append(f"module={clip_cell(module)}")
    if name is not None:
        filters.append(f"name={clip_cell(name)}")
    header = [
        f"project={view.name}  search node={clip_cell(node)}"
        + (f" filters={' '.join(filters)}" if filters else "")
        + f" resolve={'true' if resolve else 'false'}: showing {len(shown)} match"
        + ("" if len(shown) == 1 else "es")
    ]
    notes: list[str] = []
    if has_more:
        notes.append("More matches exist; narrow the pattern or unit/module/name filter, or raise limit (maximum 50).")
    if not shown:
        notes.append(
            "No loaded AST node matches this pattern. Use catalog=true to inspect node kinds and allowed fields."
        )
    return render(header, rows, notes=notes)


async def _handle(args: Mapping[str, object], context: ToolContext) -> str:
    project = project_argument(args)
    catalog = bool_argument(args, "catalog", False)
    node_filter = optional_string(args, "node")
    limit = limit_argument(args, "limit", 10, 50)

    async with context.sessions.use(project) as view:
        if catalog:
            return await asyncio.to_thread(_run_catalog, view, node_filter)
        node = required_string(args, "node")
        raw_fields = args.get("fields")
        if raw_fields is not None and not isinstance(raw_fields, dict):
            raise InputError("fields must be a JSON object")
        fields = cast("dict[str, object] | None", raw_fields)
        unit = optional_string(args, "unit")
        module = optional_string(args, "module")
        name = optional_string(args, "name")
        resolve = bool_argument(args, "resolve", True)
        return await asyncio.to_thread(
            _run_search,
            view,
            node=node,
            fields=fields,
            unit=unit,
            module=module,
            name=name,
            resolve=resolve,
            limit=limit,
        )


TOOL = ToolSpec(
    name="search",
    title="Search loaded ASTs with a structural pattern",
    description=DESCRIPTION,
    input_schema=_schema(),
    handler=_handle,
)
