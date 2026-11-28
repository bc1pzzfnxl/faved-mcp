"""End-to-end smoke test: stub Faved API + MCP stdio handshake.

Run: PYTHONPATH=src .venv/bin/python scripts/smoke_stdio.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silence
        pass

    def _json(self, payload, status=200, cookie=False):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        if cookie:
            self.send_header("Set-Cookie", "CSRF-TOKEN=smoke; Path=/")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/app-info":
            self._json({"success": True, "data": {"installed_version": "2.10.1"}}, cookie=True)
        elif self.path == "/api/settings/user":
            self._json({"success": True, "data": {"username": "smoke", "role": "owner"}})
        elif self.path == "/api/items":
            self._json([])
        elif self.path == "/api/tags":
            self._json({})
        else:
            self._json({"success": False, "message": "not found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("content-length") or 0)
        self.rfile.read(length)
        if self.path == "/api/auth/login":
            self._json({"success": True, "message": "ok", "data": {"user": {"id": 1}}})
        else:
            self._json({"success": False, "message": "not found"}, 404)


async def main() -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    env = {
        **os.environ,
        "PYTHONPATH": os.path.abspath("src"),
        "FAVED_URL": f"http://127.0.0.1:{port}",
        "FAVED_USERNAME": "smoke",
        "FAVED_PASSWORD": "smoke",
    }
    params = StdioServerParameters(command=sys.executable, args=["-m", "faved_mcp"], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("tools:", len(tools.tools))
            result = await session.call_tool("faved_status", {})
            print("status:", result.content[0].text if result.content else result)
    server.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
