# Security

## Reporting

Do not open a public issue for a vulnerability. Use GitHub's private vulnerability reporting on this repository (Security → Report a vulnerability), or contact the maintainer listed on the repository profile.

Include the version, a minimal reproduction, and the impact you believe it has.

## Scope

- Exposed MCP HTTP endpoints without a bearer token.
- Credential handling: Faved passwords and MCP tokens must never be logged, committed or returned by a tool.
- Write-tool bypasses of Faved's role enforcement.
- SSRF or path traversal in import/metadata handling.

## Operational guidance

- Keep `FAVED_MCP_TOKEN` secret and rotate it if it leaks.
- Do not publish the MCP port directly on the internet; use a TLS reverse proxy with the bearer token.
- Use a dedicated Faved account (or a `reader` account for read-only) instead of a personal one when the server is shared.
- Run the container as a non-root user for the MCP process; Apache keeps its usual privileges.
- Keep the Faved base image pinned and rebuild the MCP layer on upstream security releases.
