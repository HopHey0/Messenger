import pytest

from libs.messenger_common.models import ChatNotificationSettings, NotificationSettings
from libs.messenger_common.web import new_id
from stubs.app import DENIED_CHAT, MISSING_CHAT
from test_support.http import check, error, unauthenticated

pytestmark = pytest.mark.component


def test_preferences(component):
    client, auth = component
    headers = auth()
    path = "/api/notification-settings"
    chat = new_id()
    for_chat = f"{path}/chats/{chat}"
    changed = {"push_enabled":False}
    enabled = {"enabled":False}
    unauthenticated(client, [("GET", path, {}), ("PATCH", path, {"json":changed}),
                             ("GET", for_chat, {}), ("PUT", for_chat, {"json":enabled})])
    assert check(client.get(path, headers=headers), 200, NotificationSettings)["push_enabled"] is True
    error(client.patch(path, headers=headers, json={}), 422)
    assert check(client.patch(path, headers=headers, json=changed), 200, NotificationSettings)["push_enabled"] is False
    assert check(client.get(for_chat, headers=headers), 200, ChatNotificationSettings)["enabled"] is True
    error(client.get(f"{path}/chats/bad", headers=headers), 400)
    error(client.get(f"{path}/chats/{MISSING_CHAT}", headers=headers), 404)
    error(client.put(f"{path}/chats/{DENIED_CHAT}", headers=headers, json=enabled), 403)
    error(client.put(for_chat, headers=headers, json={"enabled":0}), 422)
    assert check(client.put(for_chat, headers=headers, json=enabled), 200, ChatNotificationSettings) == {"chat_id":chat, **enabled}
