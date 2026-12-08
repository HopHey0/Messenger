import pytest

from libs.messenger_common.models import Page, Reaction, Story
from libs.messenger_common.web import new_id
from stubs.app import PREMIUM_USER
from test_support.http import check, error, unauthenticated

pytestmark = pytest.mark.component


def test_story_premium_visibility_and_reaction(component):
    client, auth = component
    path = "/api/stories"
    draft = {"file_id":new_id(), "duration_hours":48, "visibility":"contacts"}
    error(client.post(path, headers=auth(), json=draft), 409)
    error(client.post(path, headers=auth(), json={"file_id":"invalid"}), 422)
    premium = auth(PREMIUM_USER)
    story = check(client.post(path, headers=premium, json=draft), 201, Story)
    item = f"{path}/{story['id']}"
    react = f"{item}/reactions/me"
    emoji = {"emoji":"👍"}
    unauthenticated(client, [("POST", path, {"json":draft}), ("GET", path, {}),
                             ("GET", item, {}), ("PUT", react, {"json":emoji})])
    assert check(client.get(item, headers=premium), 200, Story)["id"] == story["id"]
    error(client.get(item, headers=auth()), 404)
    error(client.get(f"{path}/bad", headers=premium), 400)
    error(client.get(f"{path}?count=101", headers=premium), 422)
    assert check(client.get(f"{path}?author_id={PREMIUM_USER}", headers=premium), 200, Page[Story])["total"] >= 1
    assert check(client.get(f"{path}?author_id={PREMIUM_USER}", headers=auth()), 200, Page[Story])["total"] == 0
    error(client.put(react, headers=auth(), json=emoji), 404)
    error(client.put(react, headers=premium, json={}), 422)
    assert check(client.put(react, headers=premium, json=emoji), 200, Reaction) == {"user_id":PREMIUM_USER, **emoji}
