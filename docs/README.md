# SattLine MCP documentation

This directory is the durable context for anyone, human or AI agent, working on
`sattline-mcp`. The package is a read-only Model Context Protocol server that
exposes deterministic navigation of loaded SattLine projects over stdio.

`docs/architecture.md` owns the module map and invariants. This page is the
documentation index and the responsibility statement.

## What this package is

`sattline-mcp` is **transport, session, and navigation shell** around the public
`sattline-parser` API. It answers "how do I retrieve parser facts about a
configured, loaded project over MCP?". It does not answer "how is this source
parsed?" or "is this program good?". Parsing, name folding, reference
resolution, storage expansion, and result ordering belong to `sattline-parser`.

The server is read-only and uses the parser's documented public names through
one import door, `src/sattline_mcp/parser_api.py`. No other module imports
`sattline_parser`. The MCP layer owns configuration, sessions, freshness,
concurrency, output shaping, and error wording.

| Responsibility | Owned by | Entry point |
| --- | --- | --- |
| Stdio MCP transport, tool registration, error-to-result mapping, prewarm and watcher lifetime | `server.py` | `SattlineMcpServer`, `serve_stdio` |
| Command-line arguments, configuration loading, logging, process lifetime | `cli.py`, `__main__.py` | `main` |
| TOML parsing and validation of server and project settings | `config.py` | `load_config`, `default_config_path` |
| Read-only view and session protocols between tools and sessions | `contracts.py` | `ProjectView`, `SessionProvider`, `ToolContext` |
| Server instructions naming configured projects and the default | `instructions.py` | `build_instructions` |
| One module per tool, argument validation, parser calls, and text rendering | `tools/` | `locate`, `show_source`, `related`, `search`, `facts`, `contract`, `review` |
| Ordered tool metadata and JSON input schemas | `tool_registry.py` | `ToolSpec`, `all_tools` |
| Immutable generations, manifest checks, reload retries, parser cache, source reads, per-session locks, prewarm, idle and LRU eviction | `sessions.py` | `SessionManager`, `ProjectSession`, `GenerationView` |
| Recursive stat manifests under configured roots | `freshness.py` | `manifest_for_roots` |
| Optional watchdog event source for debounced background refreshes | `watcher.py` | `ProjectWatcher` |
| Shared limits, clipping, compact values, row fitting, and response budget | `render.py` | `render`, `fit_rows`, `clip_cell` |
| Domain errors and user-facing error messages | `errors.py` | `ToolError` and its subclasses |
| The only import door to `sattline_parser` | `parser_api.py` | re-exported public parser names |

### What it deliberately does not own

- Source parsing, grammar, name folding, selector parsing, AST walking,
  reference resolution, storage expansion, fact construction, contract
  construction, review row construction, or result ordering. Those come from
  `sattline-parser`.
- Lint policy, validation findings, change review, refactoring, or code
  generation. The server reports parser facts and contracts, not findings.
- Semantic search, embeddings, model downloads, or relevance ranking. Search is
  a conservative structural AST pattern search, and the deterministic tools are
  the supported surface.
- Source edits or arbitrary file access. The server exposes tool calls over
  stdio, not a network listener, and reads only loaded project sources within
  configured roots.

## Reading paths

| If you need to | Read |
| --- | --- |
| Understand the whole server quickly | this file, then [architecture.md](architecture.md) |
| Configure projects, sessions, or freshness | [configuration.md](configuration.md) |
| Call a tool or understand its defaults and output contract | [tools.md](tools.md) |
| Set up the repository, follow its workflow, or prepare a pull request | [development.md](development.md) |
| Run tests, coverage, CI checks, or packaging checks | [testing.md](testing.md) |
| Report a security problem or check scope | [../SECURITY.md](../SECURITY.md) |
| See release history or add a changelog fragment | [../CHANGELOG.md](../CHANGELOG.md), [../changelog.d/README.md](../changelog.d/README.md) |

## Documentation ownership

- `architecture.md` owns the module map, import direction, failure paths, and
  invariants.
- `configuration.md` owns configuration keys, startup behavior, session
  lifetime, and freshness rules.
- `tools.md` owns the complete tool surface, input defaults and caps, output
  contract, and tool-specific behavior.
- `development.md` owns setup, repository layout, workflow, writing style,
  typing conventions, versioning, changelog rules, docs maintenance, and the
  pull request checklist.
- `testing.md` owns test layout, commands, coverage gates, helper scripts, CI
  expectations, packaging, and how to add tests.
- Public behavior changes update the matching page and add a changelog fragment
  when the public contract changes. Do not duplicate a fact in several places;
  link to its owner.

Run `python scripts/check_docs.py` after changing Markdown. It checks relative
links, anchors, and dash punctuation, and can extract Mermaid blocks for
rendering. See [testing.md](testing.md) for the complete verification ladder.
