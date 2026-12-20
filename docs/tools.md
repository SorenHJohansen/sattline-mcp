# Tools

The server exposes seven tools over stdio. Each tool validates its arguments,
asks the session layer for a fresh generation of the named project, calls the
documented public parser API through `parser_api.py`, and renders compact plain
text.

Every tool accepts an optional `project` argument naming a configured project.
Omit it to use the server default. Tool argument schemas are closed objects:
unknown or mistyped arguments are rejected. Limits reject zero, booleans, and
values above the documented cap.

## Shared output contract

- Results are plain text, location first, and preserve parser order. Paths are
  absolute as loaded by the parser.
- Responses have a 12,000-character budget. The search node catalog uses
  40,000 characters. Complete rows are added until the budget is reached.
- An omitted-row note states that the response was shortened. A truncation note
  distinguishes a limited result from an empty one. Raise `limit` within the
  cap, narrow the selector, or request another source window.
- Long individual source or field lines are clipped and explicitly marked as
  shortened. Shared rendering clips cells, collapses whitespace in cells, and
  expands tabs in source lines.
- A valid query with no matches returns a successful empty result with a
  specific hint, not a tool error.
- A valid query that asks for a row beyond the file length, a malformed
  selector, an unknown project, or a project load failure returns a tool error.
  Parser load and selector errors are explained with their file and position
  where available.
- An unexpected defect returns a generic error to the client and logs the
  traceback only to stderr. Internal detail is not returned as a tool result.

Only configured project names and loaded source paths are exposed. Tool
arguments cannot add roots or choose arbitrary paths. No tool edits a source,
invokes an analyzer, or reports policy findings.

## locate

Deterministic lookup of declarations, module definitions, or members at a
source position.

| Argument | Meaning |
| --- | --- |
| `project` | Optional configured project name. |
| `match` | `name` (default), `suffix`, `module`, or `position`. |
| `query` | Identifier, suffix, or module selector for `name`, `suffix`, and `module`. Required for those modes. |
| `file` | Absolute loaded source path for `position`. |
| `line` | One-based source line for `position`. |
| `column` | Optional one-based column for `position`. |
| `kind` | Optional declaration kind filter for `name` and `suffix`: `program`, `datatype`, `moduletype`, `parameter`, `variable`, or `field`. |
| `limit` | Rows to show, default 5, maximum 25. |

`match=name` is an exact identifier lookup with the language fold applied.
`match=suffix` matches names ending with the query. `match=module` matches
loaded module definitions with a parser module selector. `match=position`
returns declarations covering the source position.

`locate` is exact and deterministic. It does not fuzzy-match prose; use `search`
with a structural AST pattern for structure.

## show_source

Bounded, numbered source lines around a location returned by another tool.

| Argument | Meaning |
| --- | --- |
| `project` | Optional configured project name. |
| `file` | Absolute loaded source path. Required. |
| `line` | One-based target line. Required. |
| `column` | Optional one-based target column. |
| `lines` | Total window size, default 10, maximum 80. |
| `before` | Lines preceding the target, default 3, range 0 to 40. |

The result shows numbered lines around the target with the target marked. The
window stays inside the file and is tied to the source generation. Text comes
from the parser's public reader, so coded and marker-compressed files use the
same coordinates as parser results.

`show_source` reads only loaded project sources. Any other path is rejected,
including relative paths and files outside the project, and a line beyond the
file is an error.

## related

Relations proved directly by the public parser API around one source location.

| Argument | Meaning |
| --- | --- |
| `project` | Optional configured project name. |
| `file` | Absolute loaded source path. Required. |
| `line` | One-based source line. Required. |
| `column` | Optional one-based source column. |
| `relation` | `references` (default) or `members`. |
| `limit` | Rows to show, default 5, maximum 25. |

`relation=references` resolves a declaration at the position, or the
declaration named by a reference there, and returns the declaration and its
uses. `relation=members` returns immediate module-tree members of the enclosing
module.

`related` does not infer call graphs or semantic similarity. It reports the
relations the public parser API proves directly.

## search

Conservative structural AST pattern search, or the node and field catalog.

