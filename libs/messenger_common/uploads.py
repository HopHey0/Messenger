from .web import ApiError


async def upload_part(ctx, file):
    content = await file.read(ctx.settings.file_max_bytes + 1)
    if len(content) > ctx.settings.file_max_bytes:
        raise ApiError(413)
    if not file.filename:
        raise ApiError(422)
    return file.filename, content, file.content_type or "application/octet-stream"


async def send_file(ctx, file):
    return await ctx.call("files", "POST", "/api/files",
                          files={"file": await upload_part(ctx, file)}, accepted=(201, 202))
