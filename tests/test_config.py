from __future__ import annotations

import json
from pathlib import Path

import pytest

from sattline_mcp.config import load_config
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
