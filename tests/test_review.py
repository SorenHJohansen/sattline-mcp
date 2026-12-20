from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path

import pytest

from sattline_mcp.errors import InputError, SourceDataError
from sattline_mcp.parser_api import ReviewDocument, ReviewRow
from sattline_mcp.tools import review
from tests.support import StubView, invoke, make_app, make_single_project


def test_review_kinds_validation_and_filters(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        listed = await invoke(
            app,
            "review",
            {
                "unit": "Main",
                "kinds": ["module", "comment"],
                "outline": False,
                "include_comments": True,
                "limit": 50,
            },
        )
        assert "review Main" in listed
        assert "module BasePicture" in listed
        assert "comment" in listed

        text = await invoke(
            app,
            "review",
            {
                "unit": "Main",
                "kinds": "module,comment",
                "outline": False,
                "include_comments": True,
                "limit": 50,
            },
        )
        assert "module BasePicture" in text

        for kinds in (" ", [], [1], ["module", ""]):
            with pytest.raises(InputError, match="kinds must"):
                await invoke(app, "review", {"unit": "Main", "kinds": kinds})

        with pytest.raises(InputError, match="start_line must be positive"):
            await invoke(app, "review", {"unit": "Main", "start_line": 0})
        with pytest.raises(InputError, match="end_line must be positive"):
            await invoke(app, "review", {"unit": "Main", "end_line": 0})
        with pytest.raises(InputError, match="start_line must not be after end_line"):
            await invoke(app, "review", {"unit": "Main", "start_line": 5, "end_line": 2})

        empty = await invoke(
            app,
            "review",
            {"unit": "Main", "start_line": 999, "end_line": 1000},
        )
        assert "0 rows" in empty
        assert "No review rows match this range or filter" in empty

    asyncio.run(scenario())


def test_review_detailed_rows_include_source_literals_and_written_text(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))
    main = str((tmp_path / "plant" / "Main.s").resolve())

    async def scenario() -> None:
        detailed = await invoke(
            app,
            "review",
            {
                "unit": "Main",
                "outline": False,
                "include_comments": True,
                "include_literals": True,
                "limit": 50,
            },
        )
        assert "written=0.0" in detailed
        assert f"{main}  expression Speed" in detailed

    asyncio.run(scenario())


def test_review_row_helper_renders_written_and_clamped() -> None:
    row = ReviewRow(
        kind="expression",
        module_path="Main",
        name=None,
        line=None,
        column=None,
        start=None,
        end=None,
        source=None,
        written="1",
        clamped=True,
        comments=(),
        detail=None,
    )
    assert review._row("/p/Main.s", row) == "/p/Main.s  expression  module=Main  written=1  clamped"


def test_review_cache_hit_and_eviction(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = make_app(make_single_project(tmp_path))
    calls: list[str] = []
    original = review.review_source_text

    def counting_review(
        source: str,
        *,
        name: str | None = None,
        coded: bool = False,
        module: str | None = None,
        kinds: str | Sequence[str] | None = None,
        start_line: int | None = None,
        end_line: int | None = None,
        outline: bool = False,
        include_comments: bool = True,
        include_literals: bool = True,
        limit: int | None = None,
        log_failures: bool = True,
    ) -> ReviewDocument:
        calls.append(source)
        return original(
            source,
            name=name,
            coded=coded,
            module=module,
            kinds=kinds,
            start_line=start_line,
            end_line=end_line,
            outline=outline,
            include_comments=include_comments,
            include_literals=include_literals,
            limit=limit,
            log_failures=log_failures,
        )

    monkeypatch.setattr(review, "review_source_text", counting_review)

    async def scenario() -> None:
        await invoke(app, "review", {"unit": "Main", "limit": 3})
        await invoke(app, "review", {"unit": "Main", "limit": 3})
        assert len(calls) == 1

    asyncio.run(scenario())

    review._CACHE.clear()
    empty = ReviewDocument(encoding="plain", program=None, rows=(), name=None)
    try:
        for index in range(review._CACHE_LIMIT + 2):
            review._cache_put((index,), empty)
        assert len(review._CACHE) == review._CACHE_LIMIT
        assert (0,) not in review._CACHE
        assert (1,) not in review._CACHE
        assert review._cache_get((2,)) is empty
        assert review._cache_get((999,)) is None
    finally:
        review._CACHE.clear()


def test_review_maps_filter_and_parse_errors(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        with pytest.raises(InputError, match="matched no rows"):
            await invoke(app, "review", {"unit": "Main", "module": "Missing"})

    asyncio.run(scenario())

    view = StubView(source_paths={"Main": "/p/Main.s"}, source_text="not sattline\n")
    with pytest.raises(SourceDataError, match="Could not build review rows"):
        review._run(
            view,
            unit="Main",
            module=None,
            kinds=None,
            start_line=None,
            end_line=None,
            outline=True,
            include_comments=False,
            include_literals=False,
            limit=10,
        )
