# Configuration

The server reads one TOML configuration file at startup. Configuration changes
require a restart.

## File location and startup options

The default configuration path is `$SATTLINE_MCP_CONFIG` when set, otherwise
`$XDG_CONFIG_HOME/sattline-mcp/config.toml`, falling back to
`~/.config/sattline-mcp/config.toml`.

| Argument | Meaning |
| --- | --- |
| `--config PATH` | Use this configuration file instead of the default path. |
| `--project NAME` | Override `server.default_project` for this process. |
| `--log-level LEVEL` | Stderr log level: `DEBUG`, `INFO`, `WARNING` (default), or `ERROR`. |
| `--version` | Print the package version and exit. |

Configuration errors print to stderr and exit with status 2. Stdout is reserved
for MCP messages. Errors also use stderr for logging and tracebacks.

## Example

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

A copy lives at [examples/config.toml](../examples/config.toml).

Relative paths resolve against the configuration file directory once at
startup. `roots` order is the parser's lookup order. Each named project is one
parser snapshot. If targets need separate failure handling, configure separate
named projects.

## Server keys

| Key | Meaning |
| --- | --- |
| `server.default_project` | Project used when a tool omits `project`. Optional when only one project is configured; required when several projects are configured. `--project` overrides it for the process. |
| `server.max_sessions` | Maximum in-memory project generations, default 2. Must be an integer of at least 1. Active calls are never evicted. |
| `server.idle_seconds` | Evict unused sessions after this idle time, default 1800. Must be an integer of at least 0. `0` disables idle eviction. |
| `server.watch` | `auto` uses `watchdog` when installed; `off` disables it. Default `auto`. |
| `server.cache_dir` | Root for private parser caches. Defaults to `$XDG_CACHE_HOME/sattline-mcp`, falling back to `~/.cache/sattline-mcp`. |

## Project keys

Project names must match `[A-Za-z0-9][A-Za-z0-9_.-]*`.

| Key | Meaning |
| --- | --- |
| `projects.<name>.roots` | Required non-empty ordered list of existing directories. Relative paths resolve against the configuration file. `~` is expanded. |
| `projects.<name>.mode` | Required: `draft` or `official`. |
| `projects.<name>.targets` | Required explicit list passed to one parser load. Targets are not auto-discovered. |
| `projects.<name>.strict` | Parser strict source selection, default `true`. Must be `true` or `false`. |
| `projects.<name>.validate` | `none` (default), `invoked`, or `full`. The default avoids spending time on validation findings for fact queries. |
| `projects.<name>.cache_dir` | Optional private parser cache directory for this project. Resolves against the configuration file. Defaults to `<server cache root>/<name>/parser`. It must not equal a project root. |

Unknown keys in the root document, `[server]`, and any `[projects.<name>]`
table are rejected. Every configured root must be an existing directory. An
invalid file, TOML syntax, value, project name, or default project produces a
configuration error naming the problem.

## Sessions, concurrency, and freshness

1. A session loads its configured roots, mode, targets, validation setting, and
   private parser cache with `SattLineProject.load`.
2. Before and after the load the server computes a manifest of every file under
   the roots, excluding the parser cache and repository metadata directories. A
   load is accepted only when both manifests agree. Up to three attempts handle
   edits during a load; if the files keep changing, the call fails with a
   change-during-load error.
3. Before every tool call the manifest is checked again. An unchanged
   generation is reused without reparsing or rebuilding the parser index. If
   anything changed, the old generation is discarded before rebuilding. A
   failed rebuild never serves an older snapshot.
4. A reload reuses unchanged file ASTs through the parser's own cache. MCP
   never patches a snapshot or caches ASTs, definitions, facts, or contracts
   itself.
5. Source text is read through the parser's public reader, so coded and
   marker-compressed files use the same coordinates as parser results. A read
   is followed by a freshness check. If files changed during the read, the call
   fails with a retry message and the generation is discarded. Source text read
   once in a generation is reused within that generation.
6. Review rows are cached only for the generation and exact query that produced
   them.

The manifest covers every file reachable under configured roots, including
new files not present in the previous generation. It follows directory
symlinks with cycle protection and ignores repository metadata and tool cache
directories such as `.git`, `.venv`, `__pycache__`, `.mypy_cache`,
`.ruff_cache`, and `.pytest_cache`.

A manifest uses file identity (device and inode), type, size, nanosecond
modification time, and change time. It detects ordinary edits, atomic
replacements, additions outside the loaded set, renames, and deletions. A
rewrite that deliberately preserves all of those values is not detected.

Calls for one project are serialized by a session lock that covers freshness,
load, and the whole tool operation. Different project sessions may run
concurrently. Concurrent calls share one initial load.

The default project is prewarmed at startup. The server accepts MCP traffic
while prewarming runs; the first call waits on that same load. A prewarm
failure is reported by a later tool call instead of stopping the server.

Idle and LRU eviction never remove a session with active references. When
`server.max_sessions` is exceeded, the least recently used unpinned session is
evicted. Idle eviction is skipped when `server.idle_seconds` is `0`.

## Optional watcher

`watchdog` is installed through the `watch` extra and is never required. With
`watch = "auto"` and `watchdog` installed, filesystem events feed debounced
background refreshes. Without the extra, `watch = "auto"` behaves like `off`.

The watcher is not trusted for correctness. It only refreshes sessions ahead of
time; every call still checks the manifest. Events under the server cache root
are ignored by the watcher, and a failed ahead-of-time refresh never turns into
a stale successful answer.

## Parser cache

The parser cache is private to the user. The server chooses a per-user default
location beneath `$XDG_CACHE_HOME` or `~/.cache`, creates each project cache
directory with private permissions, and passes it to the parser. Cache format,
invalidation, and the privacy boundary are owned by `sattline-parser`; do not
point `cache_dir` at a shared location. See [../SECURITY.md](../SECURITY.md#scope)
for the security boundary.
