# E03-S01 Name and Alter value objects

- **Epic:** E03 Naming core
- **Status:** Ready
- **Depends on:** E01-S02
- **Decisions:** D-005, D-006, D-032, D-066
- **Flows:** FLOWS.md 4.1

## Goal

Names and alters are validated and compared identically everywhere.

## Scope and detail

- Add framework-free `FileName`, `Alter`, and `FolderName` value objects under
  `backend/src/twin/domain/`.
- File names accept 1–255 characters. Reject leading and trailing whitespace,
  final dots and uppercase extension letters. Keep the stem case.
- Alters accept 1–100 characters. Reject leading whitespace, strip trailing
  whitespace automatically, then reject a final dot. Preserve case.
- Both reject raw controls and forbidden characters per D-032. Compare
  case-sensitive Unicode NFC keys. Folder rules remain unchanged.
- Use stable errors `invalid_name`, `invalid_alter`, and `invalid_folder_name`,
  with field and reason details suitable for the shared API error shape.

## Acceptance criteria

- **AC1:** Valid values can be constructed and retain display text and a
  deterministic comparison key.
- **AC2:** A case change to either field produces a distinct pair. NFC
  equivalents still match. Folder names still compare without regard to case.
- **AC3:** Invalid inputs produce a stable field error with a reason.

## Value contract

Expose immutable display text and a key. Equality and hashing use the key
within one value type. Strip trailing Alter whitespace from display and key.
No HTTP or UI changes in this story.

## Tests

- AC1 — Exercise length boundaries, emoji, device names, cleaned Alters,
  display preservation and immutability.
- AC2 — Check Notes.txt vs notes.txt, Draft vs draft, NFC equivalents,
  different lowercase extensions and unchanged folder comparisons.
- AC3 — Check blank and oversized values, leading spaces, uppercase or mixed
  extensions, forbidden characters, raw controls, trailing file spaces and
  dots including dots followed by spaces on Alters.
- Run the layer tests to enforce framework independence.

## Verification

Use api proof in `.verification/e03-s01/`. Map AC1–AC3 to focused unit tests in
proof.md and pass the Factory audit. Browser smoke evidence covers regression
only because the value objects have no route.

## Assumptions

- **Verified:** D-032 is the source of truth for character and comparison rules.
- **Proposed:** use the last suffix after a nonempty stem as the extension.
  Treat a single leading dot as part of a hidden file name.

## Non-goals

No persistence, API route, file bytes, or frontend changes.
