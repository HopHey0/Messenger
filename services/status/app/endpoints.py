from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter
from pydantic import StrictBool

from libs.messenger_common.models import ContractModel, Status, Typing, view
from libs.messenger_common.web import ApiError, Ctx, User, now

router = APIRouter()


class TypingChange(ContractModel):
    is_typing: StrictBool


@router.get("/api/users/{user_id}/status", response_model=Status)
def get_status(user_id: UUID, ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        status = tx.get("status", str(user_id))
    if status is None:
        raise ApiError(404)
    if datetime.fromisoformat(status["last_seen_at"]) + timedelta(seconds=ctx.settings.status_ttl_seconds) <= now():
        status["state"] = "offline"
    return status


@router.put("/api/chats/{chat_id}/typing/me", response_model=Typing)
async def set_typing(chat_id: UUID, change: TypingChange, ctx: Ctx, user: User):
    await ctx.members(chat_id)
    key = f"{chat_id}:{user}"
    expires = (now() + timedelta(seconds=10)).isoformat() if change.is_typing else None
    status = {"chat_id": str(chat_id), "user_id": user, "is_typing": change.is_typing, "expires_at": expires}
    with ctx.repo.transaction() as tx:
        if change.is_typing:
            tx.put("typing", key, status)
        else:
            tx.delete("typing", key)
    return view(Typing, status)


@router.get("/api/chats/{chat_id}/typing", response_model=list[Typing])
async def list_typing(chat_id: UUID, ctx: Ctx, user: User):
    await ctx.members(chat_id)
    current = now()
    with ctx.repo.transaction() as tx:
        return [view(Typing, item) for item in tx.list("typing")
                if item["chat_id"] == str(chat_id) and datetime.fromisoformat(item["expires_at"]) > current]
