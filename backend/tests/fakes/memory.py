from collections.abc import Collection, Iterable, Iterator
from dataclasses import replace
from datetime import datetime
from functools import cmp_to_key
from types import TracebackType
from typing import Any, Self
from uuid import UUID, uuid4

from twin.application.ports.blob_store import BlobNotFound
from twin.application.ports.folder_read_repository import (
    CursorPosition,
    Direction,
    FolderChild,
    FolderContent,
    Sort,
)
from twin.application.ports.folder_repository import FolderRepository
from twin.domain.email import Email
from twin.domain.files import (
    FileConflict,
    FileIdentity,
    FolderNotFound,
    Pair,
    PairTaken,
)
from twin.domain.folders import FolderNameTaken
from twin.domain.session import RefreshToken
from twin.domain.vault import CurrentVault, EmailTaken, Folder, User, Vault


class MemoryStore:
    """What survives between transactions."""

    def __init__(self) -> None:
        self.blobs: dict[tuple[UUID, UUID], bytes] = {}
        self.files: list[FileIdentity] = []
        self.users: list[User] = []
        self.vaults: list[Vault] = []
        self.folders: list[Folder] = []
        self.refresh_tokens: dict[UUID, RefreshToken] = {}
        self.password_hashes: dict[UUID, str] = {}  # changes waiting for commit


class MemoryUserRepository:
    def __init__(self, store: MemoryStore, pending: MemoryStore) -> None:
        self._store, self._pending = store, pending

    def add(self, user: User) -> None:
        if self.get_by_email(user.email) is not None:
            raise EmailTaken("taken")
        self._pending.users.append(user)

    def _with_changes(self, user: User) -> User:
        new_hash = self._pending.password_hashes.get(user.id)
        return replace(user, password_hash=new_hash) if new_hash else user

    def get_by_email(self, email: Email) -> User | None:
        for user in [*self._store.users, *self._pending.users]:
            if user.email.key == email.key:
                return self._with_changes(user)
        return None

    def get_by_id(self, user_id: UUID) -> User | None:
        for user in [*self._store.users, *self._pending.users]:
            if user.id == user_id:
                return self._with_changes(user)
        return None

    def set_password_hash(self, user_id: UUID, password_hash: str) -> None:
        self._pending.password_hashes[user_id] = password_hash

    def get_by_google_subject(self, subject: str) -> User | None:
        for user in [*self._store.users, *self._pending.users]:
            if user.google_subject == subject:
                return user
        return None


class MemoryRefreshTokenRepository:
    """Works on a copy of the stored tokens; `MemoryUnitOfWork.commit` publishes it."""

    def __init__(self, tokens: dict[UUID, RefreshToken]) -> None:
        self.tokens = tokens

    def add(self, token: RefreshToken) -> None:
        self.tokens[token.id] = token

    def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        for token in self.tokens.values():
            if token.token_hash == token_hash:
                return token
        return None

    def mark_replaced(self, token_id: UUID, replaced_by: UUID) -> None:
        self.tokens[token_id] = replace(self.tokens[token_id], replaced_by=replaced_by)

    def revoke_family(self, family_id: UUID, at: datetime) -> None:
        for token_id, token in list(self.tokens.items()):
            if token.family_id == family_id and token.revoked_at is None:
                self.tokens[token_id] = replace(token, revoked_at=at)

    def revoke_user_families(
        self, user_id: UUID, except_family: UUID | None, at: datetime
    ) -> None:
        for token_id, token in list(self.tokens.items()):
            if (
                token.user_id == user_id
                and token.revoked_at is None
                and token.family_id != except_family
            ):
                self.tokens[token_id] = replace(token, revoked_at=at)


class MemoryVaultRepository:
    def __init__(self, store: MemoryStore, pending: MemoryStore) -> None:
        self._store, self._pending = store, pending

    def add(self, vault: Vault, root: Folder) -> None:
        self._pending.vaults.append(vault)
        self._pending.folders.append(root)

    def get_current(self, owner_id: UUID) -> CurrentVault | None:
        for vault in self._store.vaults:
            if vault.owner_id == owner_id:
                root = next(
                    f
                    for f in self._store.folders
                    if f.vault_id == vault.id and f.parent_id is None
                )
                return CurrentVault(vault.id, owner_id, root.id)
        return None

    def get_folder(self, vault_id: UUID, folder_id: UUID) -> Folder | None:
        return MemoryFolderStorage(self._store, self._pending).get(vault_id, folder_id)


