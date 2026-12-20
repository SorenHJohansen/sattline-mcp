"""Smoke test for an *installed* sattline-mcp artifact (wheel or sdist).

Run from a clean virtualenv that only contains the built artifact (plus the
runtime deps it pulls in). Verifies:
- the package imports from outside the checkout and reports a CalVer version
- the PEP 561 marker ships with the package
- the seven documented tools are registered in order
- the ``sattline-mcp`` console script and ``python -m sattline_mcp`` both emit
  the version banner
"""

from __future__ import annotations

import importlib.metadata
import importlib.resources
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import sattline_mcp
from sattline_mcp import __version__
from sattline_mcp.tool_registry import all_tools

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRUBBED_CHILD_ENV = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP")
EXPECTED_TOOLS = (
    "locate",
    "show_source",
    "related",
    "search",
    "facts",
    "contract",
    "review",
)


def _check_installed_outside_checkout(package_file: Path, checkout: Path) -> None:
    package_path = package_file.resolve()
    checkout_path = checkout.resolve()
    if package_path.is_relative_to(checkout_path):
        raise RuntimeError(
            f"sattline_mcp was imported from checkout path {package_path}; "
            "run smoke_installed.py inside a clean virtualenv with the built artifact installed"
        )


def _child_env(base: Mapping[str, str] | None = None) -> dict[str, str]:
    environment = dict(os.environ if base is None else base)
    for name in _SCRUBBED_CHILD_ENV:
        environment.pop(name, None)
    return environment


def _check_resources() -> None:
    package = importlib.resources.files("sattline_mcp")
    if not package.joinpath("py.typed").is_file():
        raise RuntimeError("PEP 561 marker py.typed is missing from the installed package")


def _check_version_metadata() -> None:
    try:
        installed = importlib.metadata.version("sattline-mcp")
    except importlib.metadata.PackageNotFoundError as exc:
        raise RuntimeError("installed sattline-mcp distribution metadata is missing") from exc
    if installed != __version__:
        raise RuntimeError(f"sattline-mcp metadata reports {installed!r}, expected {__version__!r}")


def _check_tools() -> None:
    specs = all_tools()
    names = tuple(spec.name for spec in specs)
    if names != EXPECTED_TOOLS:
        raise RuntimeError(f"registered tools were {names!r}, expected {EXPECTED_TOOLS!r}")
    for spec in specs:
        if not spec.description:
            raise RuntimeError(f"tool {spec.name!r} has no description")
        if spec.handler is None:
            raise RuntimeError(f"tool {spec.name!r} has no handler")


def _check_version_command(command: list[str], *, label: str) -> None:
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
            env=_child_env(),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{label} timed out") from exc
    if completed.returncode != 0:
        raise RuntimeError(f"{label} exited {completed.returncode}: {completed.stderr.strip()}")
    expected = f"sattline-mcp {__version__}"
    if completed.stdout.strip() != expected:
        raise RuntimeError(f"{label} emitted {completed.stdout.strip()!r}, expected {expected!r}")


def _check_cli() -> None:
    console = _console_script()
    _check_version_command([console, "--version"], label="sattline-mcp --version")
    _check_version_command(
        [sys.executable, "-m", "sattline_mcp", "--version"],
        label="python -m sattline_mcp --version",
    )


def _console_script() -> str:
    """The installed ``sattline-mcp`` script: beside the interpreter, else on ``PATH``."""
    for candidate in (
        Path(sys.executable).with_name("sattline-mcp"),
        Path(sys.executable).with_name("sattline-mcp.exe"),
    ):
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("sattline-mcp")
    if found is None:
        raise RuntimeError("the sattline-mcp console script is missing from the installed environment")
    return found


def main() -> None:
    """Run the installed-artifact checks and print a summary."""
    _check_installed_outside_checkout(Path(sattline_mcp.__file__), _REPO_ROOT)
    _check_resources()
    _check_version_metadata()
    _check_tools()
    _check_cli()
    print(f"smoke OK (sattline-mcp {__version__})")


if __name__ == "__main__":
    main()
