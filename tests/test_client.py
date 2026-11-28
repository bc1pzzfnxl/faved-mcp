from __future__ import annotations

import json

import httpx
import pytest
import respx

from faved_mcp.client import FavedClient, FavedError, normalize_url

BASE = "http://faved.test"


@pytest.fixture
def client():
    c = FavedClient(BASE, "mcp", "secret")
    yield c
    c.close()


def app_info_response() -> httpx.Response:
    return httpx.Response(
        200,
        json={"success": True, "message": "ok", "data": {"installed_version": "2.10.1"}},
        headers={"set-cookie": "CSRF-TOKEN=csrf123; Path=/"},
    )


def test_normalize_url_strips_tracking_and_trailing_slash():
    assert normalize_url("HTTPS://Example.com:443/Path/?utm_source=x&b=2&a=1#top") == "https://example.com/Path?a=1&b=2"


@respx.mock
def test_login_sends_csrf_header(client):
    respx.get(f"{BASE}/api/app-info").mock(return_value=app_info_response())
    login = respx.post(f"{BASE}/api/auth/login").mock(
        return_value=httpx.Response(200, json={"success": True, "message": "ok", "data": {"user": {"id": 1}}})
    )

    client.login()

    assert login.called
    assert login.calls[0].request.headers["x-csrf-token"] == "csrf123"


@respx.mock
def test_write_retries_once_after_csrf_rejection(client):
    respx.get(f"{BASE}/api/app-info").mock(return_value=app_info_response())
    respx.post(f"{BASE}/api/auth/login").mock(return_value=httpx.Response(200, json={"success": True, "data": {}}))
    route = respx.post(f"{BASE}/api/items").mock(
        side_effect=[
            httpx.Response(403, json={"success": False, "message": "CSRF token validation failed"}),
            httpx.Response(200, json={"success": True, "data": {"item_id": 9}}),
        ]
    )

    result = client.create_item({"title": "T", "url": "https://a.test", "description": "", "comments": "", "image": "", "tags": []})

    assert result["item_id"] == 9
    assert route.call_count == 2


@respx.mock
def test_tags_are_keyed_by_int_and_paths_resolve(client):
    respx.get(f"{BASE}/api/app-info").mock(return_value=app_info_response())
    respx.post(f"{BASE}/api/auth/login").mock(return_value=httpx.Response(200, json={"success": True, "data": {}}))
    respx.get(f"{BASE}/api/tags").mock(
        return_value=httpx.Response(
            200,
            json={
                "1": {"id": 1, "title": "Tech", "parent": 0},
                "3": {"id": 3, "title": "Python", "parent": 1},
            },
        )
    )

    assert client.resolve_tag("tech/python") == 3
    with pytest.raises(FavedError) as exc:
        client.resolve_tag("tech/rust")
    assert exc.value.code == "not_found"


@respx.mock
def test_import_html_uses_multipart_fields(client):
    respx.get(f"{BASE}/api/app-info").mock(return_value=app_info_response())
    respx.post(f"{BASE}/api/auth/login").mock(return_value=httpx.Response(200, json={"success": True, "data": {}}))
    route = respx.post(f"{BASE}/api/import/bookmarks").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"imported": 2}})
    )

    client.import_html(b"<html></html>", source="browser")

    body = route.calls[0].request.content
    assert b'name="bookmark-file-html"' in body
    assert b'name="import-source-name"' in body
