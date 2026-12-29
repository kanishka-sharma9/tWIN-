# E06-S02 List the bin

- **Epic:** E06 Recycle bin
- **Status:** Draft
- **Depends on:** E06-S01
- **Decisions:** D-035
- **Flows:** FLOWS.md 7.1

## Required app delivery

Open the E08-S11 bin from the sidebar. Show original paths, deletion times and the empty state. Ship with S01.

Follow the [app evidence requirements](../ROADMAP.md) in this delivery.

## Goal

A user can see what is in the bin.

## Scope

- Endpoint listing bin items with name, alter, original location and deletion date.
- A deleted folder shows as one item.

## Acceptance criteria

- Every deleted item is listed until restored or permanently deleted.
- Items inside a deleted folder are not listed separately.

## Open questions

None yet.
