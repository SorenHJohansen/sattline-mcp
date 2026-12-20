# Testing and CI

The repository treats tests as executable evidence. A change is not done until
the focused test passes, then the wider gates pass.

## Test layout

| Path | Scope |
| --- | --- |
| `tests/__init__.py` | Makes `tests` a package, so modules import shared helpers through one stable name. |
| `tests/support.py` | Typed helpers for temporary configs, synthetic projects, server construction, and tool invocation. |
| `tests/sources.py` | Small synthetic source variants used by configuration, lifecycle, and tool tests. |
| `tests/fixtures/config.toml` | Example fixture configuration in the workspace layout. |
| `tests/fixtures/projects/nav/Main.s` | Small synthetic navigation fixture, including CP1252 source text. |
| `tests/test_boundaries.py` | Parser import boundary, documented parser modules, and the complete ordered tool registry. |
| `tests/test_ci_scripts.py` | Unit tests for the document, changelog, coverage, sdist, and installed-artifact helper scripts. |
| `tests/test_config.py`, `tests/test_freshness.py`, `tests/test_render.py`, `tests/test_watcher.py` | Configuration defaults and errors, manifest change detection and symlinks, rendering budgets, and watcher safety including a fake watchdog. |
| `tests/test_lifecycle.py`, `tests/test_sessions.py` | Generation reuse and reload, failed reload handling, source-read races, concurrency, prewarm, LRU and idle eviction, active-session protection, parser cache handling, and session errors. |
| `tests/test_protocol.py`, `tests/test_server.py`, `tests/test_cli.py` | End-to-end stdio MCP behavior, server registration and error mapping, stdio lifecycle, command-line arguments, and entry points. |
| `tests/test_tools.py`, `tests/test_shared.py` | Cross-tool limits, path restrictions, project errors, and shared composition helpers. |
| `tests/test_locate.py`, `tests/test_show_source.py`, `tests/test_related.py`, `tests/test_search.py`, `tests/test_facts.py`, `tests/test_contract.py`, `tests/test_review.py` | Focused success, empty, invalid-input, truncation, and parser-error paths for each tool. |

Tests use `tmp_path` and synthetic fixtures. `tests/support.py` provides
`write_config`, `make_single_project`, `make_two_projects`, `make_app`, and
`invoke` so a test exercises the same server handler path as the protocol.
`pyproject.toml` configures pytest with `testpaths = ["tests"]`,
`pythonpath = ["src", "../sattline-parser/src"]`, `python_files` covering both
`test_*.py` and `*_test.py`, and `--strict-markers` plus `--strict-config`.

## Running tests

```bash
pytest -q
pytest tests/test_tools.py -q
pytest -k locate -q
PYTHONPATH=src:../sattline-parser/src pytest -q
python scripts/check_branch_coverage.py
```

From the sibling workspace layout, plain `pytest` resolves both `src` and the
sibling parser source through the configured `pythonpath`. A normal installed
package resolves the pinned parser release from PyPI instead. Use the explicit
`PYTHONPATH` form when running with an interpreter or environment that does not
pick up the repository configuration.

A plain `pytest` run does not enforce coverage. `scripts/check_branch_coverage.py`
runs the complete configured suite with branch coverage and is the
authoritative gate.

## Coverage gates

| Gate | Minimum | Owner |
| --- | --- | --- |
| Line coverage | 100 percent after configured exclusions | `scripts/check_branch_coverage.py` |
| Branch coverage | 100 percent after configured exclusions | `scripts/check_branch_coverage.py` |

Coverage configuration cannot express separate line and branch fail
thresholds, so `scripts/check_branch_coverage.py` runs the full suite and
enforces both gates. It writes `coverage-branch.json` and `coverage.xml` for CI
and prints the uncovered lines and branches when a gate fails. The script runs
the complete suite with pytest and coverage environment overrides scrubbed, so
an exported filter or plugin cannot narrow the run and still pass.

`pyproject.toml` configures branch coverage and a 100 percent coverage fail
under, excluding `# pragma: no cover` comments, `if TYPE_CHECKING:` blocks, and
one-line protocol or overload stubs whose body is `...`. Concrete functions
must have a real body. A purely defensive branch is either exercised by a
focused test or excluded with a documented `# pragma: no cover` comment and a
reason. The script reports excluded lines in its output so 100 percent is not
mistaken for full source coverage.

## Helper scripts

| Script | Purpose |
| --- | --- |
| `scripts/check_branch_coverage.py` | Run the full suite with branch coverage and enforce both coverage gates. |
| `scripts/build_changelog.py` | Validate fragments and an empty `[Unreleased]`, preview `[Unreleased]`, or cut a dated release. |
| `scripts/check_docs.py` | Check relative links, anchors, and dash punctuation, and extract Mermaid blocks. |
| `scripts/check_sdist.py` | Validate that a built source archive contains the promised files and directories. |
| `scripts/smoke_installed.py` | Smoke-test an installed wheel or source distribution outside the checkout. |

Usual invocations:

