from __future__ import annotations

import os
from pathlib import Path

import pytest

from sattline_mcp import freshness
from sattline_mcp.errors import ProjectUnavailableError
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
    with pytest.raises(ProjectUnavailableError, match="cannot inspect project root"):
        manifest_for_roots((tmp_path / "missing",))


def test_scandir_error_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "src"
    root.mkdir()

    def fail_scandir(path: object) -> object:
        raise PermissionError(f"denied {path}")

    monkeypatch.setattr(freshness.os, "scandir", fail_scandir)
    with pytest.raises(ProjectUnavailableError, match="cannot list project directory"):
        manifest_for_roots((root,))


def test_broken_symlink_has_missing_entry_signature(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    link = root / "Broken.s"
    os.symlink(root / "missing.s", link)
    manifest = manifest_for_roots((root,))
    assert manifest == ((str(link), "x", 0, 0, 0, 0, 0),)


class _BadEntry:
    name = "Bad.s"
    path = "/project/Bad.s"

    def is_dir(self, *, follow_symlinks: bool = True) -> bool:
        del follow_symlinks
        return False

    def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
        del follow_symlinks
        raise PermissionError("cannot stat entry")


def test_file_stat_error_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "src"
    root.mkdir()

    def fake_scandir(path: object) -> list[_BadEntry]:
        del path
        return [_BadEntry()]

    monkeypatch.setattr(freshness.os, "scandir", fake_scandir)
    with pytest.raises(ProjectUnavailableError, match="cannot inspect project file"):
        manifest_for_roots((root,))
