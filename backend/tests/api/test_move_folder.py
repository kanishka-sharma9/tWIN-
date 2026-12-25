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
from tests.api.test_folders import PATH, check_error, create, home
from tests.fakes.clock import FixedClock

from twin.adapters.persistence.models import FileRow, FolderRow
from twin.adapters.persistence.repositories import SqlFileRepository
from twin.application.folders import FolderWrites
from twin.domain.files import FileIdentity
from twin.domain.names import Alter, FileName
from twin.settings import Settings


def move(
    client: TestClient, owner: Account, source: str, parent: str, **extra: object
) -> Response:
    result: Response = client.post(
        f"{PATH}/{source}/move",
        headers=owner[0],
        json={"parent_id": parent, **extra},
    )
    return result


def test_subtree_moves_and_retry_preserve_identity(
    client: TestClient, owner: Account, db_session: Session
) -> None:
    root = home(client, owner)
    work = create(client, owner, root, "Work")
    archive = create(client, owner, root, "Archive")
    reports = create(client, owner, work, "Straße")
    child = create(client, owner, reports, "Costs")
    create(client, owner, archive, "STRASSE")
    create(client, owner, archive, "Café")
    create(client, owner, work, "Annual")
    files = [
        FileIdentity(
            uuid4(),
            owner[1],
            UUID(child),
            FileName("bill.pdf"),
            Alter(month),
            datetime.now(UTC),
        )
        for month in ("April", "May")
    ]
    with cast(FastAPI, client.app).state.session_factory() as session, session.begin():
        for file in files:
            SqlFileRepository(session).add(file)
    pairs = [{"name": f.name.value, "alter": f.alter.value} for f in files]
    rows = (
        select(FolderRow.__table__)
        .where(FolderRow.vault_id == owner[1])
        .order_by(FolderRow.id)
    )
    contents = (
        select(FileRow.__table__)
        .where(FileRow.vault_id == owner[1])
        .order_by(FileRow.id)
    )
    before = db_session.execute(rows).all()
    original_files = db_session.execute(contents).all()
    others = rows.where(FolderRow.id != UUID(reports))
    original_others = db_session.execute(others).all()

    def verify(path: str) -> None:
        result = client.post(
            "/api/files/pair-availability", headers=owner[0], json={"pairs": pairs}
        )
        assert result.status_code == 200
        assert [r["conflict"] for r in result.json()["results"]] == [
            {**pair, "file_id": str(file.id), "folder_path": path}
            for pair, file in zip(pairs, files, strict=True)
        ]
        assert db_session.execute(contents).all() == original_files
        assert db_session.execute(others).all() == original_others

    verify("Home/Work/Straße/Costs")
    for extra, status, code in [
        ({}, 409, "folder_name_taken"),
        ({"name": "CAFE\u0301"}, 409, "folder_name_taken"),
        ({"name": "bad/"}, 422, "validation_error"),
    ]:
        check_error(move(client, owner, reports, archive, **extra), status, code)
        assert db_session.execute(rows).all() == before
        verify("Home/Work/Straße/Costs")
    retry = move(client, owner, reports, archive, name="Annual")
    assert retry.status_code == 200
    assert retry.json()["id"] == reports
    assert retry.json()["parent_id"] == archive
    assert retry.json()["name"] == "Annual"
    verify("Home/Archive/Annual/Costs")
    back = move(client, owner, reports, root)
    assert back.status_code == 200
    assert back.json()["id"] == reports
    verify("Home/Annual/Costs")


