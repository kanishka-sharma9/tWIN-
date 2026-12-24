from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session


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
    assert _version(test_database_url) == "0004_files"
    command.downgrade(config, "base")
    assert _version(test_database_url) is None
    command.upgrade(config, "head")
    assert _version(test_database_url) == "0004_files"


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
    }
    assert [column["name"] for column in columns if column["nullable"]] == [
        "deleted_at"
    ]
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
