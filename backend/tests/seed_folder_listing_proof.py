"""Seed two files for the Swagger folder listing proof run."""

import sys
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from twin.adapters.persistence.models import FileRow, VaultRow
from twin.domain.names import Alter, FileName
from twin.settings import Settings


def main(user_id: UUID, folder_id: UUID) -> None:
    settings = Settings()
    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            vault_id = session.scalars(
                select(VaultRow.id).where(VaultRow.owner_id == user_id)
            ).one()
            for alter, size in (("Alpha", 120), ("Zulu", 240)):
                name = FileName("Report.pdf")
                alternate_name = Alter(alter)
                session.add(
                    FileRow(
                        id=uuid4(),
                        vault_id=vault_id,
                        folder_id=folder_id,
                        name=name.value,
                        alter=alternate_name.value,
                        name_key=name.key,
                        alter_key=alternate_name.key,
                        content_type="application/pdf",
                        size_bytes=size,
                        modified_at=datetime(2026, 1, 1, tzinfo=UTC),
                    )
                )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main(UUID(sys.argv[1]), UUID(sys.argv[2]))
