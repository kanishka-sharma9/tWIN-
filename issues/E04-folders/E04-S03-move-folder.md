# E04-S03 Move folders

- **Epic:** E04 Folders
- **Status:** Ready
- **Depends on:** E04-S01, E03-S03, E04-S02
- **Decisions:** D-002, D-007, D-009, D-032, D-037, D-039
- **Flows:** FLOWS.md 6.2, 9

## Goal

A user can move a populated subtree and resolve a destination clash without
temporarily renaming the source or moving its files individually.

## API contract

`POST /api/folders/{folder_id}/move` accepts a required destination
`parent_id` and an optional string `name`. Omission keeps the current
spelling. A retry after a conflict can send both fields together.

```json
{"parent_id":"f1826628-fdcb-4215-93cf-508bb2ccdd8d","name":"Reports 2026"}
```

Return 200 with the updated S02 folder representation. Apply the shared
authentication, validation and missing-folder responses in [the epic](EPIC.md).
Reject explicit null or invalid names with 422. Never infer a suffix on move.

## Transaction

Take S01's vault lock, load both live rows, reject a root source, then walk
up from the destination. Check the final sibling key excluding the source.
Change only the source's parent, display name, key and modified time in one
commit. Map a late unique violation just like an early clash. The Explorer
can cancel after a refusal by sending nothing.

## Acceptance criteria

- **AC1** A move to another folder or Home preserves the source ID, child
  links, file IDs, pairs and timestamps inside the subtree. Pair availability
  reports the new path immediately after commit.
- **AC2** Moving Home returns 409 `root_folder_protected`. Self and descendant
  moves return 409 `folder_cycle`. A missing, deleted or foreign source or
  destination returns 404 `folder_not_found`. No refusal changes either tree.
- **AC3** A folded sibling clash returns 409 `folder_name_taken`. Retrying
  with a valid free name performs both changes together. A second clash or
  invalid retry leaves the original path intact.
- **AC4** An unchanged same-parent move succeeds without touching timestamps.
  A same-parent name change follows S02 rename rules.
- **AC5** Simultaneous A into B and B into A moves cannot both commit. The
  second sees the committed ancestry and returns `folder_cycle`.

## Verification

- AC1 — Seed three levels and two files sharing a name with distinct Alters.
  Assert stored rows and E03-S03 conflict paths before and after the move.
- AC2–AC3 — API-test each refusal, including 401, malformed IDs, deep
  descendants, two vaults and Unicode clashes. Compare snapshots after each
  failure and check a successful retry whose name is taken only at source.
- AC4–AC5 — Compare timestamps for no-op and case-only rename. Use independent
  PostgreSQL transactions for opposite moves and two same-named folders
  racing to one destination. Assert one success and the specific 409.

Regenerate OpenAPI and TypeScript. Capture the clash, retry and cycle refusal
in the app and map AC1–AC5 in `.verification/e04-s03/proof.md`.
Include a destination picker in the integrated Explorer. Drag gestures follow in E08. Folder copy is E10-S07.

Run the Factory audit and capture signed-in Explorer screenshots and video in Chromium at desktop (1280 px) and phone (390 px) in the same directory as proof.md.
