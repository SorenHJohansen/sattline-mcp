from __future__ import annotations

import importlib
import runpy
from pathlib import Path

import pytest

from sattline_mcp import cli
from sattline_mcp.__version__ import __version__
from sattline_mcp.config import ServerConfig
from tests.support import write_config


def test_main_runs_server_and_returns_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_path = write_config(tmp_path)
    seen: list[ServerConfig] = []

    async def fake_serve(config: ServerConfig) -> None:
        seen.append(config)

    monkeypatch.setattr(cli, "serve_stdio", fake_serve)
    assert cli.main(["--config", str(config_path), "--log-level", "DEBUG"]) == 0
    assert len(seen) == 1
    assert seen[0].default_project == "plant"


def test_main_reports_config_error_for_explicit_and_default_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "missing.toml"
    assert cli.main(["--config", str(missing)]) == 2
    assert "configuration error" in capsys.readouterr().err

    monkeypatch.setenv("SATTLINE_MCP_CONFIG", str(missing))
    assert cli.main([]) == 2
    assert "configuration error" in capsys.readouterr().err


def test_main_returns_130_on_keyboard_interrupt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_path = write_config(tmp_path)

    async def interrupt(config: ServerConfig) -> None:
        del config
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "serve_stdio", interrupt)
    assert cli.main(["--config", str(config_path)]) == 130


def test_main_version_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_module_entry_point_executes_main(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str] | None] = []

    def fake_main(argv: list[str] | None = None) -> int:
        calls.append(argv)
        return 3

    monkeypatch.setattr(cli, "main", fake_main)
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("sattline_mcp.__main__", run_name="__main__")
    assert exc.value.code == 3
    assert calls == [None]

    module = importlib.import_module("sattline_mcp.__main__")
    assert module.main is fake_main
