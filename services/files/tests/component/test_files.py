from time import monotonic, sleep

import pytest

from libs.messenger_common.models import File, FileOperation
from libs.messenger_common.web import new_id
from test_support.http import check, error, unauthenticated

pytestmark = pytest.mark.component


def test_upload_download_and_operation(component):
    client, auth = component
    headers = auth()
    path = "/api/files"
    small = {"file": ("small.txt", b"test", "text/plain")}
    big = {"file": ("big.txt", b"X" * 20, "text/plain")}
    error(client.post(path, headers=headers), 422)
    file = check(client.post(path, headers=headers, files=small), 201, File)
    item = f"{path}/{file['id']}"
    download = f"{item}/content"
    pending = client.post(path, headers=headers, files=big)
    operation = check(pending, 202, FileOperation)
    poll = f"/api/file-operations/{operation['id']}"
    assert pending.headers["Location"] == poll
    unauthenticated(client, [("POST", path, {"files":small}), ("GET", item, {}), ("GET", download, {}), ("GET", poll, {})])
    assert check(client.get(item, headers=headers), 200, File)["size_bytes"] == 4
    response = check(client.get(download, headers=headers), 200)
    assert response.content == b"test" and "small.txt" in response.headers["Content-Disposition"]
    error(client.get(item, headers=auth()), 404)
    error(client.get(download, headers=auth()), 404)
    error(client.get(poll, headers=auth()), 404)
    error(client.get(f"{path}/bad", headers=headers), 400)
    error(client.get(f"{path}/bad/content", headers=headers), 400)
    error(client.get("/api/file-operations/bad", headers=headers), 400)
    error(client.get(f"{path}/{new_id()}", headers=headers), 404)
    deadline = monotonic() + 4
    while monotonic() < deadline:
        status = check(client.get(poll, headers=headers), 200, FileOperation)
        if status["status"] == "completed":
            break
        sleep(.1)
    assert status["status"] == "completed"
