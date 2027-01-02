from collections.abc import Collection, Generator
from contextlib import contextmanager
from datetime import datetime
from types import TracebackType
from typing import Self
from uuid import UUID

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from twin.adapters.persistence.blobs import SqlBlobStore
from twin.adapters.persistence.folder_reads import SqlFolderReadRepository
from twin.adapters.persistence.models import (
    FileRow,
    FolderRow,
    RefreshTokenRow,
    UserRow,
    VaultRow,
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
from twin.domain.names import Alter, FileName, FolderName
from twin.domain.session import RefreshToken
from twin.domain.vault import CurrentVault, EmailTaken, Folder, User, Vault

EMAIL_INDEX = "uq_users_email_lower"


def _constraint(error: IntegrityError) -> str | None:
    diag = getattr(error.orig, "diag", None)
    name = getattr(diag, "constraint_name", None)
    return name if isinstance(name, str) else None


def _user(row: UserRow) -> User:
    return User(
        row.id, Email(row.email), row.password_hash, row.google_subject, row.created_at
    )


def _refresh_token(row: RefreshTokenRow) -> RefreshToken:
    return RefreshToken(
        row.id,
        row.user_id,
        row.token_hash,
        row.family_id,
        row.expires_at,
        row.revoked_at,
        row.replaced_by,
        row.created_at,
    )


def _folder(row: FolderRow) -> Folder:
    return Folder(
        row.id,
        row.vault_id,
        row.parent_id,
        FolderName(row.name),
        row.created_at,
        row.modified_at,
        row.deleted_at,
    )


class SqlUserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, user: User) -> None:
        self._session.add(
            UserRow(
                id=user.id,
                email=user.email.value,
                password_hash=user.password_hash,
                google_subject=user.google_subject,
                created_at=user.created_at,
            )
        )
        try:
            self._session.flush()
        except IntegrityError as error:
            if _constraint(error) == EMAIL_INDEX:
                raise EmailTaken(
                    "An account with this email already exists.",
                    details={"field": "email"},
                ) from error
            raise

    def get_by_email(self, email: Email) -> User | None:
        row = self._session.scalar(
            select(UserRow).where(func.lower(UserRow.email) == email.key)
        )
        return _user(row) if row else None

    def get_by_id(self, user_id: UUID) -> User | None:
        row = self._session.get(UserRow, user_id)
        return _user(row) if row else None

    def get_by_google_subject(self, subject: str) -> User | None:
        row = self._session.scalar(
            select(UserRow).where(UserRow.google_subject == subject)
        )
        return _user(row) if row else None

    def set_password_hash(self, user_id: UUID, password_hash: str) -> None:
        self._session.execute(
            update(UserRow)
            .where(UserRow.id == user_id)
            .values(password_hash=password_hash)
        )


class SqlRefreshTokenRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, token: RefreshToken) -> None:
        self._session.add(
            RefreshTokenRow(
                id=token.id,
                user_id=token.user_id,
                token_hash=token.token_hash,
                family_id=token.family_id,
                expires_at=token.expires_at,
                revoked_at=token.revoked_at,
                replaced_by=token.replaced_by,
                created_at=token.created_at,
            )
        )
        self._session.flush()

    def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        row = self._session.scalar(
            select(RefreshTokenRow)
            .where(RefreshTokenRow.token_hash == token_hash)
            .with_for_update()
        )
        return _refresh_token(row) if row else None

    def mark_replaced(self, token_id: UUID, replaced_by: UUID) -> None:
        self._session.execute(
            update(RefreshTokenRow)
            .where(RefreshTokenRow.id == token_id)
            .values(replaced_by=replaced_by)
        )

    def revoke_family(self, family_id: UUID, at: datetime) -> None:
        self._session.execute(
            update(RefreshTokenRow)
            .where(
                RefreshTokenRow.family_id == family_id,
                RefreshTokenRow.revoked_at.is_(None),
            )
            .values(revoked_at=at)
        )

    def revoke_user_families(
        self, user_id: UUID, except_family: UUID | None, at: datetime
    ) -> None:
        conditions = [
            RefreshTokenRow.user_id == user_id,
            RefreshTokenRow.revoked_at.is_(None),
        ]
        if except_family is not None:
            conditions.append(RefreshTokenRow.family_id != except_family)
        self._session.execute(
            update(RefreshTokenRow).where(*conditions).values(revoked_at=at)
        )


class SqlVaultRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, vault: Vault, root: Folder) -> None:
        self._session.add(
            VaultRow(id=vault.id, owner_id=vault.owner_id, created_at=vault.created_at)
        )
        self._session.flush()
        self._session.add(
            FolderRow(
                id=root.id,
                vault_id=root.vault_id,
                parent_id=root.parent_id,
                name=root.name.value,
                name_key=root.name.key,
                modified_at=root.modified_at,
                created_at=root.created_at,
            )
        )
        self._session.flush()

    def get_current(self, owner_id: UUID) -> CurrentVault | None:
        row = self._session.execute(
            select(VaultRow.id, FolderRow.id)
            .join(FolderRow, FolderRow.vault_id == VaultRow.id)
            .where(VaultRow.owner_id == owner_id, FolderRow.parent_id.is_(None))
        ).one_or_none()
        return CurrentVault(row[0], owner_id, row[1]) if row else None

    def get_folder(self, vault_id: UUID, folder_id: UUID) -> Folder | None:
        row = self._session.scalar(
            select(FolderRow)
            .execution_options(populate_existing=True)
            .where(
                FolderRow.id == folder_id,
                FolderRow.vault_id == vault_id,
                FolderRow.deleted_at.is_(None),
            )
        )
        return _folder(row) if row else None


class SqlFolderStorage:
    def __init__(self, session: Session) -> None:
        self._session = session

    def lock(self, vault_id: UUID) -> None:
        locked = self._session.scalar(
            select(VaultRow.id).where(VaultRow.id == vault_id).with_for_update()
        )
        if locked is None:
            raise FolderNotFound("Folder not found.")

    def get(self, vault_id: UUID, folder_id: UUID) -> Folder | None:
        return SqlVaultRepository(self._session).get_folder(vault_id, folder_id)

    @contextmanager
    def _write(self) -> Generator[None]:
        try:
            with self._session.begin_nested():
                yield
                self._session.flush()
        except IntegrityError as error:
            if (
                _constraint(error) != "uq_folders_live_sibling"
                or getattr(error.orig, "sqlstate", None) != "23505"
            ):
                raise
            raise FolderNameTaken("A folder with this name already exists.") from error

    def child_keys(self, vault_id: UUID, parent_id: UUID, prefix: str) -> set[str]:
        return set(
            self._session.scalars(
                select(FolderRow.name_key).where(
                    FolderRow.vault_id == vault_id,
                    FolderRow.parent_id == parent_id,
                    FolderRow.deleted_at.is_(None),
                    FolderRow.name_key.startswith(prefix, autoescape=True),
                )
            )
        )

    def insert(self, folder: Folder) -> None:
        with self._write():
            self._session.add(
                FolderRow(
                    id=folder.id,
                    vault_id=folder.vault_id,
                    parent_id=folder.parent_id,
                    name=folder.name.value,
                    name_key=folder.name.key,
                    created_at=folder.created_at,
                    modified_at=folder.modified_at,
                )
            )

    def update(self, folder: Folder) -> None:
        sibling = self._session.scalar(
            select(FolderRow.id).where(
                FolderRow.vault_id == folder.vault_id,
                FolderRow.parent_id == folder.parent_id,
                FolderRow.name_key == folder.name.key,
                FolderRow.deleted_at.is_(None),
                FolderRow.id != folder.id,
            )
        )
        if sibling is not None:
            raise FolderNameTaken("A folder with this name already exists.")
        # The unique index still decides any conflict after the lookup.
        with self._write():
            self._session.execute(
                update(FolderRow)
                .where(
                    FolderRow.vault_id == folder.vault_id,
                    FolderRow.id == folder.id,
                    FolderRow.parent_id.is_not(None),
                    FolderRow.deleted_at.is_(None),
                )
                .values(
                    parent_id=folder.parent_id,
                    name=folder.name.value,
                    name_key=folder.name.key,
                    modified_at=folder.modified_at,
                )
            )


