from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from typing import cast
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session
from tests.api.accounts import Account, account
from tests.api.test_folder_listings import add_file, make_folder

from twin.adapters.persistence.blobs import SqlBlobStore
from twin.adapters.persistence.models import BlobRow, ChunkRow, FileRow, FolderRow
from twin.settings import Settings

USAGE = "/api/vault/usage"
FILES = "/api/files"


@pytest.fixture
def limits(settings: Settings) -> None:
    settings.max_file_bytes = 4
    settings.vault_quota_bytes = 8


pytestmark = pytest.mark.usefixtures("limits")


def root(client: TestClient, owner: Account) -> str:
    return str(client.get("/api/folders/root", headers=owner[0]).json()["id"])


def send(
    client: TestClient,
    owner: Account,
    folder: str,
    content: bytes = b"data",
    name: str = "notes.txt",
    alter: str = "Red",
) -> httpx.Response:
    result: httpx.Response = client.post(
        FILES,
        headers=owner[0],
        data={"folder_id": folder, "name": name, "alter": alter},
        files={"file": ("ignored.TXT", content, "text/plain")},
    )
    return result


def usage(client: TestClient, owner: Account) -> int:
    r = client.get(USAGE, headers=owner[0])
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    print(r.status_code, r.headers["cache-control"], r.json())
    return int(r.json()["used_bytes"])


def test_refusals(client: TestClient, owner: Account, settings: Settings) -> None:
    for path, method in [(FILES, "POST"), (USAGE, "GET")]:
        for headers in ({}, {"Authorization": "Bearer invalid"}):
            assert client.request(method, path, headers=headers).status_code == 401
        assert (
            client.request(method, path + "?vault_id=bad", headers=owner[0]).status_code
            == 422
        )
    assert client.request("GET", USAGE, headers=owner[0], json={}).status_code == 422
    folder = root(client, owner)
    for name, alter in [("notes.TXT", "a"), ("n", "  ")]:
        assert send(client, owner, folder, name=name, alter=alter).status_code == 422
    extras: list[list[tuple[str, tuple[str | None, str | bytes]]]] = [
        [],
        [("file", ("again", b""))],
        [("vault_id", (None, "test"))],
    ]
    for extra in extras:
        parts: list[tuple[str, tuple[str | None, str | bytes]]] = [
            ("name", (None, "n")),
            ("folder_id", (None, folder)),
            ("file", ("f", b"")),
        ]
        parts.extend(extra)
        response = client.post(FILES, headers=owner[0], files=parts)
        assert response.status_code == 422
        assert response.json()["error"]["details"]["fields"]
    assert send(client, owner, "invalid").status_code == 422
    with account(client, settings) as other:
        assert send(client, owner, root(client, other)).status_code == 404
    binned = make_folder(client, owner, folder, "Bin")
    with cast(FastAPI, client.app).state.session_factory() as db_session:
        db_session.execute(
            update(FolderRow)
            .where(FolderRow.id == UUID(binned))
            .values(deleted_at=datetime.now(UTC))
        )
        db_session.commit()
    assert send(client, owner, binned).status_code == 404
    assert usage(client, owner) == 0


def test_contents(client: TestClient, owner: Account, db_session: Session) -> None:
    folder = root(client, owner)
    for i, data in enumerate([b"", b"\xff\x00\r", b"data"]):
        response = send(client, owner, folder, data, alter=f"Red{i}  ")
        print(response.status_code, response.headers["cache-control"], response.json())
        assert response.status_code == 201
        assert response.headers["cache-control"] == "no-store"
        saved = response.json()
        assert saved["name"] == "notes.txt"
        assert saved["alter"] == f"Red{i}"
        assert "blob_id" not in saved
        assert saved["size_bytes"] == len(data)
        row = db_session.get(FileRow, UUID(saved["id"]))
        assert row
        assert row.blob_id
        assert b"".join(SqlBlobStore(db_session, owner[1]).open(row.blob_id)) == data
        items = client.get(f"/api/folders/{folder}/contents", headers=owner[0]).json()[
            "items"
        ]
        item = next(x for x in items if x["id"] == saved["id"])
        assert item["size_bytes"] == len(data)
        assert item["type"] == saved["content_type"] == "text/plain"
        result = client.post(
            FILES + "/pair-availability",
            headers=owner[0],
            json={"pairs": [{"name": saved["name"], "alter": saved["alter"]}]},
        )
        assert result.json()["results"][0]["conflict"]["folder_path"] == "Home"
    assert usage(client, owner) == 7


