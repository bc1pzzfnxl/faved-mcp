"""Console entry point: stdio for local clients, streamable HTTP for containers."""

from __future__ import annotations

import asyncio
import hmac
import sys

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .config import Config
from .server import mcp


class BearerAuth(BaseHTTPMiddleware):
    def __init__(self, app, token: str):
        super().__init__(app)
        self.token = token

    async def dispatch(self, request, call_next):
        if request.url.path == "/health":
            return JSONResponse({"ok": True})
        header = request.headers.get("authorization", "")
        expected = f"Bearer {self.token}"
        if not hmac.compare_digest(header, expected):
            return JSONResponse({"ok": False, "code": "unauthorized", "message": "Bearer token required"}, status_code=401)
        return await call_next(request)


def main() -> None:
    config = Config.from_env()
    transport = config.transport

    if transport == "stdio":
        asyncio.run(mcp.run_stdio_async())
        return

    if transport not in {"http", "streamable-http"}:
        sys.exit(f"Unsupported transport '{transport}'. Use stdio or http.")

    if not config.token:
        sys.exit("FAVED_MCP_TOKEN is required for the HTTP transport.")

    import uvicorn

    app = mcp.streamable_http_app(host=config.host)
    app.add_middleware(BearerAuth, token=config.token)
    uvicorn.run(app, host=config.host, port=config.port)


if __name__ == "__main__":
    main()