```bash
python scripts/check_branch_coverage.py
python scripts/build_changelog.py --check
python scripts/build_changelog.py
python scripts/build_changelog.py --release 2026.12.0 --date 2026-12-01
python scripts/check_docs.py
python scripts/check_docs.py --mermaid-dir /tmp/sattline-mcp-mermaid
python scripts/check_sdist.py dist/*.tar.gz
```

`build_changelog.py --check` validates fragments and confirms `[Unreleased]` is
empty. The plain invocation fills `[Unreleased]` for a preview only; never hand
edit `[Unreleased]` in `CHANGELOG.md`. `--release` moves the fragments under a
dated version heading, reopens an empty `[Unreleased]`, and deletes the
consumed fragment files. `check_docs.py --mermaid-dir` extracts every Mermaid
block to a directory for rendering.

## CI jobs

`.github/workflows/ci.yml` runs on pull requests, pushes to `main`, manual
dispatch, and as a reusable workflow called by publish. It uses `uv` with the
frozen environment from `uv.lock`.

| Job | What it runs |
| --- | --- |
| `lint` | Python 3.14: `ruff check src tests scripts`, `ruff format --check src tests scripts`, `pyright src tests scripts`, `python scripts/build_changelog.py --check`, `python scripts/check_docs.py`, `bandit -q -r src scripts -x tests -c pyproject.toml`, and `pre-commit run --all-files` |
| `tests` | Python 3.13 and 3.14 matrix: `python scripts/check_branch_coverage.py` on 3.13 with a `coverage.xml` existence check, and `python -m pytest` on 3.14 |
| `security` and `security-gate` | Python 3.13 on Linux and 3.14 on Windows: `pip-audit` on the locked environment and on the build backend requirements; the stable `Dependency Security Audit` check requires the full matrix to pass |
| `build-package` | Python 3.14: reproducible `python -m build`, `twine check dist/*`, `python scripts/check_sdist.py dist/*.tar.gz`, checksums, and artifact upload |
| `artifact-smoke` | Installs the built wheel and sdist in clean virtualenvs under runtime constraints and runs `scripts/smoke_installed.py` on Linux and Windows |
| `sdist-test` | Extracts the sdist, runs `uv sync --frozen --all-extras` from the archive, and runs the test suite from the extracted tree |

`.github/workflows/docs.yml` runs when documentation paths change. It checks
`scripts/check_docs.py --mermaid-dir`, requires at least one extracted Mermaid
diagram, renders every diagram with the pinned Mermaid CLI from
`.github/mermaid/`, and uploads the SVG artifact.

`.github/workflows/publish.yml` runs on `v*` tags and on manual validation
dispatch. It calls the full CI workflow first, checks the release commit, no
pending fragments, an empty `[Unreleased]`, version and release-note date
consistency, artifact checksums, and twine metadata. Only a tag reaches PyPI
through trusted publishing with attestations; manual dispatch is
validation-only.

`.github/dependabot.yml` requests weekly grouped updates for GitHub Actions,
`uv`, and pre-commit hooks only.

## Packaging

`pyproject.toml` builds a wheel and a source distribution with setuptools. The
wheel ships the `sattline_mcp` package, the `py.typed` marker, and the
`sattline-mcp` console script. The sdist is the source input downstream
packagers use, so `MANIFEST.in` promises the source, tests, documentation,
changelog files, scripts, examples, `uv.lock`, and packaging metadata needed to
inspect and verify the project from the extracted archive.

Build the distribution artifacts and validate the source archive:

```bash
python -m build
python scripts/check_sdist.py dist/*.tar.gz
```

`scripts/check_sdist.py` checks that the gzipped archive has one top-level
directory and carries every promised file and directory. Run the full
verification ladder when packaging changes, not just the sdist inspection. The
CI `build-package`, `artifact-smoke`, and `sdist-test` jobs cover the build,
twine metadata, clean-environment install smoke tests, and tests from the
extracted source archive.

`scripts/smoke_installed.py` runs from a clean virtualenv that contains only
the installed artifact and its runtime dependencies. It checks that the package
imports from outside the checkout, the `py.typed` marker and distribution
version metadata are present and match `__version__`, the seven tools are
registered in order, and both `sattline-mcp --version` and
`python -m sattline_mcp --version` print the expected version banner. The
runtime dependency bounds in `pyproject.toml` are the supported contract:
`mcp>=1.27,<2` and `sattline-parser==2026.12.0`.

## Adding a test

1. Pick the owning suite: configuration, boundaries, freshness, lifecycle,
   protocol, rendering, tools, or watcher.
2. Use `tests/support.py` and a synthetic fixture under `tests/fixtures/`. Never
   copy third-party or customer source into the repository.
3. Assert the observable contract: exact result text, locations, parser order,
   row limits, truncation notes, error wording, and `isError` results. Do not
   assert only that no exception was raised.
4. Add a boundary assertion when the change touches the parser import door, the
   tool registry, or a closed argument schema.
5. Test failure paths as well as success: stale generations, failed loads,
   changed files during reads, unknown projects, and rejected paths.
6. Run the focused file first, then `pytest -q`, then
   `python scripts/check_branch_coverage.py`.
7. Update the relevant documentation and add a changelog fragment when the
   public contract changes.
