from collections.abc import Generator
from contextlib import contextmanager
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

from twin.adapters.persistence.models import (
    BlobRow,
    FileRow,
    FolderRow,
    RefreshTokenRow,
    UserRow,
    VaultRow,
)
from twin.settings import Settings

type Account = tuple[dict[str, str], UUID]


@contextmanager
def account(client: TestClient, settings: Settings) -> Generator[Account]:
    response = client.post(
        "/api/auth/signup",
        json={"email": f"{uuid4()}@example.com", "password": uuid4().hex},
    )
    assert response.status_code == 201
    user_id = UUID(response.json()["user"]["id"])
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        vault = session.scalars(
            select(VaultRow.id).where(VaultRow.owner_id == user_id)
        ).one()
    try:
        yield {"Authorization": f"Bearer {response.json()['access_token']}"}, vault
    finally:
        with Session(engine) as session, session.begin():
            session.execute(delete(FileRow).where(FileRow.vault_id == vault))
            session.execute(delete(BlobRow).where(BlobRow.vault_id == vault))
            session.execute(delete(FolderRow).where(FolderRow.vault_id == vault))
            session.execute(delete(VaultRow).where(VaultRow.id == vault))
            session.execute(
                delete(RefreshTokenRow).where(RefreshTokenRow.user_id == user_id)
            )
            session.execute(delete(UserRow).where(UserRow.id == user_id))
        engine.dispose()
