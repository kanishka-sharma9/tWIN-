from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from twin.application.ports.clock import Clock
from twin.application.ports.unit_of_work import UnitOfWork
from twin.domain.errors import DomainError
from twin.domain.files import Content, FileIdentity, Pair, PairTaken
from twin.domain.folders import check_destination


class FileTooLarge(DomainError):
    code = "file_too_large"


class QuotaExceeded(DomainError):
    code = "quota_exceeded"


@dataclass(frozen=True)
class Usage:
    used_bytes: int
    quota_bytes: int
    max_file_bytes: int
    remaining_bytes: int


@dataclass(frozen=True)
class File:
    id: UUID
    folder_id: UUID
    name: str
    alter: str
    size_bytes: int
    content_type: str
    modified_at: datetime


@dataclass(frozen=True)
class Uploads:
    clock: Clock
    limit: int
    quota: int

    def usage(self, uow: UnitOfWork, vault: UUID) -> Usage:
        used = uow.files.used_bytes(vault)
        return Usage(used, self.quota, self.limit, max(0, self.quota - used))

    def check_size(self, size: int) -> None:
        if size > self.limit:
            raise FileTooLarge(
                "Choose a smaller file.", details={"max_file_bytes": self.limit}
            )

    def check_increase(
        self, uow: UnitOfWork, vault: UUID, sizes: Sequence[int]
    ) -> None:
        """For uploads and copies. Caller keeps the vault locked through commit."""
        for size in sizes:
            self.check_size(size)
        usage = self.usage(uow, vault)
        if sum(sizes) > usage.remaining_bytes:
            raise QuotaExceeded(
                "There is not enough storage in this vault.",
                details={"used_bytes": usage.used_bytes, "quota_bytes": self.quota},
            )

    def save(
        self,
        uow: UnitOfWork,
        vault: UUID,
        folder_id: UUID,
        pair: Pair,
        mime: str,
        size: int,
        chunks: Iterable[bytes],
    ) -> File:
        self.check_size(size)
        uow.folders.lock(vault)
        key = uuid4()
        check_destination(
            vault, key, folder_id, lambda folder: uow.folders.get(vault, folder)
        )
        self.check_increase(uow, vault, [size])
        if conflict := uow.files.find_conflicts(vault, [pair]).get(pair):
            raise PairTaken(conflict)
        blob, stored = uow.blobs(vault).store(chunks)
        if stored != size:
            raise OSError("Upload size changed.")
        now = self.clock.now()
        name, alter = pair
        uow.files.add(
            FileIdentity(
                key, vault, folder_id, name, alter, now, Content(blob, size, mime)
            )
        )
        uow.commit()
        return File(key, folder_id, name.value, alter.value, size, mime, now)
