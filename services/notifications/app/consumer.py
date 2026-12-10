import logging

from .services import enabled_for, settings_for

log = logging.getLogger(__name__)


class FakePush:
    def __init__(self, fail):
        self.fail = fail

    def send(self):
        if self.fail:
            raise RuntimeError("push_unavailable")


def handle(repo, settings, event):
    event_key = str(event.event_id)
    data = event.data
    recipients = data.get("recipient_ids")
    if recipients is None:
        recipients = [data["author_id"]] if data["author_id"] != data["actor_id"] else []
    chat = data.get("chat_id")
    sent = 0
    with repo.transaction() as tx:
        if tx.get("processed", event_key):
            return
        push = FakePush(settings.push_fail)
        for recipient in sorted(set(recipients)):
            options = settings_for(tx, recipient)
            if not options["push_enabled"] or chat and not enabled_for(tx, recipient, chat):
                continue
            push.send()
            key = f"{event_key}:{recipient}"
            tx.put("notifications", key, {
                "event_id": event_key, "event_type": event.event_type, "recipient_id": recipient,
                "sound_enabled": options["sound_enabled"], "preview_enabled": options["preview_enabled"],
                "occurred_at": event.occurred_at.isoformat(),
            })
            sent += 1
        tx.put("processed", event_key, {"event_id": event_key})
    if sent:
        log.info("push_delivered count=%d", sent)
