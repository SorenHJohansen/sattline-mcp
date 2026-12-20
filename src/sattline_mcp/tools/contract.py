"""contract: summary or detail view of one module definition or instance."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping

from ..contracts import ProjectView, ToolContext
from ..errors import InputError
from ..parser_api import (
    ContractOptionError,
    ContractQueryError,
    module_contract,
)
from ..render import (
    clip_cell,
    compact_value,
    enum_value,
    limit_argument,
    location,
    outcome_label,
    render,
)
from ..tool_registry import ToolSpec, object_schema
from ._shared import PROJECT_SCHEMA, optional_string, project_argument, required_string

DESCRIPTION = (
    "Summarize the parser contract of one loaded module definition or concrete instance. Select unit and "
    "optional module selector, instance path, or formal name. view=summary returns outcome counts, "
    "unresolved totals by reason, and budget state; view=full adds formals, variables, mappings, child "
    "instances, and unresolved rows. This is a policy-free contract, not findings. limit controls shown "
    "unresolved details in full view (default 10, maximum 50)."
)


def _schema() -> dict[str, object]:
    return object_schema(
        {
            "project": PROJECT_SCHEMA,
            "unit": {"type": "string", "minLength": 1, "description": "Loaded unit key or name."},
            "module": {"type": "string", "minLength": 1, "description": "Optional parser module selector."},
            "instance": {"type": "string", "minLength": 1, "description": "Optional concrete instance path."},
            "formal": {"type": "string", "minLength": 1, "description": "Optional formal parameter name filter."},
            "view": {"type": "string", "enum": ["summary", "full"], "default": "summary"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
        },
        required=("unit",),
    )


def _span_location(view: ProjectView, contract: object, span: object) -> str:
    program = getattr(contract, "program", None)
    path = None
    if program:
        try:
            path = view.source_path_for_program(program)
        except InputError:
            path = None
    line = getattr(span, "line", None) if span is not None else None
    column = getattr(span, "column", None) if span is not None else None
    return location(path, line, column)


def _flags(item: object) -> list[str]:
    parts: list[str] = []
    modifiers = getattr(item, "modifiers", ())
    if modifiers:
        parts.append("modifiers=" + ",".join(enum_value(value) for value in modifiers))
    for name in ("const", "state", "is_global", "opsave", "generated"):
        if getattr(item, name, False):
            parts.append(name)
    return parts


def _summary_line(contract: object) -> str:
    summary = getattr(contract, "summary", None)
    outcomes = getattr(summary, "outcomes", ()) if summary is not None else ()
    counts = [
        f"{enum_value(getattr(item, 'kind', ''))}/{enum_value(getattr(item, 'reason', ''))}:{getattr(item, 'count', 0)}"
        for item in outcomes
        if getattr(item, "count", 0)
    ]
    parts = ["summary outcomes=" + (", ".join(counts) if counts else "none")]
    parts.append(f"unresolved={getattr(contract, 'unresolved_total', 0)}")
    if getattr(contract, "unresolved_truncated", False):
        parts.append("unresolved-truncated=true")
    if getattr(contract, "budget_exhausted", False):
        parts.append("budget-exhausted=true")
    return "  ".join(parts)


def _formal_row(view: ProjectView, contract: object, item: object) -> str:
    parts = [
        _span_location(view, contract, getattr(item, "span", None)),
        "formal",
        clip_cell(getattr(item, "name", "")),
        clip_cell(getattr(item, "datatype", "")),
    ]
    direction = getattr(item, "direction", None)
    if direction is not None:
        parts.append("direction=" + enum_value(direction))
    access = getattr(item, "access", None)
    if access is not None:
        parts.append("access=" + enum_value(access))
    if getattr(item, "has_default", False):
        initializer = getattr(item, "initializer", None)
        rendered = compact_value(initializer)
        parts.append("default=" + (rendered if rendered is not None else "yes"))
    parts.extend(_flags(item))
    binding = getattr(item, "binding", None)
    outcome = outcome_label(getattr(binding, "outcome", None)) if binding is not None else ""
    if outcome:
        parts.append("outcome=" + outcome)
    return "  ".join(parts)


def _variable_row(view: ProjectView, contract: object, item: object) -> str:
    parts = [
        _span_location(view, contract, getattr(item, "span", None)),
        "variable",
        clip_cell(getattr(item, "name", "")),
        clip_cell(getattr(item, "datatype", "")),
    ]
    access = getattr(item, "access", None)
    if access is not None:
        parts.append("access=" + enum_value(access))
    if getattr(item, "has_default", False):
        rendered = compact_value(getattr(item, "initializer", None))
        parts.append("init=" + (rendered if rendered is not None else "yes"))
    parts.extend(_flags(item))
    return "  ".join(parts)


def _mapping_row(contract: object, item: object) -> str:
    target = clip_cell(getattr(item, "formal_name", "") or getattr(item, "target_name", ""))
    source = clip_cell(getattr(item, "target_name", ""))
    parts = ["-", "mapping", f"{target}<={source}"]
    if getattr(item, "extra", False):
        parts.append("extra")
    if not getattr(item, "selected", True):
        parts.append("unselected")
    source_text = getattr(item, "source_text", None)
    if source_text:
        parts.append("source=" + clip_cell(source_text))
    outcome = outcome_label(getattr(item, "outcome", None))
    if outcome:
        parts.append("outcome=" + outcome)
    return "  ".join(parts)


def _child_row(view: ProjectView, contract: object, item: object) -> str:
    parts = [
        _span_location(view, contract, getattr(item, "span", None)),
        "child",
        enum_value(getattr(item, "kind", "instance")),
        clip_cell(getattr(item, "name", "")),
    ]
    path = getattr(item, "path", ())
    if path:
        parts.append("path=" + ".".join(path))
    moduletype = getattr(item, "moduletype_name", None)
    if moduletype:
        parts.append("moduletype=" + clip_cell(moduletype))
    outcome = outcome_label(getattr(item, "outcome", None))
    if outcome:
        parts.append("outcome=" + outcome)
    return "  ".join(parts)


def _unresolved_row(view: ProjectView, contract: object, item: object) -> str:
    parts = [
        _span_location(view, contract, getattr(item, "span", None)),
        "unresolved",
        clip_cell(getattr(item, "kind", "")),
    ]
    path = getattr(item, "path", ())
    if path:
        parts.append("path=" + ".".join(path))
    detail = getattr(item, "detail", None)
    if detail:
        parts.append("detail=" + clip_cell(detail))
    outcome = outcome_label(getattr(item, "outcome", None))
    if outcome:
        parts.append("outcome=" + outcome)
    return "  ".join(parts)


def _run(
    view: ProjectView,
    *,
    unit: str,
    module_path: str | None,
    instance_path: str | None,
    formal: str | None,
    requested_view: str,
    limit: int,
) -> str:
    try:
        contract = module_contract(
            view.project,
            unit=unit,
            module_path=module_path,
            instance_path=instance_path,
            formal=formal,
            unresolved_limit=limit,
            show_unresolved=(requested_view == "full"),
            summary=(requested_view == "summary"),
        )
    except (ContractQueryError, ContractOptionError, ValueError) as exc:
        raise InputError(str(exc)) from None

    span = getattr(contract, "span", None)
    subject = (
        f"{enum_value(getattr(contract, 'subject_kind', 'module'))} {clip_cell(getattr(contract, 'subject_name', ''))}"
    )
    module_label = ".".join(getattr(contract, "module_path", ())) or "-"
    instance = getattr(contract, "instance_path", None)
    header = [
        f"project={view.name}  contract {subject}  module={module_label}"
        + (f"  instance={'.'.join(instance)}" if instance else "")
        + f"  view={requested_view}  at {_span_location(view, contract, span)}"
    ]
    rows = [_summary_line(contract)]
    notes: list[str] = []
    contract_outcome = outcome_label(getattr(contract, "outcome", None))
    if contract_outcome:
        notes.append("contract outcome=" + contract_outcome)
    if requested_view == "summary":
        notes.append("Summary view. Use view=full for formals, variables, mappings, children, and unresolved rows.")
    else:
        sections: tuple[tuple[str, Callable[[object], str]], ...] = (
            ("formals", lambda item: _formal_row(view, contract, item)),
            ("variables", lambda item: _variable_row(view, contract, item)),
            ("mappings", lambda item: _mapping_row(contract, item)),
            ("children", lambda item: _child_row(view, contract, item)),
            ("unresolved", lambda item: _unresolved_row(view, contract, item)),
        )
        for title, render_item in sections:
            items = tuple(getattr(contract, title, ()))
            rows.append(f"[{title}: {len(items)}]")
            rows.extend(render_item(item) for item in items)
        if getattr(contract, "unresolved_truncated", False):
            notes.append(f"Unresolved details are truncated at {limit}; raise limit (maximum 50).")
        if getattr(contract, "budget_exhausted", False):
            notes.append("Storage expansion budget was exhausted; the contract may be incomplete.")
    return render(header, rows, notes=notes)


async def _handle(args: Mapping[str, object], context: ToolContext) -> str:
    project = project_argument(args)
    unit = required_string(args, "unit")
    module_path = optional_string(args, "module")
    instance_path = optional_string(args, "instance")
    formal = optional_string(args, "formal")
    requested_view = args.get("view", "summary")
    if not isinstance(requested_view, str) or requested_view not in {"summary", "full"}:
        raise InputError("view must be 'summary' or 'full'")
    limit = limit_argument(args, "limit", 10, 50)

    async with context.sessions.use(project) as view:
        return await asyncio.to_thread(
            _run,
            view,
            unit=unit,
            module_path=module_path,
            instance_path=instance_path,
            formal=formal,
            requested_view=requested_view,
            limit=limit,
        )


TOOL = ToolSpec(
    name="contract",
    title="Inspect a module contract",
    description=DESCRIPTION,
    input_schema=_schema(),
    handler=_handle,
)
