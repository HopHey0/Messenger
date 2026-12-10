from uuid import UUID

from fastapi import APIRouter
from pydantic import StrictBool

from libs.messenger_common.models import ChatNotificationSettings, ContractModel, NotificationSettings
from libs.messenger_common.web import ApiError, Ctx, User
from .services import enabled_for, settings_for

router = APIRouter()


class SettingsPatch(ContractModel):
    push_enabled: StrictBool = True
    sound_enabled: StrictBool = True
    preview_enabled: StrictBool = False


class ChatSettings(ContractModel):
    enabled: StrictBool


@router.get("/api/notification-settings", response_model=NotificationSettings)
def get_settings(ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        return settings_for(tx, user)


@router.patch("/api/notification-settings", response_model=NotificationSettings)
def patch_settings(body: SettingsPatch, ctx: Ctx, user: User):
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise ApiError(422)
    with ctx.repo.transaction() as tx:
        item = settings_for(tx, user)
        item.update(changes)
        tx.put("settings", user, item)
        return item


@router.get("/api/notification-settings/chats/{chat_id}", response_model=ChatNotificationSettings)
async def get_chat_settings(chat_id: UUID, ctx: Ctx, user: User):
    await ctx.members(chat_id)
    with ctx.repo.transaction() as tx:
        return {"chat_id": str(chat_id), "enabled": enabled_for(tx, user, str(chat_id))}


@router.put("/api/notification-settings/chats/{chat_id}", response_model=ChatNotificationSettings)
async def put_chat_settings(chat_id: UUID, body: ChatSettings, ctx: Ctx, user: User):
    await ctx.members(chat_id)
    item = {"chat_id": str(chat_id), "enabled": body.enabled}
    with ctx.repo.transaction() as tx:
        tx.put("chat_settings", f"{user}:{chat_id}", item)
        return item


@router.get("/internal/notifications", include_in_schema=False)
def notifications(ctx: Ctx, user: User):
    if not ctx.settings.enable_internal_api:
        raise ApiError(404)
    with ctx.repo.transaction() as tx:
        return [item for item in tx.list("notifications") if item["recipient_id"] == user]
