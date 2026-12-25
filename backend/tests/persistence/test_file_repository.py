from collections.abc import Collection
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from twin.adapters.persistence.models import FileRow, FolderRow, UserRow, VaultRow
from twin.adapters.persistence.repositories import SqlFileRepository, SqlUnitOfWork
from twin.domain.files import (
    FileConflict,
    FileIdentity,
    FolderNotFound,
    Pair,
    PairTaken,
)
from twin.domain.names import Alter, FileName

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def seed(session: Session) -> FileIdentity:
    user, vault, root = uuid4(), uuid4(), uuid4()
    session.add(UserRow(id=user, email=f"{user}@example.com", password_hash="hash"))
    session.flush()
    session.add(VaultRow(id=vault, owner_id=user))
    session.flush()
    session.add(
        FolderRow(
            id=root, vault_id=vault, name="Home", name_key="home", modified_at=NOW
        )
    )
    session.flush()
    return FileIdentity(uuid4(), vault, root, FileName("Café.pdf"), Alter("April"), NOW)


def test_case_distinct_pairs_preserve_case_and_trim_alter(db_session: Session) -> None:
    first = seed(db_session)
    files = SqlFileRepository(db_session)
    lower_name = replace(first, id=uuid4(), name=FileName("café.pdf"))
    lower_alter = replace(first, id=uuid4(), alter=Alter("april  "))
    for file in (first, lower_name, lower_alter):
        files.add(file)

    pairs = [first.pair, lower_name.pair, (first.name, Alter("april"))]
    assert files.find_conflicts(first.vault_id, pairs) == {
        first.pair: FileConflict(first.id, "Café.pdf", "April", "Home"),
        lower_name.pair: FileConflict(lower_name.id, "café.pdf", "April", "Home"),
        lower_alter.pair: FileConflict(lower_alter.id, "Café.pdf", "april", "Home"),
    }
    row = db_session.get(FileRow, lower_alter.id)
    assert row is not None
    assert (row.name_key, row.alter_key, row.alter) == ("Café.pdf", "april", "april")


def test_pair_combinations_and_precheck_across_folders(db_session: Session) -> None:
    root = seed(db_session)
    docs = FolderRow(
        id=uuid4(),
        vault_id=root.vault_id,
        parent_id=root.folder_id,
        name="Docs",
        name_key="docs",
        modified_at=NOW,
    )
    db_session.add(docs)
    db_session.flush()
    first = replace(root, folder_id=docs.id)
    second = replace(root, id=uuid4(), name=FileName("Café.docx"))
    third = replace(root, id=uuid4(), alter=Alter("May"))
    files = SqlFileRepository(db_session)
    for file in [first, second, third]:
        assert files.add(file) == file

    duplicate = replace(
        root, id=uuid4(), name=FileName("Cafe\u0301.pdf"), alter=Alter("April  ")
    )
    assert files.find_conflicts(root.vault_id, [duplicate.pair, second.pair]) == {
        duplicate.pair: FileConflict(first.id, "Café.pdf", "April", "Home/Docs"),
        second.pair: FileConflict(second.id, "Café.docx", "April", "Home"),
    }
    with pytest.raises(PairTaken) as exc:
        files.add(duplicate)
    assert exc.value.__cause__ is None  # Friendly refusal before INSERT.
    assert exc.value.details == {
        "file_id": str(first.id),
        "name": "Café.pdf",
        "alter": "April",
        "folder_path": "Home/Docs",
    }


def test_bin_reuse_and_vault_isolation(db_session: Session) -> None:
    first, other = seed(db_session), seed(db_session)
    files = SqlFileRepository(db_session)
    files.add(first)
    assert files.find_conflicts(other.vault_id, [first.pair]) == {}
    files.add(other)
    db_session.execute(
        update(FileRow).where(FileRow.id == first.id).values(deleted_at=NOW)
    )
    assert files.find_conflicts(first.vault_id, [first.pair]) == {}
    new = replace(first, id=uuid4())
    files.add(new)
    for file in (other, new):
        assert (
            files.find_conflicts(file.vault_id, [file.pair])[file.pair].file_id
            == file.id
        )


