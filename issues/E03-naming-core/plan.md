# Plan: E03 Naming core

## Problem

Files need one consistent definition of a valid Name and Alter, and one race-safe
definition of whether their pair is available. The three stories specify the file identity,
error contract and how availability differs from an authoritative create.

The outcome is that every later file path can reuse the same value objects and
repository invariant. A live file pair is unique within one vault, the folder is
not part of the key, and a pair in the recycle bin does not block reuse.

## Acceptance criteria

- **AC1:** Valid file/folder names and alters produce comparison keys using
  case-sensitive NFC for file pairs and case-folded NFC for folders. Trailing Alter spaces are trimmed. All other boundary spaces on file pairs fail. Reject uppercase file extensions. Invalid values produce stable errors.
- **AC2:** The file schema stores display values and keys and has a partial
  unique index on `(vault_id, name_key, alter_key)` for live rows only.
- **AC3:** Two concurrent creates of the same live pair yield exactly one row;
  the loser returns `pair_taken`.
- **AC4:** Same name/different alter, different name/same alter, different
  vaults, and reuse after deletion all work.
- **AC5:** An authenticated single/batch availability endpoint is vault-scoped,
  returns conflict location, and never creates or reserves a file.
- **AC6:** A batch containing a duplicate normalized pair marks both rows.
- **AC7:** OpenAPI and generated frontend types describe the contract and are
  current.

## Non-goals

Uploading bytes, blob storage, quotas, downloads, folder CRUD, reservations,
search, jump-by-pair, and frontend availability UI.

## Approach

Use framework-free domain value objects, application repository ports, and a
PostgreSQL partial unique index. Availability is advisory and shares the lookup
logic with future creates; the database constraint remains authoritative.

Database-only comparison was rejected because Unicode behavior would vary by
database configuration. Application-only checks were rejected because races can
pass both checks. A reservation token was rejected because it adds state and
expiry without being required by the product.

## Steps

1. Implement `FileName`, `Alter`, and `FolderName` plus stable errors in
   `backend/src/twin/domain/`; add focused unit tests. Verify AC1.
2. Add the identity portion of `files` and the hand-written Alembic migration in
   `backend/src/twin/adapters/persistence/` and `backend/alembic/`; test the
   partial index. Verify AC2 and AC4.
3. Add repository/application ports and map the named PostgreSQL unique
   violation to `pair_taken`; test all combinations and a two-transaction race.
   Verify AC3 and AC4.
4. Add `POST /api/files/pair-availability`, schemas, auth/vault scoping, batch
   duplicate detection, errors, and bootstrap wiring; test API behavior. Verify
   AC5 and AC6.
5. Regenerate OpenAPI/TypeScript artifacts and run complete backend/frontend
   checks. Verify AC7.

## Test plan

- AC1 → domain unit tests for boundaries, case, NFC, whitespace, controls, and
  forbidden characters.
- AC2 → PostgreSQL migration tests for columns, foreign keys, and the partial
  unique index.
- AC3 → two-transaction integration test and mapped domain error test.
- AC4 → repository tests for allowed combinations, vault isolation, and bin
  reuse.
- AC5 → API tests for auth, scope, conflict metadata, and no mutation.
- AC6 → API tests for duplicate, mixed, empty, and maximum-size batches.
- AC7 → OpenAPI export, generated-file diff, lint, type, and test checks.

## Risks and rollback

Unicode/key mismatches could make availability disagree with create; centralize
key construction and test equivalent forms together. A migration/index mistake
could permit duplicates; block merge on the migration and race tests. Revert the
PR before consumers depend on it; afterward use a forward migration.

## Assumptions

- **Verified:** D-002, D-005, D-006, D-008, D-027, D-032, and D-037 define the
  pair, comparison, extension, bin, schema, and API principles.
- **Verified:** `get_current_vault` is the existing vault boundary.
- **Proposed:** availability uses `POST /api/files/pair-availability` with 1–100
  pairs, preserving input order.
- **Proposed:** conflict details include id, display name, alter, and folder path
  only within the caller's vault.

## New dependencies

None.
