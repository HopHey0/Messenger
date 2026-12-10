DEFAULT_SETTINGS = {"push_enabled": True, "sound_enabled": True, "preview_enabled": False}


def settings_for(tx, user):
    return tx.get("settings", user) or DEFAULT_SETTINGS.copy()


def enabled_for(tx, user, chat):
    item = tx.get("chat_settings", f"{user}:{chat}")
    return item["enabled"] if item else True
