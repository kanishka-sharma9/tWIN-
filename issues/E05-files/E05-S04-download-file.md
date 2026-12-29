# E05-S04 Download one file

- **Epic:** E05 Files
- **Status:** Ready
- **Depends on:** E05-S02
- **Decisions:** D-039, D-028, D-037
- **Flows:** FLOWS.md 5.3

## Required app delivery

Add Download to the row and touch menu. Save the selected file and compare bytes and filename with the original.

Follow the [app evidence requirements](../ROADMAP.md) in this delivery.

## Goal

A user can get a file back out, under its name.

## Contract

Apply the [shared contract](EPIC.md#shared-contract).

`GET /api/files/{file_id}/download` takes no body. Resolve live metadata and
blob before sending 200 with a binary stream, Content-Length in bytes,
stored Content-Type (fallback `application/octet-stream`) and
`X-Content-Type-Options: nosniff`. Use Content-Disposition attachment with
a safe quoted ASCII filename and UTF-8 percent-encoded filename* carrying
the display name including extension. Never append the Alter.

The Explorer download action shows pending, save and retry states. Keep
credentials out of URLs. On a read failure after headers, abort the stream,
release the snapshot and let the client report an incomplete transfer.

## Acceptance criteria

- **AC1** The saved file matches its source.
- **AC2** Reads reveal no other account data.
- **AC3** Resources close on interruption.

## Verification

- **AC1** Compare downloaded bytes and headers for zero bytes, multiple chunks, a
  non-Latin name and an unknown MIME type.
- **AC2** Compare missing, foreign and deleted responses including headers. Check
  legacy content_unavailable before streaming.
- **AC3** Disconnect after one chunk and inject a later read error. Verify connection
  return and absence of appended JSON.

Run the Factory audit with `ui` proof. Map each AC to evidence in
`.verification/e05-s04/proof.md`. Capture Chromium screenshots and video at desktop 1280 px and phone 390 px
through the signed-in app. Save both recordings beside the proof file.
