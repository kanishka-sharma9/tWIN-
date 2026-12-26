import base64
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from tests.fakes.memory import MemoryStore, MemoryUnitOfWork

from twin.application.folder_listing import FolderCursorCodec, InvalidFolderCursor
from twin.application.ports.folder_read_repository import CursorPosition
from twin.domain.names import FolderName
from twin.domain.vault import Folder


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


def test_cursor_is_encrypted_and_handles_expanded_unicode_keys() -> None:
    codec = FolderCursorCodec("a-secret-that-is-long-enough-for-this-test")
    vault, folder, item = uuid4(), uuid4(), uuid4()
    key = FolderName("ΐ" * 255).key
    position = CursorPosition(
        "children", vault, folder, None, None, 0, 0, key, key, item
    )
    token = codec.encode(position)
    assert key.encode("utf-8") not in base64.urlsafe_b64decode(token)
    assert len(token) < 4096
    assert (
        codec.decode(
            token,
            route="children",
            vault_id=vault,
            folder_id=folder,
            sort=None,
            direction=None,
        )
        == position
    )


def test_cursor_tampering_and_malformed_tokens_fail_closed() -> None:
    codec = FolderCursorCodec("a-secret-that-is-long-enough-for-this-test")
    position = CursorPosition(
        "children", uuid4(), uuid4(), None, None, 0, 0, "Reports", "reports", uuid4()
    )
    token = codec.encode(position)
    for malformed in (
        token + "x",
        ("x" if token[0] != "x" else "y") + token[1:],
        "not-a-token",
        "x" * 5000,
    ):
        with pytest.raises(InvalidFolderCursor):
            codec.decode(
                malformed,
                route="children",
                vault_id=position.vault_id,
                folder_id=position.folder_id,
                sort=None,
                direction=None,
            )


def test_memory_folder_read_fake_uses_stored_rows() -> None:

    from twin.domain.names import FolderName

    now = datetime.now(UTC)
    vault, root, child, nested = uuid4(), uuid4(), uuid4(), uuid4()
    store = MemoryStore()
    store.folders = [
        Folder(root, vault, None, FolderName("Home"), now, now),
        Folder(child, vault, root, FolderName("Work"), now, now),
        Folder(nested, vault, child, FolderName("Reports"), now, now),
    ]
    reads = MemoryUnitOfWork(store).folder_reads
    assert reads.get_live_folder(vault, root)
    page = reads.children(vault, root, None, 5)
    assert [(item.name, item.has_children) for item in page] == [("Work", True)]
    assert reads.breadcrumbs(vault, nested) == [
        (root, "Home"),
        (child, "Work"),
        (nested, "Reports"),
    ]
