# E08-S01 App shell and navigation

- **Epic:** E08 Explorer UI
- **Status:** In progress
- **Depends on:** E04-S04, E02-S06, E01-S05
- **Decisions:** D-011, D-013, D-017, D-043, D-047
- **Flows:** FLOWS.md 3.1

## Progress

PR #34 added the shell, breadcrumbs, folder links and tree. Pane resizing and dedicated navigation controls remain.

## Goal

The window is laid out like a file explorer and remembers where the user is.

## Scope

- Folder tree pane, breadcrumb bar, toolbar, content area and status bar.
- Back, forward and up.
- The address reflects the current folder, so links and refresh work.
- Resizable tree pane.
- The product name tWIN!! in the header and the page title.

## Acceptance criteria

- Opening a copied link lands in the same folder.
- Back and forward retrace the folders visited.

## Open questions

- How does the folder tree appear on a phone?
