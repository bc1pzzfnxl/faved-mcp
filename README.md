# faved-mcp

An MCP server for [Faved](https://github.com/denho/faved), the open-source bookmark manager.

It exposes Faved's bookmarks, hierarchical tags (folders), metadata, imports and exports as MCP tools, so any MCP client (Claude Desktop, Cursor, Hermes, custom agents) can read and organize a collection without screen-scraping or direct SQLite access.

- Works against any Faved instance: self-hosted or cloud.
- API-only: no database coupling, no Faved core changes.
- Read-only by default; write tools are opt-in.
- Ships both as a Python package and as a Docker layer on top of the official Faved image.

## Status

Design phase. The tool surface and decisions are in [SPEC.md](SPEC.md). Implementation follows.

## Quickstart (target)

```bash
pip install faved-mcp
export FAVED_URL=https://faved.example.com
export FAVED_USERNAME=mcp
export FAVED_PASSWORD=...
faved-mcp --transport stdio
```

HTTP mode, for containers and remote clients:

```bash
export FAVED_MCP_TOKEN=$(openssl rand -hex 32)
faved-mcp --transport http --host 0.0.0.0 --port 8090
# MCP endpoint: http://host:8090/mcp  (Authorization: Bearer $FAVED_MCP_TOKEN)
```

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `FAVED_URL` | `http://localhost` | Base URL of the Faved instance |
| `FAVED_USERNAME` | — | Faved account used by the server |
| `FAVED_PASSWORD` | — | Its password |
| `FAVED_MCP_TRANSPORT` | `stdio` | `stdio` or `http` |
| `FAVED_MCP_HOST` | `127.0.0.1` | HTTP bind address |
| `FAVED_MCP_PORT` | `8090` | HTTP port |
| `FAVED_MCP_TOKEN` | — | Bearer token required in HTTP mode |
| `FAVED_MCP_ENABLE_WRITE` | `false` | Enable mutating tools |
| `FAVED_MCP_TIMEOUT` | `15` | Upstream timeout, seconds |

Use a dedicated Faved account. A `reader` account gives read-only access at the API level; an `owner` account is required for write tools. Never expose the HTTP transport publicly without `FAVED_MCP_TOKEN`.

## Tools

See [docs/TOOLS.md](docs/TOOLS.md) for the full contract. Summary:

Read: `faved_status`, `list_bookmarks`, `get_bookmark`, `search_bookmarks`, `list_tags`, `get_tag`, `collection_stats`, `find_duplicates`, `fetch_url_metadata`.

Write (opt-in): `add_bookmark`, `update_bookmark`, `delete_bookmarks`, `tag_bookmarks`, `create_tag`, `update_tag`, `delete_tag`.

Import/export: `import_bookmarks`, `export_bookmarks`.

## License

MIT, same as Faved.
