"""Guard tree writes consistently across persistence adapters."""

from dataclasses import replace
from datetime import datetime
from typing import Protocol
from uuid import UUID

from twin.domain.files import FolderNotFound
from twin.domain.folders import check_destination, require_child
from twin.domain.names import FolderName
from twin.domain.vault import Folder


class FolderStorage(Protocol):
    def lock(self, vault_id: UUID) -> None: ...
    def get(self, vault_id: UUID, folder_id: UUID) -> Folder | None: ...
    def child_keys(self, vault_id: UUID, parent_id: UUID, prefix: str) -> set[str]: ...
    def insert(self, folder: Folder) -> None: ...
    def update(self, folder: Folder) -> None: ...


class FolderRepository:
    def __init__(self, storage: FolderStorage) -> None:
        self._storage = storage

    def lock(self, vault_id: UUID) -> None:
        """Lock before any read used to decide a write, including default name allocation."""
        self._storage.lock(vault_id)

    def get(self, vault_id: UUID, folder_id: UUID) -> Folder | None:
        return self._storage.get(vault_id, folder_id)

    def default_name(self, vault_id: UUID, parent_id: UUID) -> FolderName:
        """Hold the vault lock until the caller commits the new child."""
        self.lock(vault_id)
        base = FolderName("New folder")
        taken = self._storage.child_keys(vault_id, parent_id, base.key)
        candidate = base
        suffix = 2
        while candidate.key in taken:
            candidate = FolderName(f"{base.value} ({suffix})")
            suffix += 1
        return candidate

    def _check(self, folder: Folder, parent_id: UUID) -> None:
        check_destination(
            folder.vault_id,
            folder.id,
            parent_id,
            lambda key: self.get(folder.vault_id, key),
        )

    def add(self, folder: Folder) -> Folder:
        self.lock(folder.vault_id)
        self._check(folder, require_child(folder))
        if folder.deleted_at is not None:
            raise FolderNotFound("Folder not found.")
        self._storage.insert(folder)
        return folder

    def change(
        self,
        vault_id: UUID,
        folder_id: UUID,
        *,
        at: datetime,
        parent_id: UUID | None = None,
        name: FolderName | None = None,
    ) -> Folder:
        """Apply rename and reparent together. Omission preserves the stored value."""
        self.lock(vault_id)
        folder = self.get(vault_id, folder_id)
        if folder is None:
            raise FolderNotFound("Folder not found.")
        # A missing destination takes precedence even for Home. For children
        # the ancestry walk below already checks that destination.
        if (
            folder.parent_id is None
            and parent_id is not None
            and self.get(vault_id, parent_id) is None
        ):
            raise FolderNotFound("Folder not found.")
        previous = require_child(folder)
        destination = parent_id if parent_id is not None else previous
        self._check(folder, destination)
        final = name if name is not None else folder.name
        if destination == previous and final.value == folder.name.value:
            return folder
        changed = replace(folder, parent_id=destination, name=final, modified_at=at)
        self._storage.update(changed)
        return changed
