# Working app roadmap

Every user-facing change includes the signed-in screen, typed client and real service in the same PR. Start the frontend and backend from the same revision against a migrated database. Exercise the feature from the site at 1280 and 390 px, including a refusal and recovery. Reload to verify persisted changes, or inspect the downloaded bytes for exports. Record both journeys, inspect the recordings for readable results and link them in the PR. Disclose any seeded records. Swagger, mocks and isolated harnesses can supplement the evidence. They cannot establish that the site works.

## Delivery sequence

1. **Explorer foundation, PR #34.** Sign up, create and navigate folders, correct a clash, rename, move and reload. Sort the Name and Alter list and check pairs. The first grid uses icons. Upload, download and thumbnails need E05.
2. **Files.** Deliver S01 + S09 + S02 together, then S04, S03, S05, S06, S07 and S08. A user can save and retrieve one file before bulk workflows. Include E08-S05 actions as each becomes usable. Follow with E08-S03 and S04 for generated thumbnails, then S09 and S10 for shortcuts and drag gestures. Retain touch controls.
3. **Bin.** Ship deletion and the bin list together, then restore and permanent removal. Recheck quota and pair reuse.
4. **Search.** Ship search results, then exact pair navigation. Check that a second account cannot see the first account’s entries.
5. **Release.** E09 repeats signup through upload, download, edit, move, copy, search, deletion, restore and purge on a clean install. Run the supported browser matrix. E10 stays outside v1 and uses the same app evidence rule when promoted.

E08 is a checklist shared across those milestones. Track remaining work such as resizable panes, virtualized rows and keyboard support against the existing IDs. Never schedule a duplicate screen after its feature has shipped.

## What each PR must show

| Story | Required app behavior |
|---|---|
| [E05-S01](E05-files/E05-S01-blob-store.md) | Ship blob storage with S09 and S02. Upload a real file from Explorer and verify its size after reload. Include rollback and memory evidence. |
| [E05-S02](E05-files/E05-S02-upload-file.md) | Deliver the E08-S06 single-file picker, editable Name and required Alter. Check the pair, correct a conflict, upload and reopen the destination. |
| [E05-S03](E05-files/E05-S03-bulk-upload.md) | Extend E08-S06 to multiple files. Edit duplicate pairs, see per-row progress and retry only failed rows. |
| [E05-S04](E05-files/E05-S04-download-file.md) | Add Download to the row and touch menu. Save the selected file and compare bytes and filename with the original. |
| [E05-S05](E05-files/E05-S05-rename-file.md) | Edit Name or Alter from the row using E08-S07. Recover from a taken pair and verify the updated sort position. |
| [E05-S06](E05-files/E05-S06-move-files.md) | Select one or more files with E08-S08 and move via the E08-S07 destination picker. Check both folders after reload. |
| [E05-S07](E05-files/E05-S07-copy-files.md) | Copy a selection through E08-S07. Enter fresh Alters, resolve a clash and verify originals and copies independently. |
| [E05-S08](E05-files/E05-S08-bulk-download.md) | Download selected files as ZIP from E08-S08. Disable mixed selections and verify archive entries and bytes. |
| [E05-S09](E05-files/E05-S09-limits.md) | Show used and remaining storage and the per-file cap in Explorer with E08-S13 states. Reject an oversized upload, retry a smaller one and verify usage. |
| [E06-S01](E06-recycle-bin/E06-S01-delete-to-bin.md) | Move a file and a populated folder to the bin from Explorer. Show their disappearance and the matching bin entries. Ship with S02. |
| [E06-S02](E06-recycle-bin/E06-S02-list-bin.md) | Open the E08-S11 bin from the sidebar. Show original paths, deletion times and the empty state. Ship with S01. |
| [E06-S03](E06-recycle-bin/E06-S03-restore.md) | Restore from the bin. Resolve a name clash, then open the restored path and verify contents. |
| [E06-S04](E06-recycle-bin/E06-S04-permanent-delete.md) | Confirm a permanent deletion and empty the bin. Demonstrate cancellation first and verify storage reclaimed after confirmation. |
| [E07-S01](E07-search-and-jump/E07-S01-search.md) | Search from the E08-S12 box by Name and Alter. Show no matches, clear the query and open a result in its folder. |
| [E07-S02](E07-search-and-jump/E07-S02-jump-by-pair.md) | Use the E08-S12 Go to dialog with an exact pair. Recover from a miss and focus the matching row in its folder. |
