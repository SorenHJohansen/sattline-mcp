from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from sattline_mcp.errors import InputError
from sattline_mcp.tools import contract
from tests.sources import CONTRACT_SOURCE
from tests.support import StubView, invoke, make_app, make_single_project


def test_contract_full_sections_with_real_source(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path, source=CONTRACT_SOURCE))

    async def scenario() -> None:
        summary = await invoke(app, "contract", {"unit": "Main"})
        assert "summary outcomes=resolved/none:3" in summary
        assert "Use view=full" in summary

        definition = await invoke(
            app,
            "contract",
            {"unit": "Main", "module": "BlockType", "view": "full"},
        )
        assert "[formals: 2]" in definition
        assert "formal  Gain  real  direction=input  access=read  default=1.0" in definition
        assert "formal  Enable  boolean  direction=unproven  access=no-evidence  default=true" in definition
        assert "[variables: 4]" in definition
        assert "modifiers=const  const" in definition
        assert "modifiers=state  state" in definition
        assert "modifiers=opsave  opsave" in definition

        instance = await invoke(
            app,
            "contract",
            {"unit": "Main", "instance": "Main.First", "view": "full"},
        )
        assert "contract instance First" in instance
        assert "instance=Main.First" in instance
        assert "[mappings: 2]" in instance
        assert "mapping  Gain<=Gain  source=Setpoint  outcome=inherited" in instance
        assert (
            "mapping  Missing<=Missing  extra  unselected  source=Ghost  outcome=unresolved/mapping_inactive"
            in instance
        )

        children = await invoke(app, "contract", {"unit": "Main", "view": "full"})
        assert "[children: 2]" in children
        assert "child  instance  First  path=Main.First  moduletype=BlockType" in children

        filtered = await invoke(
            app,
            "contract",
            {"unit": "Main", "instance": "Main.First", "formal": "Gain", "view": "full"},
        )
        assert "[mappings: 1]" in filtered

        with pytest.raises(InputError, match="view must be"):
            await invoke(app, "contract", {"unit": "Main", "view": "bogus"})
        with pytest.raises(InputError, match="cannot be combined"):
            await invoke(app, "contract", {"unit": "Main", "module": "BlockType", "instance": "Main.First"})
        with pytest.raises(InputError):
            await invoke(app, "contract", {"unit": "Main", "formal": "Missing", "module": "BlockType"})

    asyncio.run(scenario())


def test_contract_span_location_branches() -> None:
    view = StubView(source_paths={"Main": "/p/Main.s"})
    contract_with_program = SimpleNamespace(program="Main")
    contract_without_program = SimpleNamespace(program=None)
    contract_missing_program = SimpleNamespace(program="Missing")
    span = SimpleNamespace(line=4, column=2)
    assert contract._span_location(view, contract_with_program, span) == "/p/Main.s:4:2"
    assert contract._span_location(view, contract_without_program, span) == "-"
    assert contract._span_location(view, contract_missing_program, span) == "-"
    assert contract._span_location(view, contract_with_program, None) == "/p/Main.s"


def test_contract_flags_and_summary_branches() -> None:
    flagged = SimpleNamespace(
        modifiers=("const", "state"),
        const=True,
        state=False,
        is_global=True,
        opsave=True,
        generated=True,
    )
    assert contract._flags(flagged) == [
        "modifiers=const,state",
        "const",
        "is_global",
        "opsave",
        "generated",
    ]
    assert contract._flags(SimpleNamespace()) == []

    summary = SimpleNamespace(
        summary=SimpleNamespace(
            outcomes=(
                SimpleNamespace(kind="resolved", reason="none", count=2),
                SimpleNamespace(kind="resolved", reason="literal_conversion", count=0),
            )
        ),
        unresolved_total=4,
        unresolved_truncated=True,
        budget_exhausted=True,
    )
    assert contract._summary_line(summary) == (
        "summary outcomes=resolved/none:2  unresolved=4  unresolved-truncated=true  budget-exhausted=true"
    )
    no_summary = SimpleNamespace(unresolved_total=0)
    assert contract._summary_line(no_summary) == "summary outcomes=none  unresolved=0"


