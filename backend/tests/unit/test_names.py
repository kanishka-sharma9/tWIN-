from dataclasses import FrozenInstanceError

import pytest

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
