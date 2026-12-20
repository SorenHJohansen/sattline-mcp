"""facts: compact projection of parser fact families."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping

from ..contracts import ProjectView, ToolContext
from ..errors import InputError
from ..parser_api import FactFamily, FactQueryError, FactRow, query_facts
from ..render import (
    clip_cell,
    compact_value,
    limit_argument,
    location,
    outcome_label,
    render,
)
from ..tool_registry import ToolSpec, object_schema
from ._shared import (
    PROJECT_SCHEMA,
    bool_argument,
    optional_string,
    project_argument,
    required_string,
)

DESCRIPTION = (
    "Query one policy-free fact family over the loaded project: storage-inventory, semantic-facts, "
    "journal-facts, event-facts, call-arguments, or parameter-bindings. Optional filters are unit, module "
    "selector, name, instance, formal, and unresolved_only. Returns compact rows with ownership, source "
    "location, selected payload fields, and non-resolved outcomes. This reports facts, not findings. "
    "Default 10 rows, maximum 50."
)

_FACT_FIELDS = (
    "display_path",
    "path",
    "name",
    "formal",
    "datatype",
    "instance_kind",
    "moduletype_name",
    "source_text",
    "literal_value",
    "value",
    "status",
    "access",
    "access_role",
    "call_kind",
    "direction",
    "modifiers",
    "const",
    "state",
)


def _schema() -> dict[str, object]:
    return object_schema(
        {
            "project": PROJECT_SCHEMA,
            "family": {
                "type": "string",
                "enum": [family.value for family in FactFamily],
            },
            "unit": {"type": "string", "minLength": 1},
            "module": {"type": "string", "minLength": 1},
            "name": {"type": "string", "minLength": 1},
            "instance": {"type": "string", "minLength": 1},
            "formal": {"type": "string", "minLength": 1},
            "unresolved_only": {"type": "boolean", "default": False},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
        },
        required=("family",),
    )


def _row(view: ProjectView, row: FactRow) -> str:
    program = row.program
    try:
        path = view.source_path_for_program(program) if program is not None else None
    except InputError:
        path = None
    parts = [location(path, row.line, row.column), clip_cell(row.kind)]
    payload = row.fields
    for key in _FACT_FIELDS:
        value = payload.get(key)
        if value is None or value == "" or value == [] or value == ():
            continue
        if type(value) is bool and not value:
            continue
        if key == "path" and payload.get("display_path"):
            continue
        rendered = compact_value(value)
        if rendered is not None:
            parts.append(f"{key}={rendered}")
    outcome = outcome_label(row.outcome)
    if outcome:
        parts.append(f"outcome={outcome}")
    return "  ".join(parts)


def _run(
    view: ProjectView,
    *,
    family: str,
    unit: str | None,
    module: str | None,
    name: str | None,
    instance: str | None,
    formal: str | None,
    unresolved_only: bool,
    limit: int,
) -> str:
    try:
        result = query_facts(
            view.project,
            family,
            unit=unit,
            module=module,
            name=name,
            instance=instance,
            formal=formal,
            unresolved_only=unresolved_only,
            limit=limit,
        )
    except FactQueryError as exc:
        raise InputError(str(exc)) from None
    rows = [_row(view, row) for row in result.rows]
    notes: list[str] = []
    if result.limit_truncated:
        notes.append("Row limit reached; raise limit (maximum 50) or narrow the filters.")
    if result.budget_exhausted:
        notes.append("The parser's storage expansion budget was exhausted; results may be incomplete.")
    if not rows:
        notes.append("No facts match these filters.")
    header = [f"project={view.name}  facts {family}: {result.count} row" + ("" if result.count == 1 else "s")]
    return render(header, rows, notes=notes)


async def _handle(args: Mapping[str, object], context: ToolContext) -> str:
    project = project_argument(args)
    family = required_string(args, "family")
    if family not in {item.value for item in FactFamily}:
        raise InputError("family must be one of " + ", ".join(item.value for item in FactFamily))
    unit = optional_string(args, "unit")
    module = optional_string(args, "module")
    name = optional_string(args, "name")
    instance = optional_string(args, "instance")
    formal = optional_string(args, "formal")
    unresolved_only = bool_argument(args, "unresolved_only", False)
    limit = limit_argument(args, "limit", 10, 50)

    async with context.sessions.use(project) as view:
        return await asyncio.to_thread(
            _run,
            view,
            family=family,
            unit=unit,
            module=module,
            name=name,
            instance=instance,
            formal=formal,
            unresolved_only=unresolved_only,
            limit=limit,
        )


TOOL = ToolSpec(
    name="facts",
    title="Query parser facts for a loaded project",
    description=DESCRIPTION,
    input_schema=_schema(),
    handler=_handle,
)
