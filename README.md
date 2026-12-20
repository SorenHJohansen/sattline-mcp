# SattLine MCP

A read-only [Model Context Protocol](https://modelcontextprotocol.io) server for
navigating loaded SattLine projects. It exposes deterministic parser operations
as compact, location-first tools for coding agents over stdio.

The server is a separate package from `sattline-parser` and SattLint. It uses
only the parser's documented public API through one import door,
`src/sattline_mcp/parser_api.py`, and does not parse source, fold identifiers,
resolve references, expand storage, or assign relevance. Those results and
their order come from the parser. The MCP layer owns configuration, sessions,
freshness, concurrency, output shaping, and error wording.

## Features

- Seven tools: `locate`, `show_source`, `related`, `search`, `facts`,
  `contract`, and `review`.
- A pinned project generation and private parser cache for each configured
  project.
- Per-call manifest checks with a rebuild after edits, additions, or removals.
  A failed rebuild never serves an older snapshot.
- Prewarming of the default project, concurrent calls serialized per project,
  idle eviction, and a configurable LRU of loaded projects.
- Absolute paths and bounded, numbered source excerpts designed to be used
  directly by an agent.
- Optional filesystem watching through the `watch` extra. Freshness checks
  remain authoritative when it is absent or misses an event.
- Stdio-only transport, no network listener, no source edits, and no dependency
  on SattLint.

Semantic search, embeddings, and model downloads are intentionally not part of
this version. Deterministic navigation is the supported surface.

## Requirements

- Python 3.13 or newer.
- `mcp>=1.27,<2` and `sattline-parser==2026.12.0`.
- Optional `watch` extra: `watchdog>=6,<7`.

## Development with a local parser checkout

This workspace keeps `sattline-parser` in the sibling directory. Run from this
repository without installing the parser:

```bash
PYTHONPATH=src:../sattline-parser/src python3 -m sattline_mcp --config /path/to/config.toml
PYTHONPATH=src:../sattline-parser/src python3 -m pytest tests
```

For repository tooling, install the locked development environment once and run
the ruff, format, and Pyright commands through it:

```bash
uv sync --frozen --all-extras
uv run --no-sync ruff check src tests scripts
uv run --no-sync ruff format --check src tests scripts
uv run --no-sync pyright
```

A normal install (`pip install -e .`) resolves the pinned parser from PyPI.
Install `.[watch]` to add the optional `watchdog` dependency and `.[dev]` for
the development tools. See [docs/development.md](docs/development.md) for setup
and repository conventions, and [docs/testing.md](docs/testing.md) for the full
test and coverage workflow.

## Run the server

Write a TOML configuration file:

```toml
[projects.plant]
roots = ["../programs", "../libs"]
mode = "official"
targets = ["Main"]
```

Run over stdio:

```bash
sattline-mcp --config /srv/sattline/mcp.toml
```

Or without installing:

```bash
PYTHONPATH=src:../sattline-parser/src python3 -m sattline_mcp --config /srv/sattline/mcp.toml
```

An MCP client entry looks like:

```json
{
  "mcp": {
    "sattline": {
      "type": "local",
      "command": "/path/to/sattline-mcp/.venv/bin/python",
      "args": ["-m", "sattline_mcp", "--config", "/srv/sattline/mcp.toml"]
    }
  }
}
```

Stdout is reserved for MCP messages and logs go to stderr. See
[docs/configuration.md](docs/configuration.md) for every configuration key,
startup option, session and freshness rule, and the optional watcher.

## Tools

Every tool accepts an optional `project`. Results are plain text, location
first, and preserve parser order with absolute paths as loaded by the parser.

| Tool | Purpose |
| --- | --- |
| `locate` | Exact lookup of declarations, module definitions, or a source position. |
| `show_source` | Numbered source lines around a loaded location. |
| `related` | Parser-proved references and uses, or immediate module members. |
| `search` | Conservative structural AST pattern search and the node field catalog. |
| `facts` | Compact rows from a parser fact family. |
| `contract` | Policy-free summary or detail contract for a module definition or instance. |
| `review` | Source-preserving structural overview rows for a loaded unit. |

See [docs/tools.md](docs/tools.md) for complete arguments, defaults, limits,
the output contract, and failure behavior.

## Documentation

| Document | Contents |
| --- | --- |
| [docs/README.md](docs/README.md) | Documentation index and responsibility statement. |
| [docs/architecture.md](docs/architecture.md) | Module map, invariants, and failure paths. |
| [docs/configuration.md](docs/configuration.md) | Configuration keys, sessions, freshness, and cache behavior. |
| [docs/tools.md](docs/tools.md) | Complete tool surface, defaults, and output contract. |
| [docs/development.md](docs/development.md) | Setup, workflow, writing style, typing, versioning, and PR checklist. |
| [docs/testing.md](docs/testing.md) | Tests, coverage gates, helper scripts, CI jobs, and packaging. |
| [SECURITY.md](SECURITY.md) | Supported versions, vulnerability reporting, and scope. |
| [CHANGELOG.md](CHANGELOG.md) | Release history. |
| [changelog.d/README.md](changelog.d/README.md) | Changelog fragment naming and commands. |

## Verification

Run `pytest -q`, `ruff check src tests scripts`,
`ruff format --check src tests scripts`, `pyright`,
`python scripts/check_branch_coverage.py`,
`python scripts/build_changelog.py --check`,
`python scripts/check_docs.py`, and `pre-commit run --all-files`. Validate a
built source archive with `python scripts/check_sdist.py dist/*.tar.gz`. See
[docs/testing.md](docs/testing.md) for coverage gates, helper scripts, CI jobs,
and packaging.