def test_foreign_folder_and_ancestor_are_rejected(db_session: Session) -> None:
    first, other = seed(db_session), seed(db_session)
    files = SqlFileRepository(db_session)
    with pytest.raises(FolderNotFound):
        files.add(replace(first, folder_id=other.folder_id))
    files.add(first)
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            update(FileRow)
            .where(FileRow.id == first.id)
            .values(folder_id=other.folder_id)
        )
    with (
        pytest.raises(IntegrityError, match="fk_folders_vault_id_folders"),
        db_session.begin_nested(),
    ):
        db_session.execute(
            update(FolderRow)
            .where(FolderRow.id == first.folder_id)
            .values(parent_id=other.folder_id)
        )
    assert (
        files.find_conflicts(first.vault_id, [first.pair])[first.pair].folder_path
        == "Home"
    )


def test_other_integrity_errors_propagate_and_caller_can_roll_back(
    db_session: Session,
) -> None:
    first = seed(db_session)
    files = SqlFileRepository(db_session)
    files.add(first)
    with pytest.raises(IntegrityError) as exc:
        files.add(replace(first, name=FileName("different")))
    assert "pk_files" in str(exc.value)
    assert first.pair in files.find_conflicts(first.vault_id, [first.pair])


def test_concurrent_creates_return_the_winner_after_both_prechecks_pass(
    test_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = create_engine(test_database_url)
    factory = sessionmaker(engine)
    with factory.begin() as session:
        first = seed(session)
        owner = session.scalar(
            select(VaultRow.owner_id).where(VaultRow.id == first.vault_id)
        )

    checked = Barrier(2, timeout=10)
    original = SqlFileRepository.find_conflicts

    def synchronized(
        self: SqlFileRepository, vault_id: UUID, pairs: Collection[Pair]
    ) -> dict[Pair, FileConflict]:
        conflicts = original(self, vault_id, pairs)
        if not conflicts:
            checked.wait()
        return conflicts

    monkeypatch.setattr(SqlFileRepository, "find_conflicts", synchronized)

    def create(file: FileIdentity) -> FileIdentity | PairTaken:
        with SqlUnitOfWork(factory) as uow:
            try:
                uow.files.add(file)
            except PairTaken as error:
                return error
            uow.commit()
            return file

    try:
        second = replace(first, id=uuid4())
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(create, (first, second)))
        [winner] = [r for r in results if isinstance(r, FileIdentity)]
        [loser] = [r for r in results if isinstance(r, PairTaken)]
        assert loser.code == "pair_taken"
        assert isinstance(loser.__cause__, IntegrityError)
        assert loser.details == {
            "file_id": str(winner.id),
            "name": winner.name.value,
            "alter": winner.alter.value,
            "folder_path": "Home",
        }
        with factory() as session:
            assert session.scalars(
                select(FileRow.id).where(FileRow.vault_id == first.vault_id)
            ).all() == [winner.id]
    finally:
        with factory.begin() as session:
            session.execute(delete(FileRow).where(FileRow.vault_id == first.vault_id))
            session.execute(
                delete(FolderRow).where(FolderRow.vault_id == first.vault_id)
            )
            session.execute(delete(VaultRow).where(VaultRow.id == first.vault_id))
            session.execute(delete(UserRow).where(UserRow.id == owner))
        engine.dispose()


def test_index_rejects_duplicate_without_repository_check(db_session: Session) -> None:
    first = seed(db_session)
    SqlFileRepository(db_session).add(first)
    with (
        pytest.raises(IntegrityError, match="uq_files_live_pair"),
        db_session.begin_nested(),
    ):
        db_session.execute(
            insert(FileRow).values(
                id=uuid4(),
                vault_id=first.vault_id,
                folder_id=first.folder_id,
                name=first.name.value,
                alter=first.alter.value,
                name_key=first.name.key,
                alter_key=first.alter.key,
            )
        )