@pytest.mark.parametrize("pair", [True, False])
def test_concurrent(
    client: TestClient, owner: Account, db_session: Session, pair: bool
) -> None:
    folder = root(client, owner)
    folders = [folder, make_folder(client, owner, folder, "Other")]
    if not pair:
        assert send(client, owner, folder).status_code == 201
    barrier = Barrier(2)

    def attempt(i: int) -> httpx.Response:
        barrier.wait(timeout=10)
        return send(
            client,
            owner,
            folders[i],
            name=["Café", "Cafe\u0301"][i],
            alter="Red" if pair else str(i),
        )

    with ThreadPoolExecutor(2) as pool:
        winner, loser = sorted(pool.map(attempt, [0, 1]), key=lambda r: r.status_code)
    assert winner.status_code == 201
    assert loser.status_code == 409
    print(loser.status_code, loser.headers["cache-control"], loser.json())
    error = loser.json()["error"]
    assert error["code"] == ("pair_taken" if pair else "quota_exceeded")
    if pair:
        assert error["details"]["file_id"] == winner.json()["id"]
    count = 1 if pair else 2
    assert usage(client, owner) == count * 4
    for model in (FileRow, BlobRow, ChunkRow):
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.vault_id == owner[1])
            )
            == count
        )


def test_lifecycle(client: TestClient, owner: Account, settings: Settings) -> None:
    folder = root(client, owner)
    add_file(
        settings,
        owner[1],
        UUID(folder),
        "old",
        "old",
        content_type=None,
        size_bytes=None,
        modified_at=datetime.now(UTC),
    )
    assert usage(client, owner) == 0
    assert send(client, owner, folder).status_code == 201
    assert usage(client, owner) == 4
    # Independent upload with identical bytes stands in for the future copy route.
    copy = send(client, owner, folder, alter="Blue")
    assert copy.status_code == 201
    with account(client, settings) as other:
        assert usage(client, other) == 0
    key = UUID(copy.json()["id"])
    with cast(FastAPI, client.app).state.session_factory() as session:
        for deleted in (datetime.now(UTC), None, datetime.now(UTC)):
            session.execute(
                update(FileRow).where(FileRow.id == key).values(deleted_at=deleted)
            )
            session.commit()
            assert usage(client, owner) == 8
        blob = session.scalar(
            delete(FileRow).where(FileRow.id == key).returning(FileRow.blob_id)
        )
        SqlBlobStore(session, owner[1]).delete(blob)
        session.commit()
    assert usage(client, owner) == 4


def test_stream(client: TestClient, owner: Account) -> None:
    def stream() -> Iterator[bytes]:
        yield b'--abc\r\nContent-Disposition: form-data; name="file"; filename="f"\r\n\r\n'
        yield b"12345"
        yield b"\r\n--abc--\r\n"

    headers = {**owner[0], "Content-Type": "multipart/form-data; boundary=abc"}
    response = client.post(FILES, headers=headers, content=stream())
    print(response.status_code, response.headers["cache-control"], response.json())
    assert "content-length" not in response.request.headers
    assert response.status_code == 413
    assert response.json()["error"]["details"] == {"max_file_bytes": 4}
    assert (
        client.post(FILES, headers=headers, content=next(stream()) + b"x").status_code
        == 422
    )
    assert usage(client, owner) == 0


def test_disconnect_releases_spool(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio
    from io import BytesIO
    from uuid import uuid4

    from starlette.requests import ClientDisconnect, Request
    from starlette.responses import Response
    from starlette.types import Message
    from tests.fakes.memory import MemoryStore, MemoryUnitOfWork

    from twin.adapters.api import uploads
    from twin.adapters.system_clock import SystemClock
    from twin.application.uploads import Uploads
    from twin.domain.vault import CurrentVault

    spool = BytesIO()
    monkeypatch.setattr(uploads, "TemporaryFile", lambda: spool)
    events: Iterator[Message] = iter(
        [
            {
                "type": "http.request",
                "body": b'--abc\r\nContent-Disposition: form-data; name="file"; filename="f"\r\n\r\nx',
                "more_body": True,
            },
            {"type": "http.disconnect"},
        ]
    )

    async def receive() -> Message:
        return next(events)

    request = Request(
        {
            "type": "http",
            "query_string": b"",
            "headers": [(b"content-type", b"multipart/form-data; boundary=abc")],
        },
        receive,
    )
    store = MemoryStore()
    with pytest.raises(ClientDisconnect):
        asyncio.run(
            uploads.upload(
                request,
                Response(),
                CurrentVault(uuid4(), uuid4(), uuid4()),
                MemoryUnitOfWork(store),
                Uploads(SystemClock(), 4, 8),
            )
        )
    assert spool.closed
    assert not store.blobs


def test_body_wait_releases_connection(
    client: TestClient, owner: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from collections.abc import AsyncIterator

    from starlette.requests import Request

    from twin.adapters.api import uploads

    app = cast(FastAPI, client.app)
    pool = app.state.session_factory.kw["bind"].pool
    baseline = pool.checkedout()
    pending = []

    async def waiting(self: Request) -> AsyncIterator[bytes]:
        pending.append(pool.checkedout())
        await asyncio.sleep(1)
        yield b""

    monkeypatch.setattr(Request, "stream", waiting)
    monkeypatch.setattr(uploads, "IDLE_SECONDS", 0.02)
    for response in (
        client.get(USAGE, headers=owner[0]),
        client.post(FILES, headers=owner[0], files={"file": ("file", b"x")}),
    ):
        assert response.status_code == 422
        assert (
            response.json()["error"]["details"]["fields"][0]["reason"]
            == "transfer_timeout"
        )
    assert pending == [baseline, baseline]
