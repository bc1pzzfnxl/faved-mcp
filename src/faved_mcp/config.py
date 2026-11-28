"""Environment-only configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass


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
        return cls(
            base_url=os.getenv("FAVED_URL", "http://localhost").rstrip("/"),
            username=os.getenv("FAVED_USERNAME", ""),
            password=os.getenv("FAVED_PASSWORD", ""),
            transport=os.getenv("FAVED_MCP_TRANSPORT", "stdio").lower(),
            host=os.getenv("FAVED_MCP_HOST", "127.0.0.1"),
            port=int(os.getenv("FAVED_MCP_PORT", "8090")),
            token=os.getenv("FAVED_MCP_TOKEN", ""),
            enable_write=_bool("FAVED_MCP_ENABLE_WRITE", False),
            allow_local_paths=_bool("FAVED_MCP_ALLOW_LOCAL_PATHS", False),
            timeout=float(os.getenv("FAVED_MCP_TIMEOUT", "15")),
        )
