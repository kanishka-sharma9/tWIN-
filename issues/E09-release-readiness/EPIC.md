# E09 Release readiness (local v1)

- **Status:** Draft
- **Depends on:** E01 to E08

## Delivery

Follow the [app roadmap](../ROADMAP.md). Every user-facing change includes the signed-in screen, typed client and real service in the same PR. Start the frontend and backend from the same revision against a migrated database. Exercise the feature from the site at 1280 and 390 px, including a refusal and recovery. Reload to verify persisted changes, or inspect the downloaded bytes for exports. Record both journeys, inspect the recordings for readable results and link them in the PR. Disclose any seeded records. Swagger, mocks and isolated harnesses can supplement the evidence. They cannot establish that the site works.

## Outcome

v1 demonstrably works end to end on a developer machine, and someone new can run it.

## Stories

| ID | Story | Depends on | Status |
|---|---|---|---|
| [E09-S01](E09-S01-e2e-tests.md) | End-to-end browser tests | E08 | Draft |
| [E09-S02](E09-S02-run-guide.md) | README and run guide | E01-S07 | Draft |
| [E09-S03](E09-S03-v1-acceptance.md) | v1 acceptance pass | E09-S01, E09-S02 | Draft |
