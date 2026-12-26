import base64
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken

from twin.application.ports.folder_read_repository import (
    CursorPosition,
    Direction,
    FolderChild,
    FolderContent,
    FolderReadRepository,
    Sort,
)
from twin.application.ports.unit_of_work import UnitOfWork
from twin.domain.errors import DomainError
from twin.domain.files import FolderNotFound
from twin.domain.vault import CurrentVault


class InvalidFolderCursor(DomainError):
    code = "validation_error"

    def __init__(self) -> None:
        super().__init__(
            "Cursor is invalid for this request.",
            details={"fields": [{"field": "cursor", "reason": "invalid_cursor"}]},
        )


@dataclass(frozen=True)
class ListingPage:
    items: list[FolderChild]
    next_cursor: str | None


@dataclass(frozen=True)
class ContentsPage:
    items: list[FolderContent]
    next_cursor: str | None
    breadcrumbs: list[tuple[UUID, str]]


class FolderCursorCodec:
    def __init__(self, secret: str) -> None:
        key = hashlib.sha256(secret.encode("utf-8")).digest()
        self._cipher = Fernet(base64.urlsafe_b64encode(key))

    def encode(self, position: CursorPosition) -> str:
        value = (
            position.value.isoformat()
            if isinstance(position.value, datetime)
            else position.value
        )
        data: dict[str, object] = {
            "v": 1,
            "route": position.route,
            "vault": str(position.vault_id),
            "folder": str(position.folder_id),
            "sort": position.sort,
            "direction": position.direction,
            "rank": position.rank,
            "null": position.null_rank,
            "name_key": position.name_key,
            "id": str(position.item_id),
        }
        # Children and name-sorted contents already carry this value as name_key.
        if position.route == "contents" and position.sort != "name":
            data["value"] = value
        return self._cipher.encrypt(
            json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ).decode("ascii")

    def decode(
        self,
        token: str,
        *,
        route: Literal["children", "contents"],
        vault_id: UUID,
        folder_id: UUID,
        sort: Sort | None,
        direction: Direction | None,
    ) -> CursorPosition:
        try:
            if len(token) > 4096:
                raise ValueError
            token_bytes = token.encode("ascii")
            token_payload = base64.urlsafe_b64decode(
                token_bytes + b"=" * (-len(token_bytes) % 4)
            )
            if base64.urlsafe_b64encode(token_payload) != token_bytes:
                raise ValueError
            data = json.loads(self._cipher.decrypt(token_bytes))
            if (
                data["v"] != 1
                or data["route"] != route
                or data["vault"] != str(vault_id)
                or data["folder"] != str(folder_id)
                or data["sort"] != sort
                or data["direction"] != direction
                or type(data["rank"]) is not int
                or data["rank"] not in (0, 1)
                or type(data["null"]) is not int
                or data["null"] not in (0, 1)
                or not isinstance(data["name_key"], str)
            ):
                raise ValueError
            item_id = UUID(data["id"])
            value = data.get("value", data["name_key"])
            if route == "children":
                if data["rank"] != 0 or data["null"] != 0 or not isinstance(value, str):
                    raise ValueError
            elif data["null"] == 1:
                if value is not None:
                    raise ValueError
            elif sort == "size":
                if not isinstance(value, int) or isinstance(value, bool):
                    raise ValueError
            elif sort == "modified":
                if not isinstance(value, str):
                    raise ValueError
                value = datetime.fromisoformat(value)
            elif not isinstance(value, str):
                raise ValueError
            return CursorPosition(
                route,
                vault_id,
                folder_id,
                sort,
                direction,
                data["rank"],
                data["null"],
                value,
                data["name_key"],
                item_id,
            )
        except (ValueError, TypeError, KeyError, UnicodeError, InvalidToken) as error:
            raise InvalidFolderCursor() from error


class FolderReads:
    def __init__(self, codec: FolderCursorCodec) -> None:
        self._codec = codec

    def children(
        self,
        uow: UnitOfWork,
        vault: CurrentVault,
        folder_id: UUID,
        cursor: str | None,
        limit: int,
    ) -> ListingPage:
        self._require_folder(uow.folder_reads, vault.id, folder_id)
        after = self._decode(cursor, "children", vault.id, folder_id, None, None)
        rows = uow.folder_reads.children(vault.id, folder_id, after, limit + 1)
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more:
            last = items[-1]
            next_cursor = self._codec.encode(
                CursorPosition(
                    "children",
                    vault.id,
                    folder_id,
                    None,
                    None,
                    0,
                    0,
                    last.name_key,
                    last.name_key,
                    last.id,
                )
            )
        return ListingPage(items, next_cursor)

    def contents(
        self,
        uow: UnitOfWork,
        vault: CurrentVault,
        folder_id: UUID,
        cursor: str | None,
        limit: int,
        sort: Sort,
        direction: Direction,
    ) -> ContentsPage:
        self._require_folder(uow.folder_reads, vault.id, folder_id)
        after = self._decode(cursor, "contents", vault.id, folder_id, sort, direction)
        rows = uow.folder_reads.contents(
            vault.id, folder_id, sort, direction, after, limit + 1
        )
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more:
            last = items[-1]
            next_cursor = self._codec.encode(
                CursorPosition(
                    "contents",
                    vault.id,
                    folder_id,
                    sort,
                    direction,
                    0 if last.kind == "folder" else 1,
                    last.null_rank,
                    last.sort_value,
                    last.name_key,
                    last.id,
                )
            )
        return ContentsPage(
            items, next_cursor, uow.folder_reads.breadcrumbs(vault.id, folder_id)
        )

    @staticmethod
    def _require_folder(
        repository: FolderReadRepository, vault_id: UUID, folder_id: UUID
    ) -> None:
        if not repository.get_live_folder(vault_id, folder_id):
            raise FolderNotFound("Folder not found.")

    def _decode(
        self,
        cursor: str | None,
        route: Literal["children", "contents"],
        vault_id: UUID,
        folder_id: UUID,
        sort: Sort | None,
        direction: Direction | None,
    ) -> CursorPosition | None:
        if cursor is None:
            return None
        return self._codec.decode(
            cursor,
            route=route,
            vault_id=vault_id,
            folder_id=folder_id,
            sort=sort,
            direction=direction,
        )
