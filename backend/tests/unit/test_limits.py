from uuid import uuid4

import pytest
from pydantic import ValidationError
from tests.fakes.memory import MemoryStore, MemoryUnitOfWork

from twin.adapters.system_clock import SystemClock
from twin.application.uploads import FileTooLarge, QuotaExceeded, Uploads
from twin.settings import Settings


@pytest.mark.parametrize("name", ["TWIN_MAX_FILE_BYTES", "TWIN_VAULT_QUOTA_BYTES"])
@pytest.mark.parametrize("value", ["-1", "0", "1.5", "invalid"])
def test_invalid_settings(
    name: str, value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings()


def test_copy_limits() -> None:
    with MemoryUnitOfWork(MemoryStore()) as uow:
        vault = uuid4()
        policy = Uploads(SystemClock(), 4, 8)
        policy.check_increase(uow, vault, [4, 4])
        with pytest.raises(QuotaExceeded):
            policy.check_increase(uow, vault, [4, 4, 1])
        with pytest.raises(FileTooLarge):
            Uploads(SystemClock(), 3, 5).check_increase(uow, vault, [4, 4])
