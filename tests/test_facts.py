from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from sattline_parser.outcomes import OutcomeKind, OutcomeReason, ResolutionOutcome

from sattline_mcp.errors import InputError
from sattline_mcp.parser_api import FactFamily, FactQueryResult, FactRow
from sattline_mcp.tools import facts
from tests.support import StubView, invoke, make_app, make_single_project


def test_facts_row_rendering_covers_payload_filters_and_outcomes() -> None:
    view = StubView(source_paths={"Main": "/p/Main.s"})
    empty = FactRow(
        family=FactFamily.STORAGE_INVENTORY,
        kind="location",
        program=None,
        line=None,
        column=None,
    )
    assert facts._row(view, empty) == "-  location"

    missing_program = FactRow(
        family=FactFamily.STORAGE_INVENTORY,
        kind="location",
        program="Missing",
        line=3,
        column=4,
        fields={"path": "Main.Counter", "name": "Counter"},
        outcome=ResolutionOutcome(
            kind=OutcomeKind.UNRESOLVED,
            reason=OutcomeReason.NO_SELECTED_OWNER,
        ),
    )
    missing_row = facts._row(view, missing_program)
    assert missing_row.startswith("-  location  path=Main.Counter  name=Counter")
    assert "outcome=unresolved/no_selected_owner" in missing_row

    populated = FactRow(
        family=FactFamily.STORAGE_INVENTORY,
        kind="location",
        program="Main",
        line=3,
        column=4,
        fields={
            "display_path": "Main.Counter",
            "path": "Main.Counter",
            "name": "Counter",
            "formal": "",
            "datatype": "integer",
            "instance_kind": [],
            "moduletype_name": (),
            "source_text": None,
            "literal_value": True,
            "value": False,
            "status": {},
            "access": "read",
            "access_role": "write",
            "call_kind": "function",
            "direction": "input",
            "modifiers": ["const", "state"],
            "const": True,
            "state": False,
        },
    )
    row = facts._row(view, populated)
    assert row.startswith("/p/Main.s:3:4  location  display_path=Main.Counter  name=Counter")
    assert "  path=Main.Counter" not in row
    assert "literal_value=true" in row
    assert "  value=" not in row
    assert "status=" not in row
    assert "modifiers=const/state" in row
    assert "const=true" in row


def test_facts_reports_limit_budget_and_empty_notes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        limited = await invoke(app, "facts", {"family": "storage-inventory", "limit": 1})
        assert "facts storage-inventory: 1 row" in limited
        assert "Row limit reached" in limited

        filtered = await invoke(
            app,
            "facts",
            {
                "family": "parameter-bindings",
                "unit": "Main",
                "module": "Main",
                "name": "Pump",
                "instance": "Main.Pump",
                "formal": "Speed",
                "unresolved_only": False,
                "limit": 10,
            },
        )
        assert "facts parameter-bindings:" in filtered

        empty = await invoke(app, "facts", {"family": "semantic-facts"})
        assert "facts semantic-facts: 0 rows" in empty
        assert "No facts match these filters" in empty

        bindings = await invoke(app, "facts", {"family": "parameter-bindings"})
        assert "outcome=inherited" in bindings

        with pytest.raises(InputError, match="family must be one of"):
            await invoke(app, "facts", {"family": "bogus"})

    asyncio.run(scenario())

    def fake_query(project: object, family: str, **kwargs: object) -> FactQueryResult:
        del project, family, kwargs
        return FactQueryResult(
            family=FactFamily.STORAGE_INVENTORY,
            rows=(),
            budget_exhausted=True,
            limit=1,
            limit_truncated=True,
        )

    monkeypatch.setattr(facts, "query_facts", fake_query)
    out = facts._run(
        StubView(),
        family="storage-inventory",
        unit=None,
        module=None,
        name=None,
        instance=None,
        formal=None,
        unresolved_only=False,
        limit=10,
    )
    assert "Row limit reached" in out
    assert "storage expansion budget was exhausted" in out
    assert "No facts match these filters" in out
