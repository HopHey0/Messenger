from libs.messenger_common.events import EventEnvelope
from libs.messenger_common.uploads import send_file
from libs.messenger_common.web import ApiError, new_id, timestamp


def subscribers(tx, channel, settings):
    seed = settings.channel_subscribers.get(channel, settings.channel_subscribers.get("*", []))
    saved = tx.get("subscribers", channel)
    return saved["user_ids"] if saved is not None else sorted(set(seed))


def accessible(tx, channel, user, settings):
    record = tx.get("channels", channel)
    if not record or (record["visibility"] == "private" and record["creator_id"] != user
                      and user not in subscribers(tx, channel, settings)):
        raise ApiError(404)
    return record


async def publish_post(ctx, channel, user, text, files):
    if not text.strip() and not files:
        raise ApiError(422)
    with ctx.repo.transaction() as tx:
        record = accessible(tx, channel, user, ctx.settings)
        if record["creator_id"] != user:
            raise ApiError(403)
        recipients = [member for member in subscribers(tx, channel, ctx.settings) if member != user]
    ids = []
    for file in files:
        status, uploaded = await send_file(ctx, file)
        ids.append(uploaded["id"] if status == 201 else uploaded["file_id"])
    item = {"id": new_id(), "channel_id": channel, "author_id": user,
            "text": text, "file_ids": ids, "created_at": timestamp()}
    await ctx.publish(EventEnvelope.create("channel.post.published", channel_id=channel,
                                            post_id=item["id"], recipient_ids=recipients))
    with ctx.repo.transaction() as tx:
        tx.put("posts", item["id"], item)
    return item
