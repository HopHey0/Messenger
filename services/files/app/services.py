from pathlib import Path
from time import time

from libs.messenger_common.web import ApiError, new_id, timestamp


def file_path(settings, file_id):
    return Path(settings.file_directory) / file_id


def store(ctx, user, part):
    name, data, mime = part
    name = name.replace("\\", "/").rsplit("/", 1)[-1].replace("\r", "").replace("\n", "").replace("\x00", "")
    if name in {"", ".", ".."}:
        raise ApiError(422)
    file_id = new_id()
    processing = len(data) >= ctx.settings.file_async_threshold
    record = {"id": file_id, "owner_id": user, "filename": name, "content_type": mime,
              "size_bytes": len(data), "status": "processing" if processing else "ready",
              "created_at": timestamp()}
    operation = {"id": new_id(), "status": "processing", "file_id": file_id, "error": None} if processing else None
    target = file_path(ctx.settings, file_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.write_bytes(data)
        with ctx.repo.transaction() as tx:
            tx.put("files", file_id, {**record, "operation_id": operation["id"] if operation else None})
            if operation:
                tx.put("operations", operation["id"], {**operation, "due_at": time() + ctx.settings.file_processing_seconds})
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return record, operation


def owned(tx, user, file_id, settings):
    file = tx.get("files", file_id)
    if not file or file["owner_id"] != user:
        raise ApiError(404)
    if file["status"] == "processing":
        operation = tx.get("operations", file["operation_id"])
        if operation["due_at"] <= time():
            exists = file_path(settings, file_id).is_file()
            file["status"] = "ready" if exists else "failed"
            operation["status"] = "completed" if exists else "failed"
            operation["error"] = None if exists else "Файл отсутствует в хранилище"
            tx.put("operations", operation["id"], operation)
            tx.put("files", file_id, file)
    return file
