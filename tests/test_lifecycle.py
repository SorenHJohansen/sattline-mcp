from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from sattline_mcp.errors import ProjectUnavailableError, StaleGenerationError
from tests.support import (
    invoke,
    make_app,
    make_single_project,
    make_two_projects,
    source_text,
)


def test_reuses_generation_and_reloads_after_edit_or_new_file(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))
    main = tmp_path / "plant" / "Main.s"

    async def scenario() -> None:
        await invoke(app, "locate", {"query": "Counter"})
        session = app.sessions._sessions["plant"]
        assert session.load_count == 1

        await invoke(app, "locate", {"query": "Counter"})
        assert session.load_count == 1

        main.write_text(source_text().replace("Limit", "Total"), encoding="cp1252")
        out = await invoke(app, "locate", {"query": "Total"})
        assert "1 match" in out
        assert session.load_count == 2

        (tmp_path / "plant" / "NewUnit.s").write_text("not loaded\n", encoding="cp1252")
        await invoke(app, "locate", {"query": "Counter"})
        assert session.load_count == 3

    asyncio.run(scenario())


def test_failed_reload_never_serves_previous_generation(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))
    main = tmp_path / "plant" / "Main.s"

    async def scenario() -> None:
        assert "1 match" in await invoke(app, "locate", {"query": "Counter"})
        session = app.sessions._sessions["plant"]
        assert session.load_count == 1

        main.write_text("not sattline\n", encoding="cp1252")
        with pytest.raises(ProjectUnavailableError, match="could not be loaded"):
            await invoke(app, "locate", {"query": "Counter"})
        assert session.generation is None
        assert session.load_count == 1

        main.write_text(source_text(), encoding="cp1252")
        assert "1 match" in await invoke(app, "locate", {"query": "Counter"})
        assert session.load_count == 2

    asyncio.run(scenario())


def test_source_read_that_races_an_edit_invalidates_generation(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))
    main = tmp_path / "plant" / "Main.s"

    async def scenario() -> None:
        with pytest.raises(StaleGenerationError):
            async with app.sessions.use(None) as view:
                path = view.source_path_for_unit("Main")
                main.write_text(source_text().replace("Counter", "Count"), encoding="cp1252")
                view.read_source(path)
        session = app.sessions._sessions["plant"]
        assert session.generation is None
        assert "1 match" in await invoke(app, "locate", {"query": "Count"})
        assert session.load_count == 2
        assert session.generation is not None

    asyncio.run(scenario())


def test_concurrent_calls_share_one_initial_load(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        results = await asyncio.gather(*(invoke(app, "locate", {"query": "Counter"}) for _ in range(4)))
        assert all("1 match" in result for result in results)
        assert app.sessions._sessions["plant"].load_count == 1

    asyncio.run(scenario())


def test_prewarm_is_reused(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        await app.sessions.prewarm()
        assert app.sessions._sessions["plant"].load_count == 1
        await invoke(app, "locate", {"query": "Counter"})
        assert app.sessions._sessions["plant"].load_count == 1

    asyncio.run(scenario())


def test_lru_evicts_unpinned_session(tmp_path: Path) -> None:
    app = make_app(make_two_projects(tmp_path, max_sessions=1))

    async def scenario() -> None:
        await invoke(app, "locate", {"project": "plant", "query": "Counter"})
        first = app.sessions._sessions["plant"]
        await invoke(app, "locate", {"project": "other", "query": "Counter"})
        assert "plant" not in app.sessions._sessions
        assert "other" in app.sessions._sessions
        await invoke(app, "locate", {"project": "plant", "query": "Counter"})
        assert app.sessions._sessions["plant"] is not first
        assert app.sessions._sessions["plant"].load_count == 1
        assert len(app.sessions._sessions) == 1

    asyncio.run(scenario())


def test_idle_session_is_evicted_on_next_access(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        await invoke(app, "locate", {"query": "Counter"})
        session = app.sessions._sessions["plant"]
        session.last_used -= 10000
        await invoke(app, "locate", {"query": "Counter"})
        assert app.sessions._sessions["plant"] is not session
        assert app.sessions._sessions["plant"].load_count == 1

    asyncio.run(scenario())


def test_active_session_cannot_be_evicted(tmp_path: Path) -> None:
    app = make_app(make_two_projects(tmp_path, max_sessions=1))

    async def scenario() -> None:
        entered = asyncio.Event()
        release = asyncio.Event()

        async def hold_plant() -> None:
            async with app.sessions.use("plant"):
                entered.set()
                await release.wait()

        task = asyncio.create_task(hold_plant())
        await entered.wait()
        held = app.sessions._sessions["plant"]
        await invoke(app, "locate", {"project": "other", "query": "Counter"})
        assert app.sessions._sessions.get("plant") is held
        assert held.references == 1
        release.set()
        await task
        assert app.sessions._sessions.get("plant") is held

    asyncio.run(scenario())


def test_two_projects_load_independently(tmp_path: Path) -> None:
    app = make_app(make_two_projects(tmp_path))

    async def scenario() -> None:
        a, b = await asyncio.gather(
            invoke(app, "locate", {"project": "plant", "query": "Counter"}),
            invoke(app, "locate", {"project": "other", "query": "Counter"}),
        )
        assert "project=plant" in a and "project=other" in b
        assert app.sessions._sessions["plant"].load_count == 1
        assert app.sessions._sessions["other"].load_count == 1

    asyncio.run(scenario())
