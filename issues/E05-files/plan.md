# E05 implementation plan

## Starting point

Main at `dc6a824` has the E03 live-pair constraint and availability route.
Wait for [E04-S04](../E04-folders/E04-S04-folder-listing-api.md) before
starting the stack. Check the actual Alembic head and the vault lock in
`backend/src/twin/adapters/persistence/repositories.py` after it lands.
Reuse FileRow content_type, size_bytes and modified_at. Preserve existing
identities with unknown sizes. Never synthesize empty files for them.

## Delivery order

Each row is one future PR based on the row above. Story IDs remain stable.
The [epic](EPIC.md) lists minimum prerequisites separately.

| Step | Story | Change and review gate |
|---|---|---|
| 1 | S01 | Add the blob port and persistence migration. Rehearse on populated E04 data and test rollback. |
| 2 | S09 | Add settings, usage and the locked quota check. Race two fixture writers before enabling uploads. |
| 3 | S02 | Bind multipart writes to both ports. Verify rollback and listing visibility together. |
| 4 | S03 | Exercise the typed upload queue with controlled completions and a real conflict. |
| 5 | S04 | Prove byte identity and cleanup on disconnect before reusing the reader. |
| 6 | S05 | Edit the pair and verify E03 lookup and E04 sorting. |
| 7 | S06 | Relocate selections under the folder write lock. |
| 8 | S07 | Reuse quota checks and the reader for independent copies. |
| 9 | S08 | Stream an archive and verify entry names and bytes with an independent reader. |

## Integration proof

Give vault A exactly 12 bytes of quota. Upload two four-byte files named
`notes.txt` with Alters `Red` and `Blue` and different payloads. Move Red
to Archive. Check its new path by pair. Rename Blue to Red and expect
409 with Archive's path. Download both as a ZIP and compare each payload.
Copy Blue as Green. Usage is now 12. Another one-byte upload must fail
without reserving its pair. Repeat reads and moves from vault B with A's
IDs and check for identical responses to missing IDs. Simulate binning
Green in a fixture. Its pair becomes available while usage stays 12.
Remove its row and blob together and expect 8. E06 owns the actual bin routes.

## Release checks

Run the backend migration, persistence, API and architecture suites serially
against an isolated test database. For HTTP changes run `npm run api:types`
in frontend and commit OpenAPI and TypeScript output. Run typecheck, Vitest,
browser proof and CI per D-049. Split commits by layer and map tests to ACs.
After real uploads exist, repair schema problems with a forward migration.
A downgrade that drops chunks would destroy user data.
