# E05-S01 Blob store port and PostgreSQL adapter

- **Epic:** E05 Files
- **Status:** Ready
- **Depends on:** E01-S03, E04-S04
- **Decisions:** D-001, D-028, D-024, D-068
- **Flows:** FLOWS.md 5.1

## Required app delivery

Ship blob storage with S09 and S02. Upload a real file from Explorer and verify its size after reload. Include rollback and memory evidence.

Follow the [app evidence requirements](../ROADMAP.md) in this delivery.

## Goal

File bytes are stored safely inside PostgreSQL, behind an interface that lets them move elsewhere later.

## Contract

Apply the [shared contract](EPIC.md#shared-contract).

Expose a synchronous BlobStore on the unit of work. Bind it to the vault.
`store(chunks) -> (blob_id, size_bytes)`, `open(blob_id) -> Iterator[bytes]`,
`size(blob_id) -> int` and `delete(blob_id) -> None` share its transaction.
Missing or foreign IDs raise the same BlobNotFound. The upload screen consumes this internal port through S02.

Add blobs keyed by (vault_id, id) with a nonnegative bigint size and
blob_chunks keyed by (vault_id, blob_id, ordinal) with bytea payloads of
1–1,048,576 bytes. Read in zero-based ordinal order with bounded fetches.
Zero bytes means a header and no chunks. Cascade header deletion to chunks.
Add a nullable unique composite reference from files (vault_id, blob_id)
to blobs for legacy rows. Restrict deletion while referenced. New uploads
and copies must link a blob. Extend the memory fake and migration head tests.

## Acceptance criteria

- **AC1** Listing and pair queries never load bytes.
- **AC2** Both adapters preserve byte order and size.
- **AC3** Production memory stays bounded.
- **AC4** File and bytes commit together.

## Verification

- **AC1** Trace SQL on a populated upgrade and confirm neither blob table is read.
- **AC2** Run one contract suite on the fake and PostgreSQL at 0, 1, chunk ±1 and
  exact chunk boundaries. Compare bytes and exercise deletion and foreign IDs.
- **AC3** Stream generated 10 MB and 100 MB inputs to a counting sink via PostgreSQL.
  Compare peak process RSS after warmup, allowing at most 8 MiB growth. Exclude fake
  storage.
- **AC4** Fail mid-stream and after linking a file, then verify from another
  transaction that neither rows nor chunks survived.

Run the Factory audit with `ui` proof. Map each AC to evidence in
`.verification/e05-s01/proof.md`. Attach SQL traces and memory measurements. Include the S02 upload recording in this delivery.
