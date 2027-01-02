from typing import Any
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session

from twin.adapters.persistence.folder_reads import SqlFolderReadRepository
from twin.adapters.persistence.repositories import SqlFileRepository
from twin.domain.names import Alter, FileName


def _version(url: str) -> str | None:
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            exists = connection.execute(
                text("SELECT to_regclass('alembic_version')")
            ).scalar()
            if exists is None:
                return None
            return connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
    finally:
        engine.dispose()


def test_upgrade_downgrade_upgrade(test_database_url: str, alembic_cfg: Config) -> None:
    config = alembic_cfg
    command.upgrade(config, "head")
    assert _version(test_database_url) == "0007_blobs"
    command.downgrade(config, "base")
    assert _version(test_database_url) is None
    command.upgrade(config, "head")
    assert _version(test_database_url) == "0007_blobs"


def test_models_match_the_migration(test_database_url: str) -> None:
    """Autogenerate finds no difference between the ORM rows and the migrated schema."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from twin.adapters.persistence.models import Base

    engine = create_engine(test_database_url)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(connection)
            assert compare_metadata(context, Base.metadata) == []
    finally:
        engine.dispose()


def test_file_identity_schema(db_session: Session) -> None:
    schema = inspect(db_session.connection())
    columns = schema.get_columns("files")
    assert {column["name"] for column in columns} == {
        "id",
        "vault_id",
        "folder_id",
        "name",
        "alter",
        "name_key",
        "alter_key",
        "created_at",
        "deleted_at",
        "content_type",
        "blob_id",
        "size_bytes",
        "modified_at",
    }
    assert {column["name"] for column in columns if column["nullable"]} == {
        "deleted_at",
        "content_type",
        "blob_id",
        "size_bytes",
    }
    keys = {fk["referred_table"]: fk for fk in schema.get_foreign_keys("files")}
    assert keys["vaults"]["constrained_columns"] == ["vault_id"]
    assert keys["folders"]["constrained_columns"] == ["vault_id", "folder_id"]
    assert keys["folders"]["referred_columns"] == ["vault_id", "id"]
    index = next(
        i for i in schema.get_indexes("files") if i["name"] == "uq_files_live_pair"
    )
    assert index["unique"]
    assert index["column_names"] == ["vault_id", "name_key", "alter_key"]
    assert index["dialect_options"]["postgresql_where"] == "(deleted_at IS NULL)"


def test_folder_upgrade_is_atomic_and_preserves_paths(
    test_database_url: str, alembic_cfg: Config
) -> None:
    engine = create_engine(test_database_url)
    ids = {
        key: uuid4()
        for key in (
            "owner",
            "vault",
            "root",
            "docs",
            "nested",
            "file",
            "other",
            "foreign",
        )
    }
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "0004_files")
    try:
        with engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO users (id,email) VALUES (:owner,'a@example.org'),(:other,'b@example.org')"
                ),
                ids,
            )
            db.execute(
                text(
                    "INSERT INTO vaults (id,owner_id) VALUES (:vault,:owner),(:foreign,:other)"
                ),
                ids,
            )
            db.execute(
                text("""
                INSERT INTO folders (id,vault_id,parent_id,name) VALUES
                (:root,:vault,NULL,'Home'),(:docs,:vault,:root,' Straße'),
                (:nested,:vault,:docs,'Docs')
            """),
                ids,
            )
            db.execute(
                text("""
                INSERT INTO files (id,vault_id,folder_id,name,"alter",name_key,alter_key)
                VALUES (:file,:vault,:nested,'a','b','a','b')
            """),
                ids,
            )
        with pytest.raises(ValueError, match=str(ids["foreign"])):
            command.upgrade(alembic_cfg, "0005_folders")
        with engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO folders (id,vault_id,name) VALUES (:other,:foreign,'Home')"
                ),
                ids,
            )

        for parent, name, reason in [
            ("root", "STRASSE", "Conflicting folders"),
            ("docs", "Docs.", "Invalid name"),
            ("other", "Docs", "Invalid parent"),
            ("nested", "Docs", "Folder cycle"),
        ]:
            with engine.begin() as db:
                db.execute(
                    text(
                        "UPDATE folders SET parent_id=:parent, name=:name WHERE id=:nested"
                    ),
                    {**ids, "parent": ids[parent], "name": name},
                )
            with pytest.raises(ValueError, match=reason) as error:
                command.upgrade(alembic_cfg, "0005_folders")
            assert str(ids["nested"]) in str(error.value)
            assert _version(test_database_url) == "0004_files"
            assert "name_key" not in {
                c["name"] for c in inspect(engine).get_columns("folders")
            }

        with engine.begin() as db:
            db.execute(text("UPDATE folders SET parent_id=:docs WHERE id=:nested"), ids)
        command.upgrade(alembic_cfg, "0005_folders")
        command.downgrade(alembic_cfg, "0004_files")
        command.upgrade(alembic_cfg, "0005_folders")
        with engine.connect() as db:
            assert db.execute(
                text("""
                SELECT parent.id,parent.parent_id,parent.name,parent.name_key,files.folder_id
                FROM files JOIN folders child ON child.id=files.folder_id
                JOIN folders parent ON parent.id=child.parent_id WHERE files.id=:file
            """),
                ids,
            ).one() == (ids["docs"], ids["root"], " Straße", "strasse", ids["nested"])
            assert (
                db.scalar(
                    text(
                        "SELECT count(*) FROM folders WHERE created_at=modified_at AND deleted_at IS NULL"
                    )
                )
                == 4
            )
        command.upgrade(alembic_cfg, "head")
        with engine.connect() as db:
            assert db.execute(
                text(
                    "SELECT modified_at=created_at, content_type, size_bytes FROM files WHERE id=:file"
                ),
                ids,
            ).one() == (True, None, None)
        with Session(engine) as session:
            statements: list[str] = []

            @event.listens_for(session.connection(), "before_cursor_execute")
            def trace(conn: Any, cursor: Any, statement: str, *args: Any) -> None:
                statements.append(statement)

            pair = FileName("a"), Alter("b")
            matches = SqlFileRepository(session).find_conflicts(ids["vault"], [pair])
            assert matches[pair].file_id == ids["file"]
            rows = SqlFolderReadRepository(session).contents(
                ids["vault"], ids["nested"], "name", "asc", None, 10
            )
            assert rows[0].size_bytes is None
            sql = "\n".join(statements)
            print(sql)
            assert "files" in sql
            assert "blobs" not in sql
            assert "blob_chunks" not in sql
        command.downgrade(alembic_cfg, "0005_folders")
        command.upgrade(alembic_cfg, "head")
    finally:
        engine.dispose()
        command.downgrade(alembic_cfg, "base")
        command.upgrade(alembic_cfg, "head")
