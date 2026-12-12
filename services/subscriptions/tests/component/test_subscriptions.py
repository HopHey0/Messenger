import pytest

from libs.messenger_common.models import PremiumAccess, Subscription
from libs.messenger_common.web import new_id
from test_support.http import check, error, unauthenticated

pytestmark = pytest.mark.component


def test_subscribe_cancel_and_premium(component):
    client, auth = component
    user = new_id()
    headers = auth(user)
    path = "/api/subscriptions"
    current = f"{path}/current"
    premium = f"/api/users/{user}/premium-access"
    draft = {"plan":"monthly", "payment_method_token":"test"}
    assert check(client.get(premium, headers=headers), 200, PremiumAccess)["active"] is False
    error(client.get(current, headers=headers), 404)
    error(client.post(path, headers=headers, json={"plan":"monthly"}), 422)
    failed = check(client.post(path, headers=headers, json={**draft, "payment_method_token":"fail-token"}), 201, Subscription)
    assert failed["status"] == "failed"
    sub = check(client.post(path, headers=headers, json=draft), 201, Subscription)
    assert sub["status"] == "active"
    cancel = f"{path}/{sub['id']}:cancel"
    unauthenticated(client, [("POST", path, {"json":draft}), ("GET", current, {}),
                             ("POST", cancel, {}), ("GET", premium, {})])
    error(client.get(premium, headers=auth()), 403)
    error(client.get("/api/users/bad/premium-access", headers=headers), 400)
    error(client.post(f"{path}/bad:cancel", headers=headers), 400)
    error(client.post(cancel, headers=auth()), 404)
    error(client.post(path, headers=headers, json=draft), 409)
    assert check(client.get(current, headers=headers), 200, Subscription) == sub
    assert check(client.post(cancel, headers=headers), 200, Subscription)["status"] == "cancelled"
    error(client.post(cancel, headers=headers), 409)
    assert check(client.get(premium, headers=headers), 200, PremiumAccess)["active"] is True
