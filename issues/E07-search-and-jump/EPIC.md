# E07 Search and jump

- **Status:** Draft
- **Depends on:** E05

## Delivery

Follow the [app roadmap](../ROADMAP.md). Every user-facing change includes the signed-in screen, typed client and real service in the same PR. Start the frontend and backend from the same revision against a migrated database. Exercise the feature from the site at 1280 and 390 px, including a refusal and recovery. Reload to verify persisted changes, or inspect the downloaded bytes for exports. Record both journeys, inspect the recordings for readable results and link them in the PR. Disclose any seeded records. Swagger, mocks and isolated harnesses can supplement the evidence. They cannot establish that the site works.

## Outcome

Any file can be found by either name, or opened directly by its pair.

## Stories

| ID | Story | Depends on | Status |
|---|---|---|---|
| [E07-S01](E07-S01-search.md) | Search names and alters | E05-S02, E04-S04 | Draft |
| [E07-S02](E07-S02-jump-by-pair.md) | Jump by pair | E03-S02 | Draft |
