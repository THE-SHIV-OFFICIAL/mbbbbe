"""Durable Telegram catalog and GridFS archive. Never send credentials to clients."""
import asyncio
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import logging
import os
import threading

from bson import ObjectId
from fastapi import HTTPException
from fastapi.responses import Response, StreamingResponse
from gridfs import GridFSBucket
from pymongo import MongoClient, ReturnDocument

from api.stream import ALLOWED, CHUNK, byte_range, check_access, read_bytes

log = logging.getLogger(__name__)
_lock = threading.Lock()


def configured():
    return bool(os.getenv("MONGO_URI", "").strip())


def now():
    return datetime.now(timezone.utc)


@lru_cache(maxsize=1)
def _connect():
    # Accept copied HTML / Markdown escaping without logging the URI.
    uri = os.environ["MONGO_URI"].strip().replace("&amp;", "&").replace(r"\_", "_")
    client = MongoClient(uri, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000,
                         socketTimeoutMS=25000, retryWrites=True, tz_aware=True)
    db = client[os.getenv("MONGO_DB_NAME", "").strip() or "MBBS"]
    try:
        db.media_items.create_index([("tg_channel_id", 1), ("tg_message_id", 1)], unique=True,
                                    partialFilterExpression={"tg_message_id": {"$type": "number"}})
        db.media_items.create_index([("source", 1), ("archive", 1), ("due", 1)])
        return db
    except Exception:
        client.close()
        raise


def database():
    with _lock:
        return _connect()


def key(doc):
    return {"tg_channel_id": doc["tg_channel_id"], "tg_message_id": doc["tg_message_id"]}


def save_index(doc):
    if not configured() or not doc.get("tg_channel_id") or not doc.get("tg_message_id"):
        return None
    db = database()
    table = db.media_items
    if doc.get("relay_channel") or doc.get("relay_post"):
        if not doc.get("relay_channel") or not doc.get("relay_post"):
            raise ValueError("Incomplete transfer")
        transfer = db.channel_transfers.find_one({
            "_id": f"{doc['tg_channel_id']}:{doc['tg_message_id']}:{doc['relay_channel']}",
            "state": "copied", "destination_post": doc["relay_post"]})
        if not transfer:
            raise ValueError("Transfer not confirmed")
    else:
        doc = {k:v for k,v in doc.items() if k not in ("relay_channel","relay_post")}
    # A repeated scan repairs an old metadata-only row, but never resets a live upload.
    table.update_one(key(doc), {"$set": {**doc, "indexed_at": now()},
                                "$setOnInsert": {"archive": "queued", "due": now(), "tries": 0}},
                     upsert=True)
    table.update_one({**key(doc), "$or": [{"archive": {"$exists": False}},
                                          {"archive": {"$in": ["blocked", "failed"]}}]},
                     {"$set": {"archive": "queued", "due": now(), "tries": 0}})
    return "catalog_saved"


def restore_catalog(factory, schema, model):
    """Rebuild the SQL search cache after a redeploy without sending notifications."""
    from sqlalchemy.exc import IntegrityError
    with factory() as sql:
        known = set(sql.query(model.tg_channel_id, model.tg_message_id).all())
        records = database().media_items.find({"tg_message_id": {"$gt": 0}}, batch_size=250).sort("_id", 1)
        for row in records:
            if (row.get("tg_channel_id"), row["tg_message_id"]) in known:
                continue
            try:
                data = schema.model_validate(row).model_dump(exclude={"relay_channel", "relay_post"})
            except ValueError:
                log.warning("Invalid catalog row skipped")
                continue
            sql.add(model(**data))
            try:
                sql.commit()
            except IntegrityError:
                sql.rollback()


def log_capacity():
    try:
        db = database()
        stats = db.command("dbStats")
        print("[ARCHIVE] data MB", stats["dataSize"] // 1048576,
              "files", db.media.files.count_documents({}), archive_status(), flush=True)
    except Exception as exc:
        log.warning("Cannot read storage statistics (%s)", type(exc).__name__)


def claim(source):
    return database().media_items.find_one_and_update(
        {"source": source, "archive": {"$in": ["queued", "copying"]}, "due": {"$lte": now()}},
        {"$set": {"archive": "copying", "due": now()+timedelta(minutes=10),
                  "lease": ObjectId()}, "$inc": {"tries": 1}},
        sort=[("due", 1)], return_document=ReturnDocument.AFTER)


