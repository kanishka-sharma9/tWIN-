# E04 implementation plan

## Starting point

Migration 0002 already gives each new vault a Home row. Migration 0004
links file identities to folders by vault and ID. Preserve those references.
The main risk is a tree that looks valid to each writer separately but
contains a cycle after two moves commit.

## Delivery order

1. [S01](E04-S01-folder-model.md) extends the table and repository. First
   rehearse the migration on a populated vault. Run the account and file
   suites before exposing folder writes.
2. [S02](E04-S02-create-rename-folder.md) exposes Home discovery, create and
   rename. Document the common response in OpenAPI. Test readback through
   the repository so this story can ship before browsing.
3. [S03](E04-S03-move-folder.md) reuses the write transaction for move and
   optional rename. Verify paths with the existing pair availability API.
4. [S04](E04-S04-folder-listing-api.md) adds read projections and file
   metadata. It can start after S02. Use seeded paths until S03 lands,
   then run the complete journey below.

## Integration proof

Create Home/Work/Reports and Home/Archive/reports. Seed two files with one
Name and different Alters under Reports. Attempt to move Reports to Archive.
Expect a clash, verify the old breadcrumb, then retry as Annual. Open Annual
by its original ID. Check Home/Archive/Annual in both the listing and the
pair lookup. Page by Alter in both directions. A second account must see
none of these IDs or names. Attempt to move Archive into Annual and confirm
the path survives the refusal.

## Risks and recovery

- Serialize tree mutations within one vault. Independent vaults can proceed
  concurrently. Test opposite moves with two connections and a bounded
  timeout. Keep reads outside the write lock.
- If the backfill detects bad data, roll back and report the rows for
  explicit repair. Rehearse downgrade on fixtures only. Once uploads depend
  on populated metadata, preserve it with a forward migration.
- E05 must reuse the listing metadata columns and advance file modification
  time on edits. E06 must mark the whole deleted subtree so direct ID reads
  cannot reach binned descendants. The Explorer includes navigation, editing, loading, empty and error states. E08 adds drag gestures.

## Completion

Apply D-049 to every story. Record AC evidence in the story's proof file,
run the Factory audit and pass CI. No new runtime dependencies are expected.
