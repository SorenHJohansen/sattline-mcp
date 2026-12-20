"""Validate that an sdist carries every path promised by ``MANIFEST.in``.

Usage::

    python scripts/check_sdist.py dist/*.tar.gz
"""

from __future__ import annotations

import argparse
import sys
import tarfile
from collections.abc import Sequence
from pathlib import Path

REQUIRED_FILES = (
    "README.md",
    "CHANGELOG.md",
    "SECURITY.md",
    "LICENSE",
    "MANIFEST.in",
    "pyproject.toml",
    "uv.lock",
    "docs/README.md",
    "docs/architecture.md",
    "changelog.d/README.md",
    "scripts/check_docs.py",
    "scripts/build_changelog.py",
    "scripts/check_branch_coverage.py",
    "scripts/check_sdist.py",
    "scripts/smoke_installed.py",
    "tests/test_ci_scripts.py",
    "tests/support.py",
    "tests/fixtures/config.toml",
    "tests/fixtures/projects/nav/Main.s",
    "examples/config.toml",
    "src/sattline_mcp/py.typed",
    "src/sattline_mcp/__init__.py",
    "src/sattline_mcp/tool_registry.py",
)

REQUIRED_DIRECTORIES = (
    "docs",
    "changelog.d",
    "tests",
    "scripts",
    "examples",
    "src/sattline_mcp",
)


def check_sdist(path: Path) -> list[str]:
    """Return every missing promised path in one gzipped sdist archive."""
    if not path.is_file():
        return [f"{path}: sdist archive is missing"]
    try:
        with tarfile.open(path, "r:gz") as archive:
            members = [member.name for member in archive.getmembers() if member.isfile()]
    except (OSError, tarfile.TarError) as exc:
        return [f"{path}: cannot read sdist archive: {exc}"]

    roots = {name.split("/", 1)[0] for name in members if "/" in name}
    if len(roots) != 1:
        return [f"{path}: expected one top-level sdist directory, found {sorted(roots)}"]
    root = next(iter(roots))
    relative = {name[len(root) + 1 :] for name in members if name.startswith(f"{root}/")}

    errors = [f"{path}: missing {required}" for required in REQUIRED_FILES if required not in relative]
    for directory in REQUIRED_DIRECTORIES:
        if not any(item.startswith(f"{directory}/") for item in relative):
            errors.append(f"{path}: missing files under {directory}/")
    return errors


def main(argv: Sequence[str] | None = None) -> int:
    """Check every sdist archive named on the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="+", type=Path, help="sdist .tar.gz archives to inspect")
    args = parser.parse_args(argv)

    errors: list[str] = []
    for archive in args.archives:
        errors.extend(check_sdist(archive))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    for archive in args.archives:
        print(f"{archive}: sdist contents OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
