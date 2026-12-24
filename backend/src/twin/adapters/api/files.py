from typing import Annotated

from fastapi import APIRouter, Depends, Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field

from twin.adapters.api.dependencies import get_current_vault, get_uow
from twin.application.pair_availability import Availability, check_availability
from twin.application.ports.unit_of_work import UnitOfWork
from twin.domain.files import Pair
from twin.domain.names import Alter, FileName, InvalidAlter, InvalidName
from twin.domain.vault import CurrentVault

router = APIRouter(prefix="/files", tags=["files"])


class PairInput(BaseModel, extra="forbid"):
    name: str = Field(
        description=(
            "File name, 1 to 255 characters without leading or trailing whitespace. "
            "Use lowercase letters in the final extension, if present."
        )
    )
    alter: str = Field(
        description=(
            "Alter, 1 to 100 characters after trailing whitespace is removed. "
            "Leading whitespace is invalid."
        )
    )


class PairAvailabilityRequest(BaseModel, extra="forbid"):
    pairs: list[PairInput] = Field(min_length=1, max_length=100)

    def validated_pairs(self) -> list[Pair]:
        pairs: list[Pair] = []
        for index, item in enumerate(self.pairs):
            try:
                pairs.append((FileName(item.name), Alter(item.alter)))
            except (InvalidName, InvalidAlter) as error:
                raise RequestValidationError(
                    [
                        {
                            "loc": ("body", "pairs", index, error.details["field"]),
                            "msg": error.details["reason"],
                            "type": error.code,
                        }
                    ]
                ) from error
        return pairs


class PairAvailabilityResponse(BaseModel):
    results: list[Availability]


@router.post("/pair-availability")
def pair_availability(
    body: PairAvailabilityRequest,
    response: Response,
    vault: Annotated[CurrentVault, Depends(get_current_vault)],
    uow: Annotated[UnitOfWork, Depends(get_uow)],
) -> PairAvailabilityResponse:
    """Check pairs in input order without reserving them.

    Both fields are case-sensitive and compared after NFC normalization.
    All occurrences of a normalized duplicate are marked duplicate_in_request,
    even when that pair is taken. Other conflicts include the live file's location.
    """
    response.headers["Cache-Control"] = "no-store"
    return PairAvailabilityResponse(
        results=check_availability(uow.files, vault.id, body.validated_pairs())
    )
