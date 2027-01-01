# Development

## Setup

Requires Python 3.13 or newer.

```bash
git clone https://github.com/SorenHJohansen/sattline-mcp.git
cd sattline-mcp
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

A normal install resolves the pinned `sattline-parser==2026.12.0` dependency
from PyPI. Install `.[watch]` to add the optional `watchdog` dependency.
Install `.[dev]` for the development tools declared in `pyproject.toml`,
including pytest with pytest-cov, Ruff, Pyright, build, twine, Bandit, pip-audit,
and pre-commit.

`uv` is the CI standard and the lockfile source:

```bash
uv sync --frozen --all-extras
```

The sibling parser checkout remains the local alternative when you are
iterating on parser changes alongside this server.

The workspace keeps `sattline-parser` in the sibling directory. Run and test
against that checkout without installing the parser package:

```bash
PYTHONPATH=src:../sattline-parser/src python3 -m sattline_mcp --config /path/to/config.toml
PYTHONPATH=src:../sattline-parser/src python3 -m pytest tests
```

`pyproject.toml` also lists `src` and `../sattline-parser/src` in the pytest
`pythonpath` for this workspace layout. The sibling checkout is development
input only; the published package depends on the pinned parser release.

## Repository map

| Path | Role |
| --- | --- |
| `src/sattline_mcp/` | The server package |
| `src/sattline_mcp/parser_api.py` | The only import door to `sattline-parser` |
| `src/sattline_mcp/tools/` | One module per tool and shared argument and row helpers |
| `src/sattline_mcp/py.typed` | PEP 561 marker shipped in the wheel |
| `tests/` | Config, boundary, script, freshness, lifecycle, protocol, rendering, tool, and watcher suites |
| `tests/fixtures/` | Synthetic project and configuration fixtures |
| `docs/` | Documentation index, architecture, configuration, tools, development, and testing |
| `examples/config.toml` | Example server and project configuration |
| `scripts/` | Coverage, changelog, documentation, sdist, and installed-artifact smoke checks |
| `pyproject.toml` | Package metadata, dependency bounds, pytest, coverage, Ruff, and Bandit configuration |
| `uv.lock` | Locked dependency set used by CI and shipped in the sdist |
| `pyrightconfig.json` | Strict Pyright configuration over source, tests, and scripts |
| `.pre-commit-config.yaml` | Ruff, repository hygiene, docs, and changelog hooks |
| `MANIFEST.in` | Promised source-distribution contents |
| `.github/workflows/ci.yml` | Lint, tests, security audit, packaging, smoke, and sdist jobs |
| `.github/workflows/docs.yml` | Link, anchor, prose, and Mermaid rendering checks |
| `.github/workflows/publish.yml` | Tag validation and PyPI trusted publishing |
| `.github/pull_request_template.md` | Pull request boundary and verification checklist |
| `.github/dependabot.yml` | Weekly grouped updates for actions, uv, and pre-commit |
| `README.md` | Public entry point |
| `CHANGELOG.md` | Release history, assembled from fragments |
| `changelog.d/` | One fragment per user-visible change, named `<slug>.<type>.md` |
| `SECURITY.md` | Vulnerability reporting and security scope |
| `LICENSE` | MIT license |

## Workflow

```mermaid
flowchart LR
    A["start from owning module or failing test"] --> B["smallest grounded edit"]
    B --> C["focused pytest run"]
    C --> D{"passes?"}
    D -->|no| B
    D -->|yes| E["widen: ruff, pyright, pre-commit"]
    E --> F["full pytest and coverage script"]
    F --> G["update docs and add a changelog fragment"]
    G --> H["feature branch and pull request"]
