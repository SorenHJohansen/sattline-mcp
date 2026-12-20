from __future__ import annotations

import os
from pathlib import Path

from sattline_mcp.freshness import manifest_for_roots


def test_manifest_detects_edit_add_and_delete(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    a = root / "A.s"
    a.write_text("aaa", encoding="utf-8")
    first = manifest_for_roots((root,))
    a.write_text("bbb", encoding="utf-8")
    second = manifest_for_roots((root,))
    assert first != second
    b = root / "B.s"
    b.write_text("ccc", encoding="utf-8")
    third = manifest_for_roots((root,))
    assert second != third
    b.unlink()
    assert manifest_for_roots((root,)) == second


def test_manifest_ignores_git_and_parser_cache(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    (root / "Main.s").write_text("x", encoding="utf-8")
    cache = root / "sattline-cache"
    cache.mkdir()
    baseline = manifest_for_roots((root,), cache)
    (cache / "ast.bin").write_bytes(b"cache")
    (root / ".git").mkdir()
    (root / ".git" / "index").write_bytes(b"git")
    assert manifest_for_roots((root,), cache) == baseline


def test_manifest_follows_directory_symlink_without_looping(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (root / "Main.s").write_text("x", encoding="utf-8")
    (outside / "Lib.s").write_text("one", encoding="utf-8")
    os.symlink(outside, root / "lib")
    os.symlink(root, outside / "loop")
    first = manifest_for_roots((root,))
    (outside / "Lib.s").write_text("two", encoding="utf-8")
    assert manifest_for_roots((root,)) != first


def test_missing_root_is_reported(tmp_path: Path) -> None:
    import pytest

    from sattline_mcp.errors import ProjectUnavailableError

    with pytest.raises(ProjectUnavailableError, match="cannot inspect project root"):
        manifest_for_roots((tmp_path / "missing",))
