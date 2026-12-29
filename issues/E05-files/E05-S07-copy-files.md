# E05-S07 Copy files

- **Epic:** E05 Files
- **Status:** Ready
- **Depends on:** E05-S02, E05-S04, E05-S09
- **Decisions:** D-004, D-039, D-036, D-069
- **Flows:** FLOWS.md 5.6

## Required app delivery

Copy a selection through E08-S07. Enter fresh Alters, resolve a clash and verify originals and copies independently.

Follow the [app evidence requirements](../ROADMAP.md) in this delivery.

## Goal

A user can duplicate a file under a new pair.

## Contract

Apply the [shared contract](EPIC.md#shared-contract).

`POST /api/files/copy` accepts JSON
`{folder_id:uuid,items:[{file_id:uuid,alter:string,name?:string}]}`.
Omitted name inherits the source name. Require an explicit Alter per row.
Validate all sources and pairs before writing. Return 422 for missing
Alters or duplicate target pairs with indexed errors. A live clash returns
409 pair_taken with the failing row index and available conflict details.

Check S09 per-file limits and aggregate quota. Stream each original to a
new blob in the same transaction. Assign fresh IDs and times, preserving
size and type. Return 201 `{items:[File,...]}` in input order. Roll back
the whole batch on any error. Folder copy remains E10-S07.

E08-S07 starts with blank Alters and editable names. The bulk table keeps
edits on failure, marks conflicting rows and refreshes usage on success.

## Acceptance criteria

- **AC1** Original pairs remain protected.
- **AC2** Copies survive removal of the source.
- **AC3** Failures never leave partial copies.

## Verification

- **AC1** Omit Alter, repeat the original pair in another folder and submit
  normalized duplicates. Assert 422, 409 and 422 respectively.
- **AC2** Copy with inherited and changed names, compare separate blob IDs, purge the
  originals in a fixture and download each copy.
- **AC3** Exceed aggregate quota by one byte, inject a second-blob failure and
  include a foreign source. Verify unchanged usage, row and chunk counts.

Run the Factory audit with `ui` proof. Map each AC to evidence in
`.verification/e05-s07/proof.md`. Capture Chromium screenshots and video at desktop 1280 px and phone 390 px
through the signed-in app. Save both recordings beside the proof file.
