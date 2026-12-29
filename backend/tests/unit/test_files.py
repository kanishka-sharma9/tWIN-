from datetime import UTC, datetime
from uuid import uuid4

import pytest
from tests.fakes.memory import MemoryStore, MemoryUnitOfWork

from twin.domain.files import FileConflict, FileIdentity, FolderNotFound, PairTaken
from twin.domain.names import Alter, FileName, FolderName
from twin.domain.vault import Folder


def test_conflict_rejects_cycles_and_foreign_ancestors() -> None:
    vault, child, parent = uuid4(), uuid4(), uuid4()
    now = datetime.now(UTC)
    file = FileIdentity(uuid4(), vault, child, FileName("a"), Alter("b"), now)
    folders = {child: Folder(child, vault, parent, FolderName("Photos"), now, now)}
    for invalid in (
        Folder(parent, vault, child, FolderName("Loop"), now, now),
        Folder(parent, uuid4(), None, FolderName("Private"), now, now),
    ):
        folders[parent] = invalid
        with pytest.raises(FolderNotFound):
            FileConflict.locate(file, folders)


def test_vanished_conflict_does_not_expose_stale_details() -> None:
    error = PairTaken(None)
    assert error.code == "pair_taken"
    assert error.details == {}


def test_memory_repository_observes_transaction_boundaries() -> None:
    store = MemoryStore()
    vault, root = uuid4(), uuid4()
    now = datetime.now(UTC)
    store.folders.append(Folder(root, vault, None, FolderName("Home"), now, now))
    file = FileIdentity(uuid4(), vault, root, FileName("a"), Alter("b"), now)
    with MemoryUnitOfWork(store) as uow:
        uow.files.add(file)
        with pytest.raises(PairTaken):
            uow.files.add(file)
    assert store.files == []
    with MemoryUnitOfWork(store) as uow:
        uow.files.add(file)
        uow.commit()
    with MemoryUnitOfWork(store) as uow:
        assert uow.files.find_conflicts(vault, [file.pair]) == {
            file.pair: FileConflict(file.id, "a", "b", "Home")
        }
        assert uow.files.find_conflicts(uuid4(), [file.pair]) == {}
