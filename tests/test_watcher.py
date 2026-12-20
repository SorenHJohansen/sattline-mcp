from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path

import pytest

from sattline_mcp.config import load_config
from sattline_mcp.watcher import ProjectWatcher
from tests.support import make_app, make_single_project, source_text, write_config


class _FakeEvent:
    def __init__(self, src_path: object) -> None:
        self.src_path = src_path


class _FakeFileSystemEventHandler:
    def on_any_event(self, event: object) -> None:
        del event


class _FakeObserver:
    last: _FakeObserver | None = None
    fail_start = False

    def __init__(self) -> None:
        self.daemon = False
        self.scheduled: list[tuple[_FakeFileSystemEventHandler, str, bool]] = []
        self.started = False
        self.stopped = False
        self.join_timeout: float | None = None
        _FakeObserver.last = self

    def schedule(
        self,
        handler: _FakeFileSystemEventHandler,
        path: str,
        *,
        recursive: bool = False,
    ) -> None:
        self.scheduled.append((handler, path, recursive))

    def start(self) -> None:
        if type(self).fail_start:
            raise OSError("watch start failed")
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def join(self, timeout: float | None = None) -> None:
        self.join_timeout = timeout


def _install_fake_watchdog(monkeypatch: pytest.MonkeyPatch) -> None:
    watchdog = types.ModuleType("watchdog")
    observers = types.ModuleType("watchdog.observers")
    events = types.ModuleType("watchdog.events")
    watchdog.__dict__["__path__"] = []
    observers.__dict__["Observer"] = _FakeObserver
    events.__dict__["FileSystemEventHandler"] = _FakeFileSystemEventHandler
    monkeypatch.setitem(sys.modules, "watchdog", watchdog)
    monkeypatch.setitem(sys.modules, "watchdog.observers", observers)
    monkeypatch.setitem(sys.modules, "watchdog.events", events)


def test_watcher_start_and_close_are_safe_without_extra(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = make_app(make_single_project(tmp_path, watch="auto"))
    for name in ("watchdog", "watchdog.observers", "watchdog.events"):
        monkeypatch.setitem(sys.modules, name, None)

    async def scenario() -> None:
        watcher = ProjectWatcher(app.config, app.sessions, asyncio.get_running_loop())
        started = watcher.start()
        assert started is False
        watcher.close()
        watcher.notify()
        assert watcher._handles == {}

    asyncio.run(scenario())


def test_notify_debounces_and_close_cancels_handles(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path, watch="auto"))

    async def scenario() -> None:
        watcher = ProjectWatcher(app.config, app.sessions, asyncio.get_running_loop())
        watcher.notify()
        first = watcher._handles["plant"]
        watcher.notify()
        second = watcher._handles["plant"]
        assert first is not second
        assert first.cancelled()
        watcher.close()
        assert second.cancelled()
        assert watcher._handles == {}
        watcher.notify()
        assert watcher._handles == {}

    asyncio.run(scenario())


def test_refresh_task_runs_and_tracks_completion(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path, watch="auto"))

    async def scenario() -> None:
        watcher = ProjectWatcher(app.config, app.sessions, asyncio.get_running_loop())
        watcher._schedule_refresh("plant")
        task = next(iter(watcher._tasks))
        await task
        await asyncio.sleep(0)
        assert watcher._tasks == set()
        assert app.sessions._sessions["plant"].load_count == 1
        watcher.close()

    asyncio.run(scenario())


def test_refresh_logs_failure_instead_of_raising(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    app = make_app(make_single_project(tmp_path, watch="auto"))

    async def scenario() -> None:
        watcher = ProjectWatcher(app.config, app.sessions, asyncio.get_running_loop())
        with caplog.at_level("DEBUG"):
            await watcher._refresh("missing")
        await watcher._refresh("plant")
        watcher.close()

    asyncio.run(scenario())
    assert any("Watcher refresh for missing failed" in record.getMessage() for record in caplog.records)


def test_close_cancels_pending_tasks(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path, watch="auto"))

    async def scenario() -> None:
        watcher = ProjectWatcher(app.config, app.sessions, asyncio.get_running_loop())
        watcher._schedule_refresh("plant")
        assert len(watcher._tasks) == 1
        watcher.close()
        assert watcher._tasks == set()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_start_with_fake_watchdog_deduplicates_roots_and_handles_events(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "plant"
    root.mkdir(parents=True)
    (root / "Main.s").write_text(source_text(), encoding="cp1252")
    config = load_config(
        write_config(
            tmp_path,
            projects={"plant": root, "other": root},
            default="plant",
            watch="auto",
        )
    )
    app = make_app(config)
    _install_fake_watchdog(monkeypatch)
    monkeypatch.setattr(_FakeObserver, "fail_start", False)

    async def scenario() -> None:
        watcher = ProjectWatcher(app.config, app.sessions, asyncio.get_running_loop())
        assert watcher.start() is True
        observer = _FakeObserver.last
        assert observer is not None
        assert observer.daemon is True
        assert observer.started is True
        assert len(observer.scheduled) == 1
        handler, path, recursive = observer.scheduled[0]
        assert path == str(root)
        assert recursive is True

        handler.on_any_event(_FakeEvent(str(app.config.cache_dir / "cache.bin")))
        await asyncio.sleep(0)
        assert watcher._handles == {}

        handler.on_any_event(_FakeEvent(""))
        await asyncio.sleep(0)
        assert set(watcher._handles) == {"plant", "other"}

        watcher.close()
        assert observer.stopped is True
        assert observer.join_timeout == 2.0
        assert watcher._handles == {}

    asyncio.run(scenario())


def test_handler_ignores_closed_loop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = make_app(make_single_project(tmp_path, watch="auto"))
    _install_fake_watchdog(monkeypatch)
    monkeypatch.setattr(_FakeObserver, "fail_start", False)
    loop = asyncio.new_event_loop()
    loop.close()
    watcher = ProjectWatcher(app.config, app.sessions, loop)
    assert watcher.start() is True
    observer = _FakeObserver.last
    assert observer is not None
    handler = observer.scheduled[0][0]
    handler.on_any_event(_FakeEvent(""))
    assert watcher._handles == {}
    watcher.close()


def test_start_returns_false_when_observer_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = make_app(make_single_project(tmp_path, watch="auto"))
    _install_fake_watchdog(monkeypatch)
    monkeypatch.setattr(_FakeObserver, "fail_start", True)
    loop = asyncio.new_event_loop()
    watcher = ProjectWatcher(app.config, app.sessions, loop)
    try:
        assert watcher.start() is False
        assert watcher._observer is None
    finally:
        watcher.close()
        loop.close()