```

Rules:

1. Never commit directly to `main`. Work on a feature branch and land through a
   pull request.
2. Commits, pushes of feature branches, pull request creation and merges, and
   release tags may be made as needed without asking; only destructive data
   deletion is approval-gated.
3. Start from the owning module. Transport and tool registration belong in
   `server.py` and `tool_registry.py`; configuration belongs in `config.py`;
   freshness belongs in `freshness.py`; generations, locking, and eviction
   belong in `sessions.py`; shared rendering belongs in `render.py`; a tool
   belongs in its own `tools/<name>.py` module. Parser behavior belongs in the
   parser repository, never here.
4. Make the smallest edit that tests the hypothesis, then run the first focused
   check immediately. Widen only after it passes.
5. Keep the parser boundary. No module other than `parser_api.py` imports
   `sattline_parser`, and `parser_api.py` only re-exports documented public
   names. Do not duplicate parser logic in the MCP layer; consume parser
   results and preserve parser order.
6. Keep the server read-only and stdio-only. Do not add a network listener,
   source edits, an analyzer, or policy findings.
7. Do not add semantic search, embeddings, model downloads, or relevance
   ranking. Those are intentionally absent and should be considered only
   against measured failures of the deterministic tools.
8. Keep touched Python files clean under Ruff and Pyright, and name the exact
   file, anchor, or failing test in the change explanation.

## Writing style

The repository follows these rules in code comments, docs, changelog
fragments, commit messages, and pull requests:

- No dashes used as punctuation. Never use an em dash or en dash. Use a comma,
  a colon, a full stop, parentheses, or a new sentence. Hyphens inside compound
  words and identifiers are normal text and stay.
- Describe behavior, not origin. Say "the server returns loaded source paths",
  never where an example or rule was learned. Keep out customer names, private
  library names, internal paths, build numbers, and third-party identifiers.
- This project is unofficial. Use "SattLine" only to name the format; do not
  imply affiliation with ABB.
- Describe only implemented behavior. Do not claim semantic search exists, and
  do not promise a parser feature that the public API does not expose.

## Typing conventions

The package, tests, and scripts are strict-typed. `pyrightconfig.json` runs
Pyright in `strict` mode over `src`, `tests`, and `scripts` with Python 3.13.
The `tests/` execution environment disables only `reportPrivateUsage`, so test
code keeps the unknown-type and missing-annotation rules. Bare `# type: ignore`
comments are disabled, and unnecessary inline directives are reported.

- Annotate every function, fixture, parameterized argument, helper, and test,
  including an explicit `-> None` on tests. Ruff's `ANN` rules enforce this.
- Prefer `object`, protocols, `TypeGuard`, `isinstance` narrowing, and shared
  typed helpers over `Any`, `cast`, and `getattr`.
- Shared test helpers live in `tests/support.py`. Keep fixture construction and
  invocation helpers typed so tests do not reach around the interfaces.
- Do not add `# type: ignore`. No inline Pyright ignores are currently needed;
  if one becomes unavoidable at an external boundary, keep it to the narrowest
  possible scope and explain why.
- Do not add file-level Pyright suppressions. Fix the code or use a typed
  helper.
- Keep type annotations meaningful to the protocol boundaries in `contracts.py`.
  Tool modules should depend on `ProjectView` and `ToolContext`, not private
  session internals.
- Ruff runs with `ruff check src tests scripts` and
  `ruff format --check src tests scripts`. Its configured rules include
  annotation, import, exception, simplification, and line-length standards from
  `pyproject.toml`; fix the cause instead of adding blanket suppressions.

## Pre-commit

`.pre-commit-config.yaml` runs Ruff and Ruff format, repository hygiene hooks
(trailing whitespace, line endings, YAML, TOML, JSON, merge conflicts, and large
files), the documentation check, and the changelog check. Run it before opening
a pull request:

```bash
pre-commit run --all-files
```

## Versioning and changelog

- `CHANGELOG.md` follows Keep a Changelog and is assembled by
  `scripts/build_changelog.py`. Never edit its `[Unreleased]` section by hand.
