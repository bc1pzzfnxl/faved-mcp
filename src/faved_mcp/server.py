"""MCP tools for Faved."""

from __future__ import annotations

import base64
import csv
import difflib
import functools
import io
import time
from collections import Counter, defaultdict
from typing import Any
from urllib.parse import urlsplit

from mcp.server.mcpserver import MCPServer

from . import __version__
from .client import FavedClient, FavedError, normalize_url
from .config import Config

config = Config.from_env()
client = FavedClient(config.base_url, config.username, config.password, config.timeout)

mcp = MCPServer(
    "faved-mcp",
    version=__version__,
    instructions=(
        "Tools for Faved, an open-source bookmark manager. Tags are hierarchical and are also "
        "called folders. Tag arguments accept an id or a path such as Tech/Python. Write tools "
        "require FAVED_MCP_ENABLE_WRITE=true and an owner account; destructive tools default to "
        "dry_run=true."
    ),
)


def _guard_errors(fn):
    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any):
        try:
            return fn(*args, **kwargs)
        except FavedError as exc:
            return exc.as_dict()

    return wrapper


def _require_write() -> None:
    if not config.enable_write:
        raise FavedError(
            "write_disabled",
            "Write tools are disabled. Set FAVED_MCP_ENABLE_WRITE=true to enable them.",
        )


def _require_owner() -> None:
    _require_write()
    user = client.current_user()
    if not user:
        raise FavedError("auth", "No authenticated Faved user")
    if (user or {}).get("role", "owner") != "owner":
        raise FavedError("read_only", "The configured Faved account has read-only access.")


def _compact(item: dict[str, Any], paths: dict[int, str]) -> dict[str, Any]:
    tag_ids = [int(t) for t in item.get("tags") or []]
    return {
        "id": int(item["id"]),
        "title": item.get("title", ""),
        "url": item.get("url", ""),
        "description": item.get("description", ""),
        "created_at": item.get("created_at"),
        "updated_at": item.get("updated_at"),
        "tag_ids": tag_ids,
        "tag_paths": [paths.get(t, str(t)) for t in tag_ids],
    }


def _full(item: dict[str, Any], paths: dict[int, str]) -> dict[str, Any]:
    out = _compact(item, paths)
    out.update(
        {
            "comments": item.get("comments", ""),
            "image": item.get("image", ""),
        }
    )
    return out


def _descendants(tags: dict[int, dict[str, Any]], root: int) -> set[int]:
    children: dict[int, list[int]] = defaultdict(list)
    for tag_id, tag in tags.items():
        children[int(tag.get("parent") or 0)].append(tag_id)
    found: set[int] = set()
    stack = [root]
    while stack:
        current = stack.pop()
        if current in found:
            continue
        found.add(current)
        stack.extend(children.get(current, []))
    return found


def _filter_items(
    items: list[dict[str, Any]],
    tags: dict[int, dict[str, Any]],
    *,
    tag: int | str | None = None,
    include_descendants: bool = True,
    domain: str | None = None,
    query: str | None = None,
    created_after: str | None = None,
    created_before: str | None = None,
    has_image: bool | None = None,
    untagged: bool = False,
) -> list[dict[str, Any]]:
    selected: set[int] | None = None
    if tag is not None:
        tag_id = client.resolve_tag(tag)
        selected = _descendants(tags, tag_id) if include_descendants else {tag_id}

    needle = (query or "").casefold().strip()
    out = []
    for item in items:
        tag_ids = {int(t) for t in item.get("tags") or []}
        if selected is not None and not (tag_ids & selected):
            continue
        if domain:
            host = (urlsplit(item.get("url", "")).hostname or "").lower()
            if host != domain.lower() and not host.endswith("." + domain.lower()):
                continue
        if untagged and tag_ids:
            continue
        if has_image is not None and bool(item.get("image")) != has_image:
            continue
        created = str(item.get("created_at") or "")
        if created_after and created < created_after:
            continue
        if created_before and created > created_before:
            continue
        if needle:
            haystack = " ".join(
                str(item.get(k) or "") for k in ("title", "description", "comments", "url")
            ).casefold()
            if needle not in haystack:
                continue
        out.append(item)
    return out


