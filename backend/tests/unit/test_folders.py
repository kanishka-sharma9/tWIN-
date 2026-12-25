from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from twin.domain.files import FolderNotFound
from twin.domain.folders import (
    FolderCycle,
    RootFolderProtected,
    check_destination,
    require_child,
)
from twin.domain.names import FolderName
from twin.domain.vault import Folder

NOW = datetime.now(UTC)


def test_root_is_protected_but_is_a_valid_destination() -> None:
    root = Folder(uuid4(), uuid4(), None, FolderName("Home"), NOW, NOW)
    with pytest.raises(RootFolderProtected):
        require_child(root)
    check_destination(root.vault_id, uuid4(), root.id, {root.id: root}.get)


def test_destination_must_reach_a_live_root_without_crossing_the_source() -> None:
    vault, source, parent, dest = uuid4(), uuid4(), uuid4(), uuid4()
    child = Folder(dest, vault, parent, FolderName("Docs"), NOW, NOW)
    chain = {dest: child}
    with pytest.raises(FolderNotFound):
        check_destination(vault, source, dest, chain.get)
    for link in (dest, source):
        chain[parent] = replace(child, id=parent, parent_id=link)
        with pytest.raises(FolderCycle):
            check_destination(vault, source, dest, chain.get)
    for root in (replace(child, vault_id=uuid4()), replace(child, deleted_at=NOW)):
        chain[parent] = replace(root, id=parent, parent_id=None)
        with pytest.raises(FolderNotFound):
            check_destination(vault, source, dest, chain.get)


def test_memory_tree_publishes_only_committed_changes() -> None:
    from tests.fakes.memory import MemoryStore, MemoryUnitOfWork

    from twin.domain.folders import FolderNameTaken

    store = MemoryStore()
    root = Folder(uuid4(), uuid4(), None, FolderName("Home"), NOW, NOW)
    store.folders.append(root)
    child = replace(root, id=uuid4(), parent_id=root.id, name=FolderName("Docs"))
    with MemoryUnitOfWork(store) as uow:
        uow.folders.add(child)
        with pytest.raises(FolderNameTaken):
            uow.folders.add(replace(child, id=uuid4(), name=FolderName("DOCS")))
        uow.commit()
    with MemoryUnitOfWork(store) as uow:
        uow.folders.change(root.vault_id, child.id, name=FolderName("Photos"), at=NOW)
    assert store.folders == [root, child]


@pytest.mark.parametrize("deleted_at", [None, NOW])
def test_memory_insert_rejects_foreign_ids_even_if_deleted(
    deleted_at: datetime | None,
) -> None:
    from tests.fakes.memory import MemoryStore, MemoryUnitOfWork

    store = MemoryStore()
    home = Folder(uuid4(), uuid4(), None, FolderName("Home"), NOW, NOW)
    foreign_root = replace(home, id=uuid4(), vault_id=uuid4())
    foreign = replace(
        foreign_root, id=uuid4(), parent_id=foreign_root.id, deleted_at=deleted_at
    )
    store.folders.extend([home, foreign_root, foreign])
    with MemoryUnitOfWork(store) as uow:
        with pytest.raises(ValueError, match="Duplicate folder ID"):
            uow.folders.add(replace(home, id=foreign.id, parent_id=home.id))
        uow.commit()
    assert store.folders == [home, foreign_root, foreign]
