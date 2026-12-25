# E04-S02 Create and rename folders

- **Epic:** E04 Folders
- **Status:** Ready
- **Depends on:** E04-S01, E03-S03, E02-S03
- **Decisions:** D-007, D-009, D-032, D-037, D-067
- **Flows:** FLOWS.md 6.1

## Goal

A user can create a folder in the current location, edit its name immediately
and correct a clash without losing the existing folder.

## API contract

Use [the shared responses](EPIC.md#shared-api-contract) and S01's transaction
and naming rules. Return the same folder fields on every success.

| Request | Body | Success |
|---|---|---|
| GET `/api/folders/root` | None | 200 with the current vault's Home and null parent |
| POST `/api/folders` | Required UUID `parent_id`, optional string `name` | 201 with the persisted child |
| PATCH `/api/folders/{folder_id}` | Required string `name` only | 200 with the persisted folder |

Example create response

```json
{
  "id": "75296414-5458-40c6-bfd1-0ee5ff70c258",
  "parent_id": "f1826628-fdcb-4215-93cf-508bb2ccdd8d",
  "name": "New folder",
  "modified_at": "2026-12-24T10:00:00Z"
}
```

Only omission on create requests a default. Under the vault lock choose the
first free live sibling key from `New folder`, `New folder (2)`, `New folder (3)`
and so on, reusing gaps. Explicit input always goes through `FolderName`.
E08 selects the returned name for editing. Escape keeps the created folder
or cancels an unsaved rename. A clash keeps the attempted text editable.

## Acceptance criteria

- **AC1** Root lookup allows a fresh account to create a named child and
  grandchild. Each appears exactly once under the requested parent on readback.
- **AC2** Two concurrent unnamed creates get distinct defaults. Explicit
  equivalent names produce 409 `folder_name_taken` on create or rename.
  Existing rows stay unchanged on conflict.
- **AC3** Rename preserves identity, parent and contents. A spelling-only
  change updates display and modified time even if the key is unchanged.
  An identical rename returns 200 without changing time. The old key becomes
  available after a change to a different key.
- **AC4** Home rename returns 409 `root_folder_protected`. Missing, foreign
  and deleted targets or parents return the same 404. Invalid input and
  unauthenticated calls create no rows and change no names.

## Verification

- AC1 — Use an authenticated API fixture and repository readback. Check
  root stability, nested IDs and absence of internal fields.
- AC2 — Seed mixed-case defaults, a suffix gap and a deleted sibling.
  Race two sessions for automatic and explicit names. Include NFC collisions.
- AC3 — Compare timestamps with a controlled clock, verify nested file paths
  through pair availability and create a sibling under the freed name.
- AC4 — Assert 401, 404, 409 and 422 envelopes, including null, blank, slash,
  trailing dot, trailing space, 255/256 characters and extra `vault_id`.

Regenerate OpenAPI and TypeScript. Record creation, case-only rename and a
clash in Swagger with AC1–AC4 evidence in `.verification/e04-s02/proof.md`.
The listing endpoint follows in S04. No Explorer components or delete route.

Run the Factory audit and capture Swagger screenshots and video in Chromium at desktop (1280 px) and phone (390 px) in the same directory as proof.md.
