from collections.abc import Collection
from typing import Protocol
from uuid import UUID

from twin.domain.files import FileConflict, FileIdentity, Pair


class FileRepository(Protocol):
    def used_bytes(self, vault_id: UUID) -> int: ...

    def find_conflicts(
        self, vault_id: UUID, pairs: Collection[Pair]
    ) -> dict[Pair, FileConflict]:
        """Look up live matches for one or more pairs in this vault without reserving them."""
        ...

    def add(self, file: FileIdentity) -> FileIdentity:
        """Insert a live identity or raise PairTaken or FolderNotFound. Caller commits."""
        ...
