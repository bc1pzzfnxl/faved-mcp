# Deployment and authentication

Three independent layers. Do not confuse them.

## 1. MCP client → faved-mcp

The client (Claude Desktop, Cursor, Hermes, a script) calls:

```
POST https://<mcp-host>/mcp
Authorization: Bearer <FAVED_MCP_TOKEN>
```

`FAVED_MCP_TOKEN` is generated per deployment (`openssl rand -hex 32`) and stored in the container environment. Requests without it get `401` with `{"ok":false,"code":"unauthorized"}`. `/health` is the only unauthenticated path. Rotate by changing the variable and restarting the container.

This token identifies the deployment, not the Faved instance.

## 2. faved-mcp → Faved

The server logs into Faved with an existing account. The simplest path is:

```bash
faved-mcp setup
```

It asks for the Faved URL, the username and password you already use, verifies the login, and writes `~/.config/faved-mcp/config.json` (mode 600). Environment variables override that file:

```
FAVED_URL=http://127.0.0.1        # same container, Apache on port 80
FAVED_USERNAME=alice
FAVED_PASSWORD=<existing password>
```

Faved's API is session-based: `POST /api/auth/login` returns a `faved-session` cookie and a `CSRF-TOKEN` cookie; every write then sends `X-CSRF-TOKEN`. The password never leaves the machine or container and is never sent to MCP clients. A dedicated account is optional; use a `reader` account when you want read-only access.

## 3. Faved roles

The account role is enforced by Faved itself:

- `owner`: read and write.
- `reader`: read-only; the API rejects writes with 403 and the MCP returns `read_only`.

Create a dedicated account, never a personal one. The MCP does not need user administration tools.

## "Registry token" / multiple instances

Faved has no API tokens or OAuth clients: only user sessions. There is therefore no native token to register inside Faved.

- For one instance, the bearer token above is enough; the binding is `FAVED_URL` + the dedicated account.
- For several Faved instances, run one `faved-mcp` per instance and give each its own `FAVED_MCP_TOKEN`. A future registry can map `token -> instance`, but it is not needed for a single deployment.

## WAN exposure

Put the MCP behind the existing Nginx Proxy Manager, next to Faved:

- proxy host `faved-mcp.<domain>` → `faved-web-app:8090`, scheme `http`
- Let's Encrypt certificate via the existing DuckDNS DNS-01 credentials
- SSL forced, websocket upgrade enabled
- do **not** publish 8090 on the host; only NPM reaches it on `proxy_net`
- `/health` can be used for uptime checks; `/` and `/mcp` answer 401 without the token

Minimal NPM proxy host is enough. If a host with `advanced_config` is created and no `proxy_host/<id>.conf` appears, delete it and recreate without `advanced_config`, then add any SSE directives manually; NPM sometimes drops the config generation when the advanced block is present.

## Compose environment (no secrets in git)

```yaml
env_file:
  - .env.mcp
```

`.env.mcp` (mode 640, root-owned):

```
FAVED_URL=http://127.0.0.1
FAVED_USERNAME=mcp
FAVED_PASSWORD=...
FAVED_MCP_TOKEN=...
FAVED_MCP_TRANSPORT=http
FAVED_MCP_HOST=0.0.0.0
FAVED_MCP_PORT=8090
FAVED_MCP_ENABLE_WRITE=true
```
