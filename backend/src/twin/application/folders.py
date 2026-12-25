from uuid import UUID, uuid4

from twin.application.ports.clock import Clock
from twin.application.ports.unit_of_work import UnitOfWork
from twin.domain.files import FolderNotFound
from twin.domain.names import FolderName
from twin.domain.vault import CurrentVault, Folder


def get_root(uow: UnitOfWork, vault: CurrentVault) -> Folder:
    root = uow.folders.get(vault.id, vault.root_folder_id)
    if root is None:
        raise FolderNotFound("Folder not found.")
    return root


class FolderWrites:
    """Use the same request transaction as the authenticated vault lookup."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    def create(
        self,
        uow: UnitOfWork,
        vault: CurrentVault,
        parent_id: UUID,
        name: FolderName | None,
    ) -> Folder:
        if name is None:
            name = uow.folders.default_name(vault.id, parent_id)
        now = self._clock.now()
        child = Folder(uuid4(), vault.id, parent_id, name, now, now)
        uow.folders.add(child)
        uow.commit()
        return child

    def change(
        self,
        uow: UnitOfWork,
        vault: CurrentVault,
        folder_id: UUID,
        *,
        name: FolderName | None,
        parent_id: UUID | None = None,
    ) -> Folder:
        # Sample the clock only after earlier writes to this vault have committed.
        uow.folders.lock(vault.id)
        folder = uow.folders.change(
            vault.id, folder_id, at=self._clock.now(), name=name, parent_id=parent_id
        )
        uow.commit()
        return folder
