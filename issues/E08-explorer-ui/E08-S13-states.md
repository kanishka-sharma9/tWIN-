# E08-S13 Empty, loading and error states

- **Epic:** E08 Explorer UI
- **Status:** In progress
- **Depends on:** E08-S01
- **Decisions:** D-037
- **Flows:** None

## Progress

PR #34 added folder loading, empty and error states. E05 adds first-run guidance and storage states. Search remains.

## Goal

The app always says what is happening and what to do next.

## Scope

- Empty folder, empty vault (first-run hint explaining Name and Alter) and empty search.
- Loading placeholders.
- Error messages mapped from API error codes.
- Storage used and remaining.

## Acceptance criteria

- A brand-new user sees an explanation of the alter and how to upload.
- Every API error code has a human-readable message.

## Open questions

None yet.
