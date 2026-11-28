"""Interactive first-run setup: use an existing Faved login."""

from __future__ import annotations

import getpass
import json
import os
from urllib.parse import urlsplit

from .client import FavedClient, FavedError
from .config import config_path


def _normalize_url(raw: str) -> str:
    value = raw.strip().rstrip("/")
    if "://" not in value:
        value = "https://" + value
    return value


def run_setup() -> int:
    path = config_path()
    existing: dict = {}
    try:
        existing = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, ValueError):
        pass

    print("Faved MCP setup")
    print("Use your normal Faved account. Nothing is sent anywhere except to your Faved instance.\n")

    default_url = str(existing.get("base_url") or "")
    prompt = f"Faved URL{f' [{default_url}]' if default_url else ''}: "
    url = input(prompt).strip() or default_url
    if not url:
        print("A Faved URL is required, for example https://faved.example.com")
        return 1
    url = _normalize_url(url)
    if not urlsplit(url).hostname:
        print("That URL is not valid.")
        return 1

    default_user = str(existing.get("username") or "")
    prompt = f"Faved username{f' [{default_user}]' if default_user else ''}: "
    username = input(prompt).strip() or default_user
    if not username:
        print("A Faved username is required.")
        return 1

    password = getpass.getpass("Faved password: ")
    if not password:
        print("A Faved password is required.")
        return 1

    client = FavedClient(url, username, password, timeout=15.0)
    try:
        info = client.app_info()
        user = client.current_user()
        items = client.items()
        tags = client.tags()
    except FavedError as exc:
        print(f"\nLogin failed: {exc.message}")
        return 2
    finally:
        client.close()

    if not user:
        print("\nLogin succeeded, but Faved reports authentication disabled (no user account).")
        print("The MCP server will work, but write tools need an owner account.")

    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = {"base_url": url, "username": username, "password": password}
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)

    role = (user or {}).get("role", "owner")
    version = (info or {}).get("installed_version", "unknown")
    print(f"\nConnected to Faved {version} as {username} ({role}).")
    print(f"Collection: {len(items)} bookmarks, {len(tags)} tags.")
    print(f"Saved to {path} (mode 600).")
    print("\nIn your MCP client, run: faved-mcp")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_setup())
