"""Tests for the helper scripts that gate documentation, coverage, and packaging."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import time
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Protocol, runtime_checkable

import pytest

from sattline_mcp import __version__

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _REPO_ROOT / "scripts"
_CHANGELOG_TEMPLATE = (
    "# Changelog\n\n## [Unreleased]\n\n## [2026.11.1] - 2026-11-01\n\n### Added\n\n- Previous release.\n"
)


@runtime_checkable
class _FragmentLike(Protocol):
    path: Path
    kind: str
    body: str


@runtime_checkable
class _CheckDocsModule(Protocol):
    def _slug(self, heading: str) -> str: ...

    def _anchors(self, path: Path) -> set[str]: ...

    def _check_links(self, path: Path, root: Path) -> list[str]: ...

    def _check_dashes(self, path: Path, root: Path) -> list[str]: ...

    def _markdown_files(self, root: Path) -> list[Path]: ...

    def main(self, argv: list[str] | None = None) -> int: ...


@runtime_checkable
class _BuildChangelogModule(Protocol):
    ChangelogError: type[Exception]
    UNRELEASED_ERROR: str

    def load_fragments(self, fragment_dir: Path) -> list[_FragmentLike]: ...

    def render_section(self, fragments: list[_FragmentLike]) -> str: ...

    def unreleased_body(self, text: str) -> str: ...

    def replace_unreleased(self, text: str, section: str) -> str: ...

    def release_unreleased(self, text: str, version: str, date: str, section: str) -> str: ...

    def check(self, fragment_dir: Path, changelog_path: Path) -> None: ...

    def build(self, fragment_dir: Path, changelog_path: Path) -> None: ...

    def release(self, fragment_dir: Path, changelog_path: Path, version: str, date: str) -> None: ...

    def main(self, argv: list[str] | None = None) -> int: ...


@runtime_checkable
class _CheckBranchCoverageModule(Protocol):
    _JSON_REPORT: Path
    _XML_REPORT: Path

    def _scrubbed_env(self) -> dict[str, str]: ...

    def _remove_stale_reports(self) -> None: ...

    def _gate_failures(
        self,
        statements: int,
        covered_lines: int,
        branches: int,
        covered_branches: int,
    ) -> list[str]: ...

    def main(self) -> int: ...


@runtime_checkable
class _CheckSdistModule(Protocol):
    REQUIRED_FILES: tuple[str, ...]

    def check_sdist(self, path: Path) -> list[str]: ...

    def main(self, argv: Sequence[str] | None = None) -> int: ...


@runtime_checkable
class _SmokeInstalledModule(Protocol):
    EXPECTED_TOOLS: tuple[str, ...]

    def _check_installed_outside_checkout(self, package_file: Path, checkout: Path) -> None: ...

    def _child_env(self, base: Mapping[str, str] | None = None) -> dict[str, str]: ...

    def _check_resources(self) -> None: ...

    def _check_version_metadata(self) -> None: ...

    def _check_tools(self) -> None: ...

    def _check_version_command(self, command: list[str], *, label: str) -> None: ...


def _assert_isinstance[T](value: object, expected: type[T]) -> T:
    if not isinstance(value, expected):
        detail = f"expected {expected.__name__}, got {type(value).__name__}: {value!r}"
        raise AssertionError(detail)
    return value


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, _SCRIPTS / f"{name}.py")
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {_SCRIPTS / name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


check_docs: _CheckDocsModule = _assert_isinstance(_load("check_docs"), _CheckDocsModule)
build_changelog: _BuildChangelogModule = _assert_isinstance(_load("build_changelog"), _BuildChangelogModule)
check_branch_coverage: _CheckBranchCoverageModule = _assert_isinstance(
    _load("check_branch_coverage"),
    _CheckBranchCoverageModule,
)
check_sdist: _CheckSdistModule = _assert_isinstance(_load("check_sdist"), _CheckSdistModule)
smoke_installed: _SmokeInstalledModule = _assert_isinstance(
    _load("smoke_installed"),
    _SmokeInstalledModule,
)


def test_slug_matches_github_heading_anchors() -> None:
    assert check_docs._slug("Artifact formats") == "artifact-formats"
    assert check_docs._slug("`tools`") == "tools"
    assert check_docs._slug("[Distribution](x.md) companion") == "distribution-companion"
    assert check_docs._slug("Strict versus lenient: a/b") == "strict-versus-lenient-ab"


def test_anchors_suffix_repeated_headings(tmp_path: Path) -> None:
    page = tmp_path / "page.md"
    page.write_text(
        "# Title\n\n## Artifact formats\n\n## Artifact formats\n\n```\n## Not a heading\n```\n",
        encoding="utf-8",
    )

    assert check_docs._anchors(page) == {"title", "artifact-formats", "artifact-formats-1"}


def test_check_links_validates_relative_links_and_anchors(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    target = docs / "target.md"
    target.write_text("# Target page\n\n## Detail\n", encoding="utf-8")
    page = docs / "page.md"
    page.write_text(
        "# Page\n\n[ok](target.md#detail)\n[self](#page)\n[web](https://example.com/x)\n",
        encoding="utf-8",
    )

    assert check_docs._check_links(page, tmp_path) == []

    page.write_text("[missing file](gone.md)\n[missing anchor](target.md#nope)\n", encoding="utf-8")

    assert check_docs._check_links(page, tmp_path) == [
        "docs/page.md: missing link target gone.md",
        "docs/page.md: missing anchor #nope in target.md#nope",
    ]


def test_check_dashes_flags_only_prose_outside_fences(tmp_path: Path) -> None:
    page = tmp_path / "page.md"
    page.write_text(
        "# Page\n\nA \u2014 B\n\n```\nC \u2013 D\nE \u2014 F\n```\n\nG \u2013 H\n",
        encoding="utf-8",
    )

    assert check_docs._check_dashes(page, tmp_path) == [
        "page.md:3: dash punctuation",
        "page.md:10: dash punctuation",
    ]


def test_markdown_files_covers_optional_paths_that_exist(tmp_path: Path) -> None:
    (tmp_path / "docs" / "sub").mkdir(parents=True)
    (tmp_path / "docs" / "sub" / "nested.md").write_text("# Nested\n", encoding="utf-8")
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "README.md").write_text("# Package\n", encoding="utf-8")
    (tmp_path / "changelog.d").mkdir()
    (tmp_path / "changelog.d" / "slug.added.md").write_text("- **Add.** x\n", encoding="utf-8")
    (tmp_path / ".opencode").mkdir()
    (tmp_path / ".opencode" / "note.md").write_text("# Note\n", encoding="utf-8")
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "pull_request_template.md").write_text("# Checklist\n", encoding="utf-8")
    for name in ("README.md", "AGENTS.md", "CHANGELOG.md", "SECURITY.md"):
        (tmp_path / name).write_text(f"# {name}\n", encoding="utf-8")

    files = set(check_docs._markdown_files(tmp_path))

    assert tmp_path / "docs" / "sub" / "nested.md" in files
    assert tmp_path / "src" / "pkg" / "README.md" in files
    assert tmp_path / "changelog.d" / "slug.added.md" in files
    assert tmp_path / ".opencode" / "note.md" in files
    assert tmp_path / ".github" / "pull_request_template.md" in files
    assert tmp_path / "SECURITY.md" in files
    assert tmp_path / "README.md" in files


def test_check_docs_allows_missing_optional_root_and_agent_paths(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "page.md").write_text("# Page\n", encoding="utf-8")

    assert check_docs._markdown_files(tmp_path) == [docs / "page.md"]
    assert check_docs.main(["--root", str(tmp_path)]) == 0


def test_check_docs_fails_closed_on_missing_root_docs_or_markdown(tmp_path: Path) -> None:
    assert check_docs.main(["--root", str(tmp_path / "absent")]) == 1

    empty_root = tmp_path / "empty"
    empty_root.mkdir()
    assert check_docs.main(["--root", str(empty_root)]) == 1

    docs_root = tmp_path / "docs-root"
    (docs_root / "docs").mkdir(parents=True)
    assert check_docs.main(["--root", str(docs_root)]) == 1


def test_check_docs_main_fails_on_broken_link_or_dash(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    page = docs / "page.md"
    page.write_text("# Page\n\n[missing](gone.md)\n\nA \u2014 B\n", encoding="utf-8")

    assert check_docs.main(["--root", str(tmp_path)]) == 1


def test_check_docs_mermaid_extraction_is_idempotent_and_collision_free(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    (docs / "a").mkdir(parents=True)
    diagram = "# Page\n\n```mermaid\ngraph TD\nA-->B\n```\n"
    (docs / "a-b.md").write_text(diagram, encoding="utf-8")
    (docs / "a" / "b.md").write_text(diagram, encoding="utf-8")
    destination = tmp_path / "mermaid"
    destination.mkdir()
    stale = destination / "stale.mmd"
    stale.write_text("old", encoding="utf-8")

    assert check_docs.main(["--root", str(tmp_path), "--mermaid-dir", str(destination)]) == 0
    first = sorted(destination.glob("*.mmd"))
    assert len(first) == 2
    assert stale not in first

    assert check_docs.main(["--root", str(tmp_path), "--mermaid-dir", str(destination)]) == 0
    assert sorted(destination.glob("*.mmd")) == first


def _write_fragment(directory: Path, name: str, body: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(body, encoding="utf-8")
    return path


def _write_changelog(path: Path, template: str = _CHANGELOG_TEMPLATE) -> Path:
    path.write_text(template, encoding="utf-8")
    return path


def test_load_fragments_sorts_and_skips_readme(tmp_path: Path) -> None:
    fragment_dir = tmp_path / "changelog.d"
    _write_fragment(fragment_dir, "README.md", "fragment guide\n")
    _write_fragment(fragment_dir, "b.fixed.md", "- **Fix.** Second.\n")
    _write_fragment(fragment_dir, "a.added.md", "  - **Add.** First.\n  ")

    fragments = build_changelog.load_fragments(fragment_dir)

    assert [fragment.path.name for fragment in fragments] == ["a.added.md", "b.fixed.md"]
    assert [fragment.kind for fragment in fragments] == ["added", "fixed"]
    assert fragments[0].body == "- **Add.** First."
    assert build_changelog.load_fragments(tmp_path / "absent") == []


@pytest.mark.parametrize(
    ("name", "body", "message"),
    [
        ("Bad.added.md", "- text\n", "expected <slug>.<type>.md"),
        ("slug.other.md", "- text\n", "unknown type 'other'"),
        ("slug.added.md", "  \n", "fragment is empty"),
        ("slug.added.md", "text\n", "must start with a Markdown bullet"),
    ],
)
def test_load_fragments_rejects_invalid_fragments(tmp_path: Path, name: str, body: str, message: str) -> None:
    fragment_dir = tmp_path / "changelog.d"
    _write_fragment(fragment_dir, name, body)

    with pytest.raises(build_changelog.ChangelogError, match=message):
        build_changelog.load_fragments(fragment_dir)


def test_render_section_groups_by_keep_a_changelog_order(tmp_path: Path) -> None:
    fragment_dir = tmp_path / "changelog.d"
    _write_fragment(fragment_dir, "z.security.md", "- **Harden.** Z.\n")
    _write_fragment(fragment_dir, "a.fixed.md", "- **Fix.** A.\n")
    _write_fragment(fragment_dir, "b.added.md", "- **Add.** B.\n")

    section = build_changelog.render_section(build_changelog.load_fragments(fragment_dir))

    assert section == ("### Added\n\n- **Add.** B.\n\n### Fixed\n\n- **Fix.** A.\n\n### Security\n\n- **Harden.** Z.")


def test_unreleased_body_reads_correct_slice() -> None:
    assert build_changelog.unreleased_body(_CHANGELOG_TEMPLATE).strip() == ""
    tail_only = "# Changelog\n\n## [Unreleased]\n\n- pending\n"
    assert build_changelog.unreleased_body(tail_only).strip() == "- pending"
    with pytest.raises(build_changelog.ChangelogError, match="missing ## \\[Unreleased\\]"):
        build_changelog.unreleased_body("# Changelog\n")


def test_replace_unreleased_handles_empty_filled_and_missing_sections() -> None:
    assert "### Added" in build_changelog.replace_unreleased(_CHANGELOG_TEMPLATE, "### Added\n\n- One.")
    assert "- pending" not in build_changelog.replace_unreleased(
        _CHANGELOG_TEMPLATE.replace("## [Unreleased]\n", "## [Unreleased]\n\n- pending\n"),
        "",
    )

    with pytest.raises(build_changelog.ChangelogError, match="missing ## \\[Unreleased\\]"):
        build_changelog.replace_unreleased("# Changelog\n", "- one")
    with pytest.raises(build_changelog.ChangelogError, match="no section after"):
        build_changelog.replace_unreleased("## [Unreleased]\n", "- one")


def test_release_unreleased_moves_section_and_reopens_unreleased() -> None:
    updated = build_changelog.release_unreleased(
        _CHANGELOG_TEMPLATE,
        "2026.12.1",
        "2026-12-20",
        "### Added\n\n- New tool.",
    )

    assert "## [Unreleased]\n\n## [2026.12.1] - 2026-12-20\n\n### Added\n\n- New tool.\n" in updated
    assert "## [2026.11.1] - 2026-11-01" in updated
    assert build_changelog.unreleased_body(updated).strip() == ""


def test_release_unreleased_rejects_dirty_unreleased_duplicate_and_missing_section() -> None:
    dirty = _CHANGELOG_TEMPLATE.replace("## [Unreleased]\n", "## [Unreleased]\n\n- hand edited\n")
    with pytest.raises(build_changelog.ChangelogError, match="must stay empty"):
        build_changelog.release_unreleased(dirty, "2026.12.1", "2026-12-20", "- new")
    with pytest.raises(build_changelog.ChangelogError, match="already has a heading"):
        build_changelog.release_unreleased(_CHANGELOG_TEMPLATE, "2026.11.1", "2026-11-20", "- new")
    with pytest.raises(build_changelog.ChangelogError, match="no section after"):
        build_changelog.release_unreleased("## [Unreleased]\n", "2026.12.1", "2026-12-20", "- new")


def test_changelog_check_and_build_update_preview(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    fragment_dir = tmp_path / "changelog.d"
    _write_fragment(fragment_dir, "new.added.md", "- **Add.** Thing.\n")
    changelog = _write_changelog(tmp_path / "CHANGELOG.md")

    assert build_changelog.main(["--check", "--fragment-dir", str(fragment_dir), "--changelog", str(changelog)]) == 0
    assert "1 pending" in capsys.readouterr().out

    assert build_changelog.main(["--fragment-dir", str(fragment_dir), "--changelog", str(changelog)]) == 0
    assert "assembled 1 fragments" in capsys.readouterr().out
    text = changelog.read_text(encoding="utf-8")
    assert "### Added\n\n- **Add.** Thing." in text
    assert build_changelog.unreleased_body(text).strip() != ""


def test_changelog_check_and_release_report_errors(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fragment_dir = tmp_path / "changelog.d"
    fragment_dir.mkdir()
    dirty = _write_changelog(
        tmp_path / "dirty.md",
        _CHANGELOG_TEMPLATE.replace("## [Unreleased]\n", "## [Unreleased]\n\n- hand edited\n"),
    )
    assert build_changelog.main(["--check", "--fragment-dir", str(fragment_dir), "--changelog", str(dirty)]) == 1
    assert "must stay empty" in capsys.readouterr().err

    _write_fragment(fragment_dir, "Bad.added.md", "- text\n")
    changelog = _write_changelog(tmp_path / "CHANGELOG.md")
    assert build_changelog.main(["--check", "--fragment-dir", str(fragment_dir), "--changelog", str(changelog)]) == 1
    assert "expected <slug>.<type>.md" in capsys.readouterr().err
    assert (
        build_changelog.main(["--release", "bad", "--fragment-dir", str(fragment_dir), "--changelog", str(changelog)])
        == 1
    )
    assert "invalid version" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("version", "date", "message"),
    [
        ("", "2026-12-20", "must not be empty"),
        ("2026.12", "2026-12-20", "expected YYYY.M.N"),
        ("2026.12.1", "2026-13-01", "invalid release date"),
        ("2026.11.1", "2026-12-20", "does not match release date"),
    ],
)
def test_release_validates_version_and_date(tmp_path: Path, version: str, date: str, message: str) -> None:
    fragment_dir = tmp_path / "changelog.d"
    _write_fragment(fragment_dir, "new.added.md", "- **Add.** Thing.\n")
    changelog = _write_changelog(tmp_path / "CHANGELOG.md")

    with pytest.raises(build_changelog.ChangelogError, match=message):
        build_changelog.release(fragment_dir, changelog, version, date)


def test_release_requires_fragments(tmp_path: Path) -> None:
    fragment_dir = tmp_path / "changelog.d"
    fragment_dir.mkdir()
    changelog = _write_changelog(tmp_path / "CHANGELOG.md")

    with pytest.raises(build_changelog.ChangelogError, match="no fragments to release"):
        build_changelog.release(fragment_dir, changelog, "2026.12.1", "2026-12-20")


def test_main_release_moves_fragments_and_deletes_them(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fragment_dir = tmp_path / "changelog.d"
    fragment = _write_fragment(fragment_dir, "new.fixed.md", "- **Fix.** Thing.\n")
    readme = _write_fragment(fragment_dir, "README.md", "guide\n")
    changelog = _write_changelog(tmp_path / "CHANGELOG.md")

    assert (
        build_changelog.main(
            [
                "--release",
                "2026.12.1",
                "--date",
                "2026-12-20",
                "--fragment-dir",
                str(fragment_dir),
                "--changelog",
                str(changelog),
            ]
        )
        == 0
    )
    assert "released 2026.12.1 with 1 fragments" in capsys.readouterr().out
    assert not fragment.exists()
    assert readme.exists()
    text = changelog.read_text(encoding="utf-8")
    assert "## [2026.12.1] - 2026-12-20" in text
    assert "### Fixed\n\n- **Fix.** Thing." in text
    assert build_changelog.unreleased_body(text).strip() == ""


def test_scrubbed_env_drops_pytest_and_coverage_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k narrow")
    monkeypatch.setenv("PYTEST_PLUGINS", "some_plugin")
    monkeypatch.setenv("COVERAGE_RCFILE", "/tmp/coverage.ini")
    monkeypatch.setenv("COVERAGE_PROCESS_START", "/tmp/coverage.ini")
    monkeypatch.setenv("COVERAGE_FILE", "/tmp/.coverage.custom")
    monkeypatch.setenv("COV_CORE_SOURCE", "src")
    monkeypatch.setenv("SATTLINE_MCP_KEEP", "1")

    env = check_branch_coverage._scrubbed_env()

    assert "PYTEST_ADDOPTS" not in env
    assert "PYTEST_PLUGINS" not in env
    assert "COVERAGE_RCFILE" not in env
    assert "COVERAGE_PROCESS_START" not in env
    assert "COVERAGE_FILE" not in env
    assert "COV_CORE_SOURCE" not in env
    assert env["SATTLINE_MCP_KEEP"] == "1"


def test_branch_coverage_removes_stale_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    json_report = tmp_path / "coverage-branch.json"
    xml_report = tmp_path / "coverage.xml"
    json_report.write_text("{}", encoding="utf-8")
    xml_report.write_text("<coverage/>", encoding="utf-8")
    monkeypatch.setattr(check_branch_coverage, "_JSON_REPORT", json_report)
    monkeypatch.setattr(check_branch_coverage, "_XML_REPORT", xml_report)

    check_branch_coverage._remove_stale_reports()

    assert not json_report.exists()
    assert not xml_report.exists()


def test_branch_coverage_gate_rejects_zero_denominators_and_low_totals() -> None:
    assert check_branch_coverage._gate_failures(0, 0, 0, 0) == [
        "line coverage has zero measured statements",
        "branch coverage has zero measured branches",
    ]
    assert check_branch_coverage._gate_failures(100, 99, 100, 100) == ["line coverage 99.00% < 100.00%"]
    assert check_branch_coverage._gate_failures(100, 100, 100, 99) == ["branch coverage 99.00% < 100.00%"]
    assert check_branch_coverage._gate_failures(100, 100, 100, 100) == []


def _fake_pytest_result(
    args: Sequence[str] | None = None, returncode: int = 0
) -> subprocess.CompletedProcess[list[str]]:
    return subprocess.CompletedProcess(list(args or []), returncode=returncode)


def test_branch_coverage_main_returns_pytest_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(check_branch_coverage, "_JSON_REPORT", tmp_path / "coverage-branch.json")
    monkeypatch.setattr(check_branch_coverage, "_XML_REPORT", tmp_path / "coverage.xml")

    def fake_run(
        command: Sequence[str], *, cwd: Path, env: Mapping[str, str], check: bool
    ) -> subprocess.CompletedProcess[list[str]]:
        assert cwd == _REPO_ROOT
        assert check is False
        assert "--cov-branch" in command
        assert "PYTEST_ADDOPTS" not in env
        return _fake_pytest_result(command, returncode=2)

    monkeypatch.setenv("PYTEST_ADDOPTS", "-k narrow")
    monkeypatch.setattr(subprocess, "run", fake_run)

    assert check_branch_coverage.main() == 2
    assert "tests errored" in capsys.readouterr().err


def test_branch_coverage_main_rejects_missing_or_old_reports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    json_report = tmp_path / "coverage-branch.json"
    xml_report = tmp_path / "coverage.xml"
    monkeypatch.setattr(check_branch_coverage, "_JSON_REPORT", json_report)
    monkeypatch.setattr(check_branch_coverage, "_XML_REPORT", xml_report)

    def fake_run(
        command: Sequence[str], *, cwd: Path, env: Mapping[str, str], check: bool
    ) -> subprocess.CompletedProcess[list[str]]:
        return _fake_pytest_result(command)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert check_branch_coverage.main() == 1
    assert "did not produce a fresh coverage-branch.json" in capsys.readouterr().err

    json_report.write_text("{}", encoding="utf-8")
    xml_report.write_text("<coverage/>", encoding="utf-8")
    old_time = time.time_ns() - 10_000_000_000
    os.utime(json_report, ns=(old_time, old_time))
    os.utime(xml_report, ns=(old_time, old_time))

    def keep_reports() -> None:
        return None

    monkeypatch.setattr(check_branch_coverage, "_remove_stale_reports", keep_reports)
    assert check_branch_coverage.main() == 1
    assert "did not produce a fresh coverage-branch.json" in capsys.readouterr().err


def _write_coverage_reports(
    json_report: Path,
    xml_report: Path,
    payload: Mapping[str, object],
) -> None:
    json_report.write_text(json.dumps(payload), encoding="utf-8")
    xml_report.write_text("<coverage/>", encoding="utf-8")


def test_branch_coverage_main_lists_uncovered_lines_and_branches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    json_report = tmp_path / "coverage-branch.json"
    xml_report = tmp_path / "coverage.xml"
    payload: dict[str, object] = {
        "totals": {
            "num_statements": 100,
            "covered_lines": 99,
            "num_branches": 100,
            "covered_branches": 99,
        },
        "files": {
            "src/mod.py": {
                "missing_lines": [3, 9],
                "missing_branches": [[1, 2], [3, 4]],
            }
        },
    }
    monkeypatch.setattr(check_branch_coverage, "_JSON_REPORT", json_report)
    monkeypatch.setattr(check_branch_coverage, "_XML_REPORT", xml_report)

    def fake_run(
        command: Sequence[str], *, cwd: Path, env: Mapping[str, str], check: bool
    ) -> subprocess.CompletedProcess[list[str]]:
        _write_coverage_reports(json_report, xml_report, payload)
        return _fake_pytest_result(command)

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert check_branch_coverage.main() == 1
    captured = capsys.readouterr()
    assert "line coverage:   99.00%" in captured.out
    assert "src/mod.py: uncovered lines [3, 9]" in captured.err
    assert "src/mod.py: uncovered branches 1->2, 3->4" in captured.err


def test_branch_coverage_main_passes_full_coverage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    json_report = tmp_path / "coverage-branch.json"
    xml_report = tmp_path / "coverage.xml"
    payload: dict[str, object] = {
        "totals": {
            "num_statements": 100,
            "covered_lines": 100,
            "excluded_lines": 4,
            "num_branches": 100,
            "covered_branches": 100,
        },
        "files": {},
    }
    monkeypatch.setattr(check_branch_coverage, "_JSON_REPORT", json_report)
    monkeypatch.setattr(check_branch_coverage, "_XML_REPORT", xml_report)

    def fake_run(
        command: Sequence[str], *, cwd: Path, env: Mapping[str, str], check: bool
    ) -> subprocess.CompletedProcess[list[str]]:
        _write_coverage_reports(json_report, xml_report, payload)
        return _fake_pytest_result(command)

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert check_branch_coverage.main() == 0
    captured = capsys.readouterr()
    assert "excluded lines:  4 of 104 executable lines" in captured.out
    assert "coverage gates OK" in captured.out


def _write_sdist_roots(path: Path, roots: Mapping[str, Sequence[str]]) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for root, files in roots.items():
            for relative in files:
                data = b"x\n"
                info = tarfile.TarInfo(f"{root}/{relative}")
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))


def _write_sdist(path: Path, files: Sequence[str], *, root: str = "package-1.0") -> None:
    _write_sdist_roots(path, {root: files})


def test_check_sdist_requires_promised_paths(tmp_path: Path) -> None:
    archive = tmp_path / "package-1.0.tar.gz"
    _write_sdist(archive, check_sdist.REQUIRED_FILES)

    assert check_sdist.check_sdist(archive) == []
    assert check_sdist.main([str(archive)]) == 0

    incomplete = tmp_path / "incomplete-1.0.tar.gz"
    _write_sdist(incomplete, ("CHANGELOG.md",))
    errors = check_sdist.check_sdist(incomplete)
    assert any("missing docs/README.md" in error for error in errors)
    assert any("missing files under scripts/" in error for error in errors)
    assert check_sdist.main([str(incomplete)]) == 1
    assert check_sdist.check_sdist(tmp_path / "missing.tar.gz") == [
        f"{tmp_path / 'missing.tar.gz'}: sdist archive is missing"
    ]


def test_check_sdist_rejects_bad_archives_and_multiple_roots(tmp_path: Path) -> None:
    corrupt = tmp_path / "corrupt.tar.gz"
    corrupt.write_bytes(b"not a tarball")
    assert any("cannot read sdist archive" in error for error in check_sdist.check_sdist(corrupt))

    split = tmp_path / "split.tar.gz"
    _write_sdist_roots(split, {"one": ("README.md",), "two": ("uv.lock",)})
    assert check_sdist.check_sdist(split) == [f"{split}: expected one top-level sdist directory, found ['one', 'two']"]


def test_smoke_installed_requires_package_outside_checkout_and_scrubs_child_env(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    outside = tmp_path / "venv" / "site-packages" / "sattline_mcp" / "__init__.py"
    outside.parent.mkdir(parents=True)
    smoke_installed._check_installed_outside_checkout(outside, checkout)

    inside = checkout / "src" / "sattline_mcp" / "__init__.py"
    inside.parent.mkdir(parents=True)
    with pytest.raises(RuntimeError, match="imported from checkout path"):
        smoke_installed._check_installed_outside_checkout(inside, checkout)

    environment = smoke_installed._child_env(
        {
            "PYTHONPATH": "src",
            "PYTHONHOME": "/opt/python",
            "PYTHONSTARTUP": "startup.py",
            "KEEP": "1",
        }
    )
    assert environment == {"KEEP": "1"}


def test_smoke_installed_checks_resources_and_tools() -> None:
    smoke_installed._check_resources()
    smoke_installed._check_tools()
    assert smoke_installed.EXPECTED_TOOLS == (
        "locate",
        "show_source",
        "related",
        "search",
        "facts",
        "contract",
        "review",
    )


def test_smoke_installed_version_metadata_and_command(monkeypatch: pytest.MonkeyPatch) -> None:
    def installed_version(name: str) -> str:
        assert name == "sattline-mcp"
        return __version__

    monkeypatch.setattr(importlib.metadata, "version", installed_version)
    smoke_installed._check_version_metadata()

    def wrong_version(name: str) -> str:
        assert name == "sattline-mcp"
        return "0.0.0"

    monkeypatch.setattr(importlib.metadata, "version", wrong_version)
    with pytest.raises(RuntimeError, match=r"metadata reports '0\.0\.0'"):
        smoke_installed._check_version_metadata()

    smoke_installed._check_version_command(
        [sys.executable, "-c", f"print('sattline-mcp {__version__}')"],
        label="good version",
    )
    with pytest.raises(RuntimeError, match="emitted 'wrong'"):
        smoke_installed._check_version_command(
            [sys.executable, "-c", "print('wrong')"],
            label="bad version",
        )
    with pytest.raises(RuntimeError, match="exited 3"):
        smoke_installed._check_version_command(
            [sys.executable, "-c", "raise SystemExit(3)"],
            label="failing version",
        )


def test_coverage_exclude_pattern_only_matches_one_line_stub_definitions() -> None:
    data = tomllib.loads((_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    coverage = data["tool"]["coverage"]
    assert coverage["run"]["branch"] is True
    assert coverage["report"]["fail_under"] == 100
    patterns = coverage["report"]["exclude_also"]
    assert len(patterns) == 1
    pattern = patterns[0]
    assert re.search(pattern, "def stub(): ...\n") is not None
    assert re.search(pattern, "    ...\n") is None
    assert re.search(pattern, "def concrete():\n    ...\n") is None
