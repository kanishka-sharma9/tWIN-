from dataclasses import FrozenInstanceError

import pytest

from twin.domain.errors import DomainError
from twin.domain.names import Alter, FileName, FolderName

type NameType = type[FileName | FolderName | Alter]


@pytest.mark.parametrize(
    ("kind", "limit"), [(FileName, 255), (FolderName, 255), (Alter, 100)]
)
def test_valid_values_keep_display_text(kind: NameType, limit: int) -> None:
    for text in ("a", "CON", "  🐈" + "A" * (limit - 1)):
        name = kind(text)
        assert name.value == text
        assert name.key == text.strip().casefold()
        for attribute in ("value", "key"):
            with pytest.raises(FrozenInstanceError):
                setattr(name, attribute, "changed")


@pytest.mark.parametrize("kind", [FileName, FolderName, Alter])
def test_equivalent_spellings_have_one_identity(kind: NameType) -> None:
    raw = "  Straße-Cafe\u0301.PDF"
    a = kind(raw)
    b = kind("STRASSE-CAFÉ.pdf")
    assert a.value == raw
    assert a.key == b.key == "strasse-café.pdf"
    assert a == b
    assert hash(a) == hash(b)


def test_extensions_and_types_distinguish_values() -> None:
    assert FileName("report.pdf") != FileName("report.docx")
    assert len({FileName("x"), FolderName("x"), Alter("x")}) == 3


@pytest.mark.parametrize(
    ("kind", "field"),
    [(FileName, "name"), (FolderName, "folder_name"), (Alter, "alter")],
)
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "blank"),
        (" \u2003", "blank"),
        ("x.", "trailing_dot"),
        ("x ", "trailing_whitespace"),
        ("x\u00a0", "trailing_whitespace"),
        ("\tx", "control_character"),
        ("x\n", "control_character"),
        ("a\x00b", "control_character"),
        ("a\x7fb", "control_character"),
        ("a\x85b", "control_character"),
        ("a\ud800", "invalid_unicode"),
        *[(f"a{char}b", "forbidden_character") for char in '\\/:*?"<>|'],
    ],
)
def test_invalid_values_report_field_and_reason(
    kind: NameType, field: str, text: str, reason: str
) -> None:
    with pytest.raises(DomainError) as exc:
        kind(text)
    assert exc.value.code == f"invalid_{field}"
    assert exc.value.details == {"field": field, "reason": reason}


@pytest.mark.parametrize(
    ("kind", "field", "limit"),
    [(FileName, "name", 255), (FolderName, "folder_name", 255), (Alter, "alter", 100)],
)
def test_one_character_over_the_limit(kind: NameType, field: str, limit: int) -> None:
    with pytest.raises(DomainError) as exc:
        kind("a" * (limit + 1))
    assert exc.value.code == f"invalid_{field}"
    assert exc.value.details == {"field": field, "reason": "too_long"}
