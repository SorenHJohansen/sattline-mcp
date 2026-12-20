from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from sattline_mcp import sessions as sessions_module
from sattline_mcp.errors import (
    InputError,
    ProjectUnavailableError,
    SourceDataError,
    StaleGenerationError,
)
from sattline_mcp.parser_api import SattLineProject
from sattline_mcp.sessions import GenerationView, ProjectSession, _Generation
from tests.support import (
    invoke,
    make_app,
    make_single_project,
    make_two_projects,
    source_text,
)


class _ProjectStub:
    def __init__(self, programs: dict[str, object]) -> None:
        self._programs = programs

    def programs(self) -> dict[str, object]:
        return self._programs

    def get(self, name: str) -> object:
        return self._programs[name]


def test_view_source_reads_cache_and_rejects_unknown_and_stale(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))
    main = str((tmp_path / "plant" / "Main.s").resolve())
    outside = tmp_path / "outside.txt"
    outside.write_text("not project source", encoding="utf-8")

    async def scenario() -> None:
        async with app.sessions.use(None) as view:
            assert view.source_path_for_unit("Main") == main
            assert view.resolve_loaded_file(main) == main
            assert view.parser_file_key(main)
            assert view.read_source(main) == source_text()
            assert view.read_source(main) == source_text()
            with pytest.raises(InputError, match="not a loaded source"):
                view.read_source(str(tmp_path / "missing.s"))
            with pytest.raises(InputError, match="absolute paths"):
                view.read_source("relative.s")
            with pytest.raises(InputError, match="not a loaded source"):
                view.resolve_loaded_file(str(outside))
            with pytest.raises(InputError, match="not a loaded source"):
                view.parser_file_key(str(outside))
            with pytest.raises(InputError, match="is not loaded"):
                view.source_path_for_program("Missing")

        session = app.sessions._sessions["plant"]
        generation = session.generation
        assert generation is not None
        session.generation = None
        with pytest.raises(StaleGenerationError):
            session.check_unchanged(generation)
        with pytest.raises(StaleGenerationError):
            session.read_source(generation, main)

    asyncio.run(scenario())


def test_loaded_files_skips_units_without_source_and_view_rejects_them(tmp_path: Path) -> None:
    config = make_single_project(tmp_path)
    session = ProjectSession(config.projects["plant"], next_token=lambda: 1)
    stub = _ProjectStub({"NoSource": SimpleNamespace(name="NoSource", source_path=None)})
    project = cast(SattLineProject, stub)
    assert session._loaded_files(project) == {}
    generation = _Generation(token=7, manifest=(), project=project, loaded={})
    view = GenerationView(session, generation)
    assert view.generation_id == 7
    assert view.name == "plant"
    with pytest.raises(InputError, match="has no loaded source"):
        view.source_path_for_program("NoSource")


def test_manifest_failure_clears_generation(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        await invoke(app, "locate", {"query": "Counter"})
        session = app.sessions._sessions["plant"]
        assert session.generation is not None
        (tmp_path / "plant").rename(tmp_path / "plant-moved")
        with pytest.raises(ProjectUnavailableError, match="cannot inspect project root"):
            await invoke(app, "locate", {"query": "Counter"})
        assert session.generation is None

    asyncio.run(scenario())


def test_prepare_gives_up_when_files_keep_changing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = make_app(make_single_project(tmp_path))
    session = ProjectSession(app.config.projects["plant"], next_token=lambda: 1)
    original_load = session._load
    count = 0

    def churn() -> SattLineProject:
        nonlocal count
        count += 1
        project = original_load()
        (tmp_path / "plant" / f"note-{count}.txt").write_text("changed", encoding="utf-8")
        return project

    monkeypatch.setattr(session, "_load", churn)
    with pytest.raises(ProjectUnavailableError, match="kept changing while it was loaded"):
        session.prepare_sync()
    assert count == 3
    assert session.generation is None


def test_zero_idle_and_all_pinned_trim_leave_sessions(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path, idle_seconds=0, max_sessions=1))

    async def scenario() -> None:
        await invoke(app, "locate", {"query": "Counter"})
        assert "plant" in app.sessions._sessions

    asyncio.run(scenario())

    manager = make_app(make_two_projects(tmp_path / "two", max_sessions=1)).sessions
    for name in ("plant", "other"):
        session = ProjectSession(manager.config.projects[name], next_token=manager._next_token)
        session.references = 1
        manager._sessions[name] = session
    manager._trim_locked(time.monotonic())
    assert set(manager._sessions) == {"plant", "other"}
    manager._trim_locked(time.monotonic(), keep="plant")
    assert set(manager._sessions) == {"plant", "other"}


def test_stale_error_does_not_clear_replaced_generation(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        with pytest.raises(StaleGenerationError):
            async with app.sessions.use(None):
                session = app.sessions._sessions["plant"]
                session.generation = None
                raise StaleGenerationError()
        assert app.sessions._sessions["plant"].generation is None

    asyncio.run(scenario())


def test_prewarm_logs_tool_and_unexpected_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        with caplog.at_level("WARNING"):
            await app.sessions.prewarm("missing")

        async def fail_prepare(self: ProjectSession) -> None:
            raise RuntimeError("boom")

        monkeypatch.setattr(ProjectSession, "prepare", fail_prepare)
        with caplog.at_level("ERROR"):
            await app.sessions.prewarm()

    asyncio.run(scenario())
    messages = [record.getMessage() for record in caplog.records]
    assert any("Prewarm failed for missing" in message for message in messages)
    assert any("Unexpected prewarm failure for plant" in message for message in messages)


def test_read_source_maps_parser_read_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = make_app(make_single_project(tmp_path))

    def fail_read(path: Path) -> str:
        raise OSError(f"unreadable {path}")

    monkeypatch.setattr(sessions_module, "source_text_for_parse", fail_read)

    async def scenario() -> None:
        async with app.sessions.use(None) as view:
            path = view.source_path_for_unit("Main")
            with pytest.raises(SourceDataError, match="Could not read source"):
                view.read_source(path)

    asyncio.run(scenario())


def test_canonical_falls_back_when_resolve_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_resolve(self: Path, strict: bool = False) -> Path:
        raise OSError("loop")

    monkeypatch.setattr(Path, "resolve", fail_resolve)
    assert sessions_module._canonical("/tmp/a/../b") == os.path.abspath("/tmp/a/../b")
