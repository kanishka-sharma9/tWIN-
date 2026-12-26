from datetime import datetime
from typing import Annotated, Literal, NotRequired, TypedDict
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, with_config

from twin.adapters.api.dependencies import get_current_vault, get_uow
from twin.adapters.api.errors import ErrorResponse
from twin.application.folder_listing import FolderReads
from twin.application.folders import FolderWrites, get_root
from twin.application.ports.folder_read_repository import FolderChild, FolderContent
from twin.application.ports.unit_of_work import UnitOfWork
from twin.domain.names import FolderName, InvalidFolderName
from twin.domain.vault import CurrentVault, Folder


def get_folder_writes(request: Request) -> FolderWrites:
    writes: FolderWrites = request.app.state.folder_writes
    return writes


Vault = Annotated[CurrentVault, Depends(get_current_vault)]
Transaction = Annotated[UnitOfWork, Depends(get_uow)]
Writes = Annotated[FolderWrites, Depends(get_folder_writes)]


def get_folder_reads(request: Request) -> FolderReads:
    reads: FolderReads = request.app.state.folder_reads
    return reads


Reads = Annotated[FolderReads, Depends(get_folder_reads)]


@with_config(ConfigDict(extra="forbid"))
class CreateFolderRequest(TypedDict):
    parent_id: UUID
    name: NotRequired[str]


class MoveFolderRequest(CreateFolderRequest):
    """Omit name to keep the current spelling. Explicit null is invalid."""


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


class FolderChildResponse(BaseModel):
    id: UUID
    name: str
    has_children: bool

    @classmethod
    def from_child(cls, item: FolderChild) -> FolderChildResponse:
        return cls(id=item.id, name=item.name, has_children=item.has_children)


class FolderContentsItem(BaseModel):
    kind: Literal["folder", "file"]
    id: UUID
    name: str
    alter: str | None
    type: str | None
    size_bytes: int | None
    modified_at: datetime
    has_thumbnail: bool = False

    @classmethod
    def from_item(cls, item: FolderContent) -> FolderContentsItem:
        return cls(
            kind=item.kind,
            id=item.id,
            name=item.name,
            alter=item.alter,
            type=item.content_type,
            size_bytes=item.size_bytes,
            modified_at=item.modified_at,
            has_thumbnail=False,
        )


class ChildrenResponse(BaseModel):
    items: list[FolderChildResponse]
    next_cursor: str | None


class BreadcrumbResponse(BaseModel):
    id: UUID
    name: str


class ContentsResponse(BaseModel):
    breadcrumbs: list[BreadcrumbResponse]
    items: list[FolderContentsItem]
    next_cursor: str | None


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
        writes.change(uow, vault, folder_id, name=parse_name(body.name))
    )


@router.post(
    "/{folder_id}/move",
    responses={
        200: {
            "content": {
                "application/json": {
                    "example": {
                        "id": "75296414-5458-40c6-bfd1-0ee5ff70c258",
                        "parent_id": "f1826628-fdcb-4215-93cf-508bb2ccdd8d",
                        "name": "Annual",
                        "modified_at": "2026-12-24T10:00:00Z",
                    }
                }
            },
        },
        409: {
            "model": ErrorResponse,
            "description": "Name clash, protected Home or folder cycle.",
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": "folder_cycle",
                            "message": "The folder tree would contain a cycle.",
                            "details": {},
                        }
                    }
                }
            },
        },
    },
)
def move_folder(
    folder_id: UUID,
    body: MoveFolderRequest,
    vault: Vault,
    uow: Transaction,
    writes: Writes,
) -> FolderResponse:
    """Move a subtree under parent_id. Omit name to preserve spelling.

    On 409 folder_name_taken retry with a free name to rename and move together.
    Moving Home gives root_folder_protected. Self or descendant moves give
    folder_cycle. An unchanged move preserves modified_at.
    """
    name = parse_name(body["name"]) if "name" in body else None
    return FolderResponse.from_folder(
        writes.change(uow, vault, folder_id, parent_id=body["parent_id"], name=name)
    )


@router.get(
    "/{folder_id}/children",
    response_model=ChildrenResponse,
    responses={
        200: {
            "content": {
                "application/json": {
                    "example": {
                        "items": [
                            {
                                "id": "75296414-5458-40c6-bfd1-0ee5ff70c258",
                                "name": "Reports",
                                "has_children": False,
                            }
                        ],
                        "next_cursor": None,
                    }
                }
            }
        }
    },
)
def folder_children(
    folder_id: UUID,
    vault: Vault,
    uow: Transaction,
    reads: Reads,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ChildrenResponse:
    """List direct live folders, ordered by folder key and ID."""
    page = reads.children(uow, vault, folder_id, cursor, limit)
    return ChildrenResponse(
        items=[FolderChildResponse.from_child(item) for item in page.items],
        next_cursor=page.next_cursor,
    )


@router.get(
    "/{folder_id}/contents",
    response_model=ContentsResponse,
    responses={
        200: {
            "content": {
                "application/json": {
                    "example": {
                        "breadcrumbs": [
                            {
                                "id": "f1826628-fdcb-4215-93cf-508bb2ccdd8d",
                                "name": "Home",
                            }
                        ],
                        "items": [
                            {
                                "kind": "file",
                                "id": "c95b55b4-c8ee-4276-9c3a-b651c1f6f731",
                                "name": "a.pdf",
                                "alter": "Tax",
                                "type": "application/pdf",
                                "size_bytes": 1024,
                                "modified_at": "2026-12-24T10:01:00Z",
                                "has_thumbnail": False,
                            }
                        ],
                        "next_cursor": None,
                    }
                }
            }
        }
    },
)
def folder_contents(
    folder_id: UUID,
    vault: Vault,
    uow: Transaction,
    reads: Reads,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    sort: Literal["name", "alter", "type", "size", "modified"] = "name",
    direction: Literal["asc", "desc"] = "asc",
) -> ContentsResponse:
    """List direct folders and files, with the complete current path."""
    page = reads.contents(uow, vault, folder_id, cursor, limit, sort, direction)
    return ContentsResponse(
        breadcrumbs=[
            BreadcrumbResponse(id=folder_id, name=name)
            for folder_id, name in page.breadcrumbs
        ],
        items=[FolderContentsItem.from_item(item) for item in page.items],
        next_cursor=page.next_cursor,
    )