def test_refusals_leave_both_trees_unchanged(
    client: TestClient, owner: Account, db_session: Session, settings: Settings
) -> None:
    root = home(client, owner)
    a = create(client, owner, root, "A")
    b = create(client, owner, a, "B")
    c = create(client, owner, b, "C")
    deleted = create(client, owner, root, "Deleted")
    with cast(FastAPI, client.app).state.session_factory() as session, session.begin():
        session.get_one(FolderRow, UUID(deleted)).deleted_at = datetime.now(UTC)
    with account(client, settings) as other:
        foreign = create(client, other, home(client, other), "Hidden")
        rows = (
            select(FolderRow.__table__)
            .where(FolderRow.vault_id.in_([owner[1], other[1]]))
            .order_by(FolderRow.id)
        )
        before = db_session.execute(rows).all()

        def refused(result: Response, status: int, code: str) -> None:
            check_error(result, status, code)
            assert db_session.execute(rows).all() == before

        refused(move(client, owner, root, a), 409, "root_folder_protected")
        for destination in (a, b, c):
            refused(
                move(client, owner, a, destination, name="New"), 409, "folder_cycle"
            )
        for hidden in (deleted, foreign, str(uuid4())):
            for source, target in ((hidden, root), (a, hidden), (root, hidden)):
                result = move(client, owner, source, target)
                refused(result, 404, "folder_not_found")
                assert result.json()["error"]["message"] == "Folder not found."
        refused(
            client.post(f"{PATH}/{b}/move", json={"parent_id": root}),
            401,
            "unauthorized",
        )
        for source, data, field in [
            ("bad", {"parent_id": root}, "folder_id"),
            (b, {}, "parent_id"),
            (b, {"parent_id": "bad"}, "parent_id"),
            (b, {"parent_id": root, "name": None}, "name"),
            (b, {"parent_id": root, "name": "a/b"}, "name"),
            (b, {"parent_id": root, "vault_id": str(owner[1])}, "vault_id"),
        ]:
            result = client.post(f"{PATH}/{source}/move", headers=owner[0], json=data)
            refused(result, 422, "validation_error")
            issue = result.json()["error"]["details"]["fields"][0]
            assert issue["field"] == field
            assert issue["reason"]


def test_same_parent_uses_rename_clock(client: TestClient, owner: Account) -> None:
    clock = FixedClock(datetime.now(UTC))
    cast(FastAPI, client.app).state.folder_writes = FolderWrites(clock)
    root = home(client, owner)
    folder = create(client, owner, root, "Work")
    created = clock.now()
    clock.advance(timedelta(hours=1))
    for extra in ({}, {"name": "Work"}):
        result = move(client, owner, folder, root, **extra)
        assert result.status_code == 200
        assert datetime.fromisoformat(result.json()["modified_at"]) == created
    changed = move(client, owner, folder, root, name="WORK")
    assert changed.status_code == 200
    assert changed.json()["name"] == "WORK"
    assert datetime.fromisoformat(changed.json()["modified_at"]) == clock.now()


def test_concurrent_moves_serialize(
    client: TestClient, owner: Account, db_session: Session
) -> None:
    root = home(client, owner)
    a = create(client, owner, root, "A")
    b = create(client, owner, root, "B")
    first = create(client, owner, a, "Photos")
    second = create(client, owner, b, "PHOTOS")
    start = Barrier(2, timeout=10)

    def submit(args: tuple[str, str]) -> Response:
        start.wait()
        return move(client, owner, *args)

    def parents() -> dict[str, str]:
        return {
            str(row.id): str(row.parent_id)
            for row in db_session.execute(
                select(FolderRow.id, FolderRow.parent_id).where(
                    FolderRow.vault_id == owner[1]
                )
            )
        }

    with ThreadPoolExecutor(max_workers=2) as pool:
        winner, loser = sorted(
            pool.map(submit, [(a, b), (b, a)], timeout=20), key=lambda r: r.status_code
        )
        assert winner.status_code == 200
        check_error(loser, 409, "folder_cycle")
        tree = parents()
        assert (tree[a], tree[b]) in {(b, root), (root, a)}

        winner, loser = sorted(
            pool.map(submit, [(first, root), (second, root)], timeout=20),
            key=lambda r: r.status_code,
        )
        assert winner.status_code == 200
        check_error(loser, 409, "folder_name_taken")
        tree = parents()
        assert (tree[first], tree[second]) in {(root, b), (a, root)}


def test_move_contract(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    request = schema["components"]["schemas"]["MoveFolderRequest"]
    assert request["required"] == ["parent_id"]
    assert request["additionalProperties"] is False
    assert request["properties"]["name"]["type"] == "string"
    operation = schema["paths"][PATH + "/{folder_id}/move"]["post"]
    assert operation["security"] == [{"HTTPBearer": []}]
    assert {"200", "401", "404", "409", "422"} <= operation["responses"].keys()
