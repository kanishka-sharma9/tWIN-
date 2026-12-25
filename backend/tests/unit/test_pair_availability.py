from datetime import UTC, datetime
from uuid import uuid4

from tests.fakes.memory import MemoryStore, MemoryUnitOfWork

from twin.application.pair_availability import Availability, check_availability
from twin.domain.files import FileConflict, FileIdentity
from twin.domain.names import Alter, FileName, FolderName
from twin.domain.vault import Folder


def test_all_normalized_duplicates_take_precedence_and_keep_input_order() -> None:
    vault_id = uuid4()
    now = datetime.now(UTC)
    root = Folder(uuid4(), vault_id, None, FolderName("Home"), now, now)
    file = FileIdentity(
        uuid4(), vault_id, root.id, FileName("Café"), Alter("January"), root.created_at
    )
    store = MemoryStore()
    store.folders.append(root)
    store.files.append(file)
    variant = (FileName("Cafe\u0301"), Alter("January  "))
    other = (file.name, Alter("February"))
    with MemoryUnitOfWork(store) as uow:
        assert check_availability(uow.files, vault_id, [variant]) == [
            Availability(
                False, "pair_taken", FileConflict(file.id, "Café", "January", "Home")
            )
        ]
        duplicate = Availability(False, "duplicate_in_request", None)
        assert check_availability(
            uow.files, vault_id, [variant, other, file.pair, variant]
        ) == [duplicate, Availability(True, None, None), duplicate, duplicate]
