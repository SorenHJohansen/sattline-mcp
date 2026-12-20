"""Small composition and rendering helpers shared by tool modules."""

from __future__ import annotations

from collections.abc import Mapping

from ..contracts import ProjectView
from ..errors import InputError
from ..parser_api import StructuralMatch
from ..render import location, outcome_label

PROJECT_SCHEMA: dict[str, object] = {
    "type": "string",
    "minLength": 1,
    "description": "Configured project name. Omit to use the server's default project.",
}


def project_argument(args: Mapping[str, object]) -> str | None:
    value = args.get("project")
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise InputError("project must be a non-empty string")
    return value


def required_string(args: Mapping[str, object], name: str) -> str:
    value = args.get(name)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{name} must be a non-empty string")
    return value


def optional_string(args: Mapping[str, object], name: str) -> str | None:
    value = args.get(name)
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise InputError(f"{name} must be a non-empty string when supplied")
    return value


def required_int(args: Mapping[str, object], name: str) -> int:
    value = args.get(name)
    if type(value) is not int:
        raise InputError(f"{name} must be an integer")
    return value


def optional_int(args: Mapping[str, object], name: str) -> int | None:
    value = args.get(name)
    if value is None:
        return None
    if type(value) is not int:
        raise InputError(f"{name} must be an integer when supplied")
    return value


def bool_argument(args: Mapping[str, object], name: str, default: bool) -> bool:
    value = args.get(name, default)
    if type(value) is not bool:
        raise InputError(f"{name} must be true or false")
    return value


def program_location(view: ProjectView, program: str | None, line: int | None, column: int | None = None) -> str:
    if program is None:
        return location(None, line, column)
    try:
        path = view.source_path_for_program(program)
    except InputError:
        path = program
    return location(path, line, column)


def structural_row(view: ProjectView, match: StructuralMatch) -> str:
    span = match.span
    line = span.line if span is not None else None
    column = span.column if span is not None else None
    path = view.source_path_for_program(match.program) if match.program else None
    module = ".".join(match.module_path) if match.module_path else "-"
    parts = [location(path, line, column), match.node_kind]
    parts.append(f"module={module}")
    if match.path:
        parts.append("path=" + "/".join(match.path))
    if match.target:
        parts.append(f"target={match.target}")
    outcome = outcome_label(match.outcome)
    if outcome:
        parts.append(f"outcome={outcome}")
    return "  ".join(parts)
