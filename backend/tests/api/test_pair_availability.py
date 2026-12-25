from collections.abc import Generator, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

from twin.adapters.persistence.models import (
    FileRow,
    FolderRow,
    RefreshTokenRow,
    UserRow,
    VaultRow,
)
from twin.adapters.persistence.repositories import SqlFileRepository
from twin.domain.files import FileIdentity
from twin.domain.names import Alter, FileName
from twin.settings import Settings

type Account = tuple[dict[str, str], UUID]

PATH = "/api/files/pair-availability"
TAKEN = {"name": "Cafe\u0301.pdf", "alter": "April  "}
FREE = {"name": "Café.pdf", "alter": "May"}
AVAILABLE = {"available": True, "reason": None, "conflict": None}
DUPLICATE = {"available": False, "reason": "duplicate_in_request", "conflict": None}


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
            session.execute(delete(FolderRow).where(FolderRow.vault_id == vault))
            session.execute(delete(VaultRow).where(VaultRow.id == vault))
            session.execute(
                delete(RefreshTokenRow).where(RefreshTokenRow.user_id == user_id)
            )
            session.execute(delete(UserRow).where(UserRow.id == user_id))
        engine.dispose()


@pytest.fixture
def owner(client: TestClient, settings: Settings) -> Iterator[Account]:
    with account(client, settings) as user:
        yield user


@pytest.fixture
def stored(owner: Account, settings: Settings) -> Iterator[FileIdentity]:
    _, vault = owner
    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            root = session.scalars(
                select(FolderRow.id).where(FolderRow.vault_id == vault)
            ).one()
            docs = FolderRow(
                id=uuid4(),
                vault_id=vault,
                parent_id=root,
                name="Docs",
                name_key="docs",
                modified_at=datetime.now(UTC),
            )
            session.add(docs)
            session.flush()
            file = FileIdentity(
                uuid4(),
                vault,
                docs.id,
                FileName("Café.pdf"),
                Alter("April"),
                datetime.now(UTC),
            )
            SqlFileRepository(session).add(file)
        yield file
    finally:
        engine.dispose()


def test_one_and_mixed_pairs_match_create_conflicts(
    client: TestClient, owner: Account, stored: FileIdentity
) -> None:
    headers, _ = owner
    taken = {
        "available": False,
        "reason": "pair_taken",
        "conflict": {
            "file_id": str(stored.id),
            "name": "Café.pdf",
            "alter": "April",
            "folder_path": "Home/Docs",
        },
    }
    response = client.post(PATH, headers=headers, json={"pairs": [TAKEN]})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"results": [taken]}
    pairs = [
        FREE,
        TAKEN,
        {"name": "café.pdf", "alter": "April"},
        {"name": "Café.pdf", "alter": "april"},
    ]
    response = client.post(PATH, headers=headers, json={"pairs": pairs})
    assert response.json() == {"results": [AVAILABLE, taken, AVAILABLE, AVAILABLE]}


def test_all_four_case_combinations_are_distinct(
    client: TestClient, owner: Account
) -> None:
    headers, _ = owner
    pairs = [
        {"name": name, "alter": alter}
        for name in ("notes.txt", "Notes.txt")
        for alter in ("draft", "Draft")
    ]
    response = client.post(PATH, headers=headers, json={"pairs": pairs})
    assert response.status_code == 200
    assert response.json() == {"results": [AVAILABLE] * 4}


def test_foreign_file_is_invisible(
    client: TestClient, settings: Settings, stored: FileIdentity
) -> None:
    with account(client, settings) as (headers, _):
        response = client.post(PATH, headers=headers, json={"pairs": [TAKEN]})
        assert response.json() == {"results": [AVAILABLE]}


def test_duplicates_override_stored_conflicts(
    client: TestClient, owner: Account, stored: FileIdentity
) -> None:
    headers, _ = owner
    pairs = [TAKEN, FREE, {"name": "Café.pdf", "alter": "April"}, FREE]
    response = client.post(PATH, headers=headers, json={"pairs": pairs})
    assert response.json() == {"results": [DUPLICATE] * 4}


def test_bin_pair_is_free_without_mutating_rows(
    client: TestClient,
    settings: Settings,
    owner: Account,
    stored: FileIdentity,
) -> None:
    headers, vault = owner
    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            file = session.get_one(FileRow, stored.id)
            file.deleted_at = datetime.now(UTC)
        rows = select(FileRow.__table__).where(FileRow.vault_id == vault)
        with Session(engine) as session:
            before = session.execute(rows).all()
            for _ in range(2):
                response = client.post(PATH, headers=headers, json={"pairs": [TAKEN]})
                assert response.json() == {"results": [AVAILABLE]}
            assert session.execute(rows).all() == before
    finally:
        engine.dispose()


def test_batch_bounds_and_invalid_input(client: TestClient, owner: Account) -> None:
    headers, _ = owner
    pairs = [{"name": str(i), "alter": "April"} for i in range(100)]
    assert client.post(PATH, headers=headers, json={"pairs": pairs}).json() == {
        "results": [AVAILABLE] * 100
    }
    for body, field in [
        ({}, "pairs"),
        ({"pairs": [FREE], "vault_id": str(uuid4())}, "vault_id"),
        ({"pairs": []}, "pairs"),
        ({"pairs": [*pairs, FREE]}, "pairs"),
        ({"pairs": [FREE, {"name": "a/", "alter": "OK"}]}, "pairs.1.name"),
        ({"pairs": [{"name": "OK", "alter": "  "}]}, "pairs.0.alter"),
        ({"pairs": [{"name": 3, "alter": "OK"}]}, "pairs.0.name"),
    ]:
        response = client.post(PATH, headers=headers, json=body)
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "validation_error"
        issue = error["details"]["fields"][0]
        assert issue["field"] == field
        assert issue["reason"]


def test_naming_refusals_identify_the_invalid_field(
    client: TestClient, owner: Account
) -> None:
    headers, _ = owner
    for field, value, reason in [
        ("name", "Notes.TXT", "uppercase_extension"),
        ("name", " notes.txt", "leading_whitespace"),
        ("name", "notes.txt ", "trailing_whitespace"),
        ("alter", " draft", "leading_whitespace"),
    ]:
        pairs = [FREE, {**FREE, field: value}]
        response = client.post(PATH, headers=headers, json={"pairs": pairs})
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "validation_error"
        assert error["details"]["fields"] == [
            {"field": f"pairs.1.{field}", "reason": reason}
        ]


def test_missing_authentication(client: TestClient) -> None:
    response = client.post(PATH, json={"pairs": [FREE]})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_pair_contract(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    op = schema["paths"][PATH]["post"]
    assert op["security"] == [{"HTTPBearer": []}]
    models = schema["components"]["schemas"]
    pairs = models["PairAvailabilityRequest"]["properties"]["pairs"]
    assert (pairs["minItems"], pairs["maxItems"]) == (1, 100)
    assert op["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/PairAvailabilityRequest"
    )
    for status, model in [
        ("200", "PairAvailabilityResponse"),
        ("401", "ErrorResponse"),
        ("422", "ErrorResponse"),
    ]:
        assert op["responses"][status]["content"]["application/json"]["schema"][
            "$ref"
        ].endswith("/" + model)