class SqlFileRepository:
    def used_bytes(self, vault_id: UUID) -> int:
        return int(
            self._session.scalar(
                select(func.sum(FileRow.size_bytes)).where(
                    FileRow.vault_id == vault_id, FileRow.blob_id.is_not(None)
                )
            )
            or 0
        )

    def __init__(self, session: Session) -> None:
        self._session = session

    def find_conflicts(
        self, vault_id: UUID, pairs: Collection[Pair]
    ) -> dict[Pair, FileConflict]:
        keys = {(name.key, alter.key) for name, alter in pairs}
        if not keys:
            return {}
        rows = self._session.scalars(
            select(FileRow).where(
                FileRow.vault_id == vault_id,
                FileRow.deleted_at.is_(None),
                tuple_(FileRow.name_key, FileRow.alter_key).in_(keys),
            )
        )
        files = [
            FileIdentity(
                row.id,
                vault_id,
                row.folder_id,
                FileName(row.name),
                Alter(row.alter),
                row.created_at,
            )
            for row in rows
        ]
        folders = self._ancestors(vault_id, {file.folder_id for file in files})
        return {file.pair: FileConflict.locate(file, folders) for file in files}

    def _ancestors(self, vault_id: UUID, ids: set[UUID]) -> dict[UUID, Folder]:
        # One query per level across the batch, even when files share ancestors.
        folders: dict[UUID, Folder] = {}
        while ids:
            rows = self._session.scalars(
                select(FolderRow).where(
                    FolderRow.vault_id == vault_id,
                    FolderRow.id.in_(ids),
                    FolderRow.deleted_at.is_(None),
                )
            )
            parents: set[UUID] = set()
            for row in rows:
                folders[row.id] = _folder(row)
                if row.parent_id is not None:
                    parents.add(row.parent_id)
            ids = parents - folders.keys()
        return folders

    def add(self, file: FileIdentity) -> FileIdentity:
        if (
            SqlVaultRepository(self._session).get_folder(file.vault_id, file.folder_id)
            is None
        ):
            raise FolderNotFound("Folder not found.")
        conflict = self.find_conflicts(file.vault_id, [file.pair]).get(file.pair)
        if conflict:
            raise PairTaken(conflict)

        row = FileRow(
            blob_id=file.content.blob_id if file.content else None,
            size_bytes=file.content.size_bytes if file.content else None,
            content_type=file.content.content_type if file.content else None,
            id=file.id,
            vault_id=file.vault_id,
            folder_id=file.folder_id,
            name=file.name.value,
            alter=file.alter.value,
            name_key=file.name.key,
            alter_key=file.alter.key,
            created_at=file.created_at,
            modified_at=file.created_at,
        )
        try:
            # Roll back just the failed INSERT before looking up a concurrent winner.
            with self._session.begin_nested():
                self._session.add(row)
                self._session.flush()
        except IntegrityError as error:
            if _constraint(error) != "uq_files_live_pair":
                raise
            winner = self.find_conflicts(file.vault_id, [file.pair]).get(file.pair)
            raise PairTaken(winner) from error
        return file


class SqlUnitOfWork:
    """One database transaction; closing it without `commit()` rolls back."""

    def blobs(self, vault_id: UUID) -> SqlBlobStore:
        return SqlBlobStore(self._session, vault_id)

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session = session_factory()
        self.folders = FolderRepository(SqlFolderStorage(self._session))
        self.files = SqlFileRepository(self._session)
        self.folder_reads = SqlFolderReadRepository(self._session)
        self._users = SqlUserRepository(self._session)
        self._vaults = SqlVaultRepository(self._session)
        self._refresh_tokens = SqlRefreshTokenRepository(self._session)

    @property
    def users(self) -> SqlUserRepository:
        return self._users

    @property
    def refresh_tokens(self) -> SqlRefreshTokenRepository:
        return self._refresh_tokens

    @property
    def vaults(self) -> SqlVaultRepository:
        return self._vaults

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._session.rollback()
        self._session.close()

    def commit(self) -> None:
        self._session.commit()
