from libs.messenger_common.events import EventEnvelope, Outbox
from libs.messenger_common.models import Message, view
from libs.messenger_common.web import ApiError, new_id, timestamp


def membership(tx, chat, user):
    record = tx.get("chats", chat)
    if record is None:
        raise ApiError(404)
    if not any(member["user_id"] == user for member in record["members"]):
        raise ApiError(403)
    return record


def create_chat(repo, user, body):
    others = list(dict.fromkeys(str(member) for member in body.member_ids))
    if user in others:
        raise ApiError(422)
    private = body.type == "private"
    if private and len(others) != 1 or not private and (len(others) < 2 or not (body.name or "").strip()):
        raise ApiError(422)
    current = timestamp()
    chat = {"id": new_id(), "type": body.type, "name": None if private else body.name,
            "avatar_file_id": None, "created_at": current, "updated_at": current}
    members = [{"user_id": member, "role": "admin" if not private and member == user else "member",
                "joined_at": current} for member in sorted([user, *others])]
    with repo.transaction() as tx:
        if private:
            key = ":".join(sorted([user, *others]))
            if tx.get("private_chat", key):
                raise ApiError(409)
            tx.put("private_chat", key, {"chat_id": chat["id"]})
        tx.put("chats", chat["id"], {**chat, "members": members})
    return chat


def delete_group(repo, chat, user):
    with repo.transaction() as tx:
        record = membership(tx, chat, user)
        if record["type"] != "group":
            raise ApiError(409, "Удалить можно только групповой чат")
        if not any(m["user_id"] == user and m["role"] == "admin" for m in record["members"]):
            raise ApiError(403)
        for kind in ("messages", "attachments"):
            for item in tx.list(kind):
                if item["chat_id"] == chat:
                    tx.delete(kind, item["id"])
        tx.delete("chats", chat)


async def refresh_attachments(ctx, chat, user, attachment_ids):
    with ctx.repo.transaction() as tx:
        membership(tx, chat, user)
        attachments = [tx.get("attachments", attachment_id) for attachment_id in attachment_ids]
    for attachment in attachments:
        if not attachment or attachment["chat_id"] != chat or attachment["owner"] != user:
            raise ApiError(404)
        if attachment["status"] == "processing":
            _, item = await ctx.call("files", "GET", f"/api/file-operations/{attachment['operation_id']}")
            state = {"processing": "processing", "completed": "ready", "failed": "failed"}.get(item.get("status"))
            if state is None or item.get("file_id") != attachment["file_id"]:
                raise ApiError(503)
            if state != "processing":
                with ctx.repo.transaction() as tx:
                    membership(tx, chat, user)
                    attachment = tx.get("attachments", attachment["id"])
                    if attachment["status"] == "processing":
                        attachment["status"] = state
                        tx.put("attachments", attachment["id"], attachment)
        if attachment["status"] != "ready":
            raise ApiError(409, "Вложение еще не готово")


def send_message(ctx, chat, user, text, attachments):
    with ctx.repo.transaction() as tx:
        record = membership(tx, chat, user)
        recipients = [member["user_id"] for member in record["members"] if member["user_id"] != user]
        item = {"id": new_id(), "chat_id": chat, "sender_id": user, "text": text,
                "attachment_ids": attachments, "pinned": False, "created_at": timestamp(), "edited_at": None,
                "receipts": [{"user_id": recipient, "state": "sent", "delivered_at": None, "read_at": None}
                             for recipient in recipients]}
        tx.put("messages", item["id"], item)
        Outbox.enqueue(tx, EventEnvelope.create("chat.message.sent", chat_id=chat, message_id=item["id"],
                                                 sender_id=user, recipient_ids=recipients))
        return view(Message, item)
