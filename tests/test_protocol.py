from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Mapping
from pathlib import Path

from mcp import ClientSession, types
from mcp.client.stdio import StdioServerParameters, stdio_client

from sattline_mcp.contracts import ToolContext
from sattline_mcp.server import SattlineMcpServer
from sattline_mcp.tool_registry import ToolSpec
from tests.support import make_single_project

REPO = Path(__file__).parents[1]
PARSER_SRC = REPO.parent / "sattline-parser" / "src"


def _text_of(result: types.CallToolResult) -> str:
    assert result.content
    block = result.content[0]
    assert isinstance(block, types.TextContent)
    return block.text


def test_stdio_protocol_lists_and_calls_tools(tmp_path: Path) -> None:
    config = make_single_project(tmp_path)
    main = str((tmp_path / "plant" / "Main.s").resolve())
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(REPO / "src"), str(PARSER_SRC)])

    async def scenario() -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=[
                "-m",
                "sattline_mcp",
                "--config",
                str(config.path),
                "--log-level",
                "ERROR",
            ],
            env=env,
            cwd=str(REPO),
        )
        async with (
            stdio_client(params) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            initialized = await session.initialize()
            assert initialized.instructions is not None
            assert "Default project: plant" in initialized.instructions
            assert "Configured projects: plant" in initialized.instructions

            listed = await session.list_tools()
            names = [tool.name for tool in listed.tools]
            assert names == [
                "locate",
                "show_source",
                "related",
                "search",
                "facts",
                "contract",
                "review",
            ]
            assert all(tool.description for tool in listed.tools)
            assert all(tool.inputSchema["type"] == "object" for tool in listed.tools)

            located = await session.call_tool("locate", {"query": "Counter"})
            assert located.isError is False
            assert f"{main}:25:4" in _text_of(located)

            plain = await session.call_tool(
                "show_source",
                {"file": main, "line": 25, "lines": 3, "before": 1},
            )
            assert plain.isError is False
            assert "> 25 |" in _text_of(plain)

            bad_project = await session.call_tool(
                "locate",
                {"project": "missing", "query": "Counter"},
            )
            assert bad_project.isError is True
            assert "Unknown project" in _text_of(bad_project)

            bad_schema = await session.call_tool("locate", {"limit": "five"})
            assert bad_schema.isError is True

            unknown = await session.call_tool("not_a_tool", {})
            assert unknown.isError is True
            assert "Unknown tool" in _text_of(unknown)

    asyncio.run(scenario())


def test_unexpected_failure_returns_generic_message(tmp_path: Path) -> None:
    app = SattlineMcpServer(make_single_project(tmp_path))
    original = app._specs["locate"]

    async def boom(args: Mapping[str, object], context: ToolContext) -> str:
        del args, context
        raise RuntimeError("secret internal detail")

    app._specs["locate"] = ToolSpec(
        name="locate",
        title=original.title,
        description=original.description,
        input_schema=original.input_schema,
        handler=boom,
    )

    async def scenario() -> None:
        request = types.CallToolRequest(
            params=types.CallToolRequestParams(name="locate", arguments={"query": "Counter"})
        )
        result = await app.server.request_handlers[types.CallToolRequest](request)
        tool_result = result.root
        assert isinstance(tool_result, types.CallToolResult)
        assert tool_result.isError is True
        message = _text_of(tool_result)
        assert message == "Internal SattLine MCP error. Check the server log."
        assert "secret" not in message

    asyncio.run(scenario())
