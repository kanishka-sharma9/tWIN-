from collections.abc import Iterable, Iterator
from typing import Protocol
from uuid import UUID


class BlobNotFound(Exception):
    """Missing and foreign handles are indistinguishable."""


class BlobStore(Protocol):
    """Vault-bound. Consume iterators within the owning transaction."""

    def store(self, chunks: Iterable[bytes]) -> tuple[UUID, int]: ...
    def open(self, blob_id: UUID) -> Iterator[bytes]: ...
    def size(self, blob_id: UUID) -> int: ...
    def delete(self, blob_id: UUID) -> None: ...
