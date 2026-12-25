from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import cast
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.api.accounts import Account, account
from tests.fakes.clock import FixedClock

from twin.adapters.persistence.models import FolderRow
from twin.adapters.persistence.repositories import SqlFileRepository
from twin.application.folders import FolderWrites
from twin.domain.files import FileIdentity
from twin.domain.names import Alter, FileName
from twin.settings import Settings

PATH = "/api/folders"
ROOT = PATH + "/root"


def home(client: TestClient, owner: Account) -> str:
    result = client.get(ROOT, headers=owner[0])
    assert result.status_code == 200
    body = result.json()
    assert set(body) == {"id", "parent_id", "name", "modified_at"}
    assert body["name"] == "Home"
    assert body["parent_id"] is None
    return str(body["id"])


def create(client: TestClient, owner: Account, parent: str, name: str) -> str:
    response = client.post(
        PATH, headers=owner[0], json={"parent_id": parent, "name": name}
    )
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "parent_id", "name", "modified_at"}
    assert body["name"] == name
    assert body["parent_id"] == parent
    assert datetime.fromisoformat(body["modified_at"]).tzinfo == UTC
    return str(body["id"])


def check_error(response: Response, status: int, code: str) -> None:
    assert response.status_code == status
    error = response.json()["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code
    assert error["message"]
    if status != 422:
        assert error["details"] == {}


def test_root_and_nested_creation(
    client: TestClient, owner: Account, db_session: Session
) -> None:
    root = home(client, owner)
    parent = create(client, owner, root, "Work")
    child = create(client, owner, parent, " Reports.PDF")
    assert home(client, owner) == root
    rows = db_session.execute(
        select(FolderRow.id, FolderRow.parent_id).where(FolderRow.vault_id == owner[1])
    ).all()
    assert len(rows) == 3
    assert set(rows) == {
        (UUID(root), None),
        (UUID(parent), UUID(root)),
        (UUID(child), UUID(parent)),
    }


def test_simultaneous_creates(client: TestClient, owner: Account) -> None:
    root = home(client, owner)
    start = Barrier(2, timeout=10)

    def submit(body: dict[str, str]) -> Response:
        start.wait()
        result: Response = client.post(
            PATH, headers=owner[0], json={"parent_id": root, **body}
        )
        return result

    with ThreadPoolExecutor(max_workers=2) as pool:
        defaults = list(pool.map(submit, [{}, {}]))
        assert [result.status_code for result in defaults] == [201, 201]
        assert {result.json()["name"] for result in defaults} == {
            "New folder",
            "New folder (2)",
        }
        explicit = list(pool.map(submit, [{"name": "Café"}, {"name": "CAFE\u0301"}]))
        winner, loser = sorted(explicit, key=lambda response: response.status_code)
        assert winner.status_code == 201
        check_error(loser, 409, "folder_name_taken")


def test_conflicts_keep_original_rows(
    client: TestClient, owner: Account, db_session: Session
) -> None:
    root = home(client, owner)
    create(client, owner, root, "Straße")
    other = create(client, owner, root, "Other")
    rows = (
        select(FolderRow.__table__)
        .where(FolderRow.vault_id == owner[1])
        .order_by(FolderRow.id)
    )
    before = db_session.execute(rows).all()
    conflict = {"name": " STRASSE"}
    check_error(
        client.post(PATH, headers=owner[0], json={"parent_id": root, **conflict}),
        409,
        "folder_name_taken",
    )
    check_error(
        client.patch(f"{PATH}/{other}", headers=owner[0], json=conflict),
        409,
        "folder_name_taken",
    )
    assert db_session.execute(rows).all() == before


def test_rename_updates_path_and_frees_key(client: TestClient, owner: Account) -> None:
    app = cast(FastAPI, client.app)
    clock = FixedClock(datetime.now(UTC))
    app.state.folder_writes = FolderWrites(clock)
    root = home(client, owner)
    folder = create(client, owner, root, "Work")
    sub = create(client, owner, folder, "Reports")
    file = FileIdentity(
        uuid4(), owner[1], UUID(sub), FileName("cost.pdf"), Alter("April"), clock.now()
    )
    with app.state.session_factory() as session, session.begin():
        SqlFileRepository(session).add(file)

    def rename(name: str) -> Response:
        response: Response = client.patch(
            f"{PATH}/{folder}", headers=owner[0], json={"name": name}
        )
        assert response.status_code == 200
        assert response.json() == {
            "id": folder,
            "parent_id": root,
            "name": name,
            "modified_at": response.json()["modified_at"],
        }
        return response

    clock.advance(timedelta(hours=1))
    changed = rename("WORK")
    assert datetime.fromisoformat(changed.json()["modified_at"]) == clock.now()
    clock.advance(timedelta(hours=1))
    assert rename("WORK").json() == changed.json()
    rename("Archive")
    create(client, owner, root, "Work")
    pair = {"name": file.name.value, "alter": file.alter.value}
    result = client.post(
        "/api/files/pair-availability", headers=owner[0], json={"pairs": [pair]}
    )
    assert result.json()["results"][0]["conflict"] == {
        **pair,
        "file_id": str(file.id),
        "folder_path": "Home/Archive/Reports",
    }


def test_protected_and_hidden_folders(
    client: TestClient, owner: Account, settings: Settings, db_session: Session
) -> None:
    root = home(client, owner)
    deleted = create(client, owner, root, "Deleted")
    with cast(FastAPI, client.app).state.session_factory() as session, session.begin():
        session.get_one(FolderRow, UUID(deleted)).deleted_at = datetime.now(UTC)
    with account(client, settings) as stranger:
        foreign = create(client, stranger, home(client, stranger), "Private")
        rows = (
            select(FolderRow.__table__)
            .where(FolderRow.vault_id.in_([owner[1], stranger[1]]))
            .order_by(FolderRow.id)
        )
        before = db_session.execute(rows).all()
        check_error(
            client.patch(f"{PATH}/{root}", headers=owner[0], json={"name": "Other"}),
            409,
            "root_folder_protected",
        )
        for target in (deleted, foreign, str(uuid4())):
            for response in (
                client.post(PATH, headers=owner[0], json={"parent_id": target}),
                client.patch(
                    f"{PATH}/{target}", headers=owner[0], json={"name": "Other"}
                ),
            ):
                check_error(response, 404, "folder_not_found")
                assert response.json()["error"]["message"] == "Folder not found."
        assert db_session.execute(rows).all() == before


def test_invalid_or_missing_credentials_and_input(
    client: TestClient, owner: Account, db_session: Session
) -> None:
    root = home(client, owner)
    child = create(client, owner, root, "x" * 255)
    path = f"{PATH}/{child}"
    rows = (
        select(FolderRow.__table__)
        .where(FolderRow.vault_id == owner[1])
        .order_by(FolderRow.id)
    )
    before = db_session.execute(rows).all()
    for headers in ({}, {"Authorization": "Bearer invalid"}):
        check_error(client.get(ROOT, headers=headers), 401, "unauthorized")
        check_error(
            client.post(PATH, headers=headers, json={"parent_id": root}),
            401,
            "unauthorized",
        )
        check_error(
            client.patch(path, headers=headers, json={"name": "New"}),
            401,
            "unauthorized",
        )

    def invalid(response: Response, field: str) -> None:
        check_error(response, 422, "validation_error")
        issue = response.json()["error"]["details"]["fields"][0]
        assert issue["field"] == field
        assert issue["reason"]

    for value in (None, 1, "", " ", "a/b", "end.", "end ", "x" * 256):
        invalid(
            client.post(
                PATH, headers=owner[0], json={"parent_id": root, "name": value}
            ),
            "name",
        )
        invalid(client.patch(path, headers=owner[0], json={"name": value}), "name")
    invalid(
        client.post(
            PATH, headers=owner[0], json={"parent_id": root, "vault_id": str(uuid4())}
        ),
        "vault_id",
    )
    invalid(client.post(PATH, headers=owner[0], json={}), "parent_id")
    invalid(client.post(PATH, headers=owner[0], json={"parent_id": "bad"}), "parent_id")
    invalid(client.patch(path, headers=owner[0], json={}), "name")
    invalid(
        client.patch(path, headers=owner[0], json={"name": "New", "parent_id": root}),
        "parent_id",
    )
    invalid(
        client.patch(PATH + "/bad", headers=owner[0], json={"name": "New"}), "folder_id"
    )
    assert db_session.execute(rows).all() == before


def test_create_contract_allows_omission_only(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    model = schema["components"]["schemas"]["CreateFolderRequest"]
    assert model["required"] == ["parent_id"]
    assert model["properties"]["name"]["type"] == "string"
    assert model["additionalProperties"] is False
    for path, method in [
        (ROOT, "get"),
        (PATH, "post"),
        (PATH + "/{folder_id}", "patch"),
    ]:
        operation = schema["paths"][path][method]
        assert operation["security"] == [{"HTTPBearer": []}]
        assert (
            operation["responses"]["404"]["content"]["application/json"]["example"][
                "error"
            ]["code"]
            == "folder_not_found"
        )