async def copy_one(client, doc):
    db = await asyncio.to_thread(database)
    channel, kind = doc["tg_channel_id"], doc["media_type"]
    target = doc.get("relay_channel") or channel
    message = await client.get_messages(int(target), doc.get("relay_post") or doc["tg_message_id"])
    owner = doc["source"] == "bot_upload" and channel == os.getenv("OWNER_ID") and channel.isdigit()
    if target != channel and channel not in {v.strip() for v in os.getenv("STREAM_CHANNEL_IDS", "").split(",")}:
        raise HTTPException(403)
    if owner or target != channel:
        if not message or message.empty or not message.chat or str(message.chat.id) != target:
            raise HTTPException(404)
        if message.has_protected_content or message.chat.has_protected_content:
            raise HTTPException(403)
    else:
        check_access(message, channel)
    media = message.video or message.document or message.photo
    if not media or not media.file_size:
        raise HTTPException(404)
    mime = "image/jpeg" if message.photo else (media.mime_type or "").lower()
    if mime in ("", "application/octet-stream") and kind == "pdf" and (media.file_name or "").lower().endswith(".pdf"):
        mime = "application/pdf"
    if mime not in ALLOWED[kind]:
        raise HTTPException(415)
    scope = "owner" if owner else ("public" if target == channel and message.chat.username else "private")
    guard = {"_id": doc["_id"], "lease": doc["lease"]}
    bucket = GridFSBucket(db, bucket_name="media", chunk_size_bytes=CHUNK)
    # Leave room for metadata and session leases on shared Atlas clusters.
    limit = int(os.getenv("GRIDFS_BUDGET_MB", "390"))
    used = (await asyncio.to_thread(db.command, "dbStats"))["dataSize"]
    if limit and used + media.file_size > limit * 1048576:
        await asyncio.to_thread(db.media_items.update_one, guard,
            {"$set": {"archive": "metadata_only", "error": "archive_budget"},
             "$unset": {"lease": ""}})
        return
    upload = bucket.open_upload_stream(str(doc["_id"])+"."+ALLOWED[kind][mime],
                                       metadata={"mime": mime, "item": doc["_id"]})
    try:
        total = 0
        async for block in read_bytes(client, media, 0, media.file_size-1):
            await asyncio.to_thread(upload.write, block)
            total += len(block)
            if total % (16*CHUNK) == 0:
                result = await asyncio.to_thread(db.media_items.update_one, guard,
                    {"$set": {"due": now()+timedelta(minutes=10), "copied_bytes": total}})
                if not result.matched_count:
                    raise RuntimeError("Expired lease")
        if total != media.file_size:
            raise IOError("Incomplete transfer")
        await asyncio.to_thread(upload.close)
    except BaseException:
        await asyncio.to_thread(upload.abort)
        raise
    result = await asyncio.to_thread(db.media_items.update_one, guard,
        {"$set": {"archive": "ready", "file_id": upload._id, "mime": mime, "scope": scope,
                  "copied_bytes": total, "completed_at": now()}, "$unset": {"lease": "", "error": ""}})
    if not result.matched_count:
        await asyncio.to_thread(bucket.delete, upload._id)


async def archive_worker(client, source):
    if not configured():
        return
    while True:
        try:
            doc = await asyncio.to_thread(claim, source)
            if not doc:
                await asyncio.sleep(5)
                continue
            try:
                await copy_one(client, doc)
            except Exception as exc:
                blocked = isinstance(exc, HTTPException) and exc.status_code in (403, 415)
                state = "blocked" if blocked else ("failed" if doc["tries"] >= 5 else "queued")
                delay = 30 * 2**min(doc["tries"], 5)
                if type(exc).__name__ == "FloodWait":
                    delay = max(delay, getattr(exc, "value", 0) or 0)
                db = await asyncio.to_thread(database)
                await asyncio.to_thread(db.media_items.update_one, {"_id": doc["_id"], "lease": doc["lease"]},
                    {"$set": {"archive": state, "due": now()+timedelta(seconds=delay),
                              "error": type(exc).__name__}, "$unset": {"lease": ""}})
                log.warning("Archive %s (%s)", state, type(exc).__name__)
                if type(exc).__name__ == "FloodWait":
                    await asyncio.sleep(delay)
        except Exception as exc:
            log.warning("Archive unavailable (%s code=%s quota=%s)", type(exc).__name__, getattr(exc,"code",None), "quota" in str(exc).lower())
            await asyncio.sleep(30)


def archive_status():
    table = database().media_items
    return {r["_id"] or "metadata_only": r["n"] for r in table.aggregate([
        {"$group": {"_id": "$archive", "n": {"$sum": 1}}}])}


def archived_response(request, item, download=False):
    if not configured():
        return None
    db = database()
    doc = db.media_items.find_one({"tg_channel_id": item.tg_channel_id,
                                   "tg_message_id": item.tg_message_id, "archive": "ready"})
    if not doc:
        return None
    allowed = {v.strip() for v in os.getenv("STREAM_CHANNEL_IDS", "").split(",")}
    if doc.get("scope") == "owner":
        if item.tg_channel_id != os.getenv("OWNER_ID"):
            raise HTTPException(403)
    elif doc.get("scope") != "public" and item.tg_channel_id not in allowed:
        raise HTTPException(403, "Channel not published for web playback")
    mime = doc["mime"]
    if mime not in ALLOWED.get(item.media_type, {}):
        raise HTTPException(415)
    bucket = GridFSBucket(db, bucket_name="media")
    stream = bucket.open_download_stream(doc["file_id"])
    try:
        size = stream.length
        requested = request.headers.get("range")
        first, last = byte_range(requested, size)
        stream.seek(first)
        headers = {"Accept-Ranges": "bytes", "Content-Length": str(last-first+1),
                   "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
                   "Content-Disposition": ("attachment" if download else "inline") +
                       f'; filename="BETA-{item.id}.{ALLOWED[item.media_type][mime]}"'}
        status = 206 if requested else 200
        if requested:
            headers["Content-Range"] = f"bytes {first}-{last}/{size}"
        if request.method == "HEAD":
            stream.close()
            return Response(headers=headers, status_code=status, media_type=mime)
    except Exception:
        stream.close()
        raise

    async def body():
        remaining = last-first+1
        try:
            while remaining:
                chunk = await asyncio.to_thread(stream.read, min(CHUNK, remaining))
                if not chunk:
                    raise IOError("Short GridFS read")
                remaining -= len(chunk)
                yield chunk
        finally:
            await asyncio.to_thread(stream.close)
    return StreamingResponse(body(), headers=headers, status_code=status, media_type=mime)
