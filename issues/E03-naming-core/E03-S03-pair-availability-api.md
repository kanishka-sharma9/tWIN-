# E03-S03 Pair availability check

- **Epic:** E03 Naming core
- **Status:** Ready
- **Depends on:** E03-S02
- **Decisions:** D-002, D-005, D-006, D-027, D-037, D-066
- **Flows:** FLOWS.md 4.1, 5.2

## Goal

The UI and future bulk-upload flow can show whether a pair is currently free
before submission, without weakening the authoritative create invariant.

## API contract

`POST /api/files/pair-availability` requires the bearer-authenticated current
vault.

Request:

```json
{"pairs":[{"name":"Report.pdf","alter":"April"}]}
```

The request contains 1–100 pairs. The response preserves input order. Available
rows have `available: true`, `reason: null`, and `conflict: null`. Taken rows
have `available: false`, `reason: "pair_taken"`, and conflict details with the
file id, display name, alter, and folder path. Rows duplicated inside the
request are both unavailable with `reason: "duplicate_in_request"`.

Malformed input uses the shared 422 `validation_error` shape; missing
authentication is 401. The endpoint performs no writes and does not reserve a
pair.

## Acceptance criteria

- **AC1:** A single pair reports the current live-row conflict that an
  authoritative create would report at the time of the check.
- **AC2:** Results are scoped to the current vault; another vault's pair is
  available and its file details are never returned.
- **AC3:** A batch containing the same normalized pair twice marks both rows as
  `duplicate_in_request`.
- **AC4:** Deleted/bin rows are ignored and the endpoint performs no mutation.
- **AC5:** Invalid, empty, oversized, and unauthenticated requests return the
  documented error responses.

## Response and data model

HTTP 200 returns one result per input in order. A mixed example follows.

```json
{"results":[
  {"available":true,"reason":null,"conflict":null},
  {"available":false,"reason":"pair_taken","conflict":{"file_id":"85a452b6-5f3e-41af-8879-63f903988167","name":"Report.pdf","alter":"April","folder_path":"Home/Reports"}},
  {"available":false,"reason":"duplicate_in_request","conflict":null},
  {"available":false,"reason":"duplicate_in_request","conflict":null}
]}
```

Duplicate status takes precedence even for stored pairs. Validate the entire
batch before lookup. Use 401 unauthorized and 422 validation_error with the
shared `{error:{code,message,details}}` envelope. Identify bad values in
details.fields by field (such as pairs.0.name) and reason. Reuse S01 values
and S02 live lookup. No new table or screen. Regenerate OpenAPI and TS types.

## Tests

- AC1 — Single and mixed ordered results, exact stored spelling, NFC equivalents, distinct case variants, trimmed Alter suffixes, nested path and 100 valid inputs.
- AC2 — Two authenticated vaults and no leakage of foreign metadata.
- AC3 — Mark every normalized duplicate including a taken pair.
- AC4 — Check bin reuse and unchanged database state after repeated checks.
- AC5 — Assert 401 and 422 envelopes for missing auth, malformed, empty,
  invalid (including leading spaces and uppercase extensions) and 101-entry requests. Check OpenAPI schemas and generated types.

## Verification

Map AC1–AC5 in proof.md and pass the Factory audit. Record a Swagger UI
transcript for available, taken and duplicate results plus a refusal. Since
generated frontend contracts change, use ui proof with Chromium screenshots
and video at desktop 1280 and phone 390 in `.verification/e03-s03/`.

## Assumptions

- **Verified:** D-037 requires REST, generated OpenAPI/TypeScript types, and one
  shared error shape.
- **Proposed:** one POST route with a 1–100 batch is preferred over separate
  single and batch routes so both callers share one response contract.
- **Proposed:** availability is advisory, not a reservation; concurrent create
  behavior remains governed by E03-S02's unique index.

## Non-goals

No create/upload operation, reservation token, frontend screen, or search/jump
implementation.
