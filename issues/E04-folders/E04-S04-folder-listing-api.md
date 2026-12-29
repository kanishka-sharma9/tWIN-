# E04-S04 Folder tree and listing API

- **Epic:** E04 Folders
- **Status:** Ready
- **Depends on:** E04-S02, E03-S02
- **Decisions:** D-003, D-009, D-011, D-028, D-034, D-037, D-067
- **Flows:** FLOWS.md 3.1, 3.2, 10

## Goal

A user can expand one branch, reopen a folder by ID and scroll a sorted
list of its immediate contents with a clickable path back to Home.

## API contract

Start at S02's `GET /api/folders/root`. Apply the [shared API contract](EPIC.md#shared-api-contract)
to both reads. Each response includes `items` and nullable `next_cursor`.

- `GET /api/folders/{folder_id}/children` returns direct live folders only,
  ordered by folder key then ID ascending. Each item has `id`, `name` and
  `has_children` indicating at least one live child folder.
- `GET /api/folders/{folder_id}/contents` returns one combined page of direct
  live folders and files. Include ordered `breadcrumbs` from Home through
  the requested folder on every page. Example for Home follows.

```json
{
  "breadcrumbs": [{"id":"f1826628-fdcb-4215-93cf-508bb2ccdd8d","name":"Home"}],
  "items": [
    {"kind":"folder","id":"75296414-5458-40c6-bfd1-0ee5ff70c258","name":"Reports","alter":null,"type":"Folder","size_bytes":null,"modified_at":"2026-12-24T10:00:00Z","has_thumbnail":false},
    {"kind":"file","id":"c95b55b4-c8ee-4276-9c3a-b651c1f6f731","name":"a.pdf","alter":"Tax","type":null,"size_bytes":null,"modified_at":"2026-12-24T10:01:00Z","has_thumbnail":false}
  ],
  "next_cursor": null
}
```

Both routes accept an optional opaque string `cursor` and integer `limit`
(default 50, range 1–200). Omit the cursor for the first page. Fetch one
extra row to detect continuation. When more remain, issue `next_cursor`
from the last returned row, otherwise return null.

Bind the cursor to the current vault, folder, route, sort and direction.
Use a versioned, integrity-protected token. Validate the requested folder
independently on every request. Reject malformed, tampered or mismatched
cursors with 422 `validation_error` on `cursor`. Never use a token as
authorization. Restart after a sort change or a local edit.

Contents accepts `sort=name|alter|type|size|modified` and `direction=asc|desc`,
defaulting to name ascending. Sort in SQL before paging. Always group folders
first, then apply direction within each group, nulls last in both directions.
Use stored name and Alter keys with deterministic C collation, MIME type
for files, numeric bytes and UTC instants. Break ties by name key then ID
ascending. A folder's Alter and size are always null.

Seek strictly after the full ordering tuple, including folder/file rank,
null rank, directed sort value, name key and ID. For children use key and ID.
Store the values needed to resume even if the last row is deleted. Pages
reflect current data. An item whose own sort value changes can move across
the cursor, so a fresh traversal is needed for a consistent new order.

E03 files have creation time only. Add nullable content type and nonnegative
byte size plus modified time backfilled from creation in a migration after
S01. E05 upload will populate metadata. Unknown size differs from zero.
Return false for thumbnail availability until E08-S03 records a thumbnail.
Never fetch bytes or generate thumbnails while browsing.

## Acceptance criteria

- **AC1** Expanding a branch excludes files, grandchildren and deleted rows.
  An empty folder returns empty items, null continuation and its full path
  on the contents route.
- **AC2** Both reads isolate vaults at every query, including child flags
  and breadcrumbs. A moved or renamed folder opens by the same ID with its
  current path. Deleted files and folders never appear.
- **AC3** All five sorts work in both directions with folders first across
  page boundaries. On an unchanged dataset every item occurs exactly once.
- **AC4** Missing credentials return 401. Foreign, absent and deleted IDs
  return identical 404s. Bad IDs, sorts, directions or page bounds return 422.
- **AC5** With 5,000 files, a default request returns at most 50 items.
  Database statement count stays constant as siblings grow at fixed depth.
  No per-item queries, unbounded application-side sorting or blob reads.

## Verification

- AC1–AC2 — Exercise mixed branches, a file-only child, two accounts, a
  root-only vault, a relocated subtree and a deleted sibling. Verify every
  breadcrumb ID and label against storage.
- AC3 — Parameterize column and direction. Seed repeated names, distinct
  Alters including case variants, tied times, unknown and zero sizes. Compare
  concatenated pages to expected order at limits 1, 50 and 200. Include an
  exact multiple of the limit, a folder/file boundary and ties across pages.
  Delete the last returned row and insert an earlier sibling between requests.
  Verify the remaining unchanged rows appear once, including null sort values.
- AC4 — Check both endpoints and error fields, including limits 0 and 201,
  tampered cursors and replay across routes, folders, vaults and sorts.
- AC5 — Compare SQL traces for 50 and 5,000 rows. Record first and deep page
  query plans and timings. Test migration from populated E03 files and run
  the pair uniqueness suite.

Regenerate OpenAPI and TypeScript. Demonstrate expansion, reversed Alter
order and page navigation in the app. Map AC1–AC5 in
`.verification/e04-s04/proof.md`. Use the signed-in Explorer for the folder journey.

Run the Factory audit and capture signed-in Explorer screenshots and video in Chromium at desktop (1280 px) and phone (390 px) in the same directory as proof.md.
