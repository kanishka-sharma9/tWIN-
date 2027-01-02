# Delivery checks

Run from the repository root with Python 3.11 or later. These checks use Git and the Python standard library. They make no model or network calls.

## Finish a story

List all stories delivered by one Factory task in its graph entry. For example, the first file upload includes storage and quota.

```json
{"id":"e05-s02","stories":["E05-S01","E05-S09","E05-S02"],"proof":"ui","proof_dir":"e05-s02"}
```

In a worker, run `python3 scripts/delivery.py complete --factory "$FACTORY_TASK_DIR"` to read the full group from the graph. For a manual change, supply the IDs directly. Update the branch before recording the final proof.

```sh
python3 scripts/delivery.py complete E05-S01 E05-S09 E05-S02
python3 scripts/delivery.py check
python3 scripts/delivery.py title 'feat(files): upload a file with an Alter'
```

Review and commit the changes to [the implementation register](../issues/implemented.txt), the story files, their epic tables and the [index](../issues/README.md) alongside the implementation. Completion on the branch is provisional until the checks in D-049 pass. For partial work, change the story to In progress and run `python3 scripts/delivery.py sync` to refresh summaries. Backlog entries do not block a finished epic. A wholly deferred epic remains Backlog.

The Factory audit runs `backend/tests/unit/test_factory_delivery.py` through pytest. It checks the task's graph IDs using `FACTORY_TASK_DIR`, including IDs in the task name, title and branch. Use `"stories":[]` for a maintenance task without a story ID. To reproduce the gate directly, run `python3 scripts/delivery.py check --factory "$FACTORY_TASK_DIR"` in the task worktree.

## Open a PR

Use a Conventional Commit title such as `feat(files): upload a file`, `fix: preserve the folder path` or `refactor(api)!: replace the cursor format`. Scope and breaking-change marker are optional. Allowed types are build, chore, ci, docs, feat, fix, perf, refactor, revert, style and test. The title check runs again when the title is edited.

Add one line to the PR body with **every** completed ID.

```text
Implements: E05-S01, E05-S09, E05-S02
```

The story check also collects IDs from implementation branches, PR titles, commit subjects and Implements trailers. Use full IDs for grouped work. A feature PR requires an ID. For changes under backend/src, backend/alembic or frontend/src outside the story plan, use a non-feature title and a line such as `Maintenance: repair a regression in the existing login screen`. Planning-only PRs can use `docs(plan): prepare E05`. IDs in explanatory prose do not declare completion.

The check compares recorded IDs with the base branch to prevent silently removing prior completions. On a direct push to main it checks the register, summaries and IDs in implementation commits. The checker cannot infer undeclared functionality from arbitrary code or judge whether acceptance criteria were met. Keep the implementation evidence in the PR.

GitHub reports **Conventional PR title** and **Implemented stories are Done** separately. Select both as required checks in the branch ruleset to enforce merge blocking. The story check also runs on pushes to main and manual dispatch.

## Baseline

The 23 completed stories cover E01–E04. E01-S08 shipped in the initial commit `feb8ad4`. The other 22 have matching merged branches. E02-S05 stays deferred under D-031. PR #34 started several E08 screens. Their story notes list the remaining work.
