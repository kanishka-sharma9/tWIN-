from collections.abc import Iterable, Iterator
from uuid import UUID, uuid4

from sqlalchemy import delete, insert, select, update
from sqlalchemy.orm import Session

from twin.adapters.persistence.models import BlobRow, ChunkRow
from twin.application.ports.blob_store import BlobNotFound

CHUNK = 1 << 20


class SqlBlobStore:
    def __init__(self, session: Session, vault_id: UUID):
        self.session, self.vault_id = session, vault_id

    def store(self, chunks: Iterable[bytes]) -> tuple[UUID, int]:
        key = uuid4()
        self.session.execute(
            insert(BlobRow).values(vault_id=self.vault_id, id=key, size_bytes=0)
        )
        size = ordinal = 0
        for chunk in chunks:
            for start in range(0, len(chunk), CHUNK):
                payload = chunk[start : start + CHUNK]
                self.session.execute(
                    insert(ChunkRow).values(
                        vault_id=self.vault_id,
                        blob_id=key,
                        ordinal=ordinal,
                        payload=payload,
                    )
                )
                size += len(payload)
                ordinal += 1
        self.session.execute(
            update(BlobRow)
            .where(BlobRow.vault_id == self.vault_id, BlobRow.id == key)
            .values(size_bytes=size)
        )
        return key, size

    def size(self, blob_id: UUID) -> int:
        size = self.session.scalar(
            select(BlobRow.size_bytes).where(
                BlobRow.vault_id == self.vault_id, BlobRow.id == blob_id
            )
        )
        if size is None:
            raise BlobNotFound
        return size

    def open(self, blob_id: UUID) -> Iterator[bytes]:
        self.size(blob_id)
        query = (
            select(ChunkRow.payload)
            .where(ChunkRow.vault_id == self.vault_id, ChunkRow.blob_id == blob_id)
            .order_by(ChunkRow.ordinal)
            .execution_options(yield_per=1)
        )
        with self.session.execute(query) as result:
            yield from result.scalars()

    def delete(self, blob_id: UUID) -> None:
        removed = self.session.scalar(
            delete(BlobRow)
            .where(BlobRow.vault_id == self.vault_id, BlobRow.id == blob_id)
            .returning(BlobRow.id)
        )
        if removed is None:
            raise BlobNotFound
