"""MCP server wiring and stdio lifecycle."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from contextlib import suppress

from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from .__version__ import __version__
from .config import ServerConfig
from .errors import ToolError
from .instructions import build_instructions
from .sessions import SessionManager
from .tool_registry import ToolSpec, all_tools
from .watcher import ProjectWatcher

_LOGGER = logging.getLogger(__name__)


class SattlineMcpServer:
    """Own one configured server and its session manager."""

    def __init__(self, config: ServerConfig) -> None:
        self.config = config
        self.sessions = SessionManager(config)
        specs = all_tools()
        self._specs: dict[str, ToolSpec] = {spec.name: spec for spec in specs}
        self._tools = [
            types.Tool(
                name=spec.name,
                title=spec.title,
                description=spec.description,
                inputSchema=spec.input_schema,
            )
            for spec in specs
        ]
        self.server = Server(
            "sattline-mcp",
            version=__version__,
            instructions=build_instructions(config),
        )
        self._register()

    def _register(self) -> None:
        server = self.server

        @server.list_tools()
        async def list_tools() -> list[types.Tool]:
            return list(self._tools)

        @server.call_tool()
        async def call_tool(name: str, arguments: Mapping[str, object]) -> types.CallToolResult:
            spec = self._specs.get(name)
            if spec is None:
                return _error_result(f"Unknown tool {name!r}. Call tools/list to see available tools.")
            try:
                text = await spec.handler(dict(arguments), self)
            except ToolError as exc:
                return _error_result(exc.message)
            except Exception:
                _LOGGER.exception("Unhandled failure in tool %s", name)
                return _error_result("Internal SattLine MCP error. Check the server log.")
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=text)],
                isError=False,
            )


def _error_result(message: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=message)],
        isError=True,
    )


async def serve_stdio(config: ServerConfig) -> None:
    """Serve one MCP connection over stdio until the client closes it."""
    app = SattlineMcpServer(config)
    watcher: ProjectWatcher | None = None
    async with stdio_server() as (read_stream, write_stream):
        if config.watch == "auto":
            watcher = ProjectWatcher(config, app.sessions, asyncio.get_running_loop())
            watcher.start()
        prewarm = asyncio.create_task(app.sessions.prewarm())
        try:
            await app.server.run(
                read_stream,
                write_stream,
                app.server.create_initialization_options(),
            )
        finally:
            if watcher is not None:
                watcher.close()
            if not prewarm.done():
                prewarm.cancel()
            with suppress(asyncio.CancelledError):
                await prewarm
