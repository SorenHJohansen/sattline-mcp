"""Synthetic project and invocation helpers for tests."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from sattline_mcp.config import ServerConfig, load_config
from sattline_mcp.server import SattlineMcpServer
from sattline_mcp.tool_registry import all_tools

FIXTURE_ROOT = Path(__file__).parent / "fixtures"
FIXTURE_SOURCE = FIXTURE_ROOT / "projects" / "nav" / "Main.s"


def source_text() -> str:
    return FIXTURE_SOURCE.read_text(encoding="cp1252")


def write_config(
    tmp_path: Path,
    *,
    projects: Mapping[str, Path] | None = None,
    source: str | None = None,
    default: str = "plant",
    max_sessions: int = 2,
    idle_seconds: float = 1800,
    watch: str = "off",
    mode: str = "draft",
    validate: str = "none",
) -> Path:
    """Create a temporary config with private roots and parser cache."""
    if projects is None:
        root = tmp_path / "plant"
        root.mkdir(parents=True, exist_ok=True)
        (root / "Main.s").write_text(source if source is not None else source_text(), encoding="cp1252")
        projects = {"plant": root}
    lines = [
        "[server]",
        f"default_project = {json.dumps(default)}",
        f"max_sessions = {max_sessions}",
        f"idle_seconds = {int(idle_seconds)}",
        f"watch = {json.dumps(watch)}",
        f"cache_dir = {json.dumps(str(tmp_path / 'cache'))}",
        "",
    ]
    for name, root in projects.items():
        lines.extend(
            [
                f"[projects.{name}]",
                f"roots = [{json.dumps(str(root))}]",
                f"mode = {json.dumps(mode)}",
                'targets = ["Main"]',
                f"validate = {json.dumps(validate)}",
                "",
            ]
        )
    config_path = tmp_path / "config.toml"
    config_path.write_text("\n".join(lines), encoding="utf-8")
    return config_path


def make_single_project(
    tmp_path: Path,
    *,
    source: str | None = None,
    max_sessions: int = 2,
    idle_seconds: int = 1800,
    watch: str = "off",
) -> ServerConfig:
    path = write_config(
        tmp_path,
        source=source,
        max_sessions=max_sessions,
        idle_seconds=idle_seconds,
        watch=watch,
    )
    return load_config(path)


def make_app(config: ServerConfig) -> SattlineMcpServer:
    return SattlineMcpServer(config)


def make_two_projects(
    tmp_path: Path,
    *,
    max_sessions: int = 2,
    idle_seconds: int = 1800,
    watch: str = "off",
) -> ServerConfig:
    roots: dict[str, Path] = {}
    for name in ("plant", "other"):
        root = tmp_path / name
        root.mkdir(parents=True, exist_ok=True)
        (root / "Main.s").write_text(source_text(), encoding="cp1252")
        roots[name] = root
    path = write_config(
        tmp_path,
        projects=roots,
        default="plant",
        max_sessions=max_sessions,
        idle_seconds=idle_seconds,
        watch=watch,
    )
    return load_config(path)


def handler_for(name: str):
    for spec in all_tools():
        if spec.name == name:
            return spec.handler
    raise AssertionError(f"unknown tool {name}")


async def invoke(app: SattlineMcpServer, name: str, arguments: Mapping[str, object]) -> str:
    return await handler_for(name)(dict(arguments), app)
