"""Rules shared by all folder writers."""

from collections.abc import Callable
from uuid import UUID

from twin.domain.errors import DomainError
from twin.domain.files import FolderNotFound
from twin.domain.vault import Folder


class RootFolderProtected(DomainError):
    code = "root_folder_protected"


class FolderCycle(DomainError):
    code = "folder_cycle"


class FolderNameTaken(DomainError):
    code = "folder_name_taken"


def require_child(folder: Folder) -> UUID:
    if folder.parent_id is None:
        raise RootFolderProtected("Home cannot be changed.")
    return folder.parent_id


def check_destination(
    vault_id: UUID,
    source_id: UUID,
    destination_id: UUID,
    lookup: Callable[[UUID], Folder | None],
) -> None:
    """Follow the destination up to the vault's unique live root under the write lock."""
    seen = {source_id}
    current: UUID | None = destination_id
    while current is not None:
        if current in seen:
            raise FolderCycle("The folder tree would contain a cycle.")
        seen.add(current)
        node = lookup(current)
        if node is None or node.vault_id != vault_id or node.deleted_at is not None:
            raise FolderNotFound("Folder not found.")
        current = node.parent_id
