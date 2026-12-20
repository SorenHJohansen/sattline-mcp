# Architecture

SattLine MCP is a transport and lifecycle shell around the public `sattline-parser` API.

```mermaid
flowchart LR
    C["MCP client"] -->|"stdio JSON-RPC"| S["server.py"]
    S --> R["tool_registry.py"]
    R --> T["tools/*"]
    T -->|"ProjectView"| V["contracts.py"]
    V --> G["sessions.py GenerationView"]
    G --> P["SattLineProject / ProjectIndex"]
    G --> F["freshness.py"]
    S --> W["watcher.py (optional)"]
    P --> A["parser_api.py"]
    T --> A
    G --> A
```

## Modules

| Path | Responsibility |
| --- | --- |
| `cli.py`, `__main__.py` | Arguments, configuration loading, logging, stdio process lifetime. |
| `server.py` | MCP tool registration, error-to-tool-result mapping, prewarm and watcher lifetime. |
| `instructions.py` | Server instructions, including configured project names and default. |
| `config.py` | TOML parsing and validation of roots, modes, targets, limits, cache paths. |
| `contracts.py` | Read-only view and session protocols between tools and sessions. |
| `tool_registry.py` | Tool specification and complete ordered tool list. |
| `tools/` | One module per tool. Each validates arguments, invokes public parser operations through a generation-bound view, and renders agent text. |
| `sessions.py` | Immutable generations, manifest checks, reload retries, parser cache, pinned source reads, per-session locks, prewarm, use counts, idle and LRU eviction. |
| `freshness.py` | Stat manifests covering all files reachable under configured roots. |
| `watcher.py` | Optional watchdog event source feeding debounced background refreshes. |
| `render.py` | Shared limits, clipping, row fitting, character budget, and compact labels. |
| `errors.py` | Domain errors and user-facing error messages. |
| `parser_api.py` | The only import door to `sattline_parser`, re-exporting documented public names only. |

## Invariants

- No module other than `parser_api.py` imports `sattline_parser`. A test enforces this.
- The MCP package owns no grammar, name folding, selector parsing, AST walking, resolution, ranking, or language policy. Tools consume parser results and preserve parser order.
- A generation is immutable parser data plus its accepted manifest. The old generation is removed as soon as the files are found changed.
- A source read is tied to its generation and is checked against the filesystem before use. A newer file is never paired with older locations.
- A session lock covers freshness, load, and the whole tool operation. Different sessions may run concurrently in worker threads.
- Idle and LRU eviction skip sessions with active references. A session is never shared between process lifetimes.
- Tool responses contain complete rows until a documented budget is reached, then an explicit omission note. Parser result objects are never dumped as a transport contract.
- `review` and `show_source` use the parser's public source reader and line rules. They do not split files or render source themselves.
- The default parser cache is private to the user. Its format and invalidation belong to the parser.

## Failure paths

| Failure | Result |
| --- | --- |
| Unknown project | Tool error naming configured projects and the default. |
| Invalid selector, family, kind, or limit | Tool error retaining the parser's explanation. |
| Valid query with no matches | Successful empty result with a specific hint. |
| Project load failure | Tool error with parser detail. The session has no generation. |
| Files change during load | Up to a few full retries, then a change-during-load error. |
| Files change after a generation was accepted | Generation discarded and reloaded before use. |
| Files change during a source read | Tool error asks for a retry; generation discarded. |
| Internal defect | Generic tool error; traceback only to stderr. |

## Optional features

`watchdog` is an install extra and never required. Without it, `watch=auto` behaves like `off`. Events only trigger an early refresh; every call still checks the manifest.

Semantic search is deliberately absent. It would be an optional feature in this repository with its own index and model preparation, verified against current loaded sources, and would never enter the parser core. It should be added only if deterministic navigation shows measured failures.
