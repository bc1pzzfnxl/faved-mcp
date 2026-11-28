"""Console entry point: setup wizard, stdio for local clients, streamable HTTP for containers."""

from __future__ import annotations

import argparse
import asyncio
import hmac
import sys
from dataclasses import replace

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from . import __version__
from .config import Config, config_path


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


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="faved-mcp",
        description="MCP server for Faved. Run without arguments to start the stdio server.",
    )
    parser.add_argument("command", nargs="?", default="serve", choices=["serve", "setup"], help="serve (default) or setup")
    parser.add_argument("--transport", choices=["stdio", "http", "streamable-http"], help="override FAVED_MCP_TRANSPORT")
    parser.add_argument("--host", help="override FAVED_MCP_HOST")
    parser.add_argument("--port", type=int, help="override FAVED_MCP_PORT")
    parser.add_argument("--version", action="version", version=f"faved-mcp {__version__}")
    return parser


def main() -> None:
    args = _parser().parse_args()

    if args.command == "setup":
        from .setup_cli import run_setup

        raise SystemExit(run_setup())

    config = Config.from_env()
    if args.transport:
        config = replace(config, transport=args.transport.lower())
    if args.host:
        config = replace(config, host=args.host)
    if args.port:
        config = replace(config, port=args.port)

    if not config.credentials_configured():
        print(
            "No Faved credentials configured.\n"
            "Run `faved-mcp setup` once, or set FAVED_URL / FAVED_USERNAME / FAVED_PASSWORD.\n"
            f"Config file: {config_path()}",
            file=sys.stderr,
        )
        raise SystemExit(2)

    from .server import mcp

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
