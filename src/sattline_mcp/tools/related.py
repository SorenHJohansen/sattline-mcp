"""related: declarations, uses, or module members around a location."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping

from ..contracts import ProjectView, ToolContext
from ..errors import InputError
from ..parser_api import ModuleNode, ProjectIndex, ResolvedDefinition, ResolvedReference
from ..render import clip_cell, enum_value, limit_argument, location, render
from ..tool_registry import ToolSpec, object_schema
from ._shared import (
    PROJECT_SCHEMA,
    optional_int,
    program_location,
    project_argument,
    required_int,
    required_string,
)

DESCRIPTION = (
    "Find code related to a source location. relation=references resolves a declaration at the position, "
    "or the declaration named by a reference there, and lists the declarations and their uses. "
    "relation=members lists the immediate member nodes of the enclosing module from the module tree. "
    "This is deterministic parser evidence, not similarity. Default 5 rows, maximum 25."
)


def _schema() -> dict[str, object]:
    return object_schema(
        {
            "project": PROJECT_SCHEMA,
            "file": {"type": "string", "description": "Absolute loaded source path."},
            "line": {"type": "integer", "minimum": 1},
            "column": {"type": "integer", "minimum": 1},
            "relation": {"type": "string", "enum": ["references", "members"], "default": "references"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 25, "default": 5},
        },
        required=("file", "line"),
    )


def _declaration_row(view: ProjectView, item: ResolvedDefinition) -> str:
    span = item.span
    line = span.line if span is not None else None
    column = span.column if span is not None else None
    parts = [
        program_location(view, item.program, line, column),
        "declaration",
        enum_value(item.kind),
        clip_cell(item.name),
    ]
    if item.module_path:
        parts.append("module=" + ".".join(item.module_path))
    return "  ".join(parts)


def _reference_row(view: ProjectView, item: ResolvedReference, target_name: str | None) -> str:
    path = view.source_path_for_program(item.program) if item.program else None
    parts = [location(path, item.line, item.column), enum_value(item.kind), clip_cell(item.text)]
    if target_name is not None:
        parts.append(f"to={clip_cell(target_name)}")
    role = getattr(item, "access_role", None)
    if role is not None:
        role_name = enum_value(role)
        if role_name not in {"", "none"}:
            parts.append(f"role={role_name}")
    reason = getattr(item, "unresolved_reason", None)
    if reason is not None:
        reason_name = enum_value(reason)
        if reason_name not in {"", "none"}:
            parts.append(f"unresolved={reason_name}")
    return "  ".join(parts)


def _module_path_for_position(
    view: ProjectView,
    unit_key: str,
    declarations: tuple[ResolvedDefinition, ...],
    uses: tuple[ResolvedReference, ...],
) -> tuple[str, ...] | None:
    for item in declarations:
        if item.module_path:
            return item.module_path
    for item in uses:
        if item.module_path:
            return item.module_path
    tree = view.index.module_tree(unit_key)
    if tree.root is not None and tree.root.path:
        return tree.root.path
    return None


def _instance_reference(view: ProjectView, node: ModuleNode) -> ResolvedReference | None:
    if node.target_key is None:
        return None
    parent_path = node.path[:-1]
    candidates = [
        reference
        for reference in view.index.references_to(node.target_key)
        if reference.kind.value == "moduletype"
        and reference.target_key == node.target_key
        and reference.module_path == parent_path
    ]
    # The parser reference names the module type, not the instance. Show a
    # location only when it identifies one instance unambiguously.
    if len(candidates) == 1:
        return candidates[0]
    return None


def _member_row(view: ProjectView, node: ModuleNode) -> str:
    if node.kind.value == "instance":
        reference = _instance_reference(view, node)
        if reference is not None and reference.program:
            where = location(
                view.source_path_for_program(reference.program),
                reference.line,
                reference.column,
            )
        else:
            where = "-"
    else:
        declaration = view.index.definition(node.definition_key) if node.definition_key is not None else None
        if declaration is not None:
            span = declaration.span
            line = span.line if span is not None else None
            column = span.column if span is not None else None
            path = view.source_path_for_program(declaration.program)
            where = location(path, line, column)
        else:
            where = "-"
    parts = [where, enum_value(node.kind), clip_cell(node.name)]
    parts.append("module=" + (".".join(node.path) if node.path else "-"))
    target_key = node.target_key or (node.definition_key if node.kind.value == "instance" else None)
    if target_key is not None:
        target = view.index.definition(target_key)
        if target is not None:
            parts.append(f"target={clip_cell(target.name)}")
    return "  ".join(parts)


def _members(
    view: ProjectView,
    canonical: str,
    file_key: str,
    line: int,
    column: int | None,
    limit: int,
    declarations: tuple[ResolvedDefinition, ...],
    uses: tuple[ResolvedReference, ...],
) -> str:
    module_path = _module_path_for_position(view, file_key, declarations, uses)
    if module_path is None:
        return render(
            [f"project={view.name}  related members at {location(canonical, line, column)}: 0 members"],
            [],
            notes=["No enclosing module was found at this position."],
        )
    tree = view.index.module_tree(file_key)
    node = next(
        (
            candidate
            for candidate in tree.nodes
            if candidate.path == module_path and candidate.kind.value in {"root", "module", "frame", "moduletype"}
        ),
        None,
    )
    if node is None:
        return render(
            [f"project={view.name}  related members {'.'.join(module_path)}: 0 members"],
            [],
            notes=["The module path at this position has no tree node."],
        )
    all_rows = [_member_row(view, child) for child in node.children]
    total = len(all_rows)
    rows = all_rows[:limit]
    notes = []
    if total > limit:
        notes.append(f"Showing {limit} of {total} members; raise limit (maximum 25) or use contract for details.")
    if not total:
        notes.append("This module has no child members.")
    header = [
        f"project={view.name}  related members module={'.'.join(node.path)}: {total} member"
        + ("" if total == 1 else "s")
    ]
    return render(header, rows, notes=notes)


def _references(
    view: ProjectView,
    canonical: str,
    line: int,
    column: int | None,
    limit: int,
    index: ProjectIndex,
    declarations: tuple[ResolvedDefinition, ...],
    uses: tuple[ResolvedReference, ...],
) -> str:
    target_declarations: list[ResolvedDefinition] = []
    seen_targets: set[str] = set()
    for item in declarations:
        if item.key not in seen_targets:
            seen_targets.add(item.key)
            target_declarations.append(item)
    if not target_declarations:
        for use in uses:
            if use.target_key is None:
                continue
            target = index.definition(use.target_key)
            if target is not None and target.key not in seen_targets:
                seen_targets.add(target.key)
                target_declarations.append(target)

    grouped: list[str] = []
    reference_rows: list[str] = []
    for target in target_declarations:
        grouped.append(_declaration_row(view, target))
        for reference in index.references_to(target.key):
            reference_rows.append(_reference_row(view, reference, target.name))
    if target_declarations:
        grouped.extend(reference_rows)
    elif uses:
        for reference in uses:
            target = index.definition(reference.target_key) if reference.target_key is not None else None
            reference_rows.append(_reference_row(view, reference, target.name if target is not None else None))
        grouped.extend(reference_rows)

    deduplicated: list[str] = []
    seen_rows: set[str] = set()
    for row in grouped:
        if row not in seen_rows:
            seen_rows.add(row)
            deduplicated.append(row)
    total = len(deduplicated)
    rows = deduplicated[:limit]
    notes = []
    if total > limit:
        notes.append(f"Showing {limit} of {total} related rows; raise limit (maximum 25) or use a different location.")
    if not total:
        notes.append(
            "No declaration or reference covers this position. Check the line and column, or use show_source to inspect it."
        )
    target_label = ", ".join(clip_cell(item.name) for item in target_declarations)
    header = [
        f"project={view.name}  related references at {location(canonical, line, column)}"
        + (f"  targets={target_label}" if target_label else "")
        + f": {total} row"
        + ("" if total == 1 else "s")
    ]
    return render(header, rows, notes=notes)


def _run(
    view: ProjectView,
    *,
    file: str,
    line: int,
    column: int | None,
    relation: str,
    limit: int,
) -> str:
    canonical = view.resolve_loaded_file(file)
    file_key = view.parser_file_key(canonical)
    index = view.index
    try:
        declarations = index.definitions_at(file_key, line, column)
        uses_here = index.references_at(file_key, line, column)
    except ValueError as exc:
        raise InputError(str(exc)) from None
    if relation == "members":
        return _members(view, canonical, file_key, line, column, limit, declarations, uses_here)
    return _references(view, canonical, line, column, limit, index, declarations, uses_here)


async def _handle(args: Mapping[str, object], context: ToolContext) -> str:
    project = project_argument(args)
    file = required_string(args, "file")
    line = required_int(args, "line")
    column = optional_int(args, "column")
    relation = args.get("relation", "references")
    if not isinstance(relation, str) or relation not in {"references", "members"}:
        raise InputError("relation must be 'references' or 'members'")
    limit = limit_argument(args, "limit", 5, 25)
    if line < 1 or (column is not None and column < 1):
        raise InputError("line and column must be positive integers")

    async with context.sessions.use(project) as view:
        return await asyncio.to_thread(
            _run,
            view,
            file=file,
            line=line,
            column=column,
            relation=relation,
            limit=limit,
        )


TOOL = ToolSpec(
    name="related",
    title="Find references or module members around a location",
    description=DESCRIPTION,
    input_schema=_schema(),
    handler=_handle,
)
