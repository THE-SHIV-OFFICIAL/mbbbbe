"""Read authorized, indexed Telegram attachments through the active indexer."""
import asyncio
import logging
import os
import re
from urllib.parse import urlsplit

from fastapi import HTTPException
from fastapi.responses import Response, StreamingResponse

CHUNK = 1024 * 1024
ALLOWED = {
    "video": {"video/mp4": "mp4", "video/webm": "webm", "video/quicktime": "mov",
              "video/x-matroska": "mkv", "video/x-m4v": "m4v"},
    "photo": {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"},
    "pdf": {"application/pdf": "pdf"},
}


def telegram_link(url):
    return urlsplit(url or "").hostname in {"t.me", "telegram.me", "www.t.me"}


def indexed_post(item):
    return (telegram_link(item.file_url) and item.tg_message_id
            and re.fullmatch(r"-100[0-9]{5,16}", item.tg_channel_id or ""))


def byte_range(value, size):
    if not value:
        return 0, size - 1
    match = re.fullmatch(r"bytes=(\d{0,19})-(\d{0,19})", value.strip(), re.I)
    if match:
        left, right = match.groups()
        if left:
            first = int(left)
            last = min(int(right), size - 1) if right else size - 1
            if first <= last:
                return first, last
        elif right and int(right):
            return max(0, size - int(right)), size - 1
    raise HTTPException(416, "Invalid byte range", headers={
        "Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"})


async def read_bytes(client, media, first, last):
    cursor = first
    for attempt in range(3):
        offset, skip = divmod(cursor, CHUNK)
        source = client.stream_media(media, offset=offset, limit=last // CHUNK - offset + 1)
        try:
            async for chunk in source:
                data = chunk[skip:skip + last - cursor + 1]
                skip = 0
                if data:
                    cursor += len(data)
                    yield data
                if cursor > last:
                    return
            raise IOError("Telegram transfer ended early")
        except (OSError, asyncio.TimeoutError):
            if attempt == 2:
                raise
        finally:
            await source.aclose()
        await asyncio.sleep(attempt + 1)


def check_access(message, channel):
    if not message or message.empty or not message.chat or str(message.chat.id) != channel:
        raise HTTPException(404, "Post unavailable")
    if message.has_protected_content or message.chat.has_protected_content:
        raise HTTPException(403, "Protected post")
    allowed = {v.strip() for v in os.getenv("STREAM_CHANNEL_IDS", "").split(",")}
    if not message.chat.username and channel not in allowed:
        raise HTTPException(403, "Channel not published for web playback")


async def stream_post(request, item, download=False):
    if not indexed_post(item):
        raise HTTPException(404, "Indexed Telegram post required")
    client = getattr(request.app.state, "telegram", None)
    if client is None:
        raise HTTPException(503, "Telegram worker offline", headers={"Retry-After": "15"})
    channel, post_id, kind, item_id = item.tg_channel_id, item.tg_message_id, item.media_type, item.id
    try:
        message = await asyncio.wait_for(client.get_messages(int(channel), post_id), 15)
    except Exception as error:
        if type(error).__name__ == "FloodWait":
            raise HTTPException(429, "Telegram busy", headers={"Retry-After": str(error.value)}) from None
        logging.warning("Telegram lookup failed for item %s (%s)", item_id, type(error).__name__)
        raise HTTPException(502, "Cannot read Telegram post") from None

    check_access(message, channel)
    media = message.video or message.document or message.photo
    if not media or not media.file_size:
        raise HTTPException(404, "Attachment unavailable")
    mime = ("image/jpeg" if message.photo else (media.mime_type or "").lower())
    if mime not in ALLOWED.get(kind, {}):
        raise HTTPException(415, "Unsupported attachment format")
    size = media.file_size
    requested = request.headers.get("range")
    first, last = byte_range(requested, size)
    headers = {
        "Accept-Ranges": "bytes", "Content-Length": str(last - first + 1),
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": ('attachment' if download else 'inline') +
                               f'; filename="BETA-{item_id}.{ALLOWED[kind][mime]}"',
    }
    status = 206 if requested else 200
    if requested:
        headers["Content-Range"] = f"bytes {first}-{last}/{size}"
    if request.method == "HEAD":
        return Response(headers=headers, media_type=mime, status_code=status)

    # Fetch the initial chunk before committing a successful response.
    iterator = read_bytes(client, media, first, last)
    try:
        initial = await asyncio.wait_for(anext(iterator), timeout=25)
    except Exception:
        await iterator.aclose()
        raise HTTPException(502, "Attachment temporarily unavailable") from None

    async def body():
        try:
            yield initial
            async for chunk in iterator:
                yield chunk
        finally:
            await iterator.aclose()

    return StreamingResponse(body(), status_code=status, media_type=mime, headers=headers)
