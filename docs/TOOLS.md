# Tool contract

Every tool returns a JSON object. Success: `{ "ok": true, "data": ... }`. Failure: `{ "ok": false, "code": "...", "message": "...", "details": ... }`. List tools return `{ "ok": true, "data": { "items": [...], "total": N, "limit": L, "offset": O, "has_more": bool } }`.

Tags accept either an id (`12`) or a path (`"Tech/Python"`). Paths are case-insensitive; `create_missing` materializes intermediate folders.

## Read tools

### `faved_status`
No input. Returns app version, authenticated username and role, `write_enabled`, item/tag counts, upstream latency.

### `list_bookmarks`
Input: `tag` (id/path, includes descendants by default), `include_descendants` (bool, default true), `domain` (string), `query` (string, case-insensitive), `created_after` / `created_before` (ISO date), `has_image` (bool), `untagged` (bool), `sort` (`created_desc` | `created_asc` | `updated_desc` | `title_asc`), `limit` (1-200, default 50), `offset` (default 0).
Returns compact bookmarks: `id`, `title`, `url`, `description`, `created_at`, `tag_ids`, `tag_paths`.

### `get_bookmark`
Input: `id` (int) or `url` (string). Returns the full bookmark including `comments`, `image`, `updated_at`, `tag_ids`, `tag_paths`.

### `search_bookmarks`
Input: `query` (required), plus the `list_bookmarks` filters. Searches title, description, comments and URL; ranks title matches first, then description, then URL. Returns the same shape as `list_bookmarks`.

### `list_tags`
Input: `format` (`tree` | `flat`, default `tree`), `include_counts` (bool, default true). Returns tags with `id`, `title`, `path`, `description`, `color`, `parent_id`, `pinned`, `item_count`, `children`.

### `get_tag`
Input: `tag` (id/path), `include_items` (bool, default false), `limit`, `offset`. Returns the tag, its ancestors, direct children and counts; optionally its direct bookmarks.

### `collection_stats`
No input. Returns total items/tags/users, items per top-level folder, top domains, untagged count, items without description, duplicate groups count.

### `find_duplicates`
Input: `scope` (`all` | tag id/path), `include_title_similarity` (bool, default false). Returns groups of bookmarks sharing a normalized URL (and optionally a near-identical title), with a suggested keeper (oldest id).

### `fetch_url_metadata`
Input: `url`. Calls Faved's preview endpoint and returns `title`, `description`, `image`, `final_url`. Does not save anything.

## Write tools (require `FAVED_MCP_ENABLE_WRITE=true` and an owner account)

### `add_bookmark`
Input: `url` (required), `title`, `description`, `comments`, `tags` (array), `fetch_metadata` (bool, default true when title is missing), `dedupe` (`error` | `return_existing` | `allow`, default `error`).
Returns `{ id, created: bool, existing: bool }`.

### `update_bookmark`
Input: `id` (required), and any of `title`, `description`, `comments`, `url`, `image`, `tags` (replaces the tag set when provided), `refetch_metadata` (bool). Returns the updated bookmark.

### `delete_bookmarks`
Input: `ids` (array, required), `dry_run` (bool, default true). Dry run returns what would be deleted; a real run returns deleted ids and counts. Refuses an empty selection.

### `tag_bookmarks`
Input: `ids` (array, required), `add` (array of tags), `remove` (array of tags), `replace` (array of tags). At most one of `add`/`remove`/`replace` is accepted per call. `replace` removes all current tags and sets exactly the given tags; `add` preserves the current set; `remove` removes only the listed tags. `create_missing` (bool, default false) applies to `add`/`replace`.

### `create_tag`
Input: `title` (required), `parent` (id/path, default root), `description`, `color` (default `gray`), `pinned` (bool), `create_missing_parents` (bool, default true). Returns the created tag with its path.

### `update_tag`
Input: `tag` (id/path, required), and any of `title`, `description`, `color`, `pinned`, `parent` (move the subtree). Returns the updated tag.

### `delete_tag`
Input: `tag` (id/path, required), `mode` (`detach` | `delete_items`, default `detach`), `dry_run` (bool, default true). Detach keeps bookmarks and removes the tag link; `delete_items` removes the tag subtree's bookmarks as well. Returns counts by mode.

## Import / export

### `import_bookmarks`
Input: `format` (`html` | `pocket_zip` | `json`), `content_base64` or `path` (a server-side path, only when `FAVED_MCP_ALLOW_LOCAL_PATHS=true`), `source_name` (`browser` | `Raindrop.io`, HTML only). Returns imported/skipped counts and the created flag.

### `export_bookmarks`
Input: `format` (`json` | `csv` | `markdown`), `scope` (`all` or tag id/path), `include_metadata` (bool). JSON is the canonical round-trippable document (`version`, `exported_at`, `tags`, `bookmarks`); CSV has one row per bookmark with a `tags` column; Markdown groups by top-level folder.
