# E05-S08 Download several items as a zip

- **Epic:** E05 Files
- **Status:** Ready
- **Depends on:** E05-S04
- **Decisions:** D-039, D-028, D-069
- **Flows:** FLOWS.md 5.3

## Required app delivery

Download selected files as ZIP from E08-S08. Disable mixed selections and verify archive entries and bytes.

Follow the [app evidence requirements](../ROADMAP.md) in this delivery.

## Goal

A user can download a selection in one go.

## Contract

Apply the [shared contract](EPIC.md#shared-contract).

`POST /api/files/download` accepts JSON `{file_ids:[uuid,...]}`. Validate
the whole selection in one snapshot before sending 200 `application/zip`
as attachment `files.zip`. Reject folder fields with 422. A folder UUID
in file_ids is an unknown file. E08-S08 disables ZIP for mixed selections,
explains file-only support and offers retry after a failed transfer.

Plan flat entry names in request order. Compare NFC names case-insensitively
for extraction. For every member of a clash insert ` [alter]` before the
last extension or append it for extensionless names and lone dotfiles.
Reserve unchanged names first. Resolve remaining collisions with increasing
` (2)`, ` (3)` suffixes before the extension. Never emit path separators.

Stream entries sequentially with ZIP64 support, retaining only bounded
chunks and central directory metadata. On disconnect close all readers.
On late read failure abort without a successful archive footer.

## Acceptance criteria

- **AC1** Every payload has a distinct name.
- **AC2** Memory does not scale with total bytes.
- **AC3** Invalid selections yield no archive.

## Verification

- **AC1** Extract two notes.txt entries with Red and Blue Alters alongside literal
  notes [Red].txt. Verify suffix fallback, bytes, dotfiles, case variants and
  Unicode.
- **AC2** Compare peak RSS for ten 1 MB versus ten 100 MB generated files in a test
  vault. Allow 8 MiB growth. Check first output before final input and cleanup on
  cancellation.
- **AC3** Request empty, duplicate, oversized, missing, foreign and binned
  selections. Verify JSON errors before ZIP headers.

Run the Factory audit with `ui` proof. Map each AC to evidence in
`.verification/e05-s08/proof.md`. Capture Chromium screenshots and video at desktop 1280 px and phone 390 px
through the signed-in app. Save both recordings beside the proof file.
