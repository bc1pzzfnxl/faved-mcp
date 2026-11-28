from __future__ import annotations

import json

import httpx
import pytest
import respx

from faved_mcp import server
from faved_mcp.client import FavedClient
from faved_mcp.config import Config

BASE = "http://faved.test"

ITEMS = [
    {"id": 1, "title": "Python tips", "url": "https://example.com/python", "description": "decorators", "comments": "", "image": "", "created_at": "2026-01-01 10:00:00", "updated_at": "2026-01-02 10:00:00", "tags": [1]},
    {"id": 2, "title": "Async Python", "url": "https://example.com/async", "description": "asyncio", "comments": "note", "image": "https://example.com/a.png", "created_at": "2026-01-03 10:00:00", "updated_at": "2026-01-03 10:00:00", "tags": [3]},
    {"id": 3, "title": "Go guide", "url": "https://golang.org/doc", "description": "", "comments": "", "image": "", "created_at": "2026-01-04 10:00:00", "updated_at": "2026-01-04 10:00:00", "tags": [2]},
]

TAGS = {
    "1": {"id": 1, "title": "Tech", "parent": 0, "description": "", "color": "gray", "pinned": 0},
    "2": {"id": 2, "title": "Go", "parent": 0, "description": "", "color": "gray", "pinned": 0},
    "3": {"id": 3, "title": "Python", "parent": 1, "description": "", "color": "blue", "pinned": 1},
}


def mock_session():
    respx.get(f"{BASE}/api/app-info").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"installed_version": "2.10.1"}}, headers={"set-cookie": "CSRF-TOKEN=csrf; Path=/"})
    )
    respx.post(f"{BASE}/api/auth/login").mock(return_value=httpx.Response(200, json={"success": True, "data": {}}))
    respx.get(f"{BASE}/api/settings/user").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"username": "mcp", "role": "owner"}})
    )
    respx.get(f"{BASE}/api/items").mock(return_value=httpx.Response(200, json=ITEMS))
    respx.get(f"{BASE}/api/tags").mock(return_value=httpx.Response(200, json=TAGS))


@pytest.fixture
def api(monkeypatch):
    client = FavedClient(BASE, "mcp", "secret")
    monkeypatch.setattr(server, "client", client)
    monkeypatch.setattr(
        server,
        "config",
        Config(base_url=BASE, username="mcp", password="secret", enable_write=True),
    )
    yield client
    client.close()


@respx.mock
def test_list_bookmarks_includes_tag_subtree(api):
    mock_session()
    result = server.list_bookmarks(tag="Tech")
    assert result["ok"] is True
    assert result["data"]["total"] == 2
    assert {item["id"] for item in result["data"]["items"]} == {1, 2}


@respx.mock
def test_search_ranks_title_matches_first(api):
    mock_session()
    result = server.search_bookmarks(query="python")
    ids = [item["id"] for item in result["data"]["items"]]
    assert ids[0] in {1, 2}
    assert 3 not in ids


@respx.mock
def test_write_disabled_returns_structured_error(api, monkeypatch):
    mock_session()
    monkeypatch.setattr(server, "config", Config(base_url=BASE, username="mcp", password="secret", enable_write=False))
    result = server.add_bookmark(url="https://new.test", title="New")
    assert result["ok"] is False
    assert result["code"] == "write_disabled"


@respx.mock
def test_add_bookmark_dedupe_error(api):
    mock_session()
    result = server.add_bookmark(url="https://example.com/python/", title="Dup")
    assert result["ok"] is False
    assert result["code"] == "duplicate"
    assert result["details"]["id"] == 1


@respx.mock
def test_add_bookmark_return_existing(api):
    mock_session()
    result = server.add_bookmark(url="https://example.com/python/", dedupe="return_existing")
    assert result["ok"] is True
    assert result["data"] == {"id": 1, "created": False, "existing": True}


@respx.mock
def test_delete_bookmarks_defaults_to_dry_run(api):
    mock_session()
    result = server.delete_bookmarks(ids=[1, 2])
    assert result["ok"] is True
    assert result["data"]["dry_run"] is True
    assert {item["id"] for item in result["data"]["would_delete"]} == {1, 2}


@respx.mock
def test_export_json_round_trip_shape(api):
    mock_session()
    result = server.export_bookmarks(format="json")
    document = json.loads(result["data"]["content"])
    assert document["version"] == 1
    assert len(document["bookmarks"]) == 3
    assert any(bookmark["tags"] == ["Tech/Python"] for bookmark in document["bookmarks"])


@respx.mock
def test_tag_bookmarks_replace_sets_only_target(api):
    mock_session()
    update = respx.patch(f"{BASE}/api/items/tags").mock(return_value=httpx.Response(200, json={"success": True, "data": {}}))
    result = server.tag_bookmarks(ids=[1], replace=["Python"])
    assert result["ok"] is True
    payload = json.loads(update.calls[0].request.content)
    assert payload["item-ids"] == [1]
    assert payload["tag-ids-all"] == [3]
    assert payload["tag-ids-some"] == []


@respx.mock
def test_tag_bookmarks_add_keeps_existing_tags(api):
    mock_session()
    update = respx.patch(f"{BASE}/api/items/tags").mock(return_value=httpx.Response(200, json={"success": True, "data": {}}))
    result = server.tag_bookmarks(ids=[3], add=["Python"])
    assert result["ok"] is True
    payload = json.loads(update.calls[0].request.content)
    assert payload["tag-ids-all"] == [3]
    assert payload["tag-ids-some"] == [2]


@respx.mock
def test_tag_bookmarks_remove_keeps_other_tags(api):
    mock_session()
    update = respx.patch(f"{BASE}/api/items/tags").mock(return_value=httpx.Response(200, json={"success": True, "data": {}}))
    result = server.tag_bookmarks(ids=[1], remove=["Python"])
    assert result["ok"] is True
    payload = json.loads(update.calls[0].request.content)
    assert payload["tag-ids-all"] == []
    assert payload["tag-ids-some"] == [1]
