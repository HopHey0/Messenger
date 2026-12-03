from datetime import timedelta
from time import monotonic, sleep

import pytest

from libs.messenger_common.events import EventEnvelope
from libs.messenger_common.models import Status, Typing
from libs.messenger_common.settings import Settings
from libs.messenger_common.web import new_id
from services.status.app.consumer import handle
from stubs.app import DENIED_CHAT, MISSING_CHAT
from test_support.broker import connection, send
from test_support.http import check, error, unauthenticated

pytestmark = pytest.mark.component


def test_presence_and_typing(component, request):
    client, auth = component
    user = new_id()
    headers = auth(user)
    path = f"/api/users/{user}/status"
    error(client.get(path, headers=headers), 404)
    error(client.get("/api/users/bad/status", headers=headers), 400)
    event = EventEnvelope.create("account.login.succeeded", user_id=user, state="online")
    if request.node.component_container:
        with connection() as broker:
            send(broker.channel(), event)
    else:
        handle(request.node.component_repo, Settings(), event)
    deadline = monotonic() + 8
    while monotonic() < deadline:
        response = client.get(path, headers=headers)
        if response.status_code != 404:
            break
        sleep(.1)
    assert check(response, 200, Status)["state"] == "online"
    typing = f"/api/chats/{new_id()}/typing"
    mine = f"{typing}/me"
    data = {"is_typing":True}
    unauthenticated(client, [("GET", path, {}), ("GET", typing, {}), ("PUT", mine, {"json":data})])
    error(client.put(mine, headers=headers, json={"is_typing":"true"}), 422)
    error(client.get("/api/chats/invalid/typing", headers=headers), 400)
    error(client.get(f"/api/chats/{MISSING_CHAT}/typing", headers=headers), 404)
    error(client.put(f"/api/chats/{DENIED_CHAT}/typing/me", headers=headers, json=data), 403)
    assert check(client.put(mine, headers=headers, json=data), 200, Typing)["expires_at"]
    assert check(client.get(typing, headers=headers), 200, list[Typing])[0]["user_id"] == user
    assert check(client.put(mine, headers=headers, json={"is_typing":False}), 200, Typing)["expires_at"] is None
    assert check(client.get(typing, headers=headers), 200, list[Typing]) == []


def test_activity_renews_only_the_actor(component, request):
    client, auth = component
    actor, observer = new_id(), new_id()
    path = f"/api/users/{actor}/status"
    old = EventEnvelope.create("account.login.succeeded", user_id=actor, state="online")
    old.occurred_at -= timedelta(seconds=301)
    settings = Settings()
    remote = request.node.component_container
    if remote:
        with connection() as broker:
            send(broker.channel(), old)
    else:
        handle(request.node.component_repo, settings, old)

    def wait_for(state):
        deadline = monotonic() + 5
        while monotonic() < deadline:
            response = client.get(path, headers=auth(observer))
            if response.status_code == 200 and response.json()["state"] == state:
                return response.json()
            sleep(.1)
        pytest.fail(f"Expected {state}, got {response.text}")

    before = wait_for("offline")
    typing = f"/api/chats/{new_id()}/typing/me"
    error(client.put(typing, headers=auth(actor), json={"is_typing": "bad"}), 422)
    if not remote:
        events = request.node.component_publisher.items
        assert events and all(e.data["user_id"] == observer for e in events)
    check(client.put(typing, headers=auth(actor), json={"is_typing": True}), 200, Typing)
    if not remote:
        activity = events[-1]
        assert activity.event_type == "user.activity" and activity.data["user_id"] == actor
        handle(request.node.component_repo, settings, activity)
    assert wait_for("online")["last_seen_at"] > before["last_seen_at"]