class MemoryFolderStorage:
    def __init__(self, store: MemoryStore, pending: MemoryStore) -> None:
        self._store, self._pending = store, pending

    def lock(self, vault_id: UUID) -> None:
        # Unit tests operate on one in-memory transaction at a time.
        pass

    def live(self, vault_id: UUID) -> dict[UUID, Folder]:
        return {
            folder.id: folder
            for folder in [*self._store.folders, *self._pending.folders]
            if folder.vault_id == vault_id and folder.deleted_at is None
        }

    def get(self, vault_id: UUID, folder_id: UUID) -> Folder | None:
        return self.live(vault_id).get(folder_id)

    def child_keys(self, vault_id: UUID, parent_id: UUID, prefix: str) -> set[str]:
        return {
            folder.name.key
            for folder in self.live(vault_id).values()
            if folder.parent_id == parent_id and folder.name.key.startswith(prefix)
        }

    def insert(self, folder: Folder) -> None:
        if any(
            row.id == folder.id
            for row in [*self._store.folders, *self._pending.folders]
        ):
            raise ValueError("Duplicate folder ID")
        self.update(folder)

    def update(self, folder: Folder) -> None:
        for other in self.live(folder.vault_id).values():
            if (
                other.id != folder.id
                and other.parent_id == folder.parent_id
                and other.name == folder.name
            ):
                raise FolderNameTaken("A folder with this name already exists.")
        self._pending.folders.append(folder)


class MemoryFileRepository:
    def used_bytes(self, vault_id: UUID) -> int:
        return sum(
            f.content.size_bytes
            for f in [*self._store.files, *self._pending.files]
            if f.vault_id == vault_id and f.content
        )

    def __init__(self, store: MemoryStore, pending: MemoryStore) -> None:
        self._store, self._pending = store, pending

    def _folders(self, vault_id: UUID) -> dict[UUID, Folder]:
        return MemoryFolderStorage(self._store, self._pending).live(vault_id)

    def find_conflicts(
        self, vault_id: UUID, pairs: Collection[Pair]
    ) -> dict[Pair, FileConflict]:
        folders = self._folders(vault_id)
        return {
            file.pair: FileConflict.locate(file, folders)
            for file in [*self._store.files, *self._pending.files]
            if file.vault_id == vault_id and file.pair in pairs
        }

    def add(self, file: FileIdentity) -> FileIdentity:
        if file.folder_id not in self._folders(file.vault_id):
            raise FolderNotFound("Folder not found.")
        if conflict := self.find_conflicts(file.vault_id, [file.pair]).get(file.pair):
            raise PairTaken(conflict)
        self._pending.files.append(file)
        return file


class MemoryFolderReadRepository:
    """Store-backed read adapter for unit tests that use MemoryUnitOfWork."""

    def __init__(self, stored: MemoryStore, pending: MemoryStore) -> None:
        self._stored = stored
        self._pending = pending

    def _folders(self) -> list[Folder]:
        by_id = {
            folder.id: folder
            for folder in [*self._stored.folders, *self._pending.folders]
        }
        return list(by_id.values())

    def _files(self) -> list[FileIdentity]:
        return [*self._stored.files, *self._pending.files]

    def get_live_folder(self, vault_id: UUID, folder_id: UUID) -> bool:
        return any(
            folder.vault_id == vault_id
            and folder.id == folder_id
            and folder.deleted_at is None
            for folder in self._folders()
        )

    def breadcrumbs(self, vault_id: UUID, folder_id: UUID) -> list[tuple[UUID, str]]:
        folders = {
            folder.id: folder
            for folder in self._folders()
            if folder.vault_id == vault_id
        }
        result: list[tuple[UUID, str]] = []
        seen: set[UUID] = set()
        current: UUID | None = folder_id
        while current is not None:
            folder = folders.get(current)
            if folder is None or folder.deleted_at is not None or current in seen:
                raise FolderNotFound("Folder not found.")
            result.append((current, folder.name.value))
            seen.add(current)
            current = folder.parent_id
        return list(reversed(result))

    def children(
        self, vault_id: UUID, folder_id: UUID, after: CursorPosition | None, limit: int
    ) -> list[FolderChild]:
        folders = [
            folder
            for folder in self._folders()
            if folder.vault_id == vault_id
            and folder.parent_id == folder_id
            and folder.deleted_at is None
        ]
        result = [
            FolderChild(
                folder.id,
                folder.name.value,
                folder.name.key,
                any(
                    child.vault_id == vault_id
                    and child.parent_id == folder.id
                    and child.deleted_at is None
                    for child in self._folders()
                ),
            )
            for folder in folders
        ]
        result.sort(key=lambda item: (item.name_key.encode("utf-8"), item.id.int))
        if after is not None:
            result = [
                item
                for item in result
                if (item.name_key.encode("utf-8"), item.id.int)
                > (after.name_key.encode("utf-8"), after.item_id.int)
            ]
        return result[:limit]

    def contents(
        self,
        vault_id: UUID,
        folder_id: UUID,
        sort: Sort,
        direction: Direction,
        after: CursorPosition | None,
        limit: int,
    ) -> list[FolderContent]:
        result: list[FolderContent] = []
        for folder in self._folders():
            if (
                folder.vault_id == vault_id
                and folder.parent_id == folder_id
                and folder.deleted_at is None
            ):
                value: str | datetime | int | None = {
                    "name": folder.name.key,
                    "alter": None,
                    "type": "Folder",
                    "size": None,
                    "modified": folder.modified_at,
                }[sort]
                result.append(
                    FolderContent(
                        "folder",
                        folder.id,
                        folder.name.value,
                        folder.name.key,
                        None,
                        "Folder",
                        None,
                        folder.modified_at,
                        value,
                        int(value is None),
                    )
                )
        for file in self._files():
            if file.vault_id == vault_id and file.folder_id == folder_id:
                mime = file.content.content_type if file.content else None
                size = file.content.size_bytes if file.content else None
                value = {
                    "name": file.name.key,
                    "alter": file.alter.key,
                    "type": mime,
                    "size": size,
                    "modified": file.created_at,
                }[sort]
                result.append(
                    FolderContent(
                        "file",
                        file.id,
                        file.name.value,
                        file.name.key,
                        file.alter.value,
                        mime,
                        size,
                        file.created_at,
                        value,
                        int(value is None),
                    )
                )

        def compare(left: FolderContent, right: FolderContent) -> int:
            lrank = 0 if left.kind == "folder" else 1
            rrank = 0 if right.kind == "folder" else 1
            if lrank != rrank:
                return -1 if lrank < rrank else 1
            if left.null_rank != right.null_rank:
                return -1 if left.null_rank < right.null_rank else 1
            if left.null_rank == 0 and left.sort_value != right.sort_value:
                left_value: Any = left.sort_value
                right_value: Any = right.sort_value
                result = -1 if left_value < right_value else 1
                return result if direction == "asc" else -result
            left_tie = (left.name_key.encode("utf-8"), left.id.int)
            right_tie = (right.name_key.encode("utf-8"), right.id.int)
            return (left_tie > right_tie) - (left_tie < right_tie)

        result.sort(key=cmp_to_key(compare))
        if after is not None:

            def follows(item: FolderContent) -> bool:
                return (
                    compare(
                        item,
                        FolderContent(
                            "folder" if after.rank == 0 else "file",
                            after.item_id,
                            after.name_key,
                            after.name_key,
                            None,
                            None,
                            None,
                            item.modified_at,
                            after.value,
                            after.null_rank,
                        ),
                    )
                    > 0
                )

            result = [item for item in result if follows(item)]
        return result[:limit]


