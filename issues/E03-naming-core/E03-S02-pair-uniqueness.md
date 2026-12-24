# E03-S02 Pair uniqueness invariant

- **Epic:** E03 Naming core
- **Status:** Ready
- **Depends on:** E03-S01, E02-S01
- **Decisions:** D-002, D-008, D-027, D-066
- **Flows:** FLOWS.md 4.1, 4.2

## Goal

No two live files in a vault can ever share a `(name, alter)` pair, including
when requests race.

## Scope and detail

- Add the file identity portion of `files`: `id`, `vault_id`, `folder_id`,
  display `name` and `alter`, `name_key`, `alter_key`, nullable `deleted_at`,
  and `created_at`.
- Add foreign keys to the existing vault and folder tables. File bytes, content
  type, size, and blob identifiers belong to E05-S01/S02.
- Add a PostgreSQL partial unique index on
  `(vault_id, name_key, alter_key) WHERE deleted_at IS NULL`.
- Add repository/application ports for lookup and insert. The repository does a
  friendly pre-check, but maps the named unique-index violation to `pair_taken`
  as the authoritative race outcome.
- Conflict details include the other file id and folder location within the
  current vault.

## Acceptance criteria

- **AC1:** Two simultaneous creates of one live pair commit exactly one row; the
  other returns `pair_taken`.
- **AC2:** Same name/different alter and different name/same alter succeed.
- **AC3:** A deleted/bin row does not block reuse, and identical pairs in two
  vaults do not conflict.
- **AC4:** The repository exposes a friendly pre-check but never relies on it
  instead of the database constraint.

## Data and repository contract

Use UUIDs, text display and key columns, and timezone-aware timestamps.
Only deleted_at is nullable. Verify folder ownership on insert and scope every
ancestor query by vault. Compute keys from S01 values. Lookup returns a live
conflict or none. Insert returns the new identity or raises pair_taken for a
live conflict. Include file_id, name, alter and folder_path (for example
`Home/Reports`) in conflict details. Preserve unrelated database failures.
The caller owns the transaction. No HTTP or UI change.

## Tests

- AC1 — Synchronize two PostgreSQL transactions after both pre-checks.
  Assert one commit, one pair_taken, matching winner details and one live row.
- AC2 — Exercise both allowed combinations including case-only differences and a matching pair across folders.
- AC3 — Reuse after deletion, isolate identical pairs in two vaults, refuse a
  foreign folder and verify a nested path never crosses vaults.
- AC4 — Check preflight details, bypass the pre-check in a constraint test,
  propagate unrelated failures and verify migration round trip, metadata,
  foreign keys and the live-only index.

## Verification

Use api proof in `.verification/e03-s02/`. Map AC1–AC4 to PostgreSQL tests in
proof.md and pass the Factory audit. Browser smoke evidence covers regression
only because there is no file route yet.

## Assumptions

- **Verified:** E06-S01 defines deleted rows as excluded from listings and pair
  uniqueness, so `deleted_at IS NULL` is the shared lifecycle rule.
- **Verified:** E05 extends this identity row rather than creating a second file
  table.

## Non-goals

No upload endpoint, blob storage, folder operations, deletion command, or UI.
