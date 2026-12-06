import pytest

from libs.messenger_common.models import Call
from libs.messenger_common.web import new_id
from stubs.app import ADMIN_MEMBER, DENIED_CHAT, MISSING_CHAT
from test_support.http import check, error, unauthenticated

pytestmark = pytest.mark.component


def test_call_permissions_and_lifecycle(component):
    client, auth = component
    headers = auth()
    body = {"chat_id":new_id(), "type":"audio"}
    path = "/api/calls"
    call = check(client.post(path, headers=headers, json=body), 201, Call)
    item = f"{path}/{call['id']}"
    finish = f"{item}:finish"
    unauthenticated(client, [("POST", path, {"json":body}), ("GET", item, {}), ("POST", finish, {})])
    error(client.post(path, headers=headers, json={"chat_id":MISSING_CHAT, "type":"audio"}), 404)
    error(client.post(path, headers=headers, json={"chat_id":DENIED_CHAT, "type":"audio"}), 403)
    error(client.post(path, headers=headers, json={"chat_id":new_id(), "type":"unknown"}), 422)
    error(client.post(path, headers=headers, json=body), 409)
    assert check(client.get(item, headers=headers), 200, Call)["status"] == "active"
    error(client.get(f"{path}/{new_id()}", headers=headers), 404)
    error(client.get(f"{path}/invalid", headers=headers), 400)
    error(client.post(f"{path}/invalid:finish", headers=headers), 400)
    error(client.post(f"{path}/{new_id()}:finish", headers=headers), 404)
    error(client.post(finish, headers=auth()), 403)
    assert check(client.post(finish, headers=auth(ADMIN_MEMBER)), 200, Call)["status"] == "finished"
    error(client.post(finish, headers=headers), 409)
