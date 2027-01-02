"""File identity and conflict information shared by writes and availability checks."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from twin.domain.errors import DomainError
from twin.domain.names import Alter, FileName
from twin.domain.vault import Folder

type Pair = tuple[FileName, Alter]


@dataclass(frozen=True)
class Content:
    blob_id: UUID
    size_bytes: int
    content_type: str


@dataclass(frozen=True)
class FileIdentity:
    id: UUID
    vault_id: UUID
    folder_id: UUID
    name: FileName
    alter: Alter
    created_at: datetime
    content: Content | None = None

    @property
    def pair(self) -> Pair:
        return self.name, self.alter


class FolderNotFound(DomainError):
    code = "folder_not_found"


@dataclass(frozen=True)
class FileConflict:
    file_id: UUID
    name: str
    alter: str
    folder_path: str

    @classmethod
    def locate(cls, file: FileIdentity, folders: Mapping[UUID, Folder]) -> FileConflict:
        """Build the breadcrumb only if the entire path belongs to this vault."""
        parts: list[str] = []
        seen: set[UUID] = set()
        current: UUID | None = file.folder_id
        while current is not None:
            folder = folders.get(current)
            if folder is None or folder.vault_id != file.vault_id or current in seen:
                raise FolderNotFound("Folder not found.")
            parts.append(folder.name.value)
            seen.add(current)
            current = folder.parent_id
        return cls(
            file.id, file.name.value, file.alter.value, "/".join(reversed(parts))
        )


class PairTaken(DomainError):
    code = "pair_taken"

    def __init__(self, conflict: FileConflict | None) -> None:
        # A winning row might already have been deleted by the time we read it.
        details: dict[str, object] = {}
        if conflict is not None:
            details = {
                "file_id": str(conflict.file_id),
                "name": conflict.name,
                "alter": conflict.alter,
                "folder_path": conflict.folder_path,
            }
        super().__init__("This name and alter are already taken.", details=details)
