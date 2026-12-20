from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from sattline_mcp.errors import InputError
from tests.support import invoke, make_app, make_single_project


def test_show_source_shifts_window_near_end_and_renders_column(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))
    main = str((tmp_path / "plant" / "Main.s").resolve())

    async def scenario() -> None:
        near_end = await invoke(
            app,
            "show_source",
            {"file": main, "line": 41, "column": 4, "lines": 10, "before": 3},
        )
        assert f"source {main}:41:4  lines 33-42 of 42" in near_end
        assert "> 41 |" in near_end
        assert "  33 |" in near_end

        exact = await invoke(app, "show_source", {"file": main, "line": 1, "lines": 3, "before": 0})
        assert f"source {main}:1  lines 1-3 of 42" in exact

    asyncio.run(scenario())


def test_show_source_rejects_bad_window_and_bounds_arguments(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))
    main = str((tmp_path / "plant" / "Main.s").resolve())

    async def scenario() -> None:
        cases: list[tuple[dict[str, object], str | None]] = [
            ({"file": main, "line": 1, "before": "1"}, "before must be an integer"),
            ({"file": main, "line": 1, "before": True}, "before must be an integer"),
            ({"file": main, "line": 0}, "line and column must be positive"),
            ({"file": main, "line": 1, "column": 0}, "line and column must be positive"),
            ({"file": main, "line": 1, "before": -1}, "before must be an integer from 0 to 40"),
            ({"file": main, "line": 1, "before": 41}, "before must be an integer from 0 to 40"),
            ({"file": main, "line": 1, "lines": 81}, "lines must be an integer from 1 to 80"),
            ({"file": main, "line": 1, "column": 2}, None),
        ]
        for arguments, fragment in cases:
            if fragment is None:
                out = await invoke(app, "show_source", arguments)
                assert f"source {main}:1:2" in out
            else:
                with pytest.raises(InputError, match=fragment):
                    await invoke(app, "show_source", arguments)

    asyncio.run(scenario())


def test_show_source_clips_long_source_lines(tmp_path: Path) -> None:
    long_comment = "(* " + ("x" * 650) + " *)"
    lines = [
        '"Syntax version 2.23, date: 2026-06-19-12:00:00.000 N"',
        '"Original file date: ---"',
        '"Program date: 2026-06-19-12:00:00.000, name: Main"',
        long_comment,
        "",
        "BasePicture Invocation",
        "   ( 0.0 , 0.0 , 0.0 , 1.0 , 1.0",
        "    ) : MODULEDEFINITION DateCode_ 1",
        "",
        "ModuleDef",
        "ClippingBounds = ( -1.0 , -1.0 ) ( 1.0 , 1.0 )",
        "",
        "ENDDEF (*Main*);",
    ]
    source = "\n".join(lines) + "\n"
    app = make_app(make_single_project(tmp_path, source=source))
    main = str((tmp_path / "plant" / "Main.s").resolve())

    async def scenario() -> None:
        out = await invoke(app, "show_source", {"file": main, "line": 4, "lines": 1, "before": 0})
        assert "[line shortened]" in out
        assert "x" * 600 not in out

    asyncio.run(scenario())
