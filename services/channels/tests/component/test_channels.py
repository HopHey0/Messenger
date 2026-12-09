from time import monotonic, sleep

import pytest

from libs.messenger_common.models import Channel, Page, Post
from libs.messenger_common.web import new_id
from test_support.broker import connection
from test_support.http import check, error, unauthenticated

pytestmark = pytest.mark.component


def test_channel_posts_and_upload(component, request):
    client, auth = component
    user = new_id()
    headers = auth(user)
    path = "/api/channels"
    draft = {"name":"demo", "visibility":"public"}
    error(client.post(path, headers=headers, json={"name":"demo"}), 422)
    channel = check(client.post(path, headers=headers, json=draft), 201, Channel)
    item = f"{path}/{channel['id']}"
    posts = f"{item}/posts"
    unauthenticated(client, [("POST", path, {"json":draft}), ("GET", item, {}),
                             ("GET", posts, {}), ("POST", posts, {"data":{"text":"demo"}})])
    assert check(client.get(item, headers=headers), 200, Channel)["creator_id"] == user
    error(client.get(f"{path}/bad", headers=headers), 400)
    error(client.get(f"{path}/{new_id()}", headers=headers), 404)
    error(client.get(f"{posts}?count=0", headers=headers), 422)
    error(client.get(f"{path}/{new_id()}/posts", headers=headers), 404)
    error(client.post(posts, headers=headers), 422)
    error(client.post(posts, headers=auth(), data={"text":"demo"}), 403)
    error(client.post(posts, headers=headers, files={"files":("reject.txt", b"no")}), 413)

    def publish():
        posted = client.post(posts, headers=headers, data={"text":"notify"},
                             files={"files":("pending.txt", b"payload", "text/plain")})
        return check(posted, 201, Post)

    if request.node.component_container:
        with connection() as broker:
            from libs.messenger_common.events import EventEnvelope
            ch = broker.channel()
            queue = ch.queue_declare("", exclusive=True, auto_delete=True).method.queue
            ch.queue_bind(queue, "messenger.events", "channel.post.published")
            post = publish()
            deadline = monotonic() + 5
            while monotonic() < deadline:
                method, _, body = ch.basic_get(queue, auto_ack=True)
                if method and EventEnvelope.model_validate_json(body).data["post_id"] == post["id"]:
                    break
                sleep(.1)
            else:
                pytest.fail("Событие поста не получено")
    else:
        post = publish()
        assert any(e.event_type == "channel.post.published" and e.data["post_id"] == post["id"]
                   for e in request.node.component_publisher.items)
    assert len(post["file_ids"]) == 1
    assert check(client.get(f"{posts}?search=not", headers=headers), 200, Page[Post])["items"] == [post]
