# Faved MCP — specification

## Problem Statement

Faved stores bookmarks and hierarchical tags in a local SQLite database and exposes a session-authenticated REST API. Agents and MCP clients that want to use a collection have no stable, discoverable interface: they either scrape the UI, call undocumented endpoints, or open the database directly, which couples them to a specific instance and bypasses Faved's validation, URL normalization, SSRF guard and role checks. Users want to say "save this link under Tech/Python", "move these 40 bookmarks", "find duplicates", or "export my collection" from any MCP-capable assistant, against any Faved instance, without writing custom glue.

## Solution

A standalone MCP server, `faved-mcp`, written in Python and speaking only Faved's public REST API. It exposes bookmarks, tags (folders), metadata, imports, exports and collection analysis as MCP tools. It can run as a local stdio server (`pip install`) or as an HTTP service, and it ships as a thin Docker layer on top of the official `denho/faved` image so a self-hosted instance can include it with no extra container.

Safety model: read-only by default, write tools enabled explicitly, a dedicated Faved account, and a bearer token on the HTTP transport.

## User Stories

1. As a Faved user, I want an MCP server that any MCP client can connect to, so that I can manage my bookmarks from my assistant instead of the web UI.
2. As a Faved user, I want the server to work against my self-hosted instance and against a cloud instance, so that the same setup is portable.
3. As a Faved user, I want to list and filter bookmarks by tag, folder subtree, domain, text and date, so that I can find a subset without loading everything in my head.
4. As a Faved user, I want to read a single bookmark with its tags and metadata, so that an agent can reason about it before changing it.
5. As a Faved user, I want full-text search across title, description, notes and URL, so that I can retrieve a link from a half-remembered phrase.
6. As a Faved user, I want to inspect the tag tree with item counts, so that I can understand the structure of a large collection.
7. As a Faved user, I want collection statistics (items per top-level folder, domains, untagged items, duplicates), so that I can decide what to clean up.
8. As a Faved user, I want duplicate detection based on normalized URLs, so that I can merge repeated saves.
9. As a Faved user, I want to add a bookmark with a URL, optional title, notes and tags, and have missing metadata fetched, so that saving is one step.
10. As a Faved user, I want duplicate handling on create to be explicit (error, return the existing item, or force a duplicate), so that bulk imports do not silently corrupt the collection.
11. As a Faved user, I want to update a bookmark's title, description, notes, URL, image and tags, so that curation does not require the UI.
12. As a Faved user, I want to delete one or many bookmarks with a dry-run default, so that a mistaken selector cannot destroy data.
13. As a Faved user, I want to add, remove or replace tags on many bookmarks at once, so that reorganizing a folder is a single operation.
14. As a Faved user, I want to create, rename, recolor, pin, move and delete tags, so that the taxonomy can be maintained from the assistant.
15. As a Faved user, I want to delete a tag while choosing whether its bookmarks are detached or deleted, so that removing a folder is not ambiguous.
16. As a Faved user, I want to import a browser bookmarks HTML file or a Pocket export, so that migration stays inside the tool.
17. As a Faved user, I want to export the collection as JSON, CSV or Markdown, so that I can back it up or hand it to another tool.
18. As a Faved user, I want to fetch metadata for any URL without saving it, so that an agent can preview a link first.
19. As a Faved user, I want the server to expose its status, version and write capability, so that a client can fail fast with a clear message.
20. As a Faved user with a reader account, I want write tools to fail with a clear `read_only` error instead of silently doing nothing, so that permissions are understandable.
21. As a self-hoster, I want to add the server to my existing Faved image with one Dockerfile layer, so that I do not run a second public service.
22. As a self-hoster, I want the HTTP transport to require a bearer token and bind to loopback by default, so that adding MCP does not widen my attack surface.
23. As a self-hoster, I want credentials and tokens supplied by environment variables, so that nothing secret is stored in the repository.
24. As an MCP client developer, I want stable tool names, JSON Schemas and structured errors, so that integrations do not break on prose changes.
25. As an open-source contributor, I want the server tested against a mocked Faved API and a real container, so that changes are verifiable without a personal collection.
26. As an open-source contributor, I want a small, dependency-light codebase with one upstream seam, so that adding a tool is a localized change.

## Implementation Decisions

**Language and runtime.** Python 3.12+, official MCP SDK (`mcp`, FastMCP server), `httpx` for the upstream client, Pydantic v2 for tool input/output models. No PHP changes, no direct SQLite access.

**One upstream seam.** A `FavedClient` class owns every HTTP interaction: login, session cookie, re-login on 401, URL normalization, tag resolution, multipart imports, timeouts and retries. Tools call this client; tests substitute it or mock HTTP at the transport level.

**API-only.** The server uses the documented Faved endpoints: `/api/auth/login`, `/api/items`, `/api/items/delete`, `/api/items/tags`, `/api/items/fetch-metadata`, `/api/tags`, `/api/import/bookmarks`, `/api/import/pocket`, `/api/url/fetch-metadata`, `/api/app-info`. This keeps it compatible with any Faved instance and avoids schema coupling. Collections are fetched and filtered in memory; pagination is applied after filtering.

