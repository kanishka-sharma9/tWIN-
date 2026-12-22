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
- File and folder names accept 1–255 characters after trimming; alters accept
  1–100. Reject control characters, `\\ / : * ? " < > |`, and values ending in a
  space or dot. Preserve capitalization and extension in the display value.
- Build the comparison key with Unicode NFC normalization, then case-folding,
  after trimming surrounding whitespace. The key is used for equality/lookups.
- Use stable errors `invalid_name`, `invalid_alter`, and `invalid_folder_name`,
  with field and reason details suitable for the shared API error shape.

## Acceptance criteria

- **AC1:** Valid values can be constructed and retain display text and a
  deterministic comparison key.
- **AC2:** Case variants and composed/decomposed Unicode variants produce the
  same key; different extensions remain different names.
- **AC3:** Blank, over-limit, control, forbidden-character, and trailing-dot/
  space inputs cannot be constructed and return the correct stable error.

## Value contract

Each immutable value exposes the original display text and a key. For equality and
hashing compare keys within one value type. Check raw input for controls and
trailing whitespace or dots. Count Unicode code points after trimming. Leading
spaces remain visible. Emoji and device basenames such as CON are allowed.
Errors derive from DomainError and carry field and reason. No HTTP or UI change.

## Tests

- AC1 — Exercise 1, 100 and 255 where applicable, leading spaces, emoji,
  device names, display preservation and immutability.
- AC2 — Compare keys, equality and hashes for case folding, NFC equivalents and
  leading spaces. Distinguish extensions and value types.
- AC3 — Check blank and oversized input, each forbidden character, controls,
  final dot and trailing whitespace for each type, including code and reason.
- Run the layer tests to enforce framework independence.

## Verification

Use api proof in `.verification/e03-s01/`. Map AC1–AC3 to focused unit tests in
proof.md and pass the Factory audit. Browser smoke evidence covers regression
only because the value objects have no route.

## Assumptions

- **Verified:** D-032 is the source of truth for character and comparison rules.
- **Proposed:** leading spaces are accepted but ignored by the key,
  trailing whitespace is rejected as an unsafe trailing character.

## Non-goals

No persistence, API route, file bytes, or frontend changes.
