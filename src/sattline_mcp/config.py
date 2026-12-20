"""Configuration for named SattLine projects."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from .errors import ConfigError
from .parser_api import LoadMode, LoadValidation

_PROJECT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_SERVER_KEYS = {"default_project", "max_sessions", "idle_seconds", "watch", "cache_dir"}
_PROJECT_KEYS = {"roots", "mode", "targets", "strict", "validate", "cache_dir"}


@dataclass(frozen=True, slots=True)
class ProjectConfig:
    name: str
    roots: tuple[Path, ...]
    mode: LoadMode
    targets: tuple[str, ...]
    strict: bool
    validate: LoadValidation
    cache_dir: Path


@dataclass(frozen=True, slots=True)
class ServerConfig:
    path: Path
    default_project: str
    projects: dict[str, ProjectConfig]
    max_sessions: int
    idle_seconds: float
    watch: str
    cache_dir: Path


def default_config_path() -> Path:
    configured = os.environ.get("SATTLINE_MCP_CONFIG")
    if configured:
        return Path(configured).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".config"
    return root / "sattline-mcp" / "config.toml"


def _default_cache_root() -> Path:
    base = os.environ.get("XDG_CACHE_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".cache"
    return root / "sattline-mcp"


def _mapping(value: object, where: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ConfigError(f"{where} must be a table")
    return cast("dict[str, object]", value)


def _reject_unknown(data: dict[str, object], allowed: set[str], where: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ConfigError(f"{where}: unknown key {unknown[0]!r}")


def _string(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where} must be a non-empty string")
    return value


def _bool(value: object, where: str) -> bool:
    if type(value) is not bool:
        raise ConfigError(f"{where} must be true or false")
    return value


def _integer(value: object, where: str, *, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise ConfigError(f"{where} must be an integer of at least {minimum}")
    return value


def _resolve_path(value: str, base: Path, where: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = base / path
    return path.resolve()


def _project_config(
    name: str,
    raw_project: object,
    *,
    config_path: Path,
    cache_base: Path,
) -> ProjectConfig:
    if not _PROJECT_NAME.fullmatch(name):
        raise ConfigError(f"invalid project name {name!r}")
    where = f"[projects.{name}]"
    data = _mapping(raw_project, where)
    _reject_unknown(data, _PROJECT_KEYS, where)

    roots_value = data.get("roots")
    if not isinstance(roots_value, list) or not roots_value:
        raise ConfigError(f"{where}.roots must be a non-empty list of directories")
    roots: list[Path] = []
    for index, value in enumerate(cast("list[object]", roots_value), start=1):
        root_text = _string(value, f"{where}.roots[{index}]")
        root = _resolve_path(root_text, config_path.parent, f"{where}.roots[{index}]")
        if not root.is_dir():
            raise ConfigError(f"{where}.roots[{index}] is not a directory: {root}")
        roots.append(root)

    mode_value = data.get("mode")
    if mode_value not in {"draft", "official"}:
        raise ConfigError(f"{where}.mode must be 'draft' or 'official'")
    mode = LoadMode.DRAFT if mode_value == "draft" else LoadMode.OFFICIAL

    targets_value = data.get("targets")
    if not isinstance(targets_value, list) or not targets_value:
        raise ConfigError(f"{where}.targets must be a non-empty list of target names")
    targets = tuple(
        _string(value, f"{where}.targets[{i}]") for i, value in enumerate(cast("list[object]", targets_value), start=1)
    )

    strict = _bool(data.get("strict", True), f"{where}.strict")
    validate_value = data.get("validate", "none")
    if validate_value == "none":
        validate = LoadValidation.NONE
    elif validate_value == "invoked":
        validate = LoadValidation.INVOKED
    elif validate_value == "full":
        validate = LoadValidation.FULL
    else:
        raise ConfigError(f"{where}.validate must be 'none', 'invoked', or 'full'")

    if "cache_dir" in data:
        project_cache = _resolve_path(
            _string(data["cache_dir"], f"{where}.cache_dir"), config_path.parent, f"{where}.cache_dir"
        )
    else:
        project_cache = cache_base / name / "parser"
    if project_cache in roots:
        raise ConfigError(f"{where}.cache_dir must not equal a project root: {project_cache}")
    return ProjectConfig(
        name=name,
        roots=tuple(roots),
        mode=mode,
        targets=targets,
        strict=strict,
        validate=validate,
        cache_dir=project_cache,
    )


def load_config(path: Path, *, default_project: str | None = None) -> ServerConfig:
    """Read and validate one TOML configuration file."""
    config_path = Path(path).expanduser().resolve()
    try:
        raw = config_path.read_bytes()
    except OSError as exc:
        raise ConfigError(f"cannot read configuration {config_path}: {exc}") from None
    try:
        document = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"invalid TOML in {config_path}: {exc}") from None

    _reject_unknown(document, {"server", "projects"}, "configuration")
    server = _mapping(document.get("server", {}), "[server]") if "server" in document else {}
    _reject_unknown(server, _SERVER_KEYS, "[server]")
    projects_data = _mapping(document.get("projects"), "[projects]") if "projects" in document else {}
    if not projects_data:
        raise ConfigError("configuration requires at least one [projects.<name>] table")

    cache_base = _default_cache_root()
    if "cache_dir" in server:
        cache_base = _resolve_path(
            _string(server["cache_dir"], "server.cache_dir"), config_path.parent, "server.cache_dir"
        )

    max_sessions = _integer(server.get("max_sessions", 2), "server.max_sessions", minimum=1)
    idle_seconds = float(_integer(server.get("idle_seconds", 1800), "server.idle_seconds", minimum=0))
    watch = server.get("watch", "auto")
    if watch == "auto":
        watch_mode = "auto"
    elif watch == "off":
        watch_mode = "off"
    else:
        raise ConfigError("server.watch must be 'auto' or 'off'")

    projects: dict[str, ProjectConfig] = {}
    for name, raw_project in projects_data.items():
        projects[name] = _project_config(name, raw_project, config_path=config_path, cache_base=cache_base)

    selected = default_project if default_project is not None else server.get("default_project")
    if selected is None:
        if len(projects) == 1:
            selected = next(iter(projects))
        else:
            raise ConfigError("server.default_project is required when several projects are configured")
    selected = _string(selected, "default_project")
    if selected not in projects:
        known = ", ".join(sorted(projects))
        raise ConfigError(f"default project {selected!r} is not configured; configured projects: {known}")

    return ServerConfig(
        path=config_path,
        default_project=selected,
        projects=projects,
        max_sessions=max_sessions,
        idle_seconds=idle_seconds,
        watch=watch_mode,
        cache_dir=cache_base,
    )
