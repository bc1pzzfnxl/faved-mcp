"""Configuration: environment variables first, then a local setup file."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


def config_path() -> Path:
    override = os.getenv("FAVED_MCP_CONFIG")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "faved-mcp" / "config.json"


def _file_values() -> dict:
    path = config_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    base_url: str
    username: str
    password: str
    transport: str = "stdio"
    host: str = "127.0.0.1"
    port: int = 8090
    token: str = ""
    enable_write: bool = False
    allow_local_paths: bool = False
    timeout: float = 15.0

    @classmethod
    def from_env(cls) -> "Config":
        saved = _file_values()
        return cls(
            base_url=(os.getenv("FAVED_URL") or saved.get("base_url") or "http://localhost").rstrip("/"),
            username=os.getenv("FAVED_USERNAME") or str(saved.get("username") or ""),
            password=os.getenv("FAVED_PASSWORD") or str(saved.get("password") or ""),
            transport=(os.getenv("FAVED_MCP_TRANSPORT") or "stdio").lower(),
            host=os.getenv("FAVED_MCP_HOST", "127.0.0.1"),
            port=int(os.getenv("FAVED_MCP_PORT", "8090")),
            token=os.getenv("FAVED_MCP_TOKEN", ""),
            enable_write=_bool("FAVED_MCP_ENABLE_WRITE", False),
            allow_local_paths=_bool("FAVED_MCP_ALLOW_LOCAL_PATHS", False),
            timeout=float(os.getenv("FAVED_MCP_TIMEOUT", "15")),
        )

    def credentials_configured(self) -> bool:
        return bool(self.username and self.password)
