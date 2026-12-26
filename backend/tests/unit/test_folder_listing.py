from datetime import UTC, datetime
from uuid import uuid4

import pytest

from twin.application.folder_listing import FolderCursorCodec, InvalidFolderCursor
from twin.application.ports.folder_read_repository import CursorPosition


def test_cursor_round_trip_and_request_binding() -> None:
    vault, folder, item = uuid4(), uuid4(), uuid4()
    codec = FolderCursorCodec("a-secret-that-is-long-enough-for-this-test")
    position = CursorPosition(
        "contents",
        vault,
        folder,
        "modified",
        "desc",
        1,
        0,
        datetime(2026, 12, 25, 11, 2, 3, tzinfo=UTC),
        "Report.pdf",
        item,
    )
    token = codec.encode(position)
    assert (
        codec.decode(
            token,
            route="contents",
            vault_id=vault,
            folder_id=folder,
            sort="modified",
            direction="desc",
        )
        == position
    )
    with pytest.raises(InvalidFolderCursor):
        codec.decode(
            token,
            route="contents",
            vault_id=uuid4(),
            folder_id=folder,
            sort="modified",
            direction="desc",
        )
    with pytest.raises(InvalidFolderCursor):
        codec.decode(
            token,
            route="contents",
            vault_id=vault,
            folder_id=uuid4(),
            sort="modified",
            direction="desc",
        )
    with pytest.raises(InvalidFolderCursor):
        codec.decode(
            token,
            route="children",
            vault_id=vault,
            folder_id=folder,
            sort=None,
            direction=None,
        )
    with pytest.raises(InvalidFolderCursor):
        codec.decode(
            token,
            route="contents",
            vault_id=vault,
            folder_id=folder,
            sort="name",
            direction="desc",
        )
    with pytest.raises(InvalidFolderCursor):
        codec.decode(
            token,
            route="contents",
            vault_id=vault,
            folder_id=folder,
            sort="modified",
            direction="asc",
        )


def test_cursor_tampering_and_malformed_tokens_fail_closed() -> None:
    codec = FolderCursorCodec("a-secret-that-is-long-enough-for-this-test")
    position = CursorPosition(
        "children", uuid4(), uuid4(), None, None, 0, 0, "Reports", "reports", uuid4()
    )
    token = codec.encode(position)
    for malformed in (token[:-1] + "x", "not-a-token", "x" * 5000):
        with pytest.raises(InvalidFolderCursor):
            codec.decode(
                malformed,
                route="children",
                vault_id=position.vault_id,
                folder_id=position.folder_id,
                sort=None,
                direction=None,
            )
