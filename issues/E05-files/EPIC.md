# E05 Files

- **Status:** Ready
- **Depends on:** E03, E04

## Outcome

Files can be brought in, taken out, renamed, moved and copied without ever breaking the pair rule.
See the [implementation plan](plan.md) for delivery order and integration proof.
Factory marks the specifications Ready for review. Confirm or revise
[D-068 and D-069](../../DECISIONS.md#d-068-file-storage-and-limits) before implementation.

## Stories

| ID | Story | Depends on | Status |
|---|---|---|---|
| [E05-S01](E05-S01-blob-store.md) | Blob store port and PostgreSQL adapter | E01-S03, E04-S04 | Ready |
| [E05-S02](E05-S02-upload-file.md) | Upload one file with its alter | E03-S02, E04-S04, E05-S09 | Ready |
| [E05-S03](E05-S03-bulk-upload.md) | Upload several files | E05-S02, E03-S03 | Ready |
| [E05-S04](E05-S04-download-file.md) | Download one file | E05-S02 | Ready |
| [E05-S05](E05-S05-rename-file.md) | Rename a name or an alter | E03-S02, E05-S02 | Ready |
| [E05-S06](E05-S06-move-files.md) | Move files | E05-S02, E04-S01 | Ready |
| [E05-S07](E05-S07-copy-files.md) | Copy files | E05-S02, E05-S04, E05-S09 | Ready |
| [E05-S08](E05-S08-bulk-download.md) | Download several items as a zip | E05-S04 | Ready |
| [E05-S09](E05-S09-limits.md) | Upload size and vault quota | E05-S01 | Ready |

## Shared contract


Each change includes the corresponding Explorer actions from E08. Follow the [app roadmap](../ROADMAP.md) and deliver S01, S09 and S02 together.

- Require bearer authentication via `get_current_vault` on every route.
  Never accept a vault ID. Scope files, folders, ancestors and blobs by
  vault. Only live items are addressable. Use UUIDs and UTC timestamps.
  Return `Cache-Control: no-store` on private responses.
- A File response contains `{id,folder_id,name,alter,size_bytes,content_type,modified_at}`.
  Only legacy metadata may have null size or MIME type. Keep blob IDs private.
  Reuse E03 FileName and Alter, including case-sensitive NFC keys, trailing
  Alter cleanup and lowercase final extensions. The live unique index
  decides concurrent claims. Keep the original creation time on edits.
- Use `{error:{code,message,details}}`. Return 401 `unauthorized` for
  missing or invalid credentials, 404 `file_not_found` or `folder_not_found`
  for missing, foreign or binned targets and 422 `validation_error` with
  indexed fields and reasons for invalid input, unknown fields or bad UUIDs.
  Selections contain 1–100 distinct file IDs. Legacy files without stored
  content return 409 `content_unavailable` for byte operations.
- Reuse E03's 409 `pair_taken` details `{file_id,name,alter,folder_path}`
  when the winner remains visible. Allow empty details if it disappeared.
  Roll back before looking up a racing winner. Never expose foreign paths.
- Use application ports, bootstrap wiring and explicit unit-of-work commit.
  Serialize changes with E04's vault row lock before rechecking live targets,
  usage and pairs. Release on rollback. Reads stream from a consistent
  snapshot with a lifetime covering the iterator. Close on cancellation.
- For each HTTP story test missing credentials, invalid fields, a foreign
  vault and binned targets where applicable. Regenerate both client artifacts.
  Record status, headers and body examples with credentials removed.
