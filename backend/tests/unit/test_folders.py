from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from twin.domain.files import FolderNotFound
from twin.domain.folders import (
    FolderCycle,
    RootFolderProtected,
    check_destination,
    require_child,
)
from twin.domain.names import FolderName
from twin.domain.vault import Folder

NOW = datetime.now(UTC)


def test_root_is_protected_but_is_a_valid_destination() -> None:
    root = Folder(uuid4(), uuid4(), None, FolderName("Home"), NOW, NOW)
    with pytest.raises(RootFolderProtected):
        require_child(root)
    check_destination(root.vault_id, uuid4(), root.id, {root.id: root}.get)


def test_destination_must_reach_a_live_root_without_crossing_the_source() -> None:
    vault, source, parent, dest = uuid4(), uuid4(), uuid4(), uuid4()
    child = Folder(dest, vault, parent, FolderName("Docs"), NOW, NOW)
    chain = {dest: child}
    with pytest.raises(FolderNotFound):
        check_destination(vault, source, dest, chain.get)
    for link in (dest, source):
        chain[parent] = replace(child, id=parent, parent_id=link)
        with pytest.raises(FolderCycle):
            check_destination(vault, source, dest, chain.get)
    for root in (replace(child, vault_id=uuid4()), replace(child, deleted_at=NOW)):
        chain[parent] = replace(root, id=parent, parent_id=None)
        with pytest.raises(FolderNotFound):
            check_destination(vault, source, dest, chain.get)
