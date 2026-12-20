from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from sattline_mcp.errors import InputError
from sattline_mcp.tools import search
from tests.support import StubView, invoke, make_app, make_single_project


def test_search_catalog_full_list_and_no_fields_node(monkeypatch: pytest.MonkeyPatch) -> None:
    view = StubView()
    full = search._run_catalog(view, None)
    assert "search catalog: 54 node kinds" in full
    assert "BinOp: left, op, right, span" in full

    monkeypatch.setattr(search, "structural_node_catalog", lambda: {"EmptyNode": ()})
    empty = search._run_catalog(view, None)
    assert "search catalog: 1 node kind" in empty
    assert "EmptyNode: (no fields)" in empty


def test_search_filters_empty_results_and_fields_validation(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        filtered = await invoke(
            app,
            "search",
            {
                "node": "Assignment",
                "unit": "Main",
                "module": "Main",
                "name": "NoSuchName",
                "resolve": False,
                "limit": 5,
            },
        )
        assert "filters=unit=Main module=Main name=NoSuchName" in filtered
        assert "resolve=false" in filtered
        assert "showing 0 matches" in filtered
        assert "No loaded AST node matches" in filtered

        with pytest.raises(InputError, match="fields must be a JSON object"):
            await invoke(app, "search", {"node": "Assignment", "fields": "bad"})

        with pytest.raises(InputError, match="Unknown AST node"):
            await invoke(app, "search", {"catalog": True, "node": "MissingNode"})

    asyncio.run(scenario())
