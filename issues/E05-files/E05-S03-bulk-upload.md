# E05-S03 Upload several files

- **Epic:** E05 Files
- **Status:** Ready
- **Depends on:** E05-S02, E03-S03
- **Decisions:** D-012, D-037, D-069
- **Flows:** FLOWS.md 5.2

## Required app delivery

Extend E08-S06 to multiple files. Edit duplicate pairs, see per-row progress and retry only failed rows.

Follow the [app evidence requirements](../ROADMAP.md) in this delivery.

## Goal

A user can add many files in one go, each with its own alter.

## Contract

Apply the [shared contract](EPIC.md#shared-contract).

Build a typed queue under `frontend/src` using the authenticated API client.
Include the E08-S06 picker, editable table and optional prefix helper. Keep
a stable row ID, File object, name, Alter, destination, status and error
in memory. No new endpoint or persistence.

For 1–100 rows call `POST /api/files/pair-availability` with
`{"pairs":[{"name":"a.txt","alter":"Red"}]}`. Map 200 results by index
(available, reason, conflict). Block the entire start on invalid rows,
422, duplicate_in_request or pair_taken. Discard stale checks after edits.
Once all are free, send up to three S02 requests at once. Show queued,
uploading, succeeded or failed per row. Preserve 409, 413 and 422 reasons.
Recheck only corrected failures on retry. Reconcile a lost response against
the listing before retrying. Never silently resubmit successful rows.

## Acceptance criteria

- **AC1** No upload starts with known conflicts.
- **AC2** A late conflict leaves other uploads intact.
- **AC3** Concurrency stays bounded.

## Verification

- **AC1** Mock duplicate NFC pairs, blank Alters, a taken pair, stale success after
  editing and 101 rows. Assert zero file requests.
- **AC2** Claim one pair after preflight. Verify two successes and one failed row
  with a path. Edit and retry that row alone.
- **AC3** Hold five requests pending in a controlled transport. Observe three active,
  release in reverse order and verify stable row IDs and statuses.

Run the Factory audit with `ui` proof. Map each AC to evidence in
`.verification/e05-s03/proof.md`. Capture Chromium screenshots and video at desktop 1280 px and phone 390 px
through the signed-in app. Save both recordings beside the proof file.
