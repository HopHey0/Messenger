from typing import Protocol

from libs.messenger_common.events import EventEnvelope
from libs.messenger_common.web import ApiError, new_id, timestamp


class MediaBackend(Protocol):
    def start(self, call_id): ...
    def finish(self, call_id): ...


class FakeMedia:
    def start(self, call_id):
        return None

    def finish(self, call_id):
        return None


async def start(ctx, user, body, media: MediaBackend):
    chat = str(body.chat_id)
    members = await ctx.members(chat)
    if user not in members:
        raise ApiError(403)
    call = {"id": new_id(), "chat_id": chat, "initiator_id": user, "type": body.type,
            "status": "active", "created_at": timestamp(), "finished_at": None}
    with ctx.repo.transaction() as tx:
        if tx.get("active", chat):
            raise ApiError(409)
        tx.put("active", chat, call)
    try:
        media.start(call["id"])
        await ctx.publish(EventEnvelope.create("call.initiated", call_id=call["id"], chat_id=chat,
                                                initiator_id=user, recipient_ids=[item for item in members if item != user]))
        with ctx.repo.transaction() as tx:
            tx.put("calls", call["id"], call)
    except BaseException:
        media.finish(call["id"])
        with ctx.repo.transaction() as tx:
            tx.delete("active", chat)
        raise
    return call