**Authentication.** `FAVED_URL`, `FAVED_USERNAME`, `FAVED_PASSWORD`. Login returns a session cookie; the client stores it and re-authenticates once on 401. A `reader` role produces a `read_only` error on write tools; Faved also enforces this server-side.

**Write switch.** `FAVED_MCP_ENABLE_WRITE=false` by default. When disabled, write tools are still registered but return a structured `write_disabled` error explaining the flag, so clients discover the capability without guessing.

**Transport.** `stdio` for local clients, streamable HTTP for containers/remote clients. HTTP requires `FAVED_MCP_TOKEN` (`Authorization: Bearer …`), defaults to `127.0.0.1:8090`, and exposes `/mcp`. The server refuses to start in HTTP mode without a token.

**Tag paths.** Tools accept either a numeric tag id or a path such as `Tech/Python`. Paths resolve case-insensitively against the tag tree; `create_missing` on tag-creating tools can materialize intermediate folders. Deleting a tag defaults to detaching bookmarks, not deleting them.

**Duplicate policy on create.** `dedupe`: `error` (default), `return_existing`, or `allow`. Normalization strips fragments, tracking parameters (`utm_*`, `fbclid`, `gclid`), trailing slashes and default ports, and lowercases the host. The same normalizer powers `find_duplicates`.

**Metadata.** `add_bookmark` and `update_bookmark` call Faved's `/api/items/fetch-metadata` behaviour only when title/description are missing or `refetch=true`; `fetch_url_metadata` exposes the preview-only endpoint.

**Imports and exports.** Imports reuse Faved's HTML (browser/Raindrop) and Pocket ZIP endpoints with multipart upload; a server-side `path` is accepted only when `FAVED_MCP_ALLOW_LOCAL_PATHS=true`, otherwise clients send base64. Export is implemented client-side from the JSON API, producing a canonical JSON document (round-trippable), CSV, or Markdown grouped by tag path.

**Structured output.** Tools return JSON objects, not prose: `{ "ok": true, "data": … }` or `{ "ok": false, "code": "not_found" | "validation" | "read_only" | "write_disabled" | "upstream" | "auth", "message": …, "details": … }`. List tools return `{ items, total, limit, offset, has_more }`.

**Version awareness.** `faved_status` calls `/api/app-info` and reports the Faved version, the authenticated role, write capability and upstream latency. Tools that need a minimum version fail with `unsupported_version`.

**Docker integration.** A `Dockerfile` derived from `denho/faved:<pinned>` installs Python, the package and a supervisor configuration that runs Apache and `faved-mcp --transport http` together. The MCP port is internal by default; publishing it is the operator's decision. The image is tagged `ghcr.io/<owner>/faved-mcp:<version>` and documented as an optional layer, not a fork of Faved.

**Distribution.** PyPI package `faved-mcp` with a console script, plus the Docker image. MIT license, matching Faved.

## Testing Decisions

Good tests assert observable behaviour through the public seam: given an HTTP response from Faved, the tool returns the documented JSON shape; given a write-disabled server, a mutating tool returns `write_disabled`; given `Tech/Python`, the client resolves or creates the right tag ids. They do not assert private helpers or FastMCP internals.

- **Unit tests** for `FavedClient`: URL normalization, dedupe policies, tag path resolution, pagination/filtering, login and re-login, error mapping.
- **Tool tests** through the `FavedClient` seam with a mocked HTTP transport (`respx`): every read tool, every write tool, import/export round-trip, read-only enforcement, write-disabled enforcement.
- **Protocol test**: one stdio handshake that lists tools and calls `faved_status` against a stub, to catch schema/registration regressions.
- **Contract test (optional CI job)**: `docker compose` with `denho/faved` and the MCP image, seeded with a handful of bookmarks, exercising add → tag → search → export → delete.
- **Prior art**: the repository starts from scratch; tests follow the existing Python/MCP convention of a `tests/` tree with `pytest` and fixtures per tool group.

## Out of Scope

- Changes to Faved's PHP core, database schema or UI.
- A new Faved API endpoint; the server must work with the public API as-is.
- User administration (create/delete users, password changes), except reading the current role.
- Embeddings, semantic search, or automatic tagging decided inside the server: the agent decides, the server stores.
- Multi-tenant hosting: one server process targets one Faved instance.
- Public exposure hardening beyond bearer token + loopback default (TLS termination, rate limiting, WAF) — that belongs to the operator's reverse proxy.

## Further Notes

- Faved's API returns the whole collection for `GET /api/items`; filtering happens in the server. For very large collections, a cache with a short TTL may be added later without changing tool contracts.
- Faved's SSRF guard already protects metadata fetches; the MCP server must not bypass it by fetching URLs itself.
- Tool names use the domain's vocabulary (`bookmark`, `tag`) and mention "folder" in descriptions, because Faved users know tags as folders.
- The first release targets Faved 2.10.x; version checks are advisory until the API changes.
