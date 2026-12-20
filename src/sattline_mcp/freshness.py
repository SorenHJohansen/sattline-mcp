"""Cheap, conservative filesystem manifests for project freshness."""

from __future__ import annotations

import os
from pathlib import Path

from .errors import ProjectUnavailableError

type Manifest = tuple[tuple[str, str, int, int, int, int, int], ...]

_IGNORED_DIRECTORIES = frozenset({".git", "__pycache__", ".venv", ".mypy_cache", ".ruff_cache", ".pytest_cache"})


def manifest_for_roots(roots: tuple[Path, ...], cache_dir: Path | None = None) -> Manifest:
    """Return a stat manifest covering every file reachable under *roots*.

    New files are included, not only files in the previous snapshot, so a file
    that shadows an existing source changes the manifest. Directory symlinks
    are followed with cycle protection. The parser cache and repository
    metadata directories are ignored.
    """
    excluded = cache_dir.resolve() if cache_dir is not None else None
    rows: list[tuple[str, str, int, int, int, int, int]] = []

    for root in roots:
        root_path = Path(root)
        try:
            root_info = root_path.stat()
        except OSError as exc:
            raise ProjectUnavailableError(f"cannot inspect project root {root_path}: {exc}") from None
        stack: list[tuple[Path, frozenset[tuple[int, int]]]] = [
            (root_path, frozenset({(root_info.st_dev, root_info.st_ino)}))
        ]
        while stack:
            directory, ancestors = stack.pop()
            try:
                entries = list(os.scandir(directory))
            except OSError as exc:
                raise ProjectUnavailableError(f"cannot list project directory {directory}: {exc}") from None
            for entry in entries:
                if entry.is_dir(follow_symlinks=True) and entry.name in _IGNORED_DIRECTORIES:
                    continue
                path = Path(entry.path)
                try:
                    info = entry.stat(follow_symlinks=True)
                except FileNotFoundError:
                    rows.append((str(path), "x", 0, 0, 0, 0, 0))
                    continue
                except OSError as exc:
                    raise ProjectUnavailableError(f"cannot inspect project file {path}: {exc}") from None
                if entry.is_dir(follow_symlinks=True):
                    key = (info.st_dev, info.st_ino)
                    if path == excluded or key in ancestors:
                        continue
                    # Directory metadata changes when ignored or cache entries
                    # are added. File signatures below are the freshness data.
                    stack.append((path, ancestors | {key}))
                else:
                    rows.append(
                        (
                            str(path),
                            "f",
                            info.st_dev,
                            info.st_ino,
                            info.st_size,
                            info.st_mtime_ns,
                            info.st_ctime_ns,
                        )
                    )

    rows.sort(key=lambda row: (row[0], row[1]))
    return tuple(rows)
