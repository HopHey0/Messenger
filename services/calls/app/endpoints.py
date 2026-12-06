from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response

from libs.messenger_common.models import Call, ContractModel
from libs.messenger_common.web import ApiError, Ctx, User, timestamp
from .services import FakeMedia, start

router = APIRouter()
media = FakeMedia()


class CallDraft(ContractModel):
    chat_id: UUID
    type: Literal["audio", "video"]


@router.post("/api/calls", status_code=201, response_model=Call)
async def initiate(body: CallDraft, ctx: Ctx, user: User, response: Response):
    call = await start(ctx, user, body, media)
    response.headers["Location"] = f"/api/calls/{call['id']}"
    return call


@router.get("/api/calls/{call_id}", response_model=Call)
async def show(call_id: UUID, ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        call = tx.get("calls", str(call_id))
    if call is None:
        raise ApiError(404)
    await ctx.members(call["chat_id"])
    return call


@router.post("/api/calls/{call_id}:finish", response_model=Call)
async def finish(call_id: UUID, ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        call = tx.get("calls", str(call_id))
    if call is None:
        raise ApiError(404)
    if call["initiator_id"] != user:
        _, members = await ctx.call("chats", "GET", f"/api/chats/{call['chat_id']}/members?count=100")
        while not any(m["user_id"] == user and m["role"] == "admin" for m in members["items"]):
            offset = members["offset"] + members["count"]
            if offset >= members["total"]:
                raise ApiError(403)
            _, members = await ctx.call("chats", "GET", f"/api/chats/{call['chat_id']}/members?offset={offset}&count=100")
    with ctx.repo.transaction() as tx:
        call = tx.get("calls", str(call_id))
        if call["status"] == "finished":
            raise ApiError(409)
        media.finish(call["id"])
        call.update(status="finished", finished_at=timestamp())
        tx.put("calls", call["id"], call)
        tx.delete("active", call["chat_id"])
        return call
