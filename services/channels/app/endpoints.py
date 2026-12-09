from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, Response, UploadFile
from pydantic import Field

from libs.messenger_common.models import Channel, ContractModel, Page, Post
from libs.messenger_common.web import Count, Ctx, Offset, Sort, User, new_id, page, select_by_date, timestamp
from .services import accessible, publish_post, subscribers

router = APIRouter()


class ChannelDraft(ContractModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    visibility: Literal["public", "private"]
    avatar_file_id: UUID | None = None


@router.post("/api/channels", status_code=201, response_model=Channel)
def create(body: ChannelDraft, ctx: Ctx, user: User, response: Response):
    item = {**body.model_dump(mode="json"), "id": new_id(), "creator_id": user, "created_at": timestamp()}
    with ctx.repo.transaction() as tx:
        tx.put("channels", item["id"], item)
        tx.put("subscribers", item["id"], {"user_ids": subscribers(tx, item["id"], ctx.settings)})
    response.headers["Location"] = f"/api/channels/{item['id']}"
    return item


@router.get("/api/channels/{channel_id}", response_model=Channel)
def show(channel_id: UUID, ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        return accessible(tx, str(channel_id), user, ctx.settings)


@router.post("/api/channels/{channel_id}/posts", status_code=201, response_model=Post)
async def publish(channel_id: UUID, ctx: Ctx, user: User, text: Annotated[str, Form()] = "",
                  files: Annotated[list[UploadFile] | None, File()] = None):
    return await publish_post(ctx, str(channel_id), user, text, files or [])


@router.get("/api/channels/{channel_id}/posts", response_model=Page[Post])
def posts(channel_id: UUID, ctx: Ctx, user: User, offset: Offset = 0, count: Count = 20,
          search: str | None = None, date_from: datetime | None = None, date_to: datetime | None = None,
          sort: Sort = "-created_at"):
    channel = str(channel_id)
    with ctx.repo.transaction() as tx:
        accessible(tx, channel, user, ctx.settings)
        items = [item for item in tx.list("posts") if item["channel_id"] == channel]
    return page(select_by_date(items, search, date_from, date_to, sort), offset, count)
