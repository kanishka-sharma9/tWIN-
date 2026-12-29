# E05-S05 Rename a name or an alter

- **Epic:** E05 Files
- **Status:** Ready
- **Depends on:** E03-S02, E05-S02
- **Decisions:** D-002, D-005, D-006, D-008, D-069
- **Flows:** FLOWS.md 5.4

## Required app delivery

Edit Name or Alter from the row using E08-S07. Recover from a taken pair and verify the updated sort position.

Follow the [app evidence requirements](../ROADMAP.md) in this delivery.

## Goal

A user can change a file's name, its alter, or both.

## Contract

Apply the [shared contract](EPIC.md#shared-contract).

`PATCH /api/files/{file_id}` accepts JSON such as `{"alter":"Final"}`.
Require name, alter or both. Reject nulls and empty patches. Combine supplied
values with the locked current row. Validate both keys and exclude this ID
from conflict checks. Update display values, keys and modified_at together.
An unchanged display pair returns 200 File without a timestamp change.
Preserve the folder, blob and size.

E08-S07 opens the selected field for editing. Ignore a self-match during
availability checks. Confirm a changed or removed extension before saving.
Keep the input and show the conflicting location on 409. On 200 refresh
the sorted listing and retain selection by ID.

## Acceptance criteria

- **AC1** A binned pair can be reused.
- **AC2** Case-only edits obey exact identity.
- **AC3** Clashes leave the old pair intact.

## Verification

- **AC1** Seed a deleted holder, patch both fields and confirm the live lookup
  resolves to the edited file.
- **AC2** Change only name case, then Alter case. Check readback, unchanged bytes,
  timestamp and no-op behavior. Reject uppercase extension.
- **AC3** Race two edits for one pair across folders. Check one 409 with current path
  and verify the losing row. Test empty and null patches.

Run the Factory audit with `ui` proof. Map each AC to evidence in
`.verification/e05-s05/proof.md`. Capture Chromium screenshots and video at desktop 1280 px and phone 390 px
through the signed-in app. Save both recordings beside the proof file.
