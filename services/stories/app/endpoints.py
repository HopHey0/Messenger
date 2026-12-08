from datetime import timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import Field

from libs.messenger_common.events import EventEnvelope
from libs.messenger_common.models import ContractModel, Page, Reaction, Story
from libs.messenger_common.web import ApiError, Ctx, Count, Offset, Sort, User, new_id, now, page, select_by_date
from .services import available, visible

router = APIRouter()


class StoryDraft(ContractModel):
    file_id: UUID
    caption: str = ""
    visibility: Literal["public", "contacts"] = "public"
    duration_hours: int = Field(default=24, ge=1, le=8760, strict=True)


class ReactionDraft(ContractModel):
    emoji: str = Field(min_length=1, max_length=32)


@router.post("/api/stories", status_code=201, response_model=Story)
async def publish(body: StoryDraft, ctx: Ctx, user: User, response: Response):
    if body.duration_hours > 24:
        _, access = await ctx.call("subscriptions", "GET", f"/api/users/{user}/premium-access")
        if access.get("active") is not True:
            raise ApiError(409, "Требуется премиум-доступ")
    _, file = await ctx.call("files", "GET", f"/api/files/{body.file_id}")
    if file.get("status") != "ready":
        raise ApiError(409, "Файл еще не готов")
    current = now()
    story = {"id": new_id(), "author_id": user, "file_id": str(body.file_id), "caption": body.caption,
             "visibility": body.visibility, "created_at": current.isoformat(),
             "expires_at": (current + timedelta(hours=body.duration_hours)).isoformat()}
    with ctx.repo.transaction() as tx:
        tx.put("stories", story["id"], story)
    response.headers["Location"] = f"/api/stories/{story['id']}"
    return story


@router.get("/api/stories", response_model=Page[Story])
def list_stories(ctx: Ctx, user: User, offset: Offset = 0, count: Count = 20,
                 author_id: UUID | None = None, sort: Sort = "-created_at"):
    with ctx.repo.transaction() as tx:
        items = [item for item in tx.list("stories") if visible(item, user, ctx.settings)
                 and (author_id is None or item["author_id"] == str(author_id))]
    return page(select_by_date(items, None, None, None, sort), offset, count)


@router.get("/api/stories/{story_id}", response_model=Story)
def show(story_id: UUID, ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        return available(tx, str(story_id), user, ctx.settings)


@router.put("/api/stories/{story_id}/reactions/me", response_model=Reaction)
async def react(story_id: UUID, body: ReactionDraft, ctx: Ctx, user: User):
    key = f"{story_id}:{user}"
    reaction = {"user_id": user, "emoji": body.emoji}
    with ctx.repo.transaction() as tx:
        story = available(tx, str(story_id), user, ctx.settings)
        previous = tx.get("reactions", key)
    if previous != reaction:
        await ctx.publish(EventEnvelope.create("story.reaction.added", story_id=story_id,
                                                actor_id=user, author_id=story["author_id"], emoji=body.emoji))
        with ctx.repo.transaction() as tx:
            tx.put("reactions", key, reaction)
    return reaction
