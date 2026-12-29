# E06 Recycle bin

- **Status:** Draft
- **Depends on:** E04, E05

## Delivery

Follow the [app roadmap](../ROADMAP.md). Every user-facing change includes the signed-in screen, typed client and real service in the same PR. Start the frontend and backend from the same revision against a migrated database. Exercise the feature from the site at 1280 and 390 px, including a refusal and recovery. Reload to verify persisted changes, or inspect the downloaded bytes for exports. Record both journeys, inspect the recordings for readable results and link them in the PR. Disclose any seeded records. Swagger, mocks and isolated harnesses can supplement the evidence. They cannot establish that the site works.

## Outcome

Deleting is safe: items go to a bin, free their pair, and can come back.

## Stories

| ID | Story | Depends on | Status |
|---|---|---|---|
| [E06-S01](E06-S01-delete-to-bin.md) | Delete to the bin | E05-S02, E04-S01 | Draft |
| [E06-S02](E06-S02-list-bin.md) | List the bin | E06-S01 | Draft |
| [E06-S03](E06-S03-restore.md) | Restore from the bin | E06-S02, E03-S02 | Draft |
| [E06-S04](E06-S04-permanent-delete.md) | Permanent delete and empty bin | E06-S02, E05-S09 | Draft |
