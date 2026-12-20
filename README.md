# SattLine MCP

A read-only [Model Context Protocol](https://modelcontextprotocol.io) server for navigating loaded SattLine projects. It exposes deterministic parser operations as compact, location-first tools for coding agents.

The server is a separate package from `sattline-parser` and SattLint. It uses only the parser's documented public API through one import door. It does not parse source, fold identifiers, resolve references, expand storage, or assign relevance. Those results and their order come from the parser. The MCP layer owns configuration, sessions, freshness, concurrency, output shaping, and error wording.

## Features

- Seven tools: `locate`, `show_source`, `related`, `search`, `facts`, `contract`, and `review`.
- A pinned project generation and private parser cache for each configured project.
- Per-call manifest checks with a rebuild after edits, additions, or removals. A failed rebuild never serves an older snapshot.
- Prewarming of the default project, concurrent calls serialized per project, idle eviction, and a configurable LRU of loaded projects.
- Absolute paths and bounded, numbered source excerpts designed to be used directly by an agent.
- Optional filesystem watching through the `watch` extra. Freshness checks remain authoritative when it is absent or misses an event.
- No network listener, no source edits, and no dependency on SattLint.

Semantic search, embeddings, and model downloads are intentionally not part of this version. The plan gates them on measured failures of the deterministic tools.

## Requirements

- Python 3.13 or newer.
- `mcp>=1.27,<2` and `sattline-parser==2026.12.0`.

## Development with a local parser checkout

This workspace keeps `sattline-parser` in the sibling directory. Run from this repository without installing the parser:

```bash
PYTHONPATH=src:../sattline-parser/src python3 -m sattline_mcp --config /path/to/config.toml
```

Run tests and checks the same way:

```bash
PYTHONPATH=src:../sattline-parser/src python3 -m pytest tests
../sattline-parser/.venv/bin/ruff check src tests
../sattline-parser/.venv/bin/ruff format --check src tests
PYTHONPATH=src:../sattline-parser/src ../sattline-parser/.venv/bin/pyright src
```

A normal install (`pip install -e .`) resolves the pinned parser from PyPI. Install `.[watch]` to add the optional `watchdog` dependency, and `.[dev]` for pytest.

## Configuration

Write a TOML file:

```toml
[server]
default_project = "plant"
max_sessions = 2
idle_seconds = 1800
watch = "auto"

[projects.plant]
roots = ["../programs", "../libs"]
mode = "official"
targets = ["Main", "Line"]
strict = true
validate = "none"
```

Relative paths resolve against the configuration file once at startup. `roots` order is the parser's lookup order.

| Key | Meaning |
| --- | --- |
| `server.default_project` | Project used when a tool omits `project`. Optional when only one project is configured. |
| `server.max_sessions` | Maximum in-memory project generations, default 2. Active calls are never evicted. |
| `server.idle_seconds` | Evict unused sessions after this idle time, default 1800. `0` disables idle eviction. |
| `server.watch` | `auto` uses `watchdog` when installed; `off` disables it. |
| `server.cache_dir` | Root for private parser caches. Defaults to `$XDG_CACHE_HOME/sattline-mcp` or `~/.cache/sattline-mcp`. |
| `projects.<name>.roots` | Required non-empty ordered list of existing directories. |
| `projects.<name>.mode` | Required: `draft` or `official`. |
| `projects.<name>.targets` | Required explicit list passed to one parser load. Targets are not auto-discovered. |
| `projects.<name>.strict` | Parser strict source selection, default true. |
| `projects.<name>.validate` | `none` (default), `invoked`, or `full`. The default avoids spending time on validation findings for fact queries. |
| `projects.<name>.cache_dir` | Optional private parser cache directory for this project. |

Each named project is one parser snapshot. If targets need separate failure handling, configure separate named projects.

The default configuration path is `$SATTLINE_MCP_CONFIG`, or `$XDG_CONFIG_HOME/sattline-mcp/config.toml` (falling back to `~/.config`). Startup accepts `--config PATH`, `--project NAME` to override the default project, and `--log-level`. Configuration changes require a restart.

## Running over stdio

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

Stdout is reserved for MCP messages. Logs go to stderr. The server starts listening before the default project finishes prewarming; the first call waits on that same load. A prewarm failure is reported by a later tool call instead of stopping the server.

## Tools

Every tool accepts an optional `project`. Results are plain text, location first, and preserve parser order. Paths are absolute as loaded by the parser.

| Tool | Main inputs | Result |
| --- | --- | --- |
| `locate` | `match` = `name`, `suffix`, `module`, or `position`; `query`; for position `file`, `line`, optional `column`; optional `kind`; `limit` | Declarations, module definitions, or members at a position. Default 5, maximum 25. |
| `show_source` | `file`, `line`, optional `column`, `lines`, `before` | Numbered source lines around the target, with the target marked. `lines` is the total window, default 10, maximum 80; `before` defaults to 3. |
| `related` | `file`, `line`, optional `column`, `relation` = `references` or `members`, `limit` | A declaration and its uses, or immediate module-tree members. Default 5, maximum 25. |
| `search` | `node`, optional `fields`, `unit`, `module`, `name`, `resolve`, `limit`; or `catalog=true` with optional `node` | Conservative structural AST matches, or the node and field catalog. Default 10, maximum 50. |
| `facts` | `family`, optional `unit`, `module`, `name`, `instance`, `formal`, `unresolved_only`, `limit` | Compact rows from a parser fact family. Default 10, maximum 50. |
| `contract` | `unit`, optional `module`, `instance`, `formal`, `view` = `summary` or `full`, `limit` | Outcome counts first, with optional formals, variables, mappings, children, and unresolved rows. Default summary. |
| `review` | `unit`, optional `module`, `kinds`, `start_line`, `end_line`, `outline`, `include_comments`, `include_literals`, `limit` | Source-preserving structural rows from the parser's review API. Default outline view, 10 rows, maximum 50. |

Notes:

- `locate` is exact and deterministic. `search` accepts one AST pattern, not prose or regex. `search` with `catalog=true` lists node kinds and their fields.
- `show_source` and `review` read only loaded project sources. Any other path is rejected, including relative paths and files outside the project.
- `related` reports the relations the public parser API proves directly. It does not infer call graphs or semantic similarity.
- `review` is a structural source overview. It is not lint findings, validation results, or change review.
- A truncation note distinguishes a limited result from an empty one. Raise `limit` within the cap, narrow the selector, or request another source window.

Responses have a 12,000-character budget (40,000 for a full search catalog). Complete rows are added until the budget is reached; an omitted-row note states the response was shortened. Long individual source or field lines are clipped and explicitly marked as shortened.

## Sessions and freshness

1. A session loads its configured roots, mode, targets, validation setting, and private cache with `SattLineProject.load`.
2. Before and after the load the server computes a manifest of every file under the roots, excluding the parser cache and repository metadata. The load is accepted only when both manifests agree. A few retries handle edits during a load.
3. Before every tool call the manifest is checked again. An unchanged generation is reused without reparsing or rebuilding the parser index. If anything changed, the old generation is discarded before rebuilding.
4. A reload reuses unchanged file ASTs through the parser's own cache. MCP never patches a snapshot or caches ASTs, definitions, facts, or contracts itself.
5. Source text is read through the parser's public reader, so coded and marker-compressed files use the same coordinates as parser results. A read is followed by a freshness check; if files changed during the read, the call fails with a retry message and the generation is discarded.
6. Review rows are cached only for the generation and exact query that produced them.

A manifest uses file identity, size, nanosecond modification time, and change time. It detects ordinary edits, atomic replacements, additions outside the loaded set, renames, and deletions. A rewrite that deliberately preserves all of those values is not detected. The optional watcher can refresh sessions ahead of time, but it is not trusted for correctness and manifest checks still run before every call.

## Read-only and output safety

- The server exposes only configured project names and saved source paths. Tool arguments cannot add roots or choose arbitrary paths.
- No tool edits a source, invokes an analyzer, or reports policy findings.
- Parser load and selector errors are explained with their file and position where available. Unexpected defects return a generic message to the client and log the traceback only to stderr.

## Layout

See [docs/architecture.md](docs/architecture.md) for the module map and invariants. The only module permitted to import `sattline_parser` is `src/sattline_mcp/parser_api.py`.
