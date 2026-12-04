from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response, UploadFile
from pydantic import Field

from libs.messenger_common.models import Attachment, Chat, ContractModel, Member, Message, Page
from libs.messenger_common.uploads import send_file
from libs.messenger_common.web import ApiError, Count, Ctx, Offset, Sort, User, new_id, page, select_by_date
from .services import create_chat, delete_group, membership, refresh_attachments, send_message

router = APIRouter()


class ChatDraft(ContractModel):
    type: Literal["private", "group"]
    member_ids: list[UUID]
    name: str = ""


class MessageDraft(ContractModel):
    text: str = ""
    attachment_ids: list[UUID] = Field(default_factory=list)


@router.post("/api/chats", status_code=201, response_model=Chat)
def create(body: ChatDraft, ctx: Ctx, user: User):
    return create_chat(ctx.repo, user, body)


@router.delete("/api/chats/{chat_id}", status_code=204, response_class=Response,
               summary="Удаление группы администратором")
def remove(chat_id: UUID, ctx: Ctx, user: User):
    delete_group(ctx.repo, str(chat_id), user)
    return Response(status_code=204)


@router.get("/api/chats/{chat_id}/members", response_model=Page[Member])
def members(chat_id: UUID, ctx: Ctx, user: User, offset: Offset = 0, count: Count = 20):
    with ctx.repo.transaction() as tx:
        return page(membership(tx, str(chat_id), user)["members"], offset, count)


@router.post("/api/chats/{chat_id}/messages", status_code=201, response_model=Message)
async def publish(chat_id: UUID, body: MessageDraft, ctx: Ctx, user: User):
    attachment_ids = list(dict.fromkeys(map(str, body.attachment_ids)))
    if not body.text.strip() and not attachment_ids:
        raise ApiError(422)
    await refresh_attachments(ctx, str(chat_id), user, attachment_ids)
    return send_message(ctx, str(chat_id), user, body.text, attachment_ids)


@router.get("/api/chats/{chat_id}/messages", response_model=Page[Message])
def messages(chat_id: UUID, ctx: Ctx, user: User, offset: Offset = 0, count: Count = 20,
             sender_id: UUID | None = None, search: str | None = None,
             date_from: datetime | None = None, date_to: datetime | None = None, sort: Sort = "-created_at"):
    with ctx.repo.transaction() as tx:
        membership(tx, str(chat_id), user)
        items = [item for item in tx.list("messages") if item["chat_id"] == str(chat_id)
                 and (sender_id is None or item["sender_id"] == str(sender_id))]
    return page(select_by_date(items, search, date_from, date_to, sort), offset, count)


@router.post("/api/chats/{chat_id}/attachments", status_code=201, response_model=Attachment,
             responses={202: {"model": Attachment}})
async def attach(chat_id: UUID, file: UploadFile, ctx: Ctx, user: User, response: Response):
    with ctx.repo.transaction() as tx:
        membership(tx, str(chat_id), user)
    code, uploaded = await send_file(ctx, file)
    attachment = {"id": new_id(), "chat_id": str(chat_id), "file_id": uploaded["id"] if code == 201 else uploaded["file_id"],
                  "status": "ready" if code == 201 else "processing",
                  "operation_id": None if code == 201 else uploaded["id"]}
    with ctx.repo.transaction() as tx:
        membership(tx, str(chat_id), user)
        tx.put("attachments", attachment["id"], {**attachment, "owner": user})
    response.status_code = code
    return attachment