def _sort_items(items: list[dict[str, Any]], sort: str) -> list[dict[str, Any]]:
    if sort == "created_asc":
        return sorted(items, key=lambda i: int(i["id"]))
    if sort == "updated_desc":
        return sorted(items, key=lambda i: str(i.get("updated_at") or ""), reverse=True)
    if sort == "title_asc":
        return sorted(items, key=lambda i: str(i.get("title") or "").casefold())
    return sorted(items, key=lambda i: int(i["id"]), reverse=True)


def _page(items: list[dict[str, Any]], limit: int, offset: int) -> dict[str, Any]:
    total = len(items)
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    page = items[offset : offset + limit]
    return {"items": page, "total": total, "limit": limit, "offset": offset, "has_more": offset + len(page) < total}


# --------------------------------------------------------------------- read


@mcp.tool()
@_guard_errors
def faved_status() -> dict[str, Any]:
    """Check the Faved instance: version, authenticated account, role and write capability."""
    started = time.monotonic()
    info = client.app_info()
    user = client.current_user()
    items = client.items()
    tags = client.tags()
    return {
        "ok": True,
        "data": {
            "base_url": config.base_url,
            "version": (info or {}).get("installed_version"),
            "latest_version": (info or {}).get("latest_version"),
            "username": (user or {}).get("username"),
            "role": (user or {}).get("role", "owner"),
            "write_enabled": config.enable_write,
            "items": len(items),
            "tags": len(tags),
            "latency_ms": round((time.monotonic() - started) * 1000, 1),
        },
    }


