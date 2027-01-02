from types import TracebackType
from typing import Protocol, Self
from uuid import UUID

from twin.application.ports.blob_store import BlobStore
from twin.application.ports.file_repository import FileRepository
from twin.application.ports.folder_read_repository import FolderReadRepository
from twin.application.ports.folder_repository import FolderRepository
from twin.application.ports.refresh_token_repository import RefreshTokenRepository
from twin.application.ports.user_repository import UserRepository
from twin.application.ports.vault_repository import VaultRepository


class UnitOfWork(Protocol):
    """One transaction. Leaving the block without `commit()` rolls everything back."""

    def blobs(self, vault_id: UUID) -> BlobStore: ...

    @property
    def files(self) -> FileRepository: ...

    @property
    def folders(self) -> FolderRepository: ...

    @property
    def folder_reads(self) -> FolderReadRepository: ...

    @property
    def users(self) -> UserRepository: ...

    @property
    def refresh_tokens(self) -> RefreshTokenRepository: ...

    @property
    def vaults(self) -> VaultRepository: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None: ...
