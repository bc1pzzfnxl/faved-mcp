# Changelog

## v0.1.2 — 2026-11-28

- Read `__version__` from package metadata so `faved-mcp --version` matches the
  published wheel (0.1.1 shipped with a stale 0.1.0 constant).

## v0.1.1 — 2026-11-28

- Fix `tag_bookmarks` semantics against Faved's `/api/items/tags` endpoint:
  `tag-ids-some` is the keep-list, not the remove-list. `replace`, `add` and `remove`
  now behave as documented and no longer leave old tags behind.
- Add regression tests for replace, add and remove modes.
- Audit/restructuring of the reference collection applied with the corrected tool.

## v0.1.0 — 2026-11-28

First public release.

- MCP server for Faved, API-only (no database access, no fork).
- 18 tools: bookmarks, hierarchical tags/folders, metadata, stats, duplicates, import/export.
- `faved-mcp setup`: use your existing Faved login, stored in `~/.config/faved-mcp/config.json` (600).
- Read-only by default; write tools require `FAVED_MCP_ENABLE_WRITE=true` and an owner account.
- Transports: stdio for local clients, streamable HTTP with bearer token for containers.
- Docker layer on top of `denho/faved` with Apache and the MCP server under supervisor.
- Tests: 18 unit tests, stdio smoke test, HTTP auth checks.
