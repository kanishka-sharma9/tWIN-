from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from tests.api.accounts import Account, account

from twin.adapters.persistence.models import FileRow, FolderRow
from twin.domain.names import Alter, FileName
from twin.settings import Settings

FOLDERS = "/api/folders"


def add_file(
    settings: Settings,
    vault_id: UUID,
    folder_id: UUID,
    name: str,
    alter: str,
    *,
    content_type: str | None,
    size_bytes: int | None,
    modified_at: datetime,
) -> UUID:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    file_id = uuid4()
    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            session.add(
                FileRow(
                    id=file_id,
                    vault_id=vault_id,
                    folder_id=folder_id,
                    name=name,
                    alter=alter,
                    name_key=FileName(name).key,
                    alter_key=Alter(alter).key,
                    content_type=content_type,
                    size_bytes=size_bytes,
                    modified_at=modified_at,
                )
            )
    finally:
        engine.dispose()
    return file_id


def make_folder(client: TestClient, owner: Account, parent_id: str, name: str) -> str:
    response = client.post(
        FOLDERS, headers=owner[0], json={"parent_id": parent_id, "name": name}
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def test_children_paging_and_empty_contents_path(
    client: TestClient, owner: Account, settings: Settings
) -> None:
    root = client.get(FOLDERS + "/root", headers=owner[0]).json()["id"]
    alpha = make_folder(client, owner, root, "Alpha")
    beta = make_folder(client, owner, root, "Beta")
    add_file(
        settings,
        owner[1],
        UUID(beta),
        "only.txt",
        "Draft",
        content_type=None,
        size_bytes=None,
        modified_at=datetime.now(UTC),
    )
    make_folder(client, owner, alpha, "Nested")
    deleted = make_folder(client, owner, root, "Deleted")
    from sqlalchemy import create_engine

    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            session.query(FolderRow).filter(FolderRow.id == UUID(deleted)).update(
                {"deleted_at": datetime.now(UTC)}
            )
    finally:
        engine.dispose()

    first = client.get(f"{FOLDERS}/{root}/children?limit=1", headers=owner[0])
    assert first.status_code == 200
    assert first.json()["items"] == [
        {"id": alpha, "name": "Alpha", "has_children": True}
    ]
    assert first.json()["next_cursor"]
    second = client.get(
        f"{FOLDERS}/{root}/children?limit=1&cursor={first.json()['next_cursor']}",
        headers=owner[0],
    )
    assert [item["name"] for item in second.json()["items"]] == ["Beta"]
    assert second.json()["next_cursor"] is None
    assert second.json()["items"][0]["has_children"] is False

    nested = client.get(f"{FOLDERS}/{alpha}/contents", headers=owner[0]).json()
    assert [crumb["name"] for crumb in nested["breadcrumbs"]] == ["Home", "Alpha"]
    assert [item["name"] for item in nested["items"]] == ["Nested"]
    empty_id = make_folder(client, owner, root, "Empty")
    empty = client.get(f"{FOLDERS}/{empty_id}/contents", headers=owner[0])
    assert empty.status_code == 200
    assert empty.json()["items"] == []
    assert empty.json()["next_cursor"] is None
    assert [crumb["name"] for crumb in empty.json()["breadcrumbs"]] == ["Home", "Empty"]


@pytest.mark.parametrize("sort", ["name", "alter", "type", "size", "modified"])
@pytest.mark.parametrize("direction", ["asc", "desc"])
def test_all_contents_sorts_page_without_duplicates(
    client: TestClient,
    owner: Account,
    settings: Settings,
    sort: str,
    direction: str,
) -> None:
    root = client.get(FOLDERS + "/root", headers=owner[0]).json()["id"]
    folder_ids = [
        make_folder(client, owner, root, "Zulu"),
        make_folder(client, owner, root, "alpha"),
    ]
    fixed = datetime(2026, 1, 1, tzinfo=UTC)
    from sqlalchemy import create_engine

    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            session.query(FolderRow).filter(
                FolderRow.id.in_([UUID(x) for x in folder_ids])
            ).update({"modified_at": fixed}, synchronize_session=False)
    finally:
        engine.dispose()
    for name, alter, content_type, size, modified in (
        ("c.txt", "Beta", "text/plain", 5, fixed + timedelta(days=2)),
        ("A.txt", "alpha", "application/pdf", 0, fixed),
        ("b.txt", "Gamma", None, None, fixed + timedelta(days=1)),
        ("d.txt", "Beta", "text/plain", 5, fixed + timedelta(days=2)),
    ):
        add_file(
            settings,
            owner[1],
            UUID(root),
            name,
            alter,
            content_type=content_type,
            size_bytes=size,
            modified_at=modified,
        )

    gathered: list[dict[str, object]] = []
    cursor: str | None = None
    while True:
        params = f"?limit=1&sort={sort}&direction={direction}"
        if cursor:
            params += f"&cursor={cursor}"
        response = client.get(f"{FOLDERS}/{root}/contents{params}", headers=owner[0])
        assert response.status_code == 200, response.text
        body = response.json()
        gathered.extend(body["items"])
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert len(gathered) == 6
    assert len({item["id"] for item in gathered}) == 6
    assert [item["kind"] for item in gathered[:2]] == ["folder", "folder"]
    assert all(item["kind"] == "file" for item in gathered[2:])
    expected_folder_names = ["alpha", "Zulu"]
    if sort == "name" and direction == "desc":
        expected_folder_names.reverse()
    assert [item["name"] for item in gathered[:2]] == expected_folder_names
    file_names = [item["name"] for item in gathered[2:]]
    expected_files = {
        "name": ["A.txt", "b.txt", "c.txt", "d.txt"],
        "alter": ["c.txt", "d.txt", "b.txt", "A.txt"],
        "type": ["A.txt", "c.txt", "d.txt", "b.txt"],
        "size": ["A.txt", "c.txt", "d.txt", "b.txt"],
        "modified": ["A.txt", "b.txt", "c.txt", "d.txt"],
    }[sort]
    if direction == "desc":
        expected_files = {
            "name": ["d.txt", "c.txt", "b.txt", "A.txt"],
            "alter": ["A.txt", "b.txt", "c.txt", "d.txt"],
            "type": ["c.txt", "d.txt", "A.txt", "b.txt"],
            "size": ["c.txt", "d.txt", "A.txt", "b.txt"],
            "modified": ["c.txt", "d.txt", "b.txt", "A.txt"],
        }[sort]
    assert file_names == expected_files


def test_cursor_scope_invalid_parameters_and_vault_isolation(
    client: TestClient, owner: Account, settings: Settings
) -> None:
    root = client.get(FOLDERS + "/root", headers=owner[0]).json()["id"]
    make_folder(client, owner, root, "A")
    make_folder(client, owner, root, "B")
    first = client.get(f"{FOLDERS}/{root}/children?limit=1", headers=owner[0]).json()
    cursor = first["next_cursor"]
    assert cursor
    response = client.get(
        f"{FOLDERS}/{root}/contents?cursor={cursor}", headers=owner[0]
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"]["fields"][0]["field"] == "cursor"
    changed = client.get(
        f"{FOLDERS}/{root}/children?cursor={cursor}x", headers=owner[0]
    )
    assert changed.status_code == 422
    for limit in (0, 201):
        assert (
            client.get(
                f"{FOLDERS}/{root}/children?limit={limit}", headers=owner[0]
            ).status_code
            == 422
        )
    assert (
        client.get(
            f"{FOLDERS}/{root}/contents?sort=invalid", headers=owner[0]
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"{FOLDERS}/{root}/contents?direction=side", headers=owner[0]
        ).status_code
        == 422
    )
    content_page = client.get(
        f"{FOLDERS}/{root}/contents?limit=1", headers=owner[0]
    ).json()
    content_cursor = content_page["next_cursor"]
    assert content_cursor
    replay = client.get(
        f"{FOLDERS}/{root}/contents?cursor={content_cursor}&sort=size",
        headers=owner[0],
    )
    assert replay.status_code == 422
    child = make_folder(client, owner, root, "Child")
    wrong_folder = client.get(
        f"{FOLDERS}/{child}/contents?cursor={content_cursor}", headers=owner[0]
    )
    assert wrong_folder.status_code == 422
    assert (
        client.get(f"{FOLDERS}/{uuid4()}/children", headers=owner[0]).json()["error"][
            "code"
        ]
        == "folder_not_found"
    )

    with account(client, settings) as other:
        assert (
            client.get(f"{FOLDERS}/{root}/contents", headers=other[0]).json()["error"][
                "code"
            ]
            == "folder_not_found"
        )


def test_browsing_is_vault_scoped_and_hides_deleted_rows(
    client: TestClient, owner: Account, settings: Settings
) -> None:
    root = client.get(FOLDERS + "/root", headers=owner[0]).json()["id"]
    folder = make_folder(client, owner, root, "Gone")
    child_file = add_file(
        settings,
        owner[1],
        UUID(root),
        "gone.txt",
        "Old",
        content_type="text/plain",
        size_bytes=3,
        modified_at=datetime.now(UTC),
    )
    from sqlalchemy import create_engine

    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            session.query(FolderRow).filter(FolderRow.id == UUID(folder)).update(
                {"deleted_at": datetime.now(UTC)}
            )
            session.query(FileRow).filter(FileRow.id == child_file).update(
                {"deleted_at": datetime.now(UTC)}
            )
    finally:
        engine.dispose()
    assert (
        client.get(f"{FOLDERS}/{folder}/children", headers=owner[0]).json()["error"][
            "code"
        ]
        == "folder_not_found"
    )
    result = client.get(f"{FOLDERS}/{root}/contents", headers=owner[0]).json()
    assert result["items"] == []
    assert (
        client.get(f"{FOLDERS}/{root}/contents").json()["error"]["code"]
        == "unauthorized"
    )

    with account(client, settings) as foreign:
        assert (
            client.get(f"{FOLDERS}/{root}/children", headers=foreign[0]).json()[
                "error"
            ]["code"]
            == "folder_not_found"
        )
        assert (
            client.get(f"{FOLDERS}/{root}/contents", headers=foreign[0]).json()[
                "error"
            ]["code"]
            == "folder_not_found"
        )


def test_cursor_resume_after_deleted_anchor(
    client: TestClient, owner: Account, settings: Settings
) -> None:
    root = client.get(FOLDERS + "/root", headers=owner[0]).json()["id"]
    for name in ("A", "B", "C"):
        add_file(
            settings,
            owner[1],
            UUID(root),
            f"{name}.txt",
            "Draft",
            content_type="text/plain",
            size_bytes=1,
            modified_at=datetime.now(UTC),
        )
    first = client.get(f"{FOLDERS}/{root}/contents?limit=1", headers=owner[0]).json()
    assert first["items"][0]["name"] == "A.txt"
    from sqlalchemy import create_engine

    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            session.query(FileRow).filter(
                FileRow.id == UUID(first["items"][0]["id"])
            ).update({"deleted_at": datetime.now(UTC)})
    finally:
        engine.dispose()
    add_file(
        settings,
        owner[1],
        UUID(root),
        "0.txt",
        "Draft",
        content_type=None,
        size_bytes=None,
        modified_at=datetime.now(UTC),
    )
    second = client.get(
        f"{FOLDERS}/{root}/contents?limit=1&cursor={first['next_cursor']}",
        headers=owner[0],
    ).json()
    assert second["items"][0]["name"] == "B.txt"
    third = client.get(
        f"{FOLDERS}/{root}/contents?limit=1&cursor={second['next_cursor']}",
        headers=owner[0],
    ).json()
    assert third["items"][0]["name"] == "C.txt"
    assert third["next_cursor"] is None


def test_query_count_and_default_page_stay_bounded_at_5000_files(
    client: TestClient, owner: Account, settings: Settings
) -> None:
    from sqlalchemy import create_engine, event, insert
    from sqlalchemy.engine import Engine

    root = client.get(FOLDERS + "/root", headers=owner[0]).json()["id"]
    engine = create_engine(settings.database_url)

    def rows(start: int, stop: int) -> list[dict[str, object]]:
        return [
            {
                "id": uuid4(),
                "vault_id": owner[1],
                "folder_id": UUID(root),
                "name": f"File {index:05}.txt",
                "alter": "Draft",
                "name_key": f"File {index:05}.txt",
                "alter_key": "Draft",
                "content_type": "text/plain",
                "size_bytes": index,
                "modified_at": datetime(2026, 1, 1, tzinfo=UTC),
            }
            for index in range(start, stop)
        ]

    try:
        with Session(engine) as session, session.begin():
            session.execute(insert(FileRow), rows(0, 50))
        application = cast(FastAPI, client.app)
        app_engine: Engine = application.state.session_factory.kw["bind"]
        statement_counts = [0]

        def count_statement(*_args: object) -> None:
            statement_counts[0] += 1

        event.listen(app_engine, "before_cursor_execute", count_statement)
        first = client.get(f"{FOLDERS}/{root}/contents", headers=owner[0])
        small_count = statement_counts[0]
        statement_counts[0] = 0
        with Session(engine) as session, session.begin():
            session.execute(insert(FileRow), rows(50, 5000))
        large = client.get(f"{FOLDERS}/{root}/contents", headers=owner[0])
        large_count = statement_counts[0]
        statement_counts[0] = 0
        deep = client.get(
            f"{FOLDERS}/{root}/contents?cursor={large.json()['next_cursor']}",
            headers=owner[0],
        )
        deep_count = statement_counts[0]
        event.remove(app_engine, "before_cursor_execute", count_statement)
    finally:
        engine.dispose()
    assert first.status_code == large.status_code == 200
    assert len(first.json()["items"]) == len(large.json()["items"]) == 50
    assert first.json()["next_cursor"] is None
    assert large.json()["next_cursor"] is not None
    assert large_count == small_count
    assert deep_count <= large_count
    assert len(deep.json()["items"]) == 50
    wider = client.get(f"{FOLDERS}/{root}/contents?limit=200", headers=owner[0])
    assert len(wider.json()["items"]) == 200


def test_moved_folder_listing_matches_pair_path(
    client: TestClient, owner: Account, settings: Settings
) -> None:
    from tests.api.test_folders import create

    root = client.get(FOLDERS + "/root", headers=owner[0]).json()["id"]
    work = create(client, owner, root, "Work")
    reports = create(client, owner, work, "Reports")
    archive = create(client, owner, root, "Archive")
    create(client, owner, archive, "reports")
    file_id = add_file(
        settings,
        owner[1],
        UUID(reports),
        "Annual.pdf",
        "Tax",
        content_type="application/pdf",
        size_bytes=100,
        modified_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    other_file = add_file(
        settings,
        owner[1],
        UUID(reports),
        "Annual.pdf",
        "Draft",
        content_type=None,
        size_bytes=None,
        modified_at=datetime.now(UTC),
    )
    home = {"id": root, "name": "Home"}
    contents_url = f"{FOLDERS}/{reports}/contents"
    conflict = client.post(
        f"{FOLDERS}/{reports}/move",
        headers=owner[0],
        json={"parent_id": archive},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "folder_name_taken"
    assert client.get(contents_url, headers=owner[0]).json()["breadcrumbs"] == [
        home,
        {"id": work, "name": "Work"},
        {"id": reports, "name": "Reports"},
    ]
    retry = client.post(
        f"{FOLDERS}/{reports}/move",
        headers=owner[0],
        json={"parent_id": archive, "name": "Annual"},
    )
    assert retry.status_code == 200
    moved = [
        home,
        {"id": archive, "name": "Archive"},
        {"id": reports, "name": "Annual"},
    ]
    for direction, expected in (
        ("asc", [other_file, file_id]),
        ("desc", [file_id, other_file]),
    ):
        params = {"limit": "1", "sort": "alter", "direction": direction}
        for item_id in expected:
            page = client.get(contents_url, headers=owner[0], params=params).json()
            assert page["breadcrumbs"] == moved
            assert [item["id"] for item in page["items"]] == [str(item_id)]
            params["cursor"] = page["next_cursor"]
        assert page["next_cursor"] is None
    pairs = {"pairs": [{"name": "Annual.pdf", "alter": a} for a in ("Tax", "Draft")]}
    lookup = "/api/files/pair-availability"
    results = client.post(lookup, headers=owner[0], json=pairs).json()["results"]
    assert [row["conflict"]["folder_path"] for row in results] == [
        "Home/Archive/Annual"
    ] * 2
    with account(client, settings) as other:
        other_root = client.get(FOLDERS + "/root", headers=other[0]).json()["id"]
        assert client.get(
            f"{FOLDERS}/{other_root}/contents", headers=other[0]
        ).json() == {
            "items": [],
            "next_cursor": None,
            "breadcrumbs": [{"id": other_root, "name": "Home"}],
        }
        for folder in (root, work, archive, reports):
            for route in ("children", "contents"):
                assert (
                    client.get(
                        f"{FOLDERS}/{folder}/{route}", headers=other[0]
                    ).status_code
                    == 404
                )
        results = client.post(lookup, headers=other[0], json=pairs).json()["results"]
        assert [row.get("conflict") for row in results] == [None, None]
    cycle = client.post(
        f"{FOLDERS}/{archive}/move", headers=owner[0], json={"parent_id": reports}
    )
    assert cycle.status_code == 409
    assert cycle.json()["error"]["code"] == "folder_cycle"
    assert client.get(contents_url, headers=owner[0]).json()["breadcrumbs"] == moved


@pytest.mark.parametrize("route", ["children", "contents"])
def test_listing_errors(
    client: TestClient, owner: Account, settings: Settings, route: str
) -> None:
    from sqlalchemy import create_engine

    root = client.get(FOLDERS + "/root", headers=owner[0]).json()["id"]
    deleted = make_folder(client, owner, root, "Deleted")
    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            session.query(FolderRow).filter(FolderRow.id == UUID(deleted)).update(
                {"deleted_at": datetime.now(UTC)}
            )
    finally:
        engine.dispose()
    child = make_folder(client, owner, root, "A")
    make_folder(client, owner, root, "B")
    url = f"{FOLDERS}/{root}/{route}"
    assert client.get(url).status_code == 401
    token = client.get(url + "?limit=1", headers=owner[0]).json()["next_cursor"]
    assert token
    with account(client, settings) as other:
        foreign = client.get(FOLDERS + "/root", headers=other[0]).json()["id"]
        missing = client.get(f"{FOLDERS}/{uuid4()}/{route}", headers=owner[0])
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "folder_not_found"
        for folder_id in (foreign, deleted):
            hidden = client.get(f"{FOLDERS}/{folder_id}/{route}", headers=owner[0])
            assert hidden.status_code == 404
            assert hidden.json() == missing.json()
        other_route = "contents" if route == "children" else "children"
        for target, headers, field in [
            (url + "?limit=0", owner[0], "limit"),
            (url + "?limit=201", owner[0], "limit"),
            (f"{FOLDERS}/invalid/{route}", owner[0], "folder_id"),
            (url + "?cursor=" + token + "x", owner[0], "cursor"),
            (f"{FOLDERS}/{root}/{other_route}?cursor={token}", owner[0], "cursor"),
            (f"{FOLDERS}/{child}/{route}?cursor={token}", owner[0], "cursor"),
            (f"{FOLDERS}/{foreign}/{route}?cursor={token}", other[0], "cursor"),
        ]:
            invalid = client.get(target, headers=headers)
            assert invalid.status_code == 422
            error = invalid.json()["error"]
            assert error["code"] == "validation_error"
            assert error["details"]["fields"][0]["field"] == field


@pytest.mark.parametrize("sort", ["name", "alter", "type", "size", "modified"])
@pytest.mark.parametrize("direction", ["asc", "desc"])
def test_large_tied_pages(
    client: TestClient, owner: Account, settings: Settings, sort: str, direction: str
) -> None:
    from sqlalchemy import create_engine

    root = client.get(FOLDERS + "/root", headers=owner[0]).json()["id"]
    folder = make_folder(client, owner, root, "Work")
    entries = [(uuid4(), ("a" if n % 2 else "A") + str(n)) for n in range(399)]
    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            session.add_all(
                FileRow(
                    id=file_id,
                    vault_id=owner[1],
                    folder_id=UUID(root),
                    name="same.txt",
                    name_key="same.txt",
                    alter=alter,
                    alter_key=alter,
                    modified_at=datetime(2026, 1, 1, tzinfo=UTC),
                )
                for file_id, alter in entries
            )
    finally:
        engine.dispose()
    if sort == "alter":
        entries.sort(key=lambda pair: pair[1], reverse=direction == "desc")
    else:
        entries.sort()
    expected = [folder, *[str(pair[0]) for pair in entries]]
    for limit in (50, 200):
        params = {"limit": str(limit), "sort": sort, "direction": direction}
        for start in range(0, len(expected), limit):
            page = client.get(
                f"{FOLDERS}/{root}/contents", params=params, headers=owner[0]
            ).json()
            assert [item["id"] for item in page["items"]] == expected[
                start : start + limit
            ]
            assert bool(page["next_cursor"]) == (start + limit < len(expected))
            params["cursor"] = page["next_cursor"]
