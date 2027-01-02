# E05 implementation plan

## Starting point

D-068 and D-069 are accepted. Use PostgreSQL behind BlobStore for now. Future S3 writes require reconciliation outside the database transaction.

Start from the integrated Explorer in PR #34. Check the current migration head and use E04’s vault lock.
Reuse FileRow content_type, size_bytes and modified_at. Preserve existing
identities with unknown sizes. Never synthesize empty files for them.

## Delivery order

Use the [app roadmap](../ROADMAP.md) for PR order and required user journeys. The first PR combines storage, limits and the upload screen. Keep the migration, application, interface and verification in separate commits. Deliver single download next, before the multi-file queue.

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
