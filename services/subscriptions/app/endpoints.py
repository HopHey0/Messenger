from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field

from libs.messenger_common.models import ContractModel, PremiumAccess, Subscription
from libs.messenger_common.web import ApiError, Ctx, User
from .services import FakeAcquiring, create, current, state

router = APIRouter()
acquirer = FakeAcquiring()


class Order(ContractModel):
    plan: Literal["monthly", "yearly"]
    payment_method_token: str = Field(min_length=1, max_length=1024)


@router.post("/api/subscriptions", status_code=201, response_model=Subscription)
def subscribe(body: Order, ctx: Ctx, user: User):
    return create(ctx, user, body, acquirer)


@router.get("/api/subscriptions/current", response_model=Subscription)
def get_current(ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        item = current(tx, user)
        if not item:
            raise ApiError(404)
        return item


@router.post("/api/subscriptions/{subscription_id}:cancel", response_model=Subscription)
def cancel(subscription_id: UUID, ctx: Ctx, user: User):
    key = str(subscription_id)
    with ctx.repo.transaction() as tx:
        item = tx.get("subscriptions", key)
        if not item or item["user_id"] != user:
            raise ApiError(404)
        item = state(item)
        if item["status"] != "active":
            raise ApiError(409)
        item.update(status="cancelled", auto_renew=False)
        tx.put("subscriptions", key, item)
        return item


@router.get("/api/users/{user_id}/premium-access", response_model=PremiumAccess)
def premium(user_id: UUID, ctx: Ctx, user: User):
    if str(user_id) != user:
        raise ApiError(403)
    with ctx.repo.transaction() as tx:
        item = current(tx, user)
        active = bool(item and item["status"] in {"active", "cancelled"})
        return {"user_id": user, "active": active, "expires_at": item["expires_at"] if active else None}
