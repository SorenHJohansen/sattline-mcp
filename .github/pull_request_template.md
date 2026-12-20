## Summary

Describe what changed and why.

## Boundary check

- [ ] This change stays inside the MCP layer: transport, configuration,
      sessions, freshness, concurrency, tool argument validation, output
      shaping, and error wording.
- [ ] No parser logic is duplicated here: no grammar, name folding, selector
      parsing, AST walking, reference resolution, storage expansion, fact,
      contract, or review row construction, or result reordering.
- [ ] Only `src/sattline_mcp/parser_api.py` imports `sattline_parser`, and it
      re-exports documented public names only.
- [ ] The server remains read-only and stdio-only, with no network listener,
      source edits, or SattLint dependency.
- [ ] No semantic search, embeddings, model downloads, or relevance ranking was
      added.

## Verification

- [ ] Focused test for the changed subsystem
- [ ] `ruff check src tests scripts`
- [ ] `ruff format --check src tests scripts`
- [ ] `pyright`
- [ ] `python scripts/check_branch_coverage.py`
- [ ] `python scripts/build_changelog.py --check`
- [ ] `python scripts/check_docs.py` when Markdown changed
- [ ] `python scripts/check_sdist.py dist/*.tar.gz` when checking a built source archive
- [ ] `pre-commit run --all-files`

## Tests

- [ ] New behavior has a focused test in the owning suite.
- [ ] Tool tests assert exact output text, locations, limits, truncation notes,
      and error results.
- [ ] Boundary tests cover parser imports, the complete ordered tool registry,
      and closed input schemas when those change.
- [ ] Fixtures are synthetic; no third-party or customer source was added.

## Documentation and changelog

- [ ] The matching page in `docs/` is updated.
- [ ] `CHANGELOG.md` `[Unreleased]` remains empty.
- [ ] `changelog.d/<slug>.<type>.md` exists for every user-visible change, with
      a bullet-only body.
- [ ] No dash punctuation was added to prose.
- [ ] No third-party names, paths, or build numbers were added.

## Generated files

- [ ] No build output, coverage report, cache, or generated artifact was edited
      by hand.
- [ ] Configuration or fixture examples match the documented behavior.
