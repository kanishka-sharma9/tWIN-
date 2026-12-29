# E05-S02 Upload one file with its alter

- **Epic:** E05 Files
- **Status:** Ready
- **Depends on:** E03-S02, E04-S04, E05-S09
- **Decisions:** D-002, D-004, D-037, D-036, D-068
- **Flows:** FLOWS.md 5.1

## Required app delivery

Deliver the E08-S06 single-file picker, editable Name and required Alter. Check the pair, correct a conflict, upload and reopen the destination.

Follow the [app evidence requirements](../ROADMAP.md) in this delivery.

## Goal

A user can add a file by giving it a name and an alter.

## Contract

Apply the [shared contract](EPIC.md#shared-contract).

`POST /api/files` accepts multipart fields `file` (one binary part), `name`,
`alter` and `folder_id`. Return 201 File. The explicit name wins over the
part filename. Validate the MIME type or use `application/octet-stream`.
E08-S06 prefills the name, leaves Alter blank, checks availability while
typing and keeps inputs on refusal. Refresh contents on success.

Bound multipart parsing and spool file data to temporary storage in chunks.
Count actual file bytes even without Content-Length. Stop at S09's cap,
clean up on disconnect and release temporary storage on every exit.
After validation recheck the folder, quota and pair under lock. Store and
link bytes, size, type and UTC creation and modification times in one commit.
Propagate S09 errors. Skip thumbnail generation.

## Acceptance criteria

- **AC1** Invalid input creates nothing.
- **AC2** Only one concurrent pair claim survives.
- **AC3** Contents reflect the saved file.
- **AC4** Limits apply during real uploads.

## Verification

- **AC1** Omit Alter, send whitespace, uppercase extensions, duplicate parts and
  foreign destinations. Check field errors or scoped 404 and unchanged usage.
- **AC2** Upload NFC-equivalent pairs to different folders. Assert 201 and 409
  pair_taken, one linked blob and no extra chunks.
- **AC3** Upload empty and multipart binary fixtures, then compare File, E04
  contents, availability path and usage.
- **AC4** Send an unbounded-length stream one byte over the cap, exhaust quota and
  interrupt a transfer. Check errors where connected and verify cleanup.

Run the Factory audit with `ui` proof. Map each AC to evidence in
`.verification/e05-s02/proof.md`. Capture Chromium screenshots and video at desktop 1280 px and phone 390 px
through the signed-in app. Save both recordings beside the proof file.
