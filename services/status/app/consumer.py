from datetime import datetime


def handle(repo, settings, event):
    user = event.data["user_id"]
    # Timestamp comparison already deduplicates frequent activity events.
    key = str(event.event_id) if event.event_type != "user.activity" else None
    with repo.transaction() as tx:
        if key and tx.get("processed", key):
            return
        previous = tx.get("status", user)
        if previous is None or datetime.fromisoformat(previous["last_seen_at"]) < event.occurred_at:
            tx.put("status", user, {"user_id": user, "state": "online",
                                   "last_seen_at": event.occurred_at.isoformat()})
        if key:
            tx.put("processed", key, {"event_id": key})