| Argument | Meaning |
| --- | --- |
| `project` | Optional configured project name. |
| `node` | AST node kind for search, or an optional node filter with `catalog=true`. |
| `fields` | Optional mapping from field name to a nested pattern, scalar, length, or items constraint. |
| `unit` | Optional loaded unit key or name filter. |
| `module` | Optional parser module selector filter. |
| `name` | Optional parser name filter. |
| `resolve` | Include resolved targets and outcomes when the pattern needs them. Default `true`. |
| `limit` | Rows to show, default 10, maximum 50. |
| `catalog` | Boolean, default `false`. List node kinds and fields instead of searching. |

Search accepts one AST pattern. It is not natural-language prose search and
does not accept regular expressions. Optional `unit`, `module`, and `name`
filters narrow the loaded AST search.

`catalog=true` lists node kinds and their allowed fields. An optional `node`
selects one node kind; an unknown node is an error. The catalog uses the
40,000-character response budget.

## facts

Compact projection of one parser fact family.

| Argument | Meaning |
| --- | --- |
| `project` | Optional configured project name. |
| `family` | Required: `storage-inventory`, `semantic-facts`, `journal-facts`, `event-facts`, `call-arguments`, or `parameter-bindings`. |
| `unit` | Optional loaded unit filter. |
| `module` | Optional parser module selector filter. |
| `name` | Optional name filter. |
| `instance` | Optional instance path filter. |
| `formal` | Optional formal parameter filter. |
| `unresolved_only` | Boolean, default `false`. Show only non-resolved outcomes. |
| `limit` | Rows to show, default 10, maximum 50. |

Rows carry parser fact ownership, source location, selected payload fields, and
non-resolved outcomes. Results report facts, not findings. Notes distinguish a
reached row limit, an exhausted storage expansion budget, and an empty match.

## contract

Policy-free summary or detail view of one module definition or concrete
instance.

| Argument | Meaning |
| --- | --- |
| `project` | Optional configured project name. |
| `unit` | Loaded unit key or name. Required. |
| `module` | Optional parser module selector. |
| `instance` | Optional concrete instance path. |
| `formal` | Optional formal parameter name filter. |
| `view` | `summary` (default) or `full`. |
| `limit` | Unresolved detail rows shown in full view, default 10, maximum 50. |

`view=summary` returns outcome counts, unresolved totals by reason, and budget
state. `view=full` adds formals, variables, mappings, child instances, and
unresolved rows. A note states when unresolved details are truncated or the
parser's storage expansion budget was exhausted.

This is a policy-free contract, not findings.

## review

Source-preserving structural overview of one loaded unit.

| Argument | Meaning |
| --- | --- |
| `project` | Optional configured project name. |
| `unit` | Loaded unit key or name. Required. |
| `module` | Optional parser module selector. |
| `kinds` | Optional review row kind or comma-separated kinds, or a non-empty list of kinds. |
| `start_line` | Optional inclusive one-based start line. |
| `end_line` | Optional inclusive one-based end line. |
| `outline` | Boolean, default `true`. Return structural rows only. `false` adds statements, expressions, and other detailed rows. |
| `include_comments` | Boolean, default `false`. |
| `include_literals` | Boolean, default `false`. |
| `limit` | Rows to show, default 10, maximum 50. |

Rows carry original source slices from the parser, including preserved literal
spelling. `start_line` must not be after `end_line`.

`review` is a structural source overview. It is not lint findings, validation
results, or change review. Review rows are cached only for the generation and
exact query that produced them.

## Failure behavior

| Failure | Result |
| --- | --- |
| Unknown project | Tool error naming configured projects and the default. |
| Invalid selector, family, kind, or limit | Tool error retaining the parser's explanation. |
| Valid query with no matches | Successful empty result with a specific hint. |
| Project load failure | Tool error with parser detail. The session has no generation. |
| Files change during load | Up to three attempts, then a change-during-load error. |
| Files change after a generation was accepted | Generation discarded and reloaded before use. |
| Files change during a source read | Tool error asks for a retry; generation discarded. |
| Internal defect | Generic tool error; traceback only to stderr. |

Sessions, manifests, caching, and locking are documented in
[configuration.md](configuration.md). The module map and invariants are in
[architecture.md](architecture.md).
