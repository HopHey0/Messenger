from uuid import UUID

from fastapi import APIRouter, Response, UploadFile
from fastapi.responses import FileResponse

from libs.messenger_common.models import File, FileOperation, view
from libs.messenger_common.uploads import upload_part
from libs.messenger_common.web import ApiError, Ctx, User
from .services import file_path, owned, store

router = APIRouter()


@router.post("/api/files", status_code=201, response_model=File | FileOperation,
             responses={201: {"model": File}, 202: {"model": FileOperation}})
async def upload(file: UploadFile, ctx: Ctx, user: User, response: Response):
    record, operation = store(ctx, user, await upload_part(ctx, file))
    if operation:
        response.status_code = 202
        response.headers["Location"] = f"/api/file-operations/{operation['id']}"
        return operation
    response.headers["Location"] = f"/api/files/{record['id']}"
    return record


@router.get("/api/files/{file_id}", response_model=File)
def metadata(file_id: UUID, ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        return view(File, owned(tx, user, str(file_id), ctx.settings))


@router.get("/api/files/{file_id}/content", response_class=FileResponse,
            responses={200: {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}})
def download(file_id: UUID, ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        record = owned(tx, user, str(file_id), ctx.settings)
    if record["status"] != "ready":
        raise ApiError(409)
    path = file_path(ctx.settings, str(file_id))
    if not path.is_file():
        raise ApiError(404)
    return FileResponse(path, filename=record["filename"], media_type=record["content_type"])


@router.get("/api/file-operations/{operation_id}", response_model=FileOperation)
def operation(operation_id: UUID, ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        item = tx.get("operations", str(operation_id))
        if not item:
            raise ApiError(404)
        owned(tx, user, item["file_id"], ctx.settings)
        return view(FileOperation, tx.get("operations", str(operation_id)))
