from __future__ import annotations

import pytest
from sattline_parser.outcomes import OutcomeKind, OutcomeReason, ResolutionOutcome

from sattline_mcp.errors import InputError
from sattline_mcp.parser_api import SourceSpan, StructuralMatch
from sattline_mcp.tools._shared import (
    bool_argument,
    optional_int,
    optional_string,
    program_location,
    project_argument,
    required_int,
    required_string,
    structural_row,
)
from tests.support import StubView


def test_argument_helpers_accept_valid_and_reject_invalid_values() -> None:
    assert project_argument({}) is None
    assert project_argument({"project": "plant"}) == "plant"
    for value in ("", 3):
        with pytest.raises(InputError, match="project must be a non-empty string"):
            project_argument({"project": value})

    assert required_string({"x": "value"}, "x") == "value"
    for args in ({}, {"x": ""}, {"x": "   "}, {"x": 4}):
        with pytest.raises(InputError, match="x must be a non-empty string"):
            required_string(args, "x")

    assert optional_string({}, "x") is None
    assert optional_string({"x": "value"}, "x") == "value"
    for value in ("", 4):
        with pytest.raises(InputError, match="x must be a non-empty string when supplied"):
            optional_string({"x": value}, "x")

    assert required_int({"x": 2}, "x") == 2
    for args in ({}, {"x": True}, {"x": "2"}):
        with pytest.raises(InputError, match="x must be an integer"):
            required_int(args, "x")

    assert optional_int({}, "x") is None
    assert optional_int({"x": 2}, "x") == 2
    for value in (True, "2"):
        with pytest.raises(InputError, match="x must be an integer when supplied"):
            optional_int({"x": value}, "x")

    assert bool_argument({}, "x", True) is True
    assert bool_argument({"x": False}, "x", True) is False
    for value in (1, "true"):
        with pytest.raises(InputError, match="x must be true or false"):
            bool_argument({"x": value}, "x", False)


def test_program_location_uses_location_or_known_program_path() -> None:
    view = StubView(source_paths={"Main": "/p/Main.s"})
    assert program_location(view, None, 4, 2) == "-"
    assert program_location(view, "Main", 4, 2) == "/p/Main.s:4:2"
    assert program_location(view, "Unknown", 4) == "Unknown:4"


def test_structural_row_renders_span_path_target_and_outcome() -> None:
    view = StubView(source_paths={"Main": "/p/Main.s"})
    match = StructuralMatch(
        owner="owner",
        program="Main",
        library=None,
        source="Main",
        file=None,
        module_path=("Main", "TypeDef:T"),
        path=("sections[0]", "moduledef"),
        relation="child",
        node_kind="ModuleDef",
        span=SourceSpan(start=10, end=20, line=3, column=4),
        target="TargetName",
        outcome=ResolutionOutcome(
            kind=OutcomeKind.UNRESOLVED,
            reason=OutcomeReason.NO_SELECTED_OWNER,
        ),
        instance_path=(),
        evidence={},
    )
    row = structural_row(view, match)
    assert row.startswith("/p/Main.s:3:4  ModuleDef  module=Main.TypeDef:T")
    assert "path=sections[0]/moduledef" in row
    assert "target=TargetName" in row
    assert "outcome=unresolved/no_selected_owner" in row

    minimal = StructuralMatch(
        owner="owner",
        program="",
        library=None,
        source="Main",
        file=None,
        module_path=(),
        path=(),
        relation="child",
        node_kind="ModuleDef",
        span=None,
        target=None,
        outcome=None,
        instance_path=(),
        evidence={},
    )
    assert structural_row(view, minimal) == "-  ModuleDef  module=-"