def test_contract_row_helpers_cover_optional_fields() -> None:
    view = StubView(source_paths={"Main": "/p/Main.s"})
    ctx = SimpleNamespace(program="Main")
    span = SimpleNamespace(line=2, column=3)

    formal = SimpleNamespace(
        span=span,
        name="Gain",
        datatype="real",
        direction=None,
        access=None,
        has_default=True,
        initializer=None,
        modifiers=("const",),
        const=True,
        binding=SimpleNamespace(outcome=SimpleNamespace(kind="unresolved", reason="missing")),
    )
    assert contract._formal_row(view, ctx, formal) == (
        "/p/Main.s:2:3  formal  Gain  real  default=yes  modifiers=const  const  outcome=unresolved/missing"
    )
    formal_no_binding = SimpleNamespace(
        span=None,
        name="Gain",
        datatype="real",
        direction="input",
        access="read",
        has_default=False,
        initializer=1,
        binding=None,
    )
    assert (
        contract._formal_row(view, ctx, formal_no_binding)
        == "/p/Main.s  formal  Gain  real  direction=input  access=read"
    )
    formal_empty_outcome = SimpleNamespace(
        span=None,
        name="Gain",
        datatype="real",
        direction="input",
        access="read",
        has_default=False,
        binding=SimpleNamespace(outcome=SimpleNamespace(kind="resolved", reason="none")),
    )
    assert "outcome=" not in contract._formal_row(view, ctx, formal_empty_outcome)

    variable = SimpleNamespace(
        span=span,
        name="Count",
        datatype="integer",
        access=None,
        has_default=True,
        initializer=None,
    )
    assert contract._variable_row(view, ctx, variable) == "/p/Main.s:2:3  variable  Count  integer  init=yes"
    variable_no_default = SimpleNamespace(
        span=None,
        name="Count",
        datatype="integer",
        access="read",
        has_default=False,
    )
    assert contract._variable_row(view, ctx, variable_no_default) == "/p/Main.s  variable  Count  integer  access=read"

    mapping = SimpleNamespace(
        formal_name=None,
        target_name="Target",
        extra=True,
        selected=False,
        source_text="Source",
        outcome=SimpleNamespace(kind="unresolved", reason="missing"),
    )
    assert contract._mapping_row(ctx, mapping) == (
        "-  mapping  Target<=Target  extra  unselected  source=Source  outcome=unresolved/missing"
    )
    plain_mapping = SimpleNamespace(
        formal_name="Gain",
        target_name="Gain",
        extra=False,
        selected=True,
        source_text=None,
        outcome=SimpleNamespace(kind="resolved", reason="none"),
    )
    assert contract._mapping_row(ctx, plain_mapping) == "-  mapping  Gain<=Gain"

    child = SimpleNamespace(
        span=span,
        kind="instance",
        name="Pump",
        path=(),
        moduletype_name=None,
        outcome=SimpleNamespace(kind="unresolved", reason="missing"),
    )
    assert contract._child_row(view, ctx, child) == "/p/Main.s:2:3  child  instance  Pump  outcome=unresolved/missing"
    child_with_path = SimpleNamespace(
        span=None,
        name="Pump",
        path=("Main", "Pump"),
        moduletype_name="PumpType",
        outcome=SimpleNamespace(kind="resolved", reason="none"),
    )
    assert contract._child_row(view, ctx, child_with_path) == (
        "/p/Main.s  child  instance  Pump  path=Main.Pump  moduletype=PumpType"
    )

    unresolved = SimpleNamespace(
        span=span,
        kind="gap",
        path=("Main", "Pump"),
        detail="why",
        outcome=SimpleNamespace(kind="unresolved", reason="missing"),
    )
    assert contract._unresolved_row(view, ctx, unresolved) == (
        "/p/Main.s:2:3  unresolved  gap  path=Main.Pump  detail=why  outcome=unresolved/missing"
    )
    plain_unresolved = SimpleNamespace(
        span=None,
        kind="gap",
        path=(),
        detail=None,
        outcome=SimpleNamespace(kind="resolved", reason="none"),
    )
    assert contract._unresolved_row(view, ctx, plain_unresolved) == "/p/Main.s  unresolved  gap"


def test_contract_notes_outcome_truncation_and_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    view = StubView(source_paths={"Main": "/p/Main.s"})
    fake = SimpleNamespace(
        program="Main",
        span=SimpleNamespace(line=4, column=2),
        subject_kind="module",
        subject_name="Main",
        module_path=("Main",),
        instance_path=None,
        summary=SimpleNamespace(outcomes=(SimpleNamespace(kind="resolved", reason="none", count=1),)),
        unresolved_total=1,
        unresolved_truncated=True,
        budget_exhausted=True,
        outcome=SimpleNamespace(kind="unresolved", reason="missing"),
        formals=(),
        variables=(),
        mappings=(),
        children=(),
        unresolved=(
            SimpleNamespace(
                span=SimpleNamespace(line=5, column=1),
                kind="gap",
                path=("Main",),
                detail="detail",
                outcome=SimpleNamespace(kind="unresolved", reason="missing"),
            ),
        ),
    )

    def fake_contract(project: object, **kwargs: object) -> object:
        del project, kwargs
        return fake

    monkeypatch.setattr(contract, "module_contract", fake_contract)
    out = contract._run(
        view,
        unit="Main",
        module_path=None,
        instance_path=None,
        formal=None,
        requested_view="full",
        limit=2,
    )
    assert "contract outcome=unresolved/missing" in out
    assert "Unresolved details are truncated at 2" in out
    assert "Storage expansion budget was exhausted" in out
    assert "[unresolved: 1]" in out
    assert "unresolved  gap  path=Main  detail=detail  outcome=unresolved/missing" in out
