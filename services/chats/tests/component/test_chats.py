import pytest

from libs.messenger_common.models import Attachment, Chat, Member, Message, Page
from libs.messenger_common.web import new_id
from test_support.http import check, error, unauthenticated

pytestmark = pytest.mark.component


def test_members_upload_and_messages(component):
    client, auth = component
    user = new_id()
    headers = auth(user)
    other = new_id()
    draft = {"type":"private", "member_ids":[other]}
    upload = {"file":("pending.txt", b"demo", "text/plain")}
    missing = f"/api/chats/{new_id()}"
    error(client.post("/api/chats", headers=headers, json={"type":"private", "member_ids":[]}), 422)
    chat = check(client.post("/api/chats", headers=headers, json=draft), 201, Chat)
    root = f"/api/chats/{chat['id']}"
    members, messages, attachments = [f"{root}/{name}" for name in ("members","messages","attachments")]
    cases = [("POST", "/api/chats", {"json":draft}), ("GET", members, {}),
             ("GET", messages, {}), ("POST", messages, {"json":{"text":"demo"}}),
             ("POST", attachments, {"files":upload})]
    unauthenticated(client, cases)
    assert check(client.get(members, headers=headers), 200, Page[Member])["total"] == 2
    error(client.get(f"{members}?count=0", headers=headers), 422)
    error(client.get(f"{missing}/members", headers=headers), 404)
    error(client.get(members, headers=auth()), 403)
    error(client.get(messages, headers=auth()), 403)
    error(client.get(f"{messages}?sort=other", headers=headers), 422)
    error(client.post(messages, headers=headers, json={}), 422)
    error(client.post(messages, headers=auth(), json={"text":"demo"}), 403)
    error(client.post(attachments, headers=headers), 422)
    error(client.post(attachments, headers=auth(), files=upload), 403)
    item = check(client.post(attachments, headers=headers, files=upload), 202, Attachment)
    assert item["status"] == "processing"
    receipt = check(client.post(messages, headers=headers, json={"attachment_ids":[item["id"]]}), 201, Message)
    assert receipt["receipts"][0]["user_id"] == other
    assert receipt["attachment_ids"] == [item["id"]]
    result = check(client.get(f"{messages}?sender_id={user}", headers=headers), 200, Page[Message])
    assert result["total"] == 1
