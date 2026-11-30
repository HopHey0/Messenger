"""Contract doubles used only as peers of services under test."""
from uuid import UUID

import jwt
from fastapi import FastAPI, Header, Response, UploadFile
from fastapi.responses import JSONResponse

from libs.messenger_common.models import File, FileOperation, Member, Page, PremiumAccess
from libs.messenger_common.web import new_id, timestamp

app = FastAPI()
PREMIUM_USER = "00000000-0000-4000-8000-000000000022"
MISSING_CHAT = "00000000-0000-4000-8000-000000000099"
DENIED_CHAT = "00000000-0000-4000-8000-000000000098"
OTHER_MEMBER = "00000000-0000-4000-8000-000000000044"
ADMIN_MEMBER = "00000000-0000-4000-8000-000000000033"
operations = {}


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/chats/{chat_id}/members", response_model=Page[Member])
def members(chat_id: UUID, authorization: str = Header(), offset: int = 0, count: int = 20):
    if str(chat_id) in {DENIED_CHAT, MISSING_CHAT}:
        code = 404 if str(chat_id) == MISSING_CHAT else 403
        return JSONResponse({"code": "TEST_CHAT", "message": "Test chat error"}, code)
    claims = jwt.decode(authorization.split()[1], options={"verify_signature": False})
    users = sorted({claims["sub"], ADMIN_MEMBER, OTHER_MEMBER})
    result = [{"user_id": user, "role": "admin" if user == ADMIN_MEMBER else "member",
               "joined_at": timestamp()} for user in users]
    return {"items": result[offset:offset+count], "offset": offset, "count": count, "total": len(users)}


@app.get("/api/users/{user_id}/premium-access", response_model=PremiumAccess)
def premium(user_id: UUID):
    active = str(user_id) == PREMIUM_USER
    return {"user_id": user_id, "active": active, "expires_at": "2099-01-01T00:00:00Z" if active else None}


@app.get("/api/files/{file_id}", response_model=File)
def metadata(file_id: UUID):
    return {"id": file_id, "owner_id": PREMIUM_USER, "filename": "mock.txt",
            "content_type": "text/plain", "size_bytes": 4, "status": "ready", "created_at": timestamp()}


@app.post("/api/files", status_code=201, response_model=File | FileOperation)
async def upload(file: UploadFile, response: Response):
    if file.filename == "reject.txt":
        return JSONResponse({"code": "FILE_TOO_LARGE", "message": "Test upload failure"}, 413)
    file_id = new_id()
    if file.filename == "pending.txt":
        op = new_id()
        operations[op] = file_id
        response.status_code = 202
        response.headers["Location"] = f"/api/file-operations/{op}"
        return {"id": op, "file_id": file_id, "status": "processing", "error": None}
    return {"id": file_id, "owner_id": PREMIUM_USER, "filename": file.filename,
            "content_type": file.content_type, "size_bytes": len(await file.read()),
            "status": "ready", "created_at": timestamp()}


@app.get("/api/file-operations/{operation_id}", response_model=FileOperation)
def operation(operation_id: UUID):
    return {"id": operation_id, "file_id": operations[str(operation_id)], "status": "completed", "error": None}
