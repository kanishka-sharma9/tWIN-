from datetime import datetime
from typing import Annotated, NotRequired, TypedDict
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, with_config

from twin.adapters.api.dependencies import get_current_vault, get_uow
from twin.adapters.api.errors import ErrorResponse
from twin.application.folders import FolderWrites, get_root
from twin.application.ports.unit_of_work import UnitOfWork
from twin.domain.names import FolderName, InvalidFolderName
from twin.domain.vault import CurrentVault, Folder


def get_folder_writes(request: Request) -> FolderWrites:
    writes: FolderWrites = request.app.state.folder_writes
    return writes


Vault = Annotated[CurrentVault, Depends(get_current_vault)]
Transaction = Annotated[UnitOfWork, Depends(get_uow)]
Writes = Annotated[FolderWrites, Depends(get_folder_writes)]


@with_config(ConfigDict(extra="forbid"))
class CreateFolderRequest(TypedDict):
    parent_id: UUID
    name: NotRequired[str]


class RenameFolderRequest(BaseModel, extra="forbid"):
    name: str


class FolderResponse(BaseModel):
    id: UUID
    parent_id: UUID | None
    name: str = Field(examples=["New folder"])
    modified_at: datetime

    @classmethod
    def from_folder(cls, folder: Folder) -> FolderResponse:
        return cls(
            id=folder.id,
            parent_id=folder.parent_id,
            name=folder.name.value,
            modified_at=folder.modified_at,
        )


def parse_name(value: str) -> FolderName:
    try:
        return FolderName(value)
    except InvalidFolderName as error:
        raise RequestValidationError(
            [
                {
                    "loc": ("body", "name"),
                    "msg": error.details["reason"],
                    "type": error.code,
                }
            ]
        ) from error


router = APIRouter(
    prefix="/folders",
    tags=["folders"],
    responses={
        404: {
            "model": ErrorResponse,
            "description": "Missing, deleted or inaccessible folder.",
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": "folder_not_found",
                            "message": "Folder not found.",
                            "details": {},
                        }
                    }
                }
            },
        }
    },
)


@router.get("/root")
def root_folder(response: Response, vault: Vault, uow: Transaction) -> FolderResponse:
    """Return Home with a null parent for the authenticated vault."""
    response.headers["Cache-Control"] = "no-store"
    return FolderResponse.from_folder(get_root(uow, vault))


@router.post("", status_code=201)
def create_folder(
    body: CreateFolderRequest, vault: Vault, uow: Transaction, writes: Writes
) -> FolderResponse:
    """Omit name for the first free New folder, New folder (2), etc.

    Explicit names must be strings. Equivalent live siblings return 409 folder_name_taken.
    """
    name = parse_name(body["name"]) if "name" in body else None
    return FolderResponse.from_folder(
        writes.create(uow, vault, body["parent_id"], name)
    )


@router.patch("/{folder_id}")
def rename_folder(
    folder_id: UUID,
    body: RenameFolderRequest,
    vault: Vault,
    uow: Transaction,
    writes: Writes,
) -> FolderResponse:
    """Keep the folder ID and contents. An identical name preserves modified_at.

    Conflicts return 409 folder_name_taken or root_folder_protected for Home.
    """
    return FolderResponse.from_folder(
        writes.rename(uow, vault, folder_id, parse_name(body.name))
    )
