from datetime import datetime

from libs.messenger_common.web import ApiError, now


def visible(story, user, settings):
    return datetime.fromisoformat(story["expires_at"]) > now() and (
        story["visibility"] == "public" or story["author_id"] == user
        or user in settings.demo_contacts.get(story["author_id"], ())
    )


def available(tx, story_id, user, settings):
    story = tx.get("stories", story_id)
    if story is None or not visible(story, user, settings):
        raise ApiError(404)
    return story