class MemoryUnitOfWork:
    """In-memory fake of the `UnitOfWork` port: nothing is stored until `commit()`."""

    def __init__(self, store: MemoryStore) -> None:
        self._store = store
        self._pending = MemoryStore()
        self._blobs = dict(store.blobs)
        self.folders = FolderRepository(MemoryFolderStorage(store, self._pending))
        self.files = MemoryFileRepository(store, self._pending)
        self.folder_reads = MemoryFolderReadRepository(store, self._pending)
        self.users = MemoryUserRepository(store, self._pending)
        self.vaults = MemoryVaultRepository(store, self._pending)
        self.refresh_tokens = MemoryRefreshTokenRepository(dict(store.refresh_tokens))

    def blobs(self, vault_id: UUID) -> MemoryBlobStore:
        return MemoryBlobStore(self._blobs, vault_id, self._store, self._pending)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._clear()

    def commit(self) -> None:
        self._store.blobs = dict(self._blobs)
        self._store.files.extend(self._pending.files)
        self._store.users.extend(self._pending.users)
        self._store.vaults.extend(self._pending.vaults)
        folders = {f.id: f for f in [*self._store.folders, *self._pending.folders]}
        self._store.folders = list(folders.values())
        self._store.refresh_tokens = dict(self.refresh_tokens.tokens)
        self._store.users = [
            replace(u, password_hash=self._pending.password_hashes[u.id])
            if u.id in self._pending.password_hashes
            else u
            for u in self._store.users
        ]
        self._clear()

    def _clear(self) -> None:
        self._blobs = dict(self._store.blobs)
        self._pending.files.clear()
        self._pending.users.clear()
        self._pending.vaults.clear()
        self._pending.folders.clear()
        self._pending.password_hashes.clear()


class MemoryBlobStore:
    def __init__(
        self,
        data: dict[tuple[UUID, UUID], bytes],
        vault: UUID,
        store: MemoryStore,
        pending: MemoryStore,
    ):
        self.data, self.vault = data, vault
        self._store, self._pending = store, pending

    def store(self, chunks: Iterable[bytes]) -> tuple[UUID, int]:
        key = uuid4()
        data = b"".join(chunks)
        self.data[self.vault, key] = data
        return key, len(data)

    def open(self, blob_id: UUID) -> Iterator[bytes]:
        if self.size(blob_id):
            yield self.data[self.vault, blob_id]

    def size(self, blob_id: UUID) -> int:
        try:
            return len(self.data[self.vault, blob_id])
        except KeyError as exc:
            raise BlobNotFound from exc

    def delete(self, blob_id: UUID) -> None:
        self.size(blob_id)
        if any(
            f.content and f.content.blob_id == blob_id and f.vault_id == self.vault
            for f in [*self._store.files, *self._pending.files]
        ):
            raise ValueError("Referenced blob")
        del self.data[self.vault, blob_id]
