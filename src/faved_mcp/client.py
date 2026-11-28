"""Thin client over Faved's public REST API.

All HTTP lives here so tools and tests share one seam. No database access.
"""

from __future__ import annotations

import json
from typing import Any, Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
}


class FavedError(Exception):
    """Structured failure surfaced to MCP clients."""

    def __init__(self, code: str, message: str, details: Any = None, status: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details
        self.status = status

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"ok": False, "code": self.code, "message": self.message}
        if self.details is not None:
            out["details"] = self.details
        return out


def normalize_url(url: str) -> str:
    """Stable comparison key: no fragment, no tracking params, no default port, no trailing slash."""
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower() or "https"
    host = (parts.hostname or "").lower()
    port = parts.port
    netloc = host
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS and not k.lower().startswith("utm_")
    ]
    path = parts.path.rstrip("/") or ""
    return urlunsplit((scheme, netloc, path, urlencode(sorted(query)), ""))


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class FavedClient:
    def __init__(self, base_url: str, username: str, password: str, timeout: float = 15.0):
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            follow_redirects=True,
            headers={"Accept": "application/json"},
        )
        self._logged_in = False
        self._csrf = ""

    # ---------------------------------------------------------------- session

    def close(self) -> None:
        self._http.close()

    def _prime_csrf(self) -> None:
        response = self._http.get("/api/app-info")
        if response.status_code >= 500:
            raise FavedError("upstream", "Faved app-info failed", status=response.status_code)
        self._csrf = self._http.cookies.get("CSRF-TOKEN", "") or ""

    def login(self) -> None:
        self._prime_csrf()
        if not self.username or not self.password:
            raise FavedError("auth", "FAVED_USERNAME and FAVED_PASSWORD are required")
        response = self._http.post(
            "/api/auth/login",
            json={"username": self.username, "password": self.password},
            headers=self._write_headers(),
        )
        payload = self._payload(response)
        if response.status_code >= 400 or (isinstance(payload, dict) and payload.get("success") is False):
            raise FavedError("auth", "Faved login failed", payload, response.status_code)
        self._logged_in = True

    def _write_headers(self) -> dict[str, str]:
        return {"X-CSRF-TOKEN": self._csrf} if self._csrf else {}

    def _ensure_session(self) -> None:
        if not self._logged_in:
            self.login()

    @staticmethod
    def _payload(response: httpx.Response) -> Any:
        try:
            return response.json()
        except (json.JSONDecodeError, ValueError):
            return response.text

    @staticmethod
    def _unwrap(payload: Any, status: int) -> Any:
        if isinstance(payload, dict) and payload.get("success") is False:
            raise FavedError("upstream", str(payload.get("message") or "Faved refused the request"), payload, status)
        if isinstance(payload, dict) and payload.get("success") is True and "data" in payload:
            return payload["data"]
        return payload

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        self._ensure_session()
        method = method.upper()
        if method != "GET":
            kwargs.setdefault("headers", {})
            kwargs["headers"] = {**self._write_headers(), **kwargs["headers"]}
        response = self._http.request(method, path, **kwargs)

        if response.status_code == 401:
            self._logged_in = False
            self.login()
            kwargs["headers"] = {**self._write_headers(), **kwargs.get("headers", {})}
            response = self._http.request(method, path, **kwargs)

        if response.status_code == 403 and "csrf" in str(self._payload(response)).lower():
            self._prime_csrf()
            kwargs["headers"] = {**self._write_headers(), **kwargs.get("headers", {})}
            response = self._http.request(method, path, **kwargs)

        payload = self._payload(response)
        if response.status_code >= 400:
            raise FavedError("upstream", self._message(payload, response), payload, response.status_code)
        return self._unwrap(payload, response.status_code)

    @staticmethod
    def _message(payload: Any, response: httpx.Response) -> str:
        if isinstance(payload, dict):
            for key in ("message", "error", "detail"):
                if payload.get(key):
                    return str(payload[key])
        return f"Faved returned HTTP {response.status_code}"

    # ------------------------------------------------------------------- data

    def app_info(self) -> dict[str, Any]:
        return self.request("GET", "/api/app-info")

    def current_user(self) -> dict[str, Any]:
        data = self.request("GET", "/api/settings/user")
        if isinstance(data, dict) and isinstance(data.get("user"), dict):
            return data["user"]
        return data if isinstance(data, dict) else {}

    def items(self) -> list[dict[str, Any]]:
        data = self.request("GET", "/api/items")
        return list(data.values()) if isinstance(data, dict) else list(data or [])

    def tags(self) -> dict[int, dict[str, Any]]:
        data = self.request("GET", "/api/tags")
        rows = data.values() if isinstance(data, dict) else (data or [])
        return {int(row["id"]): row for row in rows}

    def tag_paths(self) -> dict[int, str]:
        tags = self.tags()
        cache: dict[int, str] = {}

        def path(tag_id: int) -> str:
            if tag_id in cache:
                return cache[tag_id]
            tag = tags.get(tag_id)
            if not tag:
                return ""
            parent = _as_int(tag.get("parent")) or 0
            cache[tag_id] = f"{path(parent)}/{tag['title']}".strip("/") if parent else tag["title"]
            return cache[tag_id]

        return {tag_id: path(tag_id) for tag_id in tags}

    def resolve_tag(self, ref: int | str, create_missing: bool = False) -> int:
        tags = self.tags()
        if isinstance(ref, int) or str(ref).isdigit():
            tag_id = int(ref)
            if tag_id not in tags:
                raise FavedError("not_found", f"Tag {tag_id} does not exist")
            return tag_id

        wanted = "/".join(part.strip() for part in str(ref).split("/") if part.strip()).lower()
        paths = self.tag_paths()
        for tag_id, path in paths.items():
            if path.lower() == wanted:
                return tag_id
        if "/" not in wanted:
            by_title = [tag_id for tag_id, row in tags.items() if str(row.get("title", "")).casefold() == wanted]
            if len(by_title) == 1:
                return by_title[0]
            if len(by_title) > 1:
                raise FavedError("ambiguous", f"Several tags are named '{ref}'; use a full path")
        if not create_missing:
            raise FavedError("not_found", f"Tag path '{ref}' does not exist")
        created = self.request("POST", "/api/tags", json={"title": str(ref)})
        new_id = _as_int((created or {}).get("tag_id")) if isinstance(created, dict) else None
        if new_id:
            return new_id
        for tag_id, path in self.tag_paths().items():
            if path.lower() == wanted:
                return tag_id
        raise FavedError("upstream", f"Tag '{ref}' was created but cannot be resolved")

    def resolve_tags(self, refs: Iterable[int | str] | None, create_missing: bool = False) -> list[int]:
        out: list[int] = []
        for ref in refs or []:
            tag_id = self.resolve_tag(ref, create_missing=create_missing)
            if tag_id not in out:
                out.append(tag_id)
        return out

    # ------------------------------------------------------------------ items

    def get_item(self, item_id: int) -> dict[str, Any] | None:
        for item in self.items():
            if int(item["id"]) == item_id:
                return item
        return None

    def find_by_url(self, url: str) -> dict[str, Any] | None:
        key = normalize_url(url)
        for item in self.items():
            if normalize_url(item.get("url", "")) == key:
                return item
        return None

    def create_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.request("POST", "/api/items", json=payload)

    def update_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.request("PATCH", "/api/items", json=payload)

    def delete_items(self, item_ids: list[int]) -> Any:
        return self.request("POST", "/api/items/delete", json={"item-ids": item_ids})

    def set_item_tags(self, item_ids: list[int], add: list[int], keep: list[int]) -> Any:
        """Apply Faved's semantics: delete all tags except *keep*, then attach *add*."""
        return self.request(
            "PATCH",
            "/api/items/tags",
            json={"item-ids": item_ids, "tag-ids-all": add, "tag-ids-some": keep},
        )

    def fetch_metadata(self, url: str) -> dict[str, Any]:
        return self.request("POST", "/api/url/fetch-metadata", json={"url": url})

    # ------------------------------------------------------------------- tags

    def create_tag(self, title: str, description: str = "") -> Any:
        payload: dict[str, Any] = {"title": title}
        if description:
            payload["description"] = description
        return self.request("POST", "/api/tags", json=payload)

    def update_tag(self, tag_id: int, title: str, description: str, parent: int = 0) -> Any:
        return self.request(
            "PATCH",
            "/api/tags/update",
            json={"tag-id": str(tag_id), "title": title, "description": description, "parent": parent},
        )

    def set_tag_pinned(self, tag_id: int, pinned: bool) -> Any:
        return self.request("PATCH", "/api/tags/update-pinned", json={"tag-id": tag_id, "pinned": pinned})

    def set_tag_color(self, tag_id: int, color: str) -> Any:
        return self.request("PATCH", "/api/tags/update-color", json={"tag-id": tag_id, "color": color})

    def delete_tag(self, tag_id: int) -> Any:
        return self.request("DELETE", "/api/tags", json={"tag-id": tag_id})

    # ---------------------------------------------------------- import/export

    def import_html(self, content: bytes, source: str = "browser") -> Any:
        files = {"bookmark-file-html": ("bookmarks.html", content, "text/html")}
        data = {"import-source-name": source}
        return self.request("POST", "/api/import/bookmarks", files=files, data=data)

    def import_pocket(self, content: bytes) -> Any:
        files = {"pocket-zip": ("pocket.zip", content, "application/zip")}
        return self.request("POST", "/api/import/pocket", files=files)
