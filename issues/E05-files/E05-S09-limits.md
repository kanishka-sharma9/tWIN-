# E05-S09 Upload size and vault quota

- **Epic:** E05 Files
- **Status:** Ready
- **Depends on:** E05-S01
- **Decisions:** D-036, D-035, D-068
- **Flows:** FLOWS.md 5.1, 5.6

## Required app delivery

Show used and remaining storage and the per-file cap in Explorer with E08-S13 states. Reject an oversized upload, retry a smaller one and verify usage.

Follow the [app evidence requirements](../ROADMAP.md) in this delivery.

## Goal

Storage use is bounded per file and per vault.

## Contract

Apply the [shared contract](EPIC.md#shared-contract).

Add positive integer settings `TWIN_MAX_FILE_BYTES` and `TWIN_VAULT_QUOTA_BYTES`
with proposed defaults 100000000 and 5000000000. Reject invalid settings at
startup. Lowering limits preserves existing data and reads.

`GET /api/vault/usage` has no body. Return 200 with
`{used_bytes,quota_bytes,max_file_bytes,remaining_bytes}`, clamping remaining
to zero. Sum file size_bytes including deleted rows, excluding thumbnails
and legacy identities without content. The Explorer shows loading, usage, full and
retry states. The server always rechecks writes.

Implement a shared application check for S02 and S07. Reject any oversized
file first with 413 `file_too_large` and details.max_file_bytes. Under the
vault lock recompute usage and compare the entire increase with remaining
space. Return 409 `quota_exceeded` with used_bytes and quota_bytes in details.
Seed writes here and repeat via real upload and copy routes as they land.

## Acceptance criteria

- **AC1** Exact limits pass and excess bytes never persist.
- **AC2** Only permanent removal frees stored bytes.
- **AC3** Concurrent writes cannot overspend.

## Verification

- **AC1** Test limit −1, limit and limit +1, including a copy after a limit reduction
  and invalid startup settings.
- **AC2** Measure before and after upload, copy, bin, restore and transactional purge
  with a second vault and a legacy row.
- **AC3** Race two transactions for the last available space. Assert one winner,
  correct usage and no orphan chunks.

Run the Factory audit with `ui` proof. Map each AC to evidence in
`.verification/e05-s09/proof.md`. Capture Chromium screenshots and video at desktop 1280 px and phone 390 px
through the signed-in app. Save both recordings beside the proof file.
