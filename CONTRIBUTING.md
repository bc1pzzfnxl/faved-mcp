# Contributing

Thanks for helping. This is a small, API-only server: keep it that way.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
PYTHONPATH=src .venv/bin/pytest -q
.venv/bin/python scripts/smoke_stdio.py
```

## Ground rules

- Do not read or write Faved's database. Every interaction goes through the public Faved API.
- Do not fork Faved to add a tool. If an operation is impossible through the API, open an issue first.
- Read tools stay read-only. Mutating tools stay behind `FAVED_MCP_ENABLE_WRITE=true`.
- Destructive tools keep `dry_run=true` by default and refuse an empty selector.
- Tool names are domain verbs (`add_bookmark`, `move_bookmarks`), not endpoint names.
- Secrets never belong in the repository, tests, logs or fixtures. Use environment variables.
- Add a test for each new behaviour, at the `FavedClient` seam or through a tool call.
- Keep the HTTP transport behind `FAVED_MCP_TOKEN` and loopback by default.

## Pull requests

Describe the problem, the tool contract change, and how you tested it against a real Faved instance (or the stub in `scripts/smoke_stdio.py`). Update `docs/TOOLS.md` and `CHANGELOG.md` when the tool surface changes.
