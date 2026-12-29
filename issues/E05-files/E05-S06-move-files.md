# E05-S06 Move files

- **Epic:** E05 Files
- **Status:** Ready
- **Depends on:** E05-S02, E04-S01
- **Decisions:** D-002, D-039, D-069
- **Flows:** FLOWS.md 5.5

## Required app delivery

Select one or more files with E08-S08 and move via the E08-S07 destination picker. Check both folders after reload.

Follow the [app evidence requirements](../ROADMAP.md) in this delivery.

## Goal

A user can move one or many files to another folder.

## Contract

Apply the [shared contract](EPIC.md#shared-contract).

`POST /api/files/move` accepts JSON `{file_ids:[uuid,...],folder_id:uuid}`.
Validate every source and the destination before changing any row. Update
only folder_id and modified_at where the folder changes. Return 200
`{items:[File,...]}` in request order including unchanged rows. No blob
writes, quota changes or pair checks.

E08-S07 offers Move to and drag and drop. Disable submission while pending.
On failure preserve selection and allow another destination. Refresh all
source folders and the destination on success.

## Acceptance criteria

- **AC1** Moving cannot cause pair_taken.
- **AC2** All paths update together.
- **AC3** Invalid selections leave every source in place.

## Verification

- **AC1** Move two files with equal names and different Alters into one folder at
  full quota. Check IDs, bytes and usage.
- **AC2** Move a mixed-source selection including a same-folder item. Compare both
  listings, lookup paths, timestamps and result order.
- **AC3** Mix valid and foreign or deleted IDs. Repeat with a binned destination,
  duplicate IDs and a concurrent folder change. Verify atomic results.

Run the Factory audit with `ui` proof. Map each AC to evidence in
`.verification/e05-s06/proof.md`. Capture Chromium screenshots and video at desktop 1280 px and phone 390 px
through the signed-in app. Save both recordings beside the proof file.