- The initial release is `0.1.0`. Future release versions use calendar
  versioning: `YYYY.M.N`. The year and month name the month the release is
  published, and `N` increments within that month.
  `scripts/build_changelog.py --release` refuses a version whose year or month
  differs from the release date.
- The version orders releases; it is not a compatibility contract.
- The public surface is the seven tool names, their input schemas and output
  contract, the command-line options, and the configuration keys. See
  [tools.md](tools.md), [configuration.md](configuration.md), and the entry
  point in [../README.md](../README.md).
- A breaking change is marked in the changelog and lands in the release that
  makes it. A superseded field, alias, name, or behavior is removed in the
  release that replaces it, so read the changelog before upgrading across a
  breaking entry.
- Every pull request that changes user-visible behavior adds one fragment file
  named `changelog.d/<slug>.<type>.md`, where `type` is `added`, `changed`,
  `removed`, `fixed`, or `security` and the content is bullet text only.
- A documentation change needs a fragment when it changes the public contract;
  a pure clarification does not. [../changelog.d/README.md](../changelog.d/README.md)
  owns the naming rules and build commands.
- Since `0.1.0` is already released, do not leave a pending fragment for it.
- CI runs `python scripts/build_changelog.py --check`. A release cuts the dated
  heading from the fragments with
  `python scripts/build_changelog.py --release <version> --date <YYYY-MM-DD>`;
  do not move `[Unreleased]` entries by hand.
- Publication is tag-driven. Pushing a `v<version>` tag calls the full CI
  workflow first, then verifies the release commit, an empty `[Unreleased]`, no
  pending fragments, version and release-note date consistency, artifact
  checksums, and distribution metadata before PyPI trusted publishing with
  attestations. Manual publish dispatch is validation-only and never uploads.

## Documentation maintenance

This repository is maintained by AI agents. Treat these documents as part of
the product:

- [docs/README.md](README.md) is the index and responsibility statement.
  [architecture.md](architecture.md) owns the module map, invariants, and
  failure paths. Each page owns one subject and cross-links the others.
- When public behavior changes, update the matching page in the same change:
  configuration in [configuration.md](configuration.md), tool input or output
  in [tools.md](tools.md), tests and checks in [testing.md](testing.md), and
  repository conventions in this page.
- When a module or subpackage is added or an import edge changes, update
  [architecture.md](architecture.md) and the repository map above in the same
  change. Keep Mermaid diagrams in sync with the actual graph.
- Tables are preferred over prose for anything a future agent will look up:
  modules, configuration keys, tool arguments, commands, and failure modes.
- Do not duplicate a fact in several places. Link to the page that owns it.
- Run `python scripts/check_docs.py` after Markdown changes. It checks relative
  links, anchors, and dash punctuation, and can extract Mermaid blocks with
  `python scripts/check_docs.py --mermaid-dir /tmp/sattline-mermaid`.
- Keep the public tree free of third-party identifiers, private paths, and
  customer or library names. Describe behavior rather than origin.

## Checklist before a pull request

- [ ] The focused test for the changed subsystem passes.
- [ ] `pytest -q` passes.
- [ ] `python scripts/check_branch_coverage.py` passes.
- [ ] `ruff check src tests scripts` passes.
- [ ] `ruff format --check src tests scripts` passes.
- [ ] `pyright` passes.
- [ ] `python scripts/build_changelog.py --check` passes.
- [ ] `python scripts/check_docs.py` passes when Markdown changed.
- [ ] `python scripts/check_sdist.py dist/*.tar.gz` passes when checking a
      built source archive.
- [ ] `pre-commit run --all-files` passes.
- [ ] Only `parser_api.py` imports `sattline_parser`, and it re-exports
      documented public names only.
- [ ] No parser logic was duplicated in the MCP layer.
- [ ] The server remains read-only and stdio-only, with the same seven tools.
- [ ] No semantic search, embeddings, or model download feature was added.
- [ ] `docs/` and `changelog.d/` are updated for every public change.
- [ ] No dash punctuation and no third-party identifiers were added.
