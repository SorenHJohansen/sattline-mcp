from __future__ import annotations

import asyncio
from pathlib import Path
from types import TracebackType

import pytest
from mcp import types
from mcp.server import Server

from sattline_mcp import server as server_module
from sattline_mcp.server import SattlineMcpServer, serve_stdio
from sattline_mcp.sessions import SessionManager
from sattline_mcp.watcher import ProjectWatcher
from tests.support import make_app, make_single_project


def _result_text(result: types.CallToolResult) -> str:
    assert result.content
    block = result.content[0]
    assert isinstance(block, types.TextContent)
    return block.text


async def _call(app: SattlineMcpServer, name: str, arguments: dict[str, object]) -> types.CallToolResult:
    request = types.CallToolRequest(params=types.CallToolRequestParams(name=name, arguments=arguments))
    response = await app.server.request_handlers[types.CallToolRequest](request)
    result = response.root
    assert isinstance(result, types.CallToolResult)
    return result


def test_request_handlers_list_and_call_tools(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path))

    async def scenario() -> None:
        listed = await app.server.request_handlers[types.ListToolsRequest](types.ListToolsRequest())
        tools = listed.root
        assert isinstance(tools, types.ListToolsResult)
        assert [tool.name for tool in tools.tools] == [
            "locate",
            "show_source",
            "related",
            "search",
            "facts",
            "contract",
            "review",
        ]
        assert all(tool.title for tool in tools.tools)

        ok = await _call(app, "locate", {"query": "Counter"})
        assert ok.isError is False
        assert "1 match" in _result_text(ok)

        bad = await _call(app, "locate", {})
        assert bad.isError is True
        assert "query" in _result_text(bad)

        unknown = await _call(app, "not_a_tool", {})
        assert unknown.isError is True
        assert "Unknown tool" in _result_text(unknown)

    asyncio.run(scenario())


class _FakeStreams:
    async def __aenter__(self) -> tuple[object, object]:
        return (object(), object())

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        del exc_type, exc, traceback


def test_serve_stdio_watch_off_and_prewarm_done(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = make_single_project(tmp_path, watch="off")
    run_calls: list[tuple[object, object, object]] = []

    def fake_stdio() -> _FakeStreams:
        return _FakeStreams()

    async def fake_run(
        self: Server,
        read_stream: object,
        write_stream: object,
        options: object,
        raise_exceptions: bool = False,
        stateless: bool = False,
    ) -> None:
        del self, raise_exceptions, stateless
        run_calls.append((read_stream, write_stream, options))
        await asyncio.sleep(0)

    async def immediate_prewarm(self: SessionManager, project: str | None = None) -> None:
        del self, project

    monkeypatch.setattr(server_module, "stdio_server", fake_stdio)
    monkeypatch.setattr(Server, "run", fake_run)
    monkeypatch.setattr(SessionManager, "prewarm", immediate_prewarm)
    asyncio.run(serve_stdio(config))
    assert len(run_calls) == 1


def test_serve_stdio_watch_auto_closes_watcher_and_cancels_pending_prewarm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = make_single_project(tmp_path, watch="auto")
    events: list[str] = []

    def fake_stdio() -> _FakeStreams:
        return _FakeStreams()

    async def fake_run(
        self: Server,
        read_stream: object,
        write_stream: object,
        options: object,
        raise_exceptions: bool = False,
        stateless: bool = False,
    ) -> None:
        del self, read_stream, write_stream, options, raise_exceptions, stateless
        return

    async def pending_prewarm(self: SessionManager, project: str | None = None) -> None:
        del self, project
        await asyncio.Event().wait()

    def fake_start(self: ProjectWatcher) -> bool:
        del self
        events.append("start")
        return True

    def fake_close(self: ProjectWatcher) -> None:
        del self
        events.append("close")

    monkeypatch.setattr(server_module, "stdio_server", fake_stdio)
    monkeypatch.setattr(Server, "run", fake_run)
    monkeypatch.setattr(SessionManager, "prewarm", pending_prewarm)
    monkeypatch.setattr(ProjectWatcher, "start", fake_start)
    monkeypatch.setattr(ProjectWatcher, "close", fake_close)
    asyncio.run(serve_stdio(config))
    assert events == ["start", "close"]
