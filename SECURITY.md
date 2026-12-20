# Security Policy

## Supported versions

Only the latest published release receives security fixes. Older releases are
not patched, so upgrade to the newest version on PyPI before reporting.

## Reporting a vulnerability

Report privately through GitHub's private vulnerability reporting:

https://github.com/SorenHJohansen/sattline-mcp/security/advisories/new

Do not open a public issue for a suspected vulnerability. A useful report
includes:

- the package version (`sattline-mcp --version` or `pip show sattline-mcp`),
- the smallest configuration and input that triggers the problem, with
  sensitive paths or project names redacted,
- the Python version, platform, and MCP client or direct stdio launch used,
- what happened, and what you expected instead.

You can expect an acknowledgement, an assessment of impact, and either a fix or
a documented decision not to fix. This is a single-maintainer project, so
timelines are best effort.

## Scope

The server reads configured project trees and untrusted SattLine source text,
and speaks MCP over stdio. In scope:

- path restriction bypass or unintended file access: any tool, configuration
  path, freshness scan, or session operation that reads relative paths, files
  outside configured roots, or files that are not loaded project sources
- exposure of source text or project data outside the configured stdio client,
  or an unexpected network listener or stdout output that breaks the stdio
  protocol boundary
- crashes, hangs, or unbounded memory use triggered by MCP requests, crafted
  tool arguments, or project files
- freshness or generation handling that can pair new source text with older
  locations, or serve a stale snapshot as a successful answer after project
  files change
- weaknesses in the published package, command-line entry point, release
  workflow, or optional watcher integration

The server is stdio-only. It reserves stdout for MCP messages, sends logs to
stderr, exposes only configured project names and saved source paths, and
rejects attempts to add roots or choose arbitrary paths through tool
arguments. Tool schema failures and unexpected internal defects return a
generic error to the client, with tracebacks logged only to stderr.

`watchdog` is an optional install extra and is never required. Without it,
`watch = "auto"` behaves like `off`. The watcher only triggers debounced
background refreshes; per-call manifest checks remain authoritative, and a
missed watcher event is not a vulnerability by itself.

The parser cache is an optimisation owned by `sattline-parser`. The MCP server
chooses a per-user cache location by default, creates project cache directories
with private permissions, and passes the path to the parser. Cache format,
invalidation, and the privacy boundary (owner, mode, parent chain, and platform
security checks) belong to the parser. A cache directory that cannot be proven
private is disabled by the parser rather than used. Do not point `cache_dir` at
a shared location. Reports about parser-owned cache behavior belong to the
`sattline-parser` security policy.

## Out of scope

- parse, navigation, resolution, contract, or review results that are merely
  wrong. These do not crash, hang, or bypass path restrictions, so report them
  as normal issues with a synthetic input and the expected result
- vulnerabilities in `sattline-parser`, `mcp`, `watchdog`, or another
  dependency. Report those upstream, though a note here is welcome if a version
  constraint needs to change
- reports that require write access to the user's own private cache directory
  or to the user's own configuration and project files
- missing optional watcher functionality, or a watcher event that is missed
  while the authoritative per-call manifest check still returns fresh results
- vulnerabilities in an MCP client, editor, or unrelated SattLint feature
