# E04-S01 Folder model and rules

- **Epic:** E04 Folders
- **Status:** Ready
- **Depends on:** E02-S01, E03-S01
- **Decisions:** D-007, D-009, D-024, D-026, D-032, D-035
- **Flows:** FLOWS.md 6.1, 6.2

## Goal

A vault owner can organize folders under Home without losing an existing
path, confusing two siblings or linking to another vault.

## Model and migration

Extend the existing `Folder`, `FolderRow` and `folders` table after Alembic
0004. Keep all IDs, display names, creation dates, file references and the
unique root index. Only the root has a null parent. Update the vault creation
path for both email and Google accounts in the same change.

- Add required text `name_key`, required timezone-aware `modified_at` and
  nullable `deleted_at`. Backfill the key with E03-S01 semantics and the
  modified time from `created_at`. Existing rows start live.
- Use `FolderName.value` for display and `.key` for comparisons. For example,
  `Straße` and `STRASSE` collide. Preserve accepted leading spaces in display.
  Reject trailing whitespace. Never apply file extension rules to folders.
- Reference `folders(vault_id, id)` from `(vault_id, parent_id)` using the
  existing unique target. Reject direct self-links and a deleted root.
  Check existing chains for foreign parents, missing roots and cycles.
  Fail the migration atomically on invalid data or equivalent live siblings.
  Report offending IDs for repair without silently renaming or merging rows.
- Create `uq_folders_live_sibling` on `(vault_id, parent_id, name_key)`
  where `deleted_at IS NULL AND parent_id IS NOT NULL`. Translate only that
  constraint's unique violation to `folder_name_taken` after rollback.

## Application boundary

Expose a folder repository through the unit of work. Look up live rows by
current vault and ID. For tree writes lock the vault row before reading
mutable state and hold it through commit. Provide a guarded parent change
that checks the destination's ancestor chain within that lock. Refuse a
cycle or a chain that fails to reach this vault's root. Root creation stays
in account provisioning. Guard rename, reparent and bin operations on root.

## Acceptance criteria

- **AC1** Empty and populated upgrades preserve one live Home per vault,
  including file links. New accounts still provision a usable root.
- **AC2** Equivalent live siblings conflict. Different parents, other vaults,
  deleted siblings and files with the same display name allow reuse.
- **AC3** Two independent transactions inserting equivalent siblings produce
  one committed folder and one mapped conflict. The losing session recovers.
- **AC4** Root mutations, foreign parents, self-links and deep cycles fail
  without changing the tree. Home remains a valid destination.

## Verification

- AC1 — Run PostgreSQL upgrades from 0004 with nested folders and files,
  exercise downgrade and re-upgrade, and test failure on a conflicting
  fixture. Run signup, Google provisioning and pair-path regressions.
- AC2–AC3 — Exercise case folding, composed/decomposed accents and reuse
  against PostgreSQL. Race two sessions and verify unrelated integrity
  errors retain their original cause.
- AC4 — Unit-test root and ancestry guards. Test composite FK and check
  constraints directly and verify repository rollback on a bad chain.

Record migration results and AC1–AC4 evidence in
`.verification/e04-s01/proof.md`. No HTTP routes, bin workflow or UI here.

## Existing consumers

Keep `VaultRepository.get_folder` consistent with the live lookup so E03 file
creation refuses a deleted destination. Cover that regression under AC2.
Reuse the existing `FolderNotFound` domain error across both repositories.

Run the Factory API audit and include the existing account provisioning flow as browser regression evidence.
