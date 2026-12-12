from datetime import datetime, timedelta
from typing import Protocol

from libs.messenger_common.web import ApiError, new_id, now


class Acquiring(Protocol):
    def charge(self, token: str, amount_minor: int) -> bool: ...


class FakeAcquiring:
    def charge(self, token, amount_minor):
        return token != "fail-token"


PLANS = {"monthly": (30, 29900), "yearly": (365, 299000)}


def state(item):
    if item["status"] in {"active", "cancelled"} and datetime.fromisoformat(item["expires_at"]) <= now():
        return {**item, "status": "expired", "auto_renew": False}
    return item


def current(tx, user):
    pointer = tx.get("current", user)
    return state(tx.get("subscriptions", pointer["id"])) if pointer else None


def create(ctx, user, body, acquiring: Acquiring):
    days, cost = PLANS[body.plan]
    with ctx.repo.transaction() as tx:
        previous = current(tx, user)
        if previous and previous["status"] in {"active", "cancelled", "pending"}:
            raise ApiError(409)
        paid = acquiring.charge(body.payment_method_token, cost)
        start = now()
        sub = {"id": new_id(), "user_id": user, "plan": body.plan, "status": "active" if paid else "failed",
               "auto_renew": paid, "starts_at": start.isoformat() if paid else None,
               "expires_at": (start + timedelta(days=days)).isoformat() if paid else None}
        payment = {"id": new_id(), "subscription_id": sub["id"], "amount_minor": cost,
                   "currency": "RUB", "status": "success" if paid else "failed", "created_at": start.isoformat()}
        tx.put("subscriptions", sub["id"], sub)
        tx.put("current", user, {"id": sub["id"]})
        tx.put("payments", payment["id"], payment)
        return sub
