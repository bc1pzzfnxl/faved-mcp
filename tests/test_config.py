from __future__ import annotations

import json

from faved_mcp.config import Config


def test_config_file_is_used_when_env_is_empty(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"base_url": "https://faved.test", "username": "alice", "password": "secret"}))
    monkeypatch.setenv("FAVED_MCP_CONFIG", str(path))
    for key in ("FAVED_URL", "FAVED_USERNAME", "FAVED_PASSWORD"):
        monkeypatch.delenv(key, raising=False)

    config = Config.from_env()

    assert config.base_url == "https://faved.test"
    assert config.username == "alice"
    assert config.password == "secret"
    assert config.credentials_configured() is True


def test_environment_overrides_config_file(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"base_url": "https://old.test", "username": "alice", "password": "secret"}))
    monkeypatch.setenv("FAVED_MCP_CONFIG", str(path))
    monkeypatch.setenv("FAVED_URL", "https://new.test")
    monkeypatch.setenv("FAVED_USERNAME", "bob")

    config = Config.from_env()

    assert config.base_url == "https://new.test"
    assert config.username == "bob"
    assert config.password == "secret"


def test_missing_credentials_are_reported(tmp_path, monkeypatch):
    path = tmp_path / "missing.json"
    monkeypatch.setenv("FAVED_MCP_CONFIG", str(path))
    for key in ("FAVED_URL", "FAVED_USERNAME", "FAVED_PASSWORD"):
        monkeypatch.delenv(key, raising=False)

    config = Config.from_env()

    assert config.credentials_configured() is False
