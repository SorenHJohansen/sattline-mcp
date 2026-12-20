from __future__ import annotations

import asyncio
from pathlib import Path

from sattline_mcp.watcher import ProjectWatcher
from tests.support import make_app, make_single_project


def test_watcher_start_and_close_are_safe_with_or_without_extra(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path, watch="auto"))

    async def scenario() -> None:
        watcher = ProjectWatcher(app.config, app.sessions, asyncio.get_running_loop())
        started = watcher.start()
        assert type(started) is bool
        watcher.close()
        watcher.notify()
        assert watcher._handles == {}

    asyncio.run(scenario())
