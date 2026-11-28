from __future__ import annotations

import json
import stat

from faved_mcp import setup_cli


class FakeClient:
    def __init__(self, url, username, password, timeout=15.0):
        self.url = url
        self.username = username
        self.password = password

    def app_info(self):
        return {"installed_version": "2.10.1"}

    def current_user(self):
        return {"username": self.username, "role": "owner"}

    def items(self):
        return [{"id": 1}, {"id": 2}]

    def tags(self):
        return {1: {"id": 1}}

    def close(self):
        pass


def test_setup_writes_a_private_config(tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    monkeypatch.setenv("FAVED_MCP_CONFIG", str(config_file))
    monkeypatch.setattr(setup_cli, "FavedClient", FakeClient)

    answers = iter(["https://faved.test", "alice"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(setup_cli.getpass, "getpass", lambda prompt="": "secret")

    assert setup_cli.run_setup() == 0
    saved = json.loads(config_file.read_text())
    assert saved == {"base_url": "https://faved.test", "username": "alice", "password": "secret"}
    assert stat.S_IMODE(config_file.stat().st_mode) == 0o600


def test_setup_accepts_a_host_without_scheme(tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    monkeypatch.setenv("FAVED_MCP_CONFIG", str(config_file))
    monkeypatch.setattr(setup_cli, "FavedClient", FakeClient)

    answers = iter(["faved.test", "alice"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(setup_cli.getpass, "getpass", lambda prompt="": "secret")

    assert setup_cli.run_setup() == 0
    assert json.loads(config_file.read_text())["base_url"] == "https://faved.test"
