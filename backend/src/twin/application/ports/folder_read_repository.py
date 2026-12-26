from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

Sort = Literal["name", "alter", "type", "size", "modified"]
Direction = Literal["asc", "desc"]
CursorValue = str | int | datetime | None


@dataclass(frozen=True)
class CursorPosition:
    route: Literal["children", "contents"]
    vault_id: UUID
    folder_id: UUID
    sort: Sort | None
    direction: Direction | None
    rank: int
    null_rank: int
    value: CursorValue
    name_key: str
    item_id: UUID


@dataclass(frozen=True)
class FolderChild:
    id: UUID
    name: str
    name_key: str
    has_children: bool


@dataclass(frozen=True)
class FolderContent:
    kind: Literal["folder", "file"]
    id: UUID
    name: str
    name_key: str
    alter: str | None
    content_type: str | None
    size_bytes: int | None
    modified_at: datetime
    sort_value: CursorValue
    null_rank: int


class FolderReadRepository(Protocol):
    def children(
        self,
        vault_id: UUID,
        folder_id: UUID,
        after: CursorPosition | None,
        limit: int,
    ) -> list[FolderChild]: ...

    def contents(
        self,
        vault_id: UUID,
        folder_id: UUID,
        sort: Sort,
        direction: Direction,
        after: CursorPosition | None,
        limit: int,
    ) -> list[FolderContent]: ...

    def get_live_folder(self, vault_id: UUID, folder_id: UUID) -> bool: ...

    def breadcrumbs(
        self, vault_id: UUID, folder_id: UUID
    ) -> list[tuple[UUID, str]]: ...
