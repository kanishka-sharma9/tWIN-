from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    String,
    and_,
    case,
    cast,
    exists,
    literal,
    or_,
    select,
)
from sqlalchemy.orm import Session

from twin.adapters.persistence.models import FileRow, FolderRow
from twin.application.ports.folder_read_repository import (
    CursorPosition,
    Direction,
    FolderChild,
    FolderContent,
    Sort,
)
from twin.domain.files import FolderNotFound


class SqlFolderReadRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_live_folder(self, vault_id: UUID, folder_id: UUID) -> bool:
        return bool(
            self._session.scalar(
                select(
                    exists().where(
                        FolderRow.vault_id == vault_id,
                        FolderRow.id == folder_id,
                        FolderRow.deleted_at.is_(None),
                    )
                )
            )
        )

    def children(
        self,
        vault_id: UUID,
        folder_id: UUID,
        after: CursorPosition | None,
        limit: int,
    ) -> list[FolderChild]:
        # Alias the outer and inner rows so the correlated EXISTS is unambiguous.
        from sqlalchemy.orm import aliased

        outer = aliased(FolderRow)
        child = aliased(FolderRow)
        has_children = exists(
            select(literal(1)).where(
                child.vault_id == outer.vault_id,
                child.parent_id == outer.id,
                child.deleted_at.is_(None),
            )
        )
        key = outer.name_key.collate("C")
        statement = select(outer.id, outer.name, outer.name_key, has_children).where(
            outer.vault_id == vault_id,
            outer.parent_id == folder_id,
            outer.deleted_at.is_(None),
        )
        if after is not None:
            statement = statement.where(
                or_(
                    key > after.name_key,
                    and_(key == after.name_key, outer.id > after.item_id),
                )
            )
        rows = self._session.execute(
            statement.order_by(key.asc(), outer.id.asc()).limit(limit)
        )
        return [
            FolderChild(id, name, name_key, bool(has_children))
            for id, name, name_key, has_children in rows
        ]

    def contents(
        self,
        vault_id: UUID,
        folder_id: UUID,
        sort: Sort,
        direction: Direction,
        after: CursorPosition | None,
        limit: int,
    ) -> list[FolderContent]:
        folder_rows = self._content_side(
            FolderRow, vault_id, folder_id, sort, direction, after, limit
        )
        file_rows = self._content_side(
            FileRow, vault_id, folder_id, sort, direction, after, limit
        )

        return [*folder_rows, *file_rows][:limit]

    def breadcrumbs(self, vault_id: UUID, folder_id: UUID) -> list[tuple[UUID, str]]:
        result: list[tuple[UUID, str]] = []
        seen: set[UUID] = set()
        current: UUID | None = folder_id
        while current is not None:
            if current in seen:
                raise FolderNotFound("Folder not found.")
            seen.add(current)
            row = self._session.execute(
                select(FolderRow.id, FolderRow.name, FolderRow.parent_id).where(
                    FolderRow.vault_id == vault_id,
                    FolderRow.id == current,
                    FolderRow.deleted_at.is_(None),
                )
            ).one_or_none()
            if row is None:
                raise FolderNotFound("Folder not found.")
            result.append((row.id, row.name))
            current = row.parent_id
        result.reverse()
        return result

    def _content_side(
        self,
        model: type[Any],
        vault_id: UUID,
        folder_id: UUID,
        sort: Sort,
        direction: Direction,
        after: CursorPosition | None,
        limit: int,
    ) -> list[FolderContent]:
        is_folder = model is FolderRow
        if after is not None and after.rank > (0 if is_folder else 1):
            return []
        name_key = model.name_key.collate("C")
        if sort == "name":
            sort_value = name_key
        elif sort == "alter":
            sort_value = (
                cast(literal(None), String)
                if is_folder
                else FileRow.alter_key.collate("C")
            )
        elif sort == "type":
            sort_value = (
                literal("Folder") if is_folder else FileRow.content_type.collate("C")
            )
        elif sort == "size":
            sort_value = (
                cast(literal(None), BigInteger) if is_folder else FileRow.size_bytes
            )
        else:
            sort_value = model.modified_at
        null_rank = case((sort_value.is_(None), 1), else_=0)
        statement = select(model, sort_value, null_rank).where(
            model.vault_id == vault_id,
            (model.parent_id if is_folder else model.folder_id) == folder_id,
            model.deleted_at.is_(None),
        )
        if after is not None and after.rank == (0 if is_folder else 1):
            statement = statement.where(
                _seek(sort_value, null_rank, name_key, model.id, after, direction)
            )
        value_order = sort_value.asc() if direction == "asc" else sort_value.desc()
        statement = statement.order_by(
            null_rank.asc(), value_order.nulls_last(), name_key.asc(), model.id.asc()
        ).limit(limit)
        contents: list[FolderContent] = []
        for raw_row, value, null in self._session.execute(statement):
            row: Any = raw_row
            content_type = "Folder" if is_folder else row.content_type
            contents.append(
                FolderContent(
                    "folder" if is_folder else "file",
                    row.id,
                    row.name,
                    row.name_key,
                    None if is_folder else row.alter,
                    content_type,
                    None if is_folder else row.size_bytes,
                    row.modified_at,
                    value,
                    null,
                )
            )
        return contents


def _seek(
    sort_value: Any,
    null_rank: Any,
    name_key: Any,
    item_id: Any,
    after: CursorPosition,
    direction: Direction,
) -> Any:
    same_group = null_rank == after.null_rank
    ties = or_(
        name_key > after.name_key,
        and_(name_key == after.name_key, item_id > after.item_id),
    )
    if after.null_rank:
        within = and_(same_group, ties)
    else:
        comparison = (
            sort_value > after.value if direction == "asc" else sort_value < after.value
        )
        within = and_(
            same_group, or_(comparison, and_(sort_value == after.value, ties))
        )
    return or_(null_rank > after.null_rank, within)
