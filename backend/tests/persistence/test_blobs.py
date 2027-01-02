from collections.abc import Iterator
from dataclasses import replace
from resource import RUSAGE_SELF, getrusage
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from tests.fakes.memory import MemoryStore, MemoryUnitOfWork
from tests.persistence.test_file_repository import seed

from twin.adapters.persistence.blobs import CHUNK, SqlBlobStore
from twin.adapters.persistence.folder_reads import SqlFolderReadRepository
from twin.adapters.persistence.models import BlobRow, ChunkRow, FileRow
from twin.adapters.persistence.repositories import SqlFileRepository, SqlUnitOfWork
from twin.application.ports.blob_store import BlobNotFound, BlobStore
from twin.domain.files import Content


@pytest.mark.parametrize("length", [0, 1, CHUNK - 1, CHUNK, CHUNK + 1, 2 * CHUNK])
@pytest.mark.parametrize("memory", [True, False])
def test_blob_contract(db_session: Session, length: int, memory: bool) -> None:
    vault = seed(db_session).vault_id
    fake = MemoryUnitOfWork(MemoryStore())
    store: BlobStore = fake.blobs(vault) if memory else SqlBlobStore(db_session, vault)
    foreign: BlobStore = (
        fake.blobs(uuid4()) if memory else SqlBlobStore(db_session, uuid4())
    )
    data = (bytes(range(251)) * (length // 251 + 1))[:length]
    key, size = store.store([data[:1], b"", data[1:]])
    assert store.size(key) == size == length
    assert b"".join(store.open(key)) == data
    for other in [foreign, store]:
        if other is store:
            store.delete(key)
        with pytest.raises(BlobNotFound):
            list(other.open(key))
        with pytest.raises(BlobNotFound):
            other.size(key)
        with pytest.raises(BlobNotFound):
            other.delete(key)
    assert (
        db_session.scalar(select(ChunkRow.ordinal).where(ChunkRow.blob_id == key))
        is None
    )


def test_bounded_rss(db_session: Session) -> None:
    blobs = SqlBlobStore(db_session, seed(db_session).vault_id)

    def peak(length: int) -> int:
        key, size = blobs.store(
            b"x" * min(CHUNK, length - i) for i in range(0, length, CHUNK)
        )
        assert sum(map(len, blobs.open(key))) == size == length
        blobs.delete(key)
        rss = getrusage(RUSAGE_SELF).ru_maxrss
        print(length, "bytes, peak KiB", rss)
        return rss

    peak(10_000_000)
    small = peak(10_000_000)
    assert peak(100_000_000) - small <= 8192


def test_rollback(test_database_url: str) -> None:
    engine = create_engine(test_database_url)
    with Session(engine) as db:
        file = seed(db)
        db.commit()

    def broken() -> Iterator[bytes]:
        yield b"a"
        raise OSError("interrupted")

    with (
        pytest.raises(OSError, match="interrupted"),
        SqlUnitOfWork(sessionmaker(engine)) as uow,
    ):
        uow.blobs(file.vault_id).store(broken())
    with SqlUnitOfWork(sessionmaker(engine)) as uow:
        key, size = uow.blobs(file.vault_id).store([b"b"])
        uow.files.add(replace(file, content=Content(key, size, "text/plain")))
    with Session(engine) as db:
        for table in (BlobRow, ChunkRow, FileRow):
            assert (
                db.scalar(select(table).where(table.vault_id == file.vault_id)) is None
            )
    engine.dispose()


def test_metadata_queries(db_session: Session) -> None:
    file = seed(db_session)
    vault = file.vault_id
    files = SqlFileRepository(db_session)
    files.add(file)
    key, size = SqlBlobStore(db_session, vault).store([b"data"])
    from twin.domain.names import Alter

    files.add(
        replace(
            file,
            id=uuid4(),
            alter=Alter("New"),
            content=Content(key, size, "text/plain"),
        )
    )
    statements: list[str] = []

    @event.listens_for(db_session.connection(), "before_cursor_execute")
    def trace(conn: Any, cursor: Any, statement: str, *args: Any) -> None:
        statements.append(statement)

    assert files.find_conflicts(vault, [file.pair])
    assert (
        len(
            SqlFolderReadRepository(db_session).contents(
                vault, file.folder_id, "name", "asc", None, 10
            )
        )
        == 2
    )
    sql = "\n".join(statements)
    print(sql)
    assert "files" in sql
    assert "blobs" not in sql
    assert "blob_chunks" not in sql


def test_retained_handle_restricts_deletion(db_session: Session) -> None:
    from sqlalchemy.exc import IntegrityError

    from twin.domain.names import FolderName
    from twin.domain.vault import Folder

    file = seed(db_session)
    memory = MemoryStore()
    memory.folders.append(
        Folder(
            file.folder_id,
            file.vault_id,
            None,
            FolderName("Home"),
            file.created_at,
            file.created_at,
        )
    )
    with MemoryUnitOfWork(memory) as uow:
        blobs = uow.blobs(file.vault_id)
        key, size = blobs.store([b"x"])
        uow.files.add(replace(file, content=Content(key, size, "text/plain")))
        with pytest.raises(ValueError, match="Referenced"):
            blobs.delete(key)
        uow.commit()
    assert memory.blobs[file.vault_id, key] == b"x"

    sql = SqlBlobStore(db_session, file.vault_id)
    key, size = sql.store([b"x"])
    SqlFileRepository(db_session).add(
        replace(file, content=Content(key, size, "text/plain"))
    )
    with (
        pytest.raises(IntegrityError, match="fk_files_blob"),
        db_session.begin_nested(),
    ):
        sql.delete(key)
    assert sql.size(key) == 1
