from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from tests.persistence.test_file_repository import seed

from twin.adapters.persistence.models import FolderRow, UserRow, VaultRow
from twin.adapters.persistence.repositories import (
    SqlFileRepository,
    SqlFolderStorage,
    SqlUnitOfWork,
    SqlVaultRepository,
)
from twin.application.ports.folder_repository import FolderRepository
from twin.domain.files import FolderNotFound
from twin.domain.folders import FolderCycle, FolderNameTaken, RootFolderProtected
from twin.domain.names import FolderName
from twin.domain.vault import Folder

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def child(vault: UUID, parent: UUID, name: str) -> Folder:
    return Folder(uuid4(), vault, parent, FolderName(name), NOW, NOW)


def test_live_keys_and_deleted_destinations(db_session: Session) -> None:
    files = SqlFileRepository(db_session)
    folders = FolderRepository(SqlFolderStorage(db_session))
    file, other = seed(db_session), seed(db_session)
    vault, root = file.vault_id, file.folder_id
    files.add(file)
    docs = folders.add(child(vault, root, file.name.value))
    assert folders.get(vault, docs.id) == docs
    assert folders.get(other.vault_id, docs.id) is None
    equivalent = child(vault, root, "CAFÉ.PDF")
    with pytest.raises(FolderNameTaken):
        folders.add(equivalent)
    folders.add(child(other.vault_id, other.folder_id, equivalent.name.value))
    branch = folders.add(child(vault, root, "Branch"))
    folders.add(child(vault, branch.id, equivalent.name.value))
    with pytest.raises(IntegrityError, match="pk_folders"):
        folders.add(replace(docs, name=FolderName("Another")))
    db_session.execute(
        update(FolderRow).where(FolderRow.id == docs.id).values(deleted_at=NOW)
    )
    assert folders.get(vault, docs.id) is None
    assert SqlVaultRepository(db_session).get_folder(vault, docs.id) is None
    with pytest.raises(FolderNotFound):
        files.add(replace(file, folder_id=docs.id))
    with pytest.raises(FolderNotFound):
        folders.add(child(vault, docs.id, "Below"))
    folders.add(equivalent)


def test_guarded_changes_preserve_tree_on_refusal(db_session: Session) -> None:
    folders = FolderRepository(SqlFolderStorage(db_session))
    file, other = seed(db_session), seed(db_session)
    vault, root = file.vault_id, file.folder_id
    a = folders.add(child(vault, root, "A"))
    b = folders.add(child(vault, a.id, "B"))
    c = folders.add(child(vault, b.id, "C"))
    for dest in (a.id, c.id):
        with pytest.raises(FolderCycle):
            folders.change(vault, a.id, parent_id=dest, at=NOW)
    with pytest.raises(RootFolderProtected):
        folders.change(vault, root, name=FolderName("Other"), at=NOW)
    with pytest.raises(RootFolderProtected):
        folders.change(vault, root, parent_id=c.id, at=NOW)
    with pytest.raises(FolderNotFound):
        folders.change(vault, a.id, parent_id=other.folder_id, at=NOW)
    with pytest.raises(FolderNotFound):
        folders.change(vault, root, parent_id=other.folder_id, at=NOW)
    with pytest.raises(FolderNameTaken) as clash:
        folders.change(vault, c.id, parent_id=root, name=FolderName("a"), at=NOW)
    assert clash.value.__cause__ is None  # rejected before the database update
    assert [folders.get(vault, x.id) for x in [a, b, c]] == [a, b, c]
    later = NOW + timedelta(days=1)
    folders.change(vault, c.id, parent_id=root, name=FolderName("c"), at=later)
    moved = folders.get(vault, c.id)
    assert moved
    assert moved.name.value == "c"
    assert moved.parent_id == root
    assert moved.modified_at == later


def test_database_guards_root_and_self_links(db_session: Session) -> None:
    file = seed(db_session)
    changes: list[tuple[dict[str, object], str]] = [
        ({"deleted_at": NOW}, "ck_folders_live_root"),
        ({"parent_id": file.folder_id}, "ck_folders_not_self"),
    ]
    for change, constraint in changes:
        with pytest.raises(IntegrityError, match=constraint), db_session.begin_nested():
            db_session.execute(
                update(FolderRow).where(FolderRow.id == file.folder_id).values(change)
            )


def test_racing_siblings_leave_one_winner_and_a_usable_session(
    test_database_url: str,
) -> None:
    engine = create_engine(
        test_database_url, connect_args={"options": "-c lock_timeout=5000"}
    )
    factory = sessionmaker(engine)
    with factory.begin() as session:
        file = seed(session)
        vault, root = file.vault_id, file.folder_id
        owner = session.scalar(select(VaultRow.owner_id).where(VaultRow.id == vault))

    ready = Barrier(2, timeout=10)

    def create(name: str) -> Folder | FolderNameTaken:
        with SqlUnitOfWork(factory) as uow:
            ready.wait()
            try:
                created = uow.folders.add(child(vault, root, name))
            except FolderNameTaken as error:
                assert uow.folders.get(vault, root) is not None
                return error
            uow.commit()
            return created

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(create, (" Straße", "STRASSE")))
        [winner] = [r for r in results if isinstance(r, Folder)]
        [loser] = [r for r in results if isinstance(r, FolderNameTaken)]
        assert loser.code == "folder_name_taken"
        assert isinstance(loser.__cause__, IntegrityError)
        with factory() as session:
            assert session.scalars(
                select(FolderRow.id).where(FolderRow.parent_id == root)
            ).all() == [winner.id]
    finally:
        with factory.begin() as session:
            session.execute(delete(FolderRow).where(FolderRow.vault_id == vault))
            session.execute(delete(VaultRow).where(VaultRow.id == vault))
            session.execute(delete(UserRow).where(UserRow.id == owner))
        engine.dispose()


def test_broken_chain_aborts_prior_writes_in_the_unit_of_work(
    db_session: Session,
) -> None:
    file = seed(db_session)
    vault, root = file.vault_id, file.folder_id
    folders = FolderRepository(SqlFolderStorage(db_session))
    a = folders.add(child(vault, root, "A"))
    b = folders.add(child(vault, a.id, "B"))
    db_session.execute(
        update(FolderRow).where(FolderRow.id == a.id).values(parent_id=b.id)
    )
    factory = sessionmaker(
        bind=db_session.connection(), join_transaction_mode="create_savepoint"
    )
    source = child(vault, root, "Source")
    with SqlUnitOfWork(factory) as uow:
        uow.folders.add(source)
        with pytest.raises(FolderCycle):
            uow.folders.change(vault, source.id, parent_id=a.id, at=NOW)
    assert folders.get(vault, source.id) is None


def test_default_name_reuses_first_live_gap(db_session: Session) -> None:
    folders = FolderRepository(SqlFolderStorage(db_session))
    file = seed(db_session)
    vault, root = file.vault_id, file.folder_id
    assert folders.default_name(vault, root).value == "New folder"
    first = folders.add(child(vault, root, " NEW FOLDER"))
    folders.add(child(vault, first.id, "New folder (2)"))
    folders.add(child(vault, root, "New folder (3)"))
    assert folders.default_name(vault, root).value == "New folder (2)"
    second = folders.add(child(vault, root, "New folder (2)"))
    assert folders.default_name(vault, root).value == "New folder (4)"
    db_session.execute(
        update(FolderRow).where(FolderRow.id == second.id).values(deleted_at=NOW)
    )
    assert folders.default_name(vault, root).value == "New folder (2)"
