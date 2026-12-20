from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from sattline_mcp.errors import InputError, ProjectUnavailableError
from sattline_mcp.server import SattlineMcpServer
from tests.support import invoke, make_app, make_single_project


def _project(tmp_path: Path) -> tuple[SattlineMcpServer, str]:
    config = make_single_project(tmp_path)
    app = make_app(config)
    return app, str((tmp_path / "plant" / "Main.s").resolve())


def test_locate_name_suffix_module_and_position(tmp_path: Path) -> None:
    app, main = _project(tmp_path)

    async def scenario() -> None:
        exact = await invoke(app, "locate", {"query": "Counter"})
        assert f"{main}:25:4" in exact
        assert "variable  Counter  module=Main" in exact
        assert "1 match" in exact

        suffix = await invoke(app, "locate", {"match": "suffix", "query": "ter"})
        assert "Counter" in suffix and "1 match" in suffix

        module = await invoke(app, "locate", {"match": "module", "query": "Main"})
        assert "ModuleDef" in module
        assert f"{main}:34:1" in module
        assert "2 matches" in module

        position = await invoke(
            app,
            "locate",
            {"match": "position", "file": main, "line": 25},
        )
        assert f"{main}:25:4" in position
        assert "1 match" in position

        missing = await invoke(app, "locate", {"query": "DoesNotExist"})
        assert "0 matches" in missing
        assert "No declaration matches" in missing

    asyncio.run(scenario())


def test_locate_limit_and_cap(tmp_path: Path) -> None:
    app, _ = _project(tmp_path)

    async def scenario() -> None:
        limited = await invoke(app, "locate", {"match": "module", "query": "Main", "limit": 1})
        assert "Showing 1 module definition matches" in limited
        with pytest.raises(InputError, match="limit must be an integer from 1 to 25"):
            await invoke(app, "locate", {"query": "Counter", "limit": 26})

    asyncio.run(scenario())


def test_show_source_window_marks_target_and_rejects_outside_paths(tmp_path: Path) -> None:
    app, main = _project(tmp_path)

    async def scenario() -> None:
        out = await invoke(
            app,
            "show_source",
            {"file": main, "line": 25, "lines": 5, "before": 2},
        )
        assert f"source {main}:25  lines 23-27" in out
        assert "> 25 |    Counter: integer  := 0;" in out
        assert "  23 | LOCALVARIABLES" in out
        assert "  27 |" in out

        with pytest.raises(InputError, match="outside"):
            await invoke(app, "show_source", {"file": main, "line": 500})

        outside = tmp_path / "secret.txt"
        outside.write_text("not project source", encoding="utf-8")
        with pytest.raises(InputError, match="not a loaded source"):
            await invoke(app, "show_source", {"file": str(outside), "line": 1})

        with pytest.raises(InputError, match="absolute paths"):
            await invoke(app, "show_source", {"file": "Main.s", "line": 1})

    asyncio.run(scenario())


def test_related_references_and_members(tmp_path: Path) -> None:
    app, main = _project(tmp_path)

    async def scenario() -> None:
        references = await invoke(
            app,
            "related",
            {"file": main, "line": 25, "limit": 10},
        )
        assert "declaration  variable  Counter" in references
        assert "variable  Counter  to=Counter" in references
        assert references.count(f"{main}:38") >= 2

        members = await invoke(
            app,
            "related",
            {"file": main, "line": 6, "relation": "members", "limit": 10},
        )
        assert "5 members" in members
        assert "moduletype  PumpType" in members
        assert "definition  Counter  module=Main.Counter" in members
        assert f"{main}:29:4  instance  Pump" in members
        assert "target=PumpType" in members

        empty = await invoke(app, "related", {"file": main, "line": 1})
        assert "0 rows" in empty
        assert "No declaration or reference" in empty

    asyncio.run(scenario())


def test_search_pattern_catalog_and_errors(tmp_path: Path) -> None:
    app, main = _project(tmp_path)

    async def scenario() -> None:
        matches = await invoke(app, "search", {"node": "Assignment", "limit": 10})
        assert "showing 3 matches" in matches
        assert "Assignment  module=Main" in matches
        assert f"{main}:38:7" in matches

        filtered = await invoke(
            app,
            "search",
            {
                "node": "Assignment",
                "fields": {"target": {"node": "VarRef", "fields": {"name": "Counter"}}},
            },
        )
        assert "showing 1 match" in filtered
        assert f"{main}:38:7" in filtered

        catalog = await invoke(app, "search", {"catalog": True, "node": "BinOp"})
        assert "BinOp: left, op, right, span" in catalog

        with pytest.raises(InputError, match="Unknown AST node"):
            await invoke(app, "search", {"catalog": True, "node": "NoSuchNode"})

        with pytest.raises(InputError):
            await invoke(app, "search", {"node": "Assignment", "fields": {"bogus": 1}})

        beyond = await invoke(app, "search", {"node": "Assignment", "limit": 2})
        assert "More matches exist" in beyond

    asyncio.run(scenario())


def test_facts_contract_and_review(tmp_path: Path) -> None:
    app, main = _project(tmp_path)

    async def scenario() -> None:
        facts = await invoke(
            app,
            "facts",
            {"family": "storage-inventory", "unit": "Main", "limit": 20},
        )
        assert "facts storage-inventory: 6 rows" in facts
        assert "display_path=Main.Counter" in facts
        assert f"{main}:25:4" in facts

        with pytest.raises(InputError):
            await invoke(app, "facts", {"family": "nonsense"})
        with pytest.raises(InputError):
            await invoke(app, "facts", {"family": "storage-inventory", "unit": "Missing"})

        contract = await invoke(app, "contract", {"unit": "Main"})
        assert "view=summary" in contract
        assert "summary outcomes=" in contract
        assert "Use view=full" in contract

        full = await invoke(app, "contract", {"unit": "Main", "view": "full", "limit": 2})
        assert "[variables: 3]" in full
        assert "variable  Counter  integer" in full
        assert "child  instance  Pump" in full
        assert "contract outcome" not in full

        with pytest.raises(InputError):
            await invoke(app, "contract", {"unit": "Missing"})

        overview = await invoke(app, "review", {"unit": "Main"})
        assert "review Main" in overview
        assert "module BasePicture" in overview
        assert "equation MainEq" in overview

        limited = await invoke(app, "review", {"unit": "Main", "limit": 2})
        assert "More rows exist; showing 2" in limited

        detailed = await invoke(
            app,
            "review",
            {"unit": "Main", "outline": False, "include_comments": True, "start_line": 1, "end_line": 4},
        )
        assert "comment" in detailed

    asyncio.run(scenario())


def test_project_unknown_and_load_failure_are_tool_errors(tmp_path: Path) -> None:
    app, main = _project(tmp_path)

    async def scenario() -> None:
        with pytest.raises(InputError, match="Unknown project") as unknown:
            await invoke(app, "locate", {"project": "other", "query": "Counter"})
        assert "plant" in str(unknown.value)

        Path(main).write_text("not sattline\n", encoding="cp1252")
        with pytest.raises(ProjectUnavailableError, match="could not be loaded"):
            await invoke(app, "locate", {"query": "Counter"})

        Path(main).write_text(
            Path(__file__).parents[1].joinpath("tests/fixtures/projects/nav/Main.s").read_text(encoding="cp1252"),
            encoding="cp1252",
        )
        recovered = await invoke(app, "locate", {"query": "Counter"})
        assert "1 match" in recovered

    asyncio.run(scenario())
