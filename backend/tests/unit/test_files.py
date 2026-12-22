from datetime import UTC, datetime
from uuid import uuid4

import pytest

from twin.domain.files import FileConflict, FileIdentity, FolderNotFound, PairTaken
from twin.domain.names import Alter, FileName
from twin.domain.vault import Folder


def test_conflict_rejects_cycles_and_foreign_ancestors() -> None:
    vault, child, parent = uuid4(), uuid4(), uuid4()
    now = datetime.now(UTC)
    file = FileIdentity(uuid4(), vault, child, FileName("a"), Alter("b"), now)
    folders = {child: Folder(child, vault, parent, "Photos", now)}
    for invalid in (
        Folder(parent, vault, child, "Loop", now),
        Folder(parent, uuid4(), None, "Private", now),
    ):
        folders[parent] = invalid
        with pytest.raises(FolderNotFound):
            FileConflict.locate(file, folders)


def test_vanished_conflict_does_not_expose_stale_details() -> None:
    error = PairTaken(None)
    assert error.code == "pair_taken"
    assert error.details == {}
