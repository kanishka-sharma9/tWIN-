# Deliver features through the app

Follow [the roadmap](issues/ROADMAP.md) and D-049. For every user-facing backend change, implement the corresponding controls and states in the signed-in site in the same PR. Group internal prerequisites with their first usable feature. Include the E08 work in the feature brief.

For Factory runs, use UI proof. Start the frontend against the changed API and migrated database. Drive the site at 1280 and 390 px through success, refusal and recovery. Check the persisted result or downloaded bytes. Inspect both videos and link them in the PR. Identify fixtures. API documentation, generated clients and test harnesses are supporting evidence only.

## Factory completion and PR titles

Follow [the deterministic delivery checks](docs/delivery.md). Put every fully implemented story ID in the graph task's `stories` array and in an `Implements:` line in the PR body. Include grouped prerequisites. Use an empty array only for work outside the story plan. Before the final proof and audit, run `python3 scripts/delivery.py complete --factory "$FACTORY_TASK_DIR"` in the worker worktree and commit the generated changes under issues/. Run `python3 scripts/delivery.py check`. A private Factory status never substitutes for tracked completion.

Validate every PR title, including plan PRs, with `python3 scripts/delivery.py title "feat(files): upload a file"` using the actual title. Put story IDs after the prefix or in the body.