@mcp.tool()
@_guard_errors
def list_bookmarks(
    tag: str | int | None = None,
    include_descendants: bool = True,
    domain: str | None = None,
    query: str | None = None,
    created_after: str | None = None,
    created_before: str | None = None,
    has_image: bool | None = None,
    untagged: bool = False,
    sort: str = "created_desc",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """List bookmarks with optional tag, domain, text and date filters. Tag accepts an id or a path."""
    items = client.items()
    tags = client.tags()
    paths = client.tag_paths()
    selected = _filter_items(
        items,
        tags,
        tag=tag,
        include_descendants=include_descendants,
        domain=domain,
        query=query,
        created_after=created_after,
        created_before=created_before,
        has_image=has_image,
        untagged=untagged,
    )
    selected = _sort_items(selected, sort)
    page = _page([_compact(i, paths) for i in selected], limit, offset)
    return {"ok": True, "data": page}


@mcp.tool()
@_guard_errors
def get_bookmark(id: int | None = None, url: str | None = None) -> dict[str, Any]:
    """Read one bookmark by id or exact URL, with its full metadata and tag paths."""
    if id is None and not url:
        raise FavedError("validation", "Provide either id or url")
    item = client.get_item(int(id)) if id is not None else client.find_by_url(url or "")
    if not item:
        raise FavedError("not_found", "Bookmark not found")
    return {"ok": True, "data": _full(item, client.tag_paths())}


@mcp.tool()
@_guard_errors
def search_bookmarks(query: str, tag: str | int | None = None, domain: str | None = None, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    """Search title, description, notes and URL. Title matches rank before description, then URL."""
    needle = query.casefold().strip()
    if not needle:
        raise FavedError("validation", "query cannot be empty")
    items = client.items()
    tags = client.tags()
    paths = client.tag_paths()
    candidates = _filter_items(items, tags, tag=tag, domain=domain)

    def score(item: dict[str, Any]) -> int:
        title = str(item.get("title") or "").casefold()
        description = str(item.get("description") or "").casefold()
        url = str(item.get("url") or "").casefold()
        return 3 if needle in title else 2 if needle in description else 1 if needle in url else 0

    ranked = sorted((i for i in candidates if score(i) > 0), key=lambda i: (score(i), int(i["id"])), reverse=True)
    page = _page([_compact(i, paths) for i in ranked], limit, offset)
    return {"ok": True, "data": page}


@mcp.tool()
@_guard_errors
def list_tags(format: str = "tree", include_counts: bool = True) -> dict[str, Any]:
    """List the tag tree (folders), optionally with direct and subtree item counts."""
    tags = client.tags()
    paths = client.tag_paths()
    counts: Counter[int] = Counter()
    for item in client.items():
        for tag_id in item.get("tags") or []:
            counts[int(tag_id)] += 1

    def node(tag_id: int) -> dict[str, Any]:
        tag = tags[tag_id]
        children = sorted(
            (node(child) for child, row in tags.items() if int(row.get("parent") or 0) == tag_id),
            key=lambda n: n["title"].casefold(),
        )
        total = counts[tag_id] + sum(child["subtree_count"] for child in children)
        return {
            "id": tag_id,
            "title": tag.get("title", ""),
            "path": paths.get(tag_id, ""),
            "description": tag.get("description", ""),
            "color": tag.get("color", "gray"),
            "pinned": bool(tag.get("pinned")),
            "parent_id": int(tag.get("parent") or 0),
            "item_count": counts[tag_id] if include_counts else None,
            "subtree_count": total if include_counts else None,
            "children": children,
        }

    roots = sorted(
        (node(tag_id) for tag_id, row in tags.items() if not int(row.get("parent") or 0)),
        key=lambda n: n["title"].casefold(),
    )
    if format == "flat":
        flat = []

        def walk(nodes: list[dict[str, Any]]) -> None:
            for entry in nodes:
                flat.append({k: v for k, v in entry.items() if k != "children"})
                walk(entry["children"])

        walk(roots)
        data: Any = flat
    else:
        data = roots
    return {"ok": True, "data": {"tags": data, "total": len(tags)}}


@mcp.tool()
@_guard_errors
def get_tag(tag: str | int, include_items: bool = False, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    """Read one tag by id or path: ancestors, direct children and counts; optionally its bookmarks."""
    tag_id = client.resolve_tag(tag)
    tags = client.tags()
    paths = client.tag_paths()
    children = sorted(
        (
            {"id": child, "title": row.get("title", ""), "path": paths.get(child, "")}
            for child, row in tags.items()
            if int(row.get("parent") or 0) == tag_id
        ),
        key=lambda c: c["title"].casefold(),
    )
    ancestors = []
    parent = int(tags[tag_id].get("parent") or 0)
    while parent:
        ancestors.append({"id": parent, "title": tags[parent].get("title", ""), "path": paths.get(parent, "")})
        parent = int(tags[parent].get("parent") or 0)
    data: dict[str, Any] = {
        "id": tag_id,
        "title": tags[tag_id].get("title", ""),
        "path": paths.get(tag_id, ""),
        "description": tags[tag_id].get("description", ""),
        "color": tags[tag_id].get("color", "gray"),
        "pinned": bool(tags[tag_id].get("pinned")),
        "ancestors": list(reversed(ancestors)),
        "children": children,
    }
    if include_items:
        subtree = _descendants(tags, tag_id)
        selected = [i for i in client.items() if {int(t) for t in i.get("tags") or []} & subtree]
        data["bookmarks"] = _page([_compact(i, paths) for i in selected], limit, offset)
    return {"ok": True, "data": data}


@mcp.tool()
@_guard_errors
def collection_stats() -> dict[str, Any]:
    """Summarize the collection: totals, items per top-level folder, domains, untagged, duplicates."""
    items = client.items()
    tags = client.tags()
    paths = client.tag_paths()
    top_level: dict[int, str] = {tag_id: row.get("title", "") for tag_id, row in tags.items() if not int(row.get("parent") or 0)}
    folder_counts: Counter[str] = Counter()
    untagged = 0
    descriptions = 0
    domains: Counter[str] = Counter()
    url_groups: dict[str, int] = defaultdict(int)
    for item in items:
        tag_ids = [int(t) for t in item.get("tags") or []]
        if not tag_ids:
            untagged += 1
        for tag_id in tag_ids:
            root = tag_id
            while int(tags.get(root, {}).get("parent") or 0):
                root = int(tags[root]["parent"])
            folder_counts[top_level.get(root, paths.get(root, str(root)))] += 1
        if item.get("description"):
            descriptions += 1
        host = (urlsplit(item.get("url", "")).hostname or "").lower()
        if host:
            domains[host] += 1
        url_groups[normalize_url(item.get("url", ""))] += 1
    duplicates = sum(count - 1 for count in url_groups.values() if count > 1)
    return {
        "ok": True,
        "data": {
            "items": len(items),
            "tags": len(tags),
            "untagged": untagged,
            "without_description": len(items) - descriptions,
            "duplicate_items": duplicates,
            "duplicate_groups": sum(1 for count in url_groups.values() if count > 1),
            "folders": dict(folder_counts.most_common()),
            "top_domains": dict(domains.most_common(15)),
        },
    }


@mcp.tool()
@_guard_errors
def find_duplicates(scope: str | int | None = None, include_title_similarity: bool = False) -> dict[str, Any]:
    """Find bookmark groups sharing a normalized URL, with a suggested keeper (oldest id)."""
    tags = client.tags()
    paths = client.tag_paths()
    items = client.items()
    if scope:
        tag_id = client.resolve_tag(scope)
        subtree = _descendants(tags, tag_id)
        items = [i for i in items if {int(t) for t in i.get("tags") or []} & subtree]

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        groups[normalize_url(item.get("url", ""))].append(item)
    result = []
    for key, rows in groups.items():
        if len(rows) < 2:
            continue
        rows.sort(key=lambda i: int(i["id"]))
        result.append({"key": key, "keeper": _compact(rows[0], paths), "duplicates": [_compact(r, paths) for r in rows[1:]]})

    if include_title_similarity:
        remaining = [i for i in items if all(normalize_url(i.get("url", "")) != g["key"] for g in result)]
        for idx, left in enumerate(remaining):
            for right in remaining[idx + 1 :]:
                ratio = difflib.SequenceMatcher(None, str(left.get("title", "")).casefold(), str(right.get("title", "")).casefold()).ratio()
                if ratio >= 0.92 and str(left.get("title", "")).strip():
                    result.append(
                        {
                            "key": f"title:{ratio:.2f}",
                            "keeper": _compact(left, paths),
                            "duplicates": [_compact(right, paths)],
                        }
                    )
    return {"ok": True, "data": {"groups": result, "total": len(result)}}


@mcp.tool()
@_guard_errors
def fetch_url_metadata(url: str) -> dict[str, Any]:
    """Preview a URL through Faved's SSRF-guarded metadata endpoint without saving it."""
    if not url.startswith(("http://", "https://")):
        raise FavedError("validation", "url must start with http:// or https://")
    return {"ok": True, "data": client.fetch_metadata(url)}


# -------------------------------------------------------------------- write


@mcp.tool()
@_guard_errors
def add_bookmark(
    url: str,
    title: str | None = None,
    description: str | None = None,
    comments: str | None = None,
    tags: list[int | str] | None = None,
    fetch_metadata: bool = True,
    dedupe: str = "error",
    create_missing_tags: bool = True,
) -> dict[str, Any]:
    """Add a bookmark. Dedupe policy: error (default), return_existing or allow."""
    _require_owner()
    if not url.startswith(("http://", "https://")):
        raise FavedError("validation", "url must start with http:// or https://")
    if dedupe not in {"error", "return_existing", "allow"}:
        raise FavedError("validation", "dedupe must be error, return_existing or allow")

    existing = client.find_by_url(url)
    if existing and dedupe == "error":
        raise FavedError("duplicate", "Bookmark already exists", {"id": int(existing["id"]), "title": existing.get("title")})
    if existing and dedupe == "return_existing":
        return {"ok": True, "data": {"id": int(existing["id"]), "created": False, "existing": True}}

    meta: dict[str, Any] = {}
    if fetch_metadata and not (title and description):
        try:
            meta = client.fetch_metadata(url) or {}
        except FavedError:
            meta = {}
    final_title = (title or meta.get("title") or urlsplit(url).hostname or url).strip()
    payload = {
        "title": final_title,
        "url": url,
        "description": description if description is not None else (meta.get("description") or ""),
        "comments": comments or "",
        "image": meta.get("image") or "",
        "tags": client.resolve_tags(tags or [], create_missing=create_missing_tags),
    }
    created = client.create_item(payload)
    new_id = int(created.get("item_id")) if isinstance(created, dict) and created.get("item_id") else None
    return {"ok": True, "data": {"id": new_id, "created": True, "existing": False, "url": url}}


@mcp.tool()
@_guard_errors
def update_bookmark(
    id: int | None = None,
    url: str | None = None,
    new_url: str | None = None,
    title: str | None = None,
    description: str | None = None,
    comments: str | None = None,
    image: str | None = None,
    tags: list[int | str] | None = None,
    refetch_metadata: bool = False,
    create_missing_tags: bool = False,
) -> dict[str, Any]:
    """Update a bookmark; tags replace the existing tag set when provided."""
    _require_owner()
    if id is None and not url:
        raise FavedError("validation", "Provide either id or url")
    current = client.get_item(int(id)) if id is not None else client.find_by_url(url or "")
    if not current:
        raise FavedError("not_found", "Bookmark not found")

    meta: dict[str, Any] = {}
    if refetch_metadata:
        meta = client.fetch_metadata(new_url or current.get("url", "")) or {}
    tag_ids = (
        client.resolve_tags(tags, create_missing=create_missing_tags) if tags is not None else [int(t) for t in current.get("tags") or []]
    )
    payload = {
        "item-id": int(current["id"]),
        "title": title if title is not None else current.get("title", ""),
        "url": new_url if new_url is not None else current.get("url", ""),
        "description": description if description is not None else (meta.get("description") or current.get("description", "")),
        "comments": comments if comments is not None else current.get("comments", ""),
        "image": image if image is not None else (meta.get("image") or current.get("image", "")),
        "tags": tag_ids,
    }
    client.update_item(payload)
    updated = client.get_item(int(current["id"]))
    return {"ok": True, "data": _full(updated, client.tag_paths()) if updated else payload}


@mcp.tool()
@_guard_errors
def delete_bookmarks(ids: list[int], dry_run: bool = True) -> dict[str, Any]:
    """Delete bookmarks by id. Dry run by default; an empty selection is refused."""
    _require_owner()
    if not ids:
        raise FavedError("validation", "ids cannot be empty")
    paths = client.tag_paths()
    items = {int(i["id"]): i for i in client.items()}
    found = [items[i] for i in ids if i in items]
    missing = [i for i in ids if i not in items]
    if not found:
        raise FavedError("not_found", "No matching bookmarks", {"ids": ids})
    if dry_run:
        return {"ok": True, "data": {"dry_run": True, "would_delete": [_compact(i, paths) for i in found], "missing": missing}}
    client.delete_items([int(i["id"]) for i in found])
    return {"ok": True, "data": {"dry_run": False, "deleted": [int(i["id"]) for i in found], "missing": missing}}


@mcp.tool()
@_guard_errors
def tag_bookmarks(
    ids: list[int],
    add: list[int | str] | None = None,
    remove: list[int | str] | None = None,
    replace: list[int | str] | None = None,
    create_missing: bool = False,
) -> dict[str, Any]:
    """Add, remove or replace tags on several bookmarks. Exactly one of add/remove/replace."""
    _require_owner()
    if not ids:
        raise FavedError("validation", "ids cannot be empty")
    if sum(x is not None for x in (add, remove, replace)) != 1:
        raise FavedError("validation", "Provide exactly one of add, remove or replace")
    items = {int(i["id"]): i for i in client.items()}
    unknown = [i for i in ids if i not in items]
    if unknown:
        raise FavedError("not_found", "Unknown bookmark ids", {"ids": unknown})

    if replace is not None:
        target = set(client.resolve_tags(replace, create_missing=create_missing))
        touched = 0
        for item_id in ids:
            current = {int(t) for t in items[item_id].get("tags") or []}
            to_add = sorted(target - current)
            to_remove = sorted(current - target)
            if to_add or to_remove:
                client.set_item_tags([item_id], to_add, to_remove)
                touched += 1
        return {"ok": True, "data": {"updated": touched, "mode": "replace"}}

    if add is not None:
        tag_ids = client.resolve_tags(add, create_missing=create_missing)
        client.set_item_tags(ids, tag_ids, [])
        return {"ok": True, "data": {"updated": len(ids), "mode": "add", "tag_ids": tag_ids}}
    tag_ids = client.resolve_tags(remove or [], create_missing=False)
    client.set_item_tags(ids, [], tag_ids)
    return {"ok": True, "data": {"updated": len(ids), "mode": "remove", "tag_ids": tag_ids}}


@mcp.tool()
@_guard_errors
def create_tag(
    title: str,
    parent: str | int | None = None,
    description: str = "",
    color: str | None = None,
    pinned: bool | None = None,
    create_missing_parents: bool = True,
) -> dict[str, Any]:
    """Create a tag (folder). A title containing slashes creates the hierarchy."""
    _require_owner()
    name = str(title).strip()
    if not name:
        raise FavedError("validation", "title cannot be empty")
    full_path = name
    if parent:
        parent_id = client.resolve_tag(parent, create_missing=create_missing_parents)
        parent_path = client.tag_paths().get(parent_id)
        if not parent_path:
            raise FavedError("not_found", f"Parent '{parent}' cannot be resolved")
        full_path = f"{parent_path}/{name}"
    client.create_tag(full_path, description)
    tag_id = client.resolve_tag(full_path, create_missing=False)
    tag = client.tags()[tag_id]
    if description and not tag.get("description"):
        client.update_tag(tag_id, str(tag.get("title", name)), description, int(tag.get("parent") or 0))
    if color:
        client.set_tag_color(tag_id, color)
    if pinned is not None:
        client.set_tag_pinned(tag_id, bool(pinned))
    tag = client.tags()[tag_id]
    return {"ok": True, "data": {"id": tag_id, "title": tag.get("title"), "path": client.tag_paths().get(tag_id)}}


@mcp.tool()
@_guard_errors
def update_tag(
    tag: str | int,
    title: str | None = None,
    description: str | None = None,
    color: str | None = None,
    pinned: bool | None = None,
    parent: str | int | None = None,
) -> dict[str, Any]:
    """Rename, recolor, pin or move a tag; moving also moves its subtree."""
    _require_owner()
    tag_id = client.resolve_tag(tag)
    current = client.tags()[tag_id]
    new_parent = client.resolve_tag(parent) if parent else int(current.get("parent") or 0)
    client.update_tag(
        tag_id,
        title if title is not None else str(current.get("title", "")),
        description if description is not None else str(current.get("description", "")),
        new_parent,
    )
    if color:
        client.set_tag_color(tag_id, color)
    if pinned is not None:
        client.set_tag_pinned(tag_id, bool(pinned))
    return {"ok": True, "data": {"id": tag_id, "path": client.tag_paths().get(tag_id)}}


@mcp.tool()
@_guard_errors
def delete_tag(tag: str | int, mode: str = "detach", dry_run: bool = True) -> dict[str, Any]:
    """Delete a tag and its subtree. detach keeps bookmarks; delete_items removes them too."""
    _require_owner()
    if mode not in {"detach", "delete_items"}:
        raise FavedError("validation", "mode must be detach or delete_items")
    tag_id = client.resolve_tag(tag)
    tags = client.tags()
    subtree = _descendants(tags, tag_id)
    affected = [int(i["id"]) for i in client.items() if {int(t) for t in i.get("tags") or []} & subtree]
    if dry_run:
        return {
            "ok": True,
            "data": {"dry_run": True, "tags": sorted(subtree), "bookmarks": len(affected), "mode": mode},
        }
    client.delete_tag(tag_id)
    if mode == "delete_items" and affected:
        client.delete_items(affected)
    return {"ok": True, "data": {"dry_run": False, "tags": sorted(subtree), "bookmarks": len(affected), "mode": mode}}


# ---------------------------------------------------------- import / export


@mcp.tool()
@_guard_errors
def import_bookmarks(
    format: str,
    content_base64: str | None = None,
    path: str | None = None,
    source_name: str = "browser",
) -> dict[str, Any]:
    """Import an HTML bookmarks file, a Pocket ZIP or a canonical JSON export."""
    _require_owner()
    if not content_base64 and not path:
        raise FavedError("validation", "Provide content_base64 or path")
    if path and not config.allow_local_paths:
        raise FavedError(
            "validation",
            "Local paths are disabled. Use content_base64, or set FAVED_MCP_ALLOW_LOCAL_PATHS=true.",
        )
    if content_base64:
        raw = base64.b64decode(content_base64)
    else:
        with open(path, "rb") as handle:
            raw = handle.read()
    if format == "html":
        result = client.import_html(raw, source=source_name)
    elif format == "pocket_zip":
        result = client.import_pocket(raw)
    elif format == "json":
        result = _import_json(raw)
    else:
        raise FavedError("validation", "format must be html, pocket_zip or json")
    return {"ok": True, "data": result}


def _import_json(raw: bytes) -> dict[str, Any]:
    import json

    document = json.loads(raw.decode("utf-8"))
    tags = document.get("tags") or []
    created_tags = 0
    for tag in tags:
        try:
            client.resolve_tag(tag.get("path") or tag.get("title", ""), create_missing=True)
            created_tags += 1
        except FavedError:
            continue
    created = 0
    skipped = 0
    for bookmark in document.get("bookmarks") or []:
        try:
            client.create_item(
                {
                    "title": bookmark.get("title") or bookmark.get("url", ""),
                    "url": bookmark.get("url", ""),
                    "description": bookmark.get("description") or "",
                    "comments": bookmark.get("comments") or "",
                    "image": bookmark.get("image") or "",
                    "tags": client.resolve_tags(bookmark.get("tags") or [], create_missing=True),
                }
            )
            created += 1
        except FavedError:
            skipped += 1
    return {"imported": created, "skipped": skipped, "tags": created_tags}


@mcp.tool()
@_guard_errors
def export_bookmarks(format: str = "json", scope: str | int | None = None, include_metadata: bool = True) -> dict[str, Any]:
    """Export the collection as canonical JSON, CSV or Markdown grouped by folder."""
    items = client.items()
    tags = client.tags()
    paths = client.tag_paths()
    if scope:
        tag_id = client.resolve_tag(scope)
        subtree = _descendants(tags, tag_id)
        items = [i for i in items if {int(t) for t in i.get("tags") or []} & subtree]

    if format == "json":
        document = {
            "version": 1,
            "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "tags": [{"path": paths[t], "title": tags[t].get("title"), "description": tags[t].get("description", ""), "color": tags[t].get("color", "gray"), "pinned": bool(tags[t].get("pinned"))} for t in sorted(tags, key=lambda t: paths.get(t, ""))],
            "bookmarks": [
                {
                    "title": i.get("title", ""),
                    "url": i.get("url", ""),
                    "description": i.get("description", "") if include_metadata else "",
                    "comments": i.get("comments", "") if include_metadata else "",
                    "image": i.get("image", "") if include_metadata else "",
                    "created_at": i.get("created_at"),
                    "tags": [paths.get(int(t), str(t)) for t in i.get("tags") or []],
                }
                for i in items
            ],
        }
        return {"ok": True, "data": {"format": "json", "content": json_dumps(document), "count": len(items)}}

    if format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["id", "title", "url", "description", "comments", "image", "created_at", "tags"])
        for item in items:
            writer.writerow(
                [
                    item["id"],
                    item.get("title", ""),
                    item.get("url", ""),
                    item.get("description", "") if include_metadata else "",
                    item.get("comments", "") if include_metadata else "",
                    item.get("image", "") if include_metadata else "",
                    item.get("created_at"),
                    " ; ".join(paths.get(int(t), str(t)) for t in item.get("tags") or []),
                ]
            )
        return {"ok": True, "data": {"format": "csv", "content": buffer.getvalue(), "count": len(items)}}

    if format == "markdown":
        by_folder: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in items:
            root = "Unsorted"
            for tag_id in item.get("tags") or []:
                path = paths.get(int(tag_id), "")
                if path:
                    root = path.split("/")[0]
                    break
            by_folder[root].append(item)
        lines = ["# Faved export", ""]
        for folder in sorted(by_folder):
            lines.append(f"## {folder}")
            lines.append("")
            for item in sorted(by_folder[folder], key=lambda i: str(i.get("title", "")).casefold()):
                lines.append(f"- [{item.get('title', item.get('url', ''))}]({item.get('url', '')})")
                if include_metadata and item.get("description"):
                    lines.append(f"  {item['description']}")
            lines.append("")
        return {"ok": True, "data": {"format": "markdown", "content": "\n".join(lines), "count": len(items)}}

    raise FavedError("validation", "format must be json, csv or markdown")


def json_dumps(document: dict[str, Any]) -> str:
    import json

    return json.dumps(document, ensure_ascii=False, indent=2)