"""Display values and comparison keys for the vault's naming rules (D-032)."""

import unicodedata
from dataclasses import dataclass, field
from typing import ClassVar

from twin.domain.errors import DomainError


class InvalidName(DomainError):
    code = "invalid_name"


class InvalidAlter(DomainError):
    code = "invalid_alter"


class InvalidFolderName(DomainError):
    code = "invalid_folder_name"


def _invalid_reason(value: object, kind: type[_Name]) -> str | None:
    if not isinstance(value, str):
        return "invalid_type"
    trimmed = value.strip()
    if len(trimmed) > kind._limit:
        return "too_long"
    # Inspect the original text so stripping cannot hide control characters.
    for char in value:
        category = unicodedata.category(char)
        if category == "Cc":
            return "control_character"
        if category == "Cs":
            return "invalid_unicode"
        if char in '\\/:*?"<>|':
            return "forbidden_character"
    if not trimmed:
        return "blank"
    if not issubclass(kind, FolderName) and value[0].isspace():
        return "leading_whitespace"
    if issubclass(kind, Alter):
        value = value.rstrip()
    if value[-1].isspace():
        return "trailing_whitespace"
    if value.endswith("."):
        return "trailing_dot"
    if issubclass(kind, FileName):
        stem, _, extension = value.rpartition(".")
        if stem and any(char.isupper() for char in extension):
            return "uppercase_extension"
    return None


@dataclass(frozen=True, slots=True)
class _Name:
    # Dataclass equality requires the same concrete type and compares only the key.
    value: str = field(compare=False)
    key: str = field(init=False)

    _field: ClassVar[str]
    _limit: ClassVar[int] = 255
    _error: ClassVar[type[DomainError]]

    def __post_init__(self) -> None:
        reason = _invalid_reason(self.value, type(self))
        if reason:
            raise self._error(
                f"Invalid {self._field.replace('_', ' ')}.",
                details={"field": self._field, "reason": reason},
            )
        if isinstance(self, Alter):
            object.__setattr__(self, "value", self.value.rstrip())
        if isinstance(self, FolderName):
            key = unicodedata.normalize("NFC", self.value.strip()).casefold()
        else:
            key = unicodedata.normalize("NFC", self.value)
        object.__setattr__(self, "key", key)


@dataclass(frozen=True, slots=True)
class FileName(_Name):
    _field = "name"
    _error = InvalidName


@dataclass(frozen=True, slots=True)
class Alter(_Name):
    _field = "alter"
    _limit = 100
    _error = InvalidAlter


@dataclass(frozen=True, slots=True)
class FolderName(_Name):
    _field = "folder_name"
    _error = InvalidFolderName
