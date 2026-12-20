"""Optional filesystem watcher used to refresh sessions ahead of queries."""

from __future__ import annotations

import asyncio
import logging
from importlib import import_module
from pathlib import Path
from typing import Protocol, cast

from .config import ServerConfig
from .sessions import SessionManager

_LOGGER = logging.getLogger(__name__)


class _EventHandler(Protocol):
    def on_any_event(self, event: object) -> None: ...


class _ObserverHandle(Protocol):
    daemon: bool

    def schedule(self, event_handler: _EventHandler, path: str, *, recursive: bool = False) -> object: ...
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def join(self, timeout: float | None = None) -> None: ...


class ProjectWatcher:
    """Debounce filesystem events into best-effort background refreshes."""

    def __init__(self, config: ServerConfig, manager: SessionManager, loop: asyncio.AbstractEventLoop) -> None:
        self.config = config
        self.manager = manager
        self.loop = loop
        self._observer: _ObserverHandle | None = None
        self._handles: dict[str, asyncio.TimerHandle] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self._closed = False

    def notify(self) -> None:
        if self._closed:
            return
        for name in self.config.projects:
            previous = self._handles.pop(name, None)
            if previous is not None:
                previous.cancel()
            self._handles[name] = self.loop.call_later(0.25, self._schedule_refresh, name)

    def _schedule_refresh(self, project: str) -> None:
        self._handles.pop(project, None)
        task = self.loop.create_task(self._refresh(project))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _refresh(self, project: str) -> None:
        try:
            async with self.manager.use(project):
                return
        except Exception as exc:  # noqa: BLE001
            # Freshness is still checked on the next query; a failed ahead
            # refresh never turns into a stale successful answer.
            _LOGGER.debug("Watcher refresh for %s failed: %s", project, exc)

    def start(self) -> bool:
        try:
            observers = import_module("watchdog.observers")
        except ImportError:
            _LOGGER.info("watchdog is not installed; using per-call manifest checks only")
            return False

        events = import_module("watchdog.events")
        loop = self.loop
        watcher = self

        def on_any_event(_handler: object, event: object) -> None:
            path = getattr(event, "src_path", "")
            if path and str(path).startswith(str(watcher.config.cache_dir)):
                return
            try:
                loop.call_soon_threadsafe(watcher.notify)
            except RuntimeError:
                return

        handler_base = cast("type[object]", events.FileSystemEventHandler)
        handler = cast(
            _EventHandler,
            type("_Handler", (handler_base,), {"on_any_event": on_any_event})(),
        )
        observer = cast(_ObserverHandle, observers.Observer())
        observer.daemon = True
        watched: set[Path] = set()
        for project in self.config.projects.values():
            for root in project.roots:
                if root not in watched:
                    watched.add(root)
        try:
            for root in watched:
                observer.schedule(handler, str(root), recursive=True)
            observer.start()
        except OSError as exc:
            _LOGGER.warning("Watcher could not start: %s", exc)
            return False
        self._observer = observer
        return True

    def close(self) -> None:
        self._closed = True
        observer = self._observer
        self._observer = None
        if observer is not None:
            observer.stop()
            observer.join(timeout=2.0)
        for handle in self._handles.values():
            handle.cancel()
        self._handles.clear()
        for task in list(self._tasks):
            task.cancel()
        self._tasks.clear()
