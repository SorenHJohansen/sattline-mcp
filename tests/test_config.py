from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from sattline_mcp.config import default_config_path, load_config
from sattline_mcp.errors import ConfigError
from tests.support import write_config


def test_loads_relative_paths_and_defaults(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        "\n".join(
            [
                "[server]",
                'watch = "off"',
                f"cache_dir = {json.dumps(str(tmp_path / 'cache'))}",
                "[projects.one]",
                'roots = ["src"]',
                'mode = "official"',
                'targets = ["Main"]',
            ]
        ),
        encoding="utf-8",
    )
    config = load_config(config_path)
    assert config.default_project == "one"
    assert config.max_sessions == 2
    assert config.idle_seconds == 1800
    project = config.projects["one"]
    assert project.roots == (root.resolve(),)
    assert project.mode.value == "official"
    assert project.strict is True
    assert project.validate.value == "none"
    assert project.cache_dir == tmp_path / "cache" / "one" / "parser"


def test_override_default_project(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    config_path = write_config(tmp_path, projects={"one": root})
    config = load_config(config_path, default_project="one")
    assert config.default_project == "one"


@pytest.mark.parametrize(
    ("body", "fragment"),
    [
        ("[projects.x]\nroots=[]\nmode='draft'\ntargets=['Main']", "roots must be a non-empty list"),
        (
            '[projects.x]\nroots=["missing"]\nmode="draft"\ntargets=["Main"]',
            "is not a directory",
        ),
        (
            '[projects.x]\nroots=["."]\nmode="other"\ntargets=["Main"]',
            "mode must be",
        ),
        (
            '[projects.x]\nroots=["."]\nmode="draft"\ntargets=[]',
            "targets must be a non-empty list",
        ),
        (
            '[projects.x]\nroots=["."]\nmode="draft"\ntargets=["Main"]\nextra=1',
            "unknown key",
        ),
        (
            "[server]\ndefault_project='missing'\n[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']",
            "not configured",
        ),
    ],
)
def test_invalid_configuration_names_the_problem(tmp_path: Path, body: str, fragment: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(body + "\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=fragment.replace("'", "'")):
        load_config(path)


def test_rejects_missing_file_and_bad_toml(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="cannot read configuration"):
        load_config(tmp_path / "missing.toml")
    bad = tmp_path / "bad.toml"
    bad.write_text("[server\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid TOML"):
        load_config(bad)


def test_rejects_unknown_project_name_shape(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        '[projects."../x"]\nroots=["."]\nmode="draft"\ntargets=["Main"]\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="invalid project name"):
        load_config(path)


def test_default_config_path_prefers_env_then_xdg_then_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    explicit = tmp_path / "explicit.toml"
    monkeypatch.setenv("SATTLINE_MCP_CONFIG", str(explicit))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert default_config_path() == explicit

    monkeypatch.setenv("SATTLINE_MCP_CONFIG", "")
    assert default_config_path() == tmp_path / "xdg" / "sattline-mcp" / "config.toml"

    monkeypatch.delenv("XDG_CONFIG_HOME")
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    assert default_config_path() == home / ".config" / "sattline-mcp" / "config.toml"


def test_default_cache_root_honours_xdg_cache_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "src"
    root.mkdir()
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        "\n".join(
            [
                "[projects.one]",
                'roots = ["src"]',
                'mode = "draft"',
                'targets = ["Main"]',
            ]
        ),
        encoding="utf-8",
    )
    cache = tmp_path / "xdg-cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache))
    config = load_config(config_path)
    assert config.cache_dir == cache / "sattline-mcp"
    assert config.projects["one"].cache_dir == cache / "sattline-mcp" / "one" / "parser"


def test_explicit_project_options_and_validate_modes(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    path = tmp_path / "config.toml"
    path.write_text(
        "\n".join(
            [
                "[projects.one]",
                'roots = ["src"]',
                'mode = "draft"',
                'targets = ["Main"]',
                "strict = false",
                'validate = "invoked"',
                'cache_dir = "private-cache"',
            ]
        ),
        encoding="utf-8",
    )
    config = load_config(path)
    project = config.projects["one"]
    assert project.strict is False
    assert project.validate.value == "invoked"
    assert project.cache_dir == tmp_path / "private-cache"

    for value in ("full",):
        path.write_text(
            "\n".join(
                [
                    "[projects.one]",
                    'roots = ["src"]',
                    'mode = "draft"',
                    'targets = ["Main"]',
                    f'validate = "{value}"',
                ]
            ),
            encoding="utf-8",
        )
        assert load_config(path).projects["one"].validate.value == value


def test_default_watch_mode_is_auto(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    path = tmp_path / "config.toml"
    path.write_text(
        '[projects.one]\nroots = ["src"]\nmode = "draft"\ntargets = ["Main"]\n',
        encoding="utf-8",
    )
    assert load_config(path).watch == "auto"


@pytest.mark.parametrize(
    ("body", "fragment"),
    [
        ("extra = 1\n[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']", "configuration: unknown key"),
        ("server = \"bad\"\n[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']", "[server] must be a table"),
        (
            "[server]\nbogus = true\n[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']",
            "[server]: unknown key",
        ),
        ("[server]\nwatch = 'off'\n", "requires at least one"),
        ("projects = 1\n", "[projects] must be a table"),
        ("[projects]\nx = 1\n", "[projects.x] must be a table"),
        (
            "[projects.x]\nroots=[' ']\nmode='draft'\ntargets=['Main']",
            "must be a non-empty string",
        ),
        (
            "[projects.x]\nroots=['.']\nmode='draft'\ntargets=['']",
            "must be a non-empty string",
        ),
        (
            "[projects.x]\nroots='.'\nmode='draft'\ntargets=['Main']",
            "roots must be a non-empty list",
        ),
        (
            "[projects.x]\nroots=['.']\nmode='draft'\ntargets='Main'",
            "targets must be a non-empty list",
        ),
        (
            "[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']\nstrict='yes'",
            "strict must be true or false",
        ),
        (
            "[server]\nmax_sessions=0\n[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']",
            "max_sessions must be an integer of at least 1",
        ),
        (
            "[server]\nmax_sessions='2'\n[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']",
            "max_sessions must be an integer of at least 1",
        ),
        (
            "[server]\nidle_seconds=-1\n[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']",
            "idle_seconds must be an integer of at least 0",
        ),
        (
            "[server]\nwatch='always'\n[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']",
            "watch must be 'auto' or 'off'",
        ),
        (
            "[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']\nvalidate='sometimes'",
            "validate must be",
        ),
        (
            "[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']\ncache_dir=''",
            "cache_dir must be a non-empty string",
        ),
        (
            "[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']\ncache_dir='.'",
            "cache_dir must not equal a project root",
        ),
        (
            "[server]\ndefault_project=''\n[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']",
            "default_project must be a non-empty string",
        ),
        (
            "[server]\ndefault_project=7\n[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']",
            "default_project must be a non-empty string",
        ),
        (
            "[projects.x]\nroots=['.']\nmode='draft'\ntargets=['Main']\n"
            "[projects.y]\nroots=['.']\nmode='draft'\ntargets=['Main']",
            "default_project is required",
        ),
    ],
)
def test_more_invalid_configuration_is_reported(tmp_path: Path, body: str, fragment: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(body + "\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=re.escape(fragment)):
        load_config(path)


def test_rejects_invalid_utf8_configuration(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(ConfigError, match="invalid TOML"):
        load_config(path)
