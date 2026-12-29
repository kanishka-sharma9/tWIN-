# E04 Folders

- **Status:** Ready
- **Depends on:** E02, E03

## Outcome

Users can build and rearrange a folder tree like Explorer's. Moving a branch
preserves file identities and updates every path that leads through it.
See the [implementation plan](plan.md) for delivery order and integration proof.

## Stories

| ID | Story | Depends on | Status |
|---|---|---|---|
| [E04-S01](E04-S01-folder-model.md) | Folder model and rules | E02-S01, E03-S01 | Ready |
| [E04-S02](E04-S02-create-rename-folder.md) | Create and rename folders | E04-S01, E03-S03, E02-S03 | Ready |
| [E04-S03](E04-S03-move-folder.md) | Move folders | E04-S01, E03-S03, E04-S02 | Ready |
| [E04-S04](E04-S04-folder-listing-api.md) | Folder tree and listing API | E04-S02, E03-S02 | Ready |

## Shared API contract

- Require bearer authentication through `get_current_vault`. Derive vault
  and root IDs from that context. Scope every lookup, including ancestors,
  to the same vault. Reject extra body fields. Use UUIDs and UTC timestamps.
- Use the shared `{error:{code,message,details}}` envelope. Missing or invalid
  credentials return 401 `unauthorized`. For a well-formed ID, absent, deleted
  and foreign folders all return 404 `folder_not_found` without metadata.
- Malformed IDs, invalid names and invalid parameters return 422
  `validation_error`. Include field and reason in `details.fields`, using
  the public field `name` for a FolderName failure. A conflict returns 409
  with the story's stable code. Failed writes leave no partial changes.
- Keep domain rules independent of FastAPI and SQLAlchemy. Wire use cases
  through the existing unit of work and bootstrap. Document success and
  error examples, run `npm run api:types` in frontend and commit both
  generated files with each HTTP story. Record desktop and phone evidence through the [working Explorer](../../docs/explorer/README.md).
