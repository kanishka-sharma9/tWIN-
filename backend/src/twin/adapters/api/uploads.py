"""Parse only after authentication, stopping at the actual byte limit."""

import asyncio
import re
from collections.abc import AsyncIterator
from tempfile import TemporaryFile
from typing import Annotated, BinaryIO
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import MultipartParser, parse_options_header
from starlette.concurrency import run_in_threadpool

from twin.adapters.api.dependencies import get_current_vault, get_uow
from twin.adapters.api.errors import ErrorResponse
from twin.application.ports.unit_of_work import UnitOfWork
from twin.application.uploads import File, Uploads, Usage
from twin.domain.names import Alter, FileName, InvalidAlter, InvalidName
from twin.domain.vault import CurrentVault

router = APIRouter(tags=["files"])
Vault = Annotated[CurrentVault, Depends(get_current_vault)]
Transaction = Annotated[UnitOfWork, Depends(get_uow)]


def service(request: Request) -> Uploads:
    uploads: Uploads = request.app.state.uploads
    return uploads


Policy = Annotated[Uploads, Depends(service)]
FIELDS = ("file", "name", "alter", "folder_id")
BODY = {
    "required": True,
    "content": {
        "multipart/form-data": {
            "schema": {
                "type": "object",
                "required": list(FIELDS),
                "additionalProperties": False,
                "properties": {
                    "file": {"type": "string", "format": "binary"},
                    "name": {"type": "string"},
                    "alter": {"type": "string"},
                    "folder_id": {"type": "string", "format": "uuid"},
                },
            }
        }
    },
}


def invalid(field: str, reason: str) -> RequestValidationError:
    return RequestValidationError(
        [{"loc": ("body", field), "msg": reason, "type": "value_error"}]
    )


def reject_query(request: Request) -> None:
    for field in request.query_params:
        raise invalid(field, "unexpected_field")


IDLE_SECONDS = 30
TRANSFER_SECONDS = 3600


async def body_stream(request: Request, uow: UnitOfWork) -> AsyncIterator[bytes]:
    # The only DB work so far is get_current_vault. Release that connection
    # while waiting on the network. Later queries start a new transaction.
    await run_in_threadpool(uow.commit)
    stream = request.stream()
    loop = asyncio.get_running_loop()
    deadline = loop.time() + TRANSFER_SECONDS
    while True:
        try:
            async with asyncio.timeout_at(min(deadline, loop.time() + IDLE_SECONDS)):
                piece = await anext(stream)
        except StopAsyncIteration:
            return
        except TimeoutError as error:
            raise invalid("body", "transfer_timeout") from error
        yield piece


@router.get("/vault/usage")
async def usage(
    request: Request,
    response: Response,
    vault: Vault,
    uow: Transaction,
    uploads: Policy,
) -> Usage:
    reject_query(request)
    async for piece in body_stream(request, uow):
        if piece:
            raise invalid("body", "unexpected_body")
    response.headers["Cache-Control"] = "no-store"
    return await run_in_threadpool(uploads.usage, uow, vault.id)


class Parts:
    def __init__(self, out: BinaryIO, uploads: Uploads):
        self.out = out
        self.uploads = uploads
        self.headers: dict[bytes, bytes] = {}
        self.key = b""
        self.value = b""
        self.fields: dict[str, bytes] = {}
        self.field = ""
        self.mime = "application/octet-stream"
        self.size = 0
        self.done = False

    def header_field(self, data: bytes, start: int, end: int) -> None:
        self.key += data[start:end].lower()

    def header_value(self, data: bytes, start: int, end: int) -> None:
        self.value += data[start:end]

    def header_end(self) -> None:
        if self.key in self.headers:
            raise invalid("body", "duplicate_header")
        self.headers[self.key] = self.value
        self.key = self.value = b""

    def begin(self) -> None:
        kind, opts = parse_options_header(self.headers.get(b"content-disposition"))
        field = opts.get(b"name", b"").decode()
        if kind != b"form-data" or field not in FIELDS:
            raise invalid(field or "body", "unexpected_field")
        if field in self.fields:
            raise invalid(field, "duplicate_field")
        if (b"filename" in opts) != (field == "file"):
            raise invalid(field, "wrong_part_type")
        if field == "file":
            mime = self.headers.get(b"content-type", b"")
            if re.fullmatch(
                rb"[a-zA-Z0-9][a-zA-Z0-9!#$&^_.+-]{0,126}/[a-zA-Z0-9][a-zA-Z0-9!#$&^_.+-]{0,126}",
                mime,
            ):
                self.mime = mime.decode().lower()
        self.headers.clear()
        self.field = field
        self.fields[field] = b""

    def data(self, data: bytes, start: int, end: int) -> None:
        if self.field == "file":
            self.size += end - start
            self.uploads.check_size(self.size)
            self.out.write(data[start:end])
        else:
            if len(self.fields[self.field]) + end - start > 4096:
                raise invalid(self.field, "too_long")
            self.fields[self.field] += data[start:end]

    def finish(self) -> None:
        self.done = True

    def save(self, uow: UnitOfWork, vault: UUID) -> File:
        if not self.done:
            raise invalid("body", "incomplete")
        for field in FIELDS:
            if field not in self.fields:
                raise invalid(field, "required")
        try:
            folder = UUID(self.fields["folder_id"].decode())
        except ValueError as error:
            raise invalid("folder_id", "invalid_uuid") from error
        try:
            pair = (
                FileName(self.fields["name"].decode()),
                Alter(self.fields["alter"].decode()),
            )
        except (InvalidName, InvalidAlter) as error:
            raise invalid(
                str(error.details["field"]), str(error.details["reason"])
            ) from error
        except UnicodeError as error:
            raise invalid("body", "invalid_unicode") from error
        self.out.seek(0)
        return self.uploads.save(
            uow,
            vault,
            folder,
            pair,
            self.mime,
            self.size,
            iter(lambda: self.out.read(1 << 20), b""),
        )


@router.post(
    "/files",
    status_code=201,
    openapi_extra={"requestBody": BODY},
    responses={413: {"model": ErrorResponse}},
)
async def upload(
    request: Request,
    response: Response,
    vault: Vault,
    uow: Transaction,
    uploads: Policy,
) -> File:
    reject_query(request)
    kind, opts = parse_options_header(request.headers.get("content-type"))
    boundary = opts.get(b"boundary", b"")
    if kind != b"multipart/form-data" or not 1 <= len(boundary) <= 70:
        raise invalid("body", "expected_multipart")
    with TemporaryFile() as spool:
        parts = Parts(spool, uploads)
        parser = MultipartParser(
            boundary,
            {
                "on_header_field": parts.header_field,
                "on_header_value": parts.header_value,
                "on_header_end": parts.header_end,
                "on_headers_finished": parts.begin,
                "on_part_data": parts.data,
                "on_end": parts.finish,
            },
            max_header_count=8,
            max_header_size=4096,
        )
        received = 0
        try:
            async for piece in body_stream(request, uow):
                for start in range(0, len(piece), 65536):
                    fragment = piece[start : start + 65536]
                    received += len(fragment)
                    await run_in_threadpool(parser.write, fragment)
                    if received - parts.size > 65536:
                        raise invalid("body", "multipart_overhead")
        except (MultipartParseError, UnicodeError) as error:
            raise invalid("body", "invalid_multipart") from error
        response.headers["Cache-Control"] = "no-store"
        return await run_in_threadpool(parts.save, uow, vault.id)
