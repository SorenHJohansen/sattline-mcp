# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
The initial release uses version 0.1.0; subsequent release headings use
calendar versioning (`YYYY.M.N`). Version numbers order releases; they are not
a compatibility contract.

## [Unreleased]

## [0.1.0] - 2026-12-20

### Added

- **Read-only MCP server.** Add a stdio-only server exposing seven deterministic navigation tools: `locate`, `show_source`, `related`, `search`, `facts`, `contract`, and `review`.
- **Parser boundary.** Route all parser access through `src/sattline_mcp/parser_api.py`, re-exporting documented public API names only and preserving parser results and order.
- **Configured projects and sessions.** Load named projects from TOML configuration with explicit roots, mode, targets, strict selection, validation setting, and private parser cache directories.
- **Pinned generations and freshness.** Check recursive file manifests before and after loads and before every call, discard stale generations, retry change-during-load races, and reject source reads that race an edit.
- **Concurrency and lifetime.** Prewarm the default project, serialize calls per project, share one initial load, and support idle and LRU eviction without evicting active calls.
- **Bounded output.** Render plain-text, location-first responses with row limits, character budgets, clipping, truncation notes, and explicit error wording.
- **Structural search only.** Provide conservative AST pattern search and a node and field catalog; semantic search, embeddings, and model downloads are not included.
- **Optional watcher.** Add the `watch` extra for debounced background refreshes while keeping manifest checks authoritative.
- **Documentation and security.** Add architecture, configuration, tool, development, testing, security, and changelog documentation with repository verification commands.
- **Repository quality gates.** Add strict typing and lint configuration, 100 percent line and branch coverage checks, changelog and documentation checks, pre-commit hooks, locked development environments, CI, documentation and release workflows, packaging smoke checks, and contributor templates.
