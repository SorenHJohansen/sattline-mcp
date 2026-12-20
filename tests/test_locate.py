from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from sattline_mcp.errors import InputError
from sattline_mcp.parser_api import ResolvedDefinition
from sattline_mcp.tools import locate
from tests.sources import RECORD_SOURCE
from tests.support import StubView, invoke, make_app, make_single_project


class _RaisingIndex:
    def definitions_at(self, file_key: str, line: int, column: int | None = None) -> object:
        del file_key, line, column
        raise ValueError("bad position")

    def definitions_of(self, name: str, *, kind: object = None) -> object:
        del name, kind
        raise ValueError("bad name")

    def definitions_by_suffix(self, suffix: str, *, kind: object = None) -> object:
        del suffix, kind
        raise ValueError("bad suffix")


def test_locate_record_field_and_module_selection(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path, source=RECORD_SOURCE))
    main = str((tmp_path / "plant" / "Main.s").resolve())

    async def scenario() -> None:
        field = await invoke(app, "locate", {"query": "Left"})
        assert "field  Left  module=Main.TypeDef:Pair  field=Left" in field

        pair = await invoke(app, "locate", {"match": "position", "file": main, "line": 10, "column": 4})
        assert "datatype  Pair" in pair

        no_rows = await invoke(app, "locate", {"match": "position", "file": main, "line": 1})
        assert "0 matches" in no_rows
        assert "No declaration covers this position" in no_rows

        missing_module = await invoke(app, "locate", {"match": "module", "query": "Main.TypeDef:Pair"})
        assert "0 matches" in missing_module
        assert "No loaded module definition matches" in missing_module

        truncated = await invoke(app, "locate", {"match": "position", "file": main, "line": 17, "limit": 1})
        assert "2 matches" in truncated
        assert "Showing 1 of 2 matches" in truncated

        filtered = await invoke(app, "locate", {"query": "Count", "kind": "variable"})
        assert "1 match" in filtered
        assert "variable  Count" in filtered

        suffix = await invoke(app, "locate", {"match": "suffix", "query": "t", "limit": 1})
        assert "Showing 1 of" in suffix

    asyncio.run(scenario())


def test_locate_argument_validation(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))
    main = str((tmp_path / "plant" / "Main.s").resolve())

    async def scenario() -> None:
        cases: list[tuple[dict[str, object], str | None]] = [
            ({"match": "bogus", "query": "x"}, "match must be one of"),
            ({}, "match=name requires query"),
            ({"match": "module", "query": "NoSuchPath"}, "not in the loaded graph"),
            ({"match": "module", "query": "[bad"}, "not in the loaded graph"),
            ({"match": "position", "file": main}, "match=position requires file and line"),
            ({"match": "position", "line": 1}, "match=position requires file and line"),
            ({"match": "position", "file": main, "line": 0}, "line and column must be positive"),
            ({"match": "position", "file": main, "line": 1, "column": 0}, "line and column must be positive"),
            ({"match": "position", "file": main, "line": 1, "column": 2}, None),
            ({"query": "Counter", "kind": "bogus"}, "kind must be one of"),
            ({"match": "suffix", "query": "t", "limit": 1}, None),
        ]
        for arguments, fragment in cases:
            if fragment is None:
                await invoke(app, "locate", arguments)
            else:
                with pytest.raises(InputError, match=fragment):
                    await invoke(app, "locate", arguments)

    asyncio.run(scenario())


def test_locate_definition_row_without_module_path_or_span() -> None:
    view = StubView(source_paths={"Main": "/p/Main.s"})
    definition = cast(
        ResolvedDefinition,
        SimpleNamespace(
            span=None,
            program="Main",
            kind=SimpleNamespace(value="variable"),
            name="Counter",
            module_path=(),
            field_path=(),
        ),
    )
    assert locate._definition_row(view, definition) == "/p/Main.s  variable  Counter"


def test_locate_maps_index_value_errors_to_input_errors() -> None:
    view = StubView(index=_RaisingIndex(), loaded={"Main.s": "Main.s"})
    with pytest.raises(InputError, match="bad name"):
        locate._run(
            view,
            mode="name",
            query="x",
            file=None,
            line=None,
            column=None,
            kind=None,
            limit=5,
        )
    with pytest.raises(InputError, match="bad suffix"):
        locate._run(
            view,
            mode="suffix",
            query="x",
            file=None,
            line=None,
            column=None,
            kind=None,
            limit=5,
        )
    with pytest.raises(InputError, match="bad position"):
        locate._run(
            view,
            mode="position",
            query=None,
            file="Main.s",
            line=1,
            column=None,
            kind=None,
            limit=5,
        )
