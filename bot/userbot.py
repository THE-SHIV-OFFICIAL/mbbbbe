"""
BETA MBBS Userbot Auto-Indexer (Pyrogram)
Monitors SOURCE_CHANNEL_ID in real-time and pushes every video, PDF note,
and diagram photo directly into the BETA Backend API (year & chapter wise).
Run with: python -m bot.userbot
"""
import asyncio
import sys
import httpx
from pyrogram import Client, filters
from pyrogram import utils as _pyro_utils
_pyro_utils.MIN_CHANNEL_ID = -100999999999999

from pyrogram.types import Message

import os
from bot.config import (
    API_ID, API_HASH, SESSION_STRING, SOURCE_CHANNEL_ID,
    API_BASE_URL, API_SECRET_KEY, AUTO_INDEX_ENABLED
)
from bot.transport import request
from bot.progress import Progress
from bot.peers import cache_dialogs
from bot.transfer import ChannelRelay, TransferError
from bot.session_guard import INVALID_SESSION, SESSION_HELP, single_session
from bot.config import OWNER_ID, BOT_TOKEN
from bot.config import INTERNAL_API_URL
from bot.parser import parse_metadata

if not (API_ID and API_HASH and SESSION_STRING):
    raise SystemExit("API_ID, API_HASH, and SESSION_STRING are required to run the userbot auto-indexer.")

TARGET_CHANNEL = int(SOURCE_CHANNEL_ID) if SOURCE_CHANNEL_ID.lstrip("-").isdigit() else SOURCE_CHANNEL_ID

userbot = Client(
    "beta_mbbs_userbot",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING,
    max_concurrent_transmissions=4,
    in_memory=True,
)



relay = ChannelRelay(userbot)


async def send_index_logger(payload: dict, api_result: dict):
    """Send confirmation to Telegram Logger Group for every auto-indexed post."""
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    log_gid = os.getenv("LOGGER_GROUP_ID", "").strip()
    if not (bot_token and log_gid):
        return
    status = api_result.get("status", "unknown")
    msg_text = (
        f"<b>BETA AUTO-INDEX LOG</b>\n"
        f"<b>Status:</b> {status}\n"
        f"<b>Title:</b> {payload.get('title')}\n"
        f"<b>Type:</b> {payload.get('media_type', '').upper()} ({payload.get('file_size_mb', '')})\n"
        f"<b>Year / Subject:</b> Year {payload.get('year')} • {payload.get('subject')}\n"
        f"<b>Chapter:</b> {payload.get('chapter')}\n"
        f"<b>TG Msg ID:</b> <code>{payload.get('tg_message_id')}</code>\n"
        f"<b>Link:</b> {payload.get('file_url')}"
    )
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            await client.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json={"chat_id": log_gid, "text": msg_text, "parse_mode": "HTML", "disable_web_page_preview": True},
            )
    except Exception:
        pass

async def push_to_api(message: Message, notify=True) -> dict:
    """Extract metadata from a Telegram channel post and index it via API."""
    media_type = None
    filename = ""
    file_id = ""
    duration_sec = 0
    file_size_mb = ""

    if message.video:
        media_type = "video"
        filename = message.video.file_name or ""
        file_id = message.video.file_id
        duration_sec = message.video.duration or 0
        file_size_mb = f"{(message.video.file_size or 0) / (1024 * 1024):.1f} MB"
    elif message.document and (message.document.mime_type == "application/pdf" or (message.document.file_name or "").lower().endswith(".pdf")):
        media_type = "pdf"
        filename = message.document.file_name or "notes.pdf"
        file_id = message.document.file_id
        file_size_mb = f"{(message.document.file_size or 0) / (1024 * 1024):.1f} MB"
    elif message.document and (message.document.mime_type or "").startswith(("video/", "image/")):
        doc = message.document
        media_type = "video" if doc.mime_type.startswith("video/") else "photo"
        filename, file_id = doc.file_name or "", doc.file_id
        file_size_mb = f"{(doc.file_size or 0) / 1048576:.1f} MB"
    elif message.photo:
        media_type = "photo"
        file_id = message.photo.file_id
        file_size_mb = f"{(message.photo.file_size or 0) / (1024 * 1024):.2f} MB"
    else:
        return {"status": "skipped_unsupported"}

    copied = await relay.copy(message)
    if isinstance(copied, str):
        return {"status": copied, "media_type": media_type}
    caption = message.caption or ""
    year, subject, chapter, title = parse_metadata(caption, filename=filename)

    # Link format: direct Telegram link fallback (or replace with your CDN / file streamer URL)
    chat_ref = str(message.chat.username) if message.chat.username else str(message.chat.id).replace("-100", "")
    file_url = f"https://t.me/{chat_ref}/{message.id}" if message.chat.username else f"https://t.me/c/{chat_ref}/{message.id}"

    payload = {
        "title": title,
        "description": caption[:1000],
        "media_type": media_type,
        "year": year,
        "subject": subject,
        "chapter": chapter,
        "file_url": file_url,
        "notes_pdf_url": file_url if media_type == "pdf" else "",
        "duration_sec": duration_sec,
        "file_size_mb": file_size_mb,
        "tg_channel_id": str(message.chat.id),
        "tg_message_id": message.id,
        "tg_file_id": file_id,
        "source": "telegram_userbot",
    }
    if copied:
        payload["relay_channel"] = str(copied["destination"])
        payload["relay_post"] = copied["post"]

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await request(client, "POST",
            f"{INTERNAL_API_URL}/api/index",
            headers={"X-API-Key": API_SECRET_KEY},
            json=payload,
        )
        res = resp.json() if resp.status_code < 400 else {"status": "error", "code": resp.status_code, "body": resp.text}
        if notify:
            await send_index_logger(payload, res)
        res["copied"] = bool(copied and copied["new"])
        res["media_type"] = media_type
        return res


sources = [TARGET_CHANNEL]
if os.getenv("ARCHIVE_CHANNEL"):
    sources = [int(v.strip()) for v in os.getenv("STREAM_CHANNEL_IDS", "").split(",")
               if v.strip().lstrip("-").isdigit()]

@userbot.on_message(filters.chat(sources) & (filters.video | filters.document | filters.photo))
async def on_new_channel_post(_, message: Message):
    if not AUTO_INDEX_ENABLED:
        return
    result = await push_to_api(message)
    print(f"[AUTO-INDEX] msg={message.id} -> {result}")


async def backfill(limit: int = 200):
    """Manually backfill latest `limit` messages from SOURCE_CHANNEL_ID."""
    async with single_session(), userbot:
        count = 0
        async for msg in userbot.get_chat_history(TARGET_CHANNEL, limit=limit):
            if msg.video or msg.document or msg.photo:
                res = await push_to_api(msg)
                print(f"[BACKFILL] msg={msg.id} -> {res}")
                count += 1
        print(f"[BACKFILL DONE] Processed {count} media posts.")






@userbot.on_message(filters.command("join") & (filters.me | filters.user(int(os.getenv("OWNER_ID", "0") or 0))))
async def cmd_join_chat(_, message: Message):
    """Owner sends /join <invite link or @username> to join a channel/group with the Userbot."""
    if len(message.command) < 2:
        await message.reply_text("Usage: `/join https://t.me/+inviteLink` or `/join @channel_username`")
        return
    target = message.command[1].strip()
    try:
        chat = await userbot.join_chat(target)
        uname = f"@{chat.username}" if chat.username else "Private (No public username)"
        reply = (
            f"**Successfully Joined!**\n"
            f"• **Name:** {chat.title}\n"
            f"• **Username:** {uname}\n"
            f"• **Chat ID:** `{chat.id}`\n\n"
            f"Use `/manualindex {chat.id} 0` to index all existing posts."
        )
        await message.reply_text(reply)
        bot_token = os.getenv("BOT_TOKEN", "").strip()
        log_gid = os.getenv("LOGGER_GROUP_ID", "").strip()
        if bot_token and log_gid:
            async with httpx.AsyncClient(timeout=8.0) as client:
                await client.post(
                    f"https://api.telegram.org/bot{bot_token}/sendMessage",
                    json={
                        "chat_id": log_gid,
                        "text": f"<b>USERBOT JOINED CHAT</b>\n<b>Name:</b> {chat.title}\n<b>Username:</b> {uname}\n<b>Chat ID:</b> <code>{chat.id}</code>",
                        "parse_mode": "HTML",
                    },
                )
    except Exception as exc:
        await message.reply_text(f"Failed to join `{target}`: `{exc}`")

async def ensure_peer_cached(chat_id):
    """Warm Pyrogram peer cache via get_dialogs() so numeric -100... IDs don't fail with Peer id invalid."""
    try:
        await userbot.get_chat(chat_id)
        return
    except INVALID_SESSION:
        raise
    except Exception:
        pass
    try:
        await cache_dialogs(userbot)
    except Exception:
        pass
    await userbot.get_chat(chat_id)
    
async def run_manual_index_job(job: dict):
    """Walks channel history from start_msg_id (0=oldest) to latest and logs final summary."""
    cid_raw = str(job["channel_id"])
    chat_id = int(cid_raw) if cid_raw.lstrip("-").isdigit() else cid_raw
    start_id = int(job.get("start_msg_id") or 0)
    end_id = int(job.get("end_msg_id") or 0)
    invalid = None
    progress = Progress(job, BOT_TOKEN, [OWNER_ID, os.getenv("LOGGER_GROUP_ID", "").strip()])
    async with httpx.AsyncClient(timeout=8) as client:
        await progress.publish(client)
        ticker = asyncio.create_task(progress.live(client))
        try:
            await ensure_peer_cached(chat_id)
            if os.getenv("ARCHIVE_CHANNEL", "").strip():
                source = await userbot.get_chat(chat_id)
                if source.id not in sources:
                    raise TransferError("Source not approved in STREAM_CHANNEL_IDS")
                if source.has_protected_content:
                    raise TransferError("Source restricts saving. Use shareable originals instead.")
                if source.id == await relay.resolve(os.environ["ARCHIVE_CHANNEL"].strip()):
                    raise TransferError("Source and destination must be different")
            async for msg in userbot.get_chat_history(chat_id, offset_id=end_id + 1 if end_id and end_id < 2147483647 else 0):
                if end_id and msg.id > end_id:
                    continue
                if msg.id < start_id:
                    break
                result = None
                if msg.video or msg.document or msg.photo:
                    result = await push_to_api(msg, notify=False)
                    if result.get("status") == "error":
                        raise RuntimeError(f"API HTTP {result.get('code')} at message {msg.id}")
                progress.record(msg.id, result)
            progress.complete()
            print(f"[INDEX {job['id']}] {progress.status} {dict(progress.reasons)}", flush=True)
        except Exception as exc:
            reason = str(exc) if type(exc) is RuntimeError and str(exc).startswith("API HTTP") else type(exc).__name__
            if isinstance(exc, INVALID_SESSION):
                invalid = exc
                reason = SESSION_HELP
            elif isinstance(exc, TransferError):
                reason = str(exc)
            progress.status = f"Failed · {reason}"
            print(f"[INDEX {job['id']}] {reason}", flush=True)
        finally:
            ticker.cancel()
            await asyncio.gather(ticker, return_exceptions=True)

        try:
            finished = await request(client, "POST",
                f"{INTERNAL_API_URL}/api/index-jobs/{job['id']}/finish",
                headers={"X-API-Key": API_SECRET_KEY},
                params={"indexed": sum(progress.counts.values()),
                        "skipped": progress.skipped + progress.duplicates,
                        "status": "done" if progress.status in ("Completed", "Already indexed") else "failed"})
            finished.raise_for_status()
        except httpx.HTTPError:
            progress.status = "Result not saved · API unavailable"
            raise
        finally:
            await progress.finish(client)
        if invalid:
            raise invalid


async def poll_manual_jobs():
    from api.mongo_sync import archive_worker
    archive = asyncio.create_task(archive_worker(userbot, "telegram_userbot"))
    probe = asyncio.create_task(check_archive())
    inspection = asyncio.create_task(inspect_sources())
    try:
        await poll_jobs()
    finally:
        archive.cancel()
        probe.cancel()
        inspection.cancel()
        await asyncio.gather(archive, probe, inspection, return_exceptions=True)


async def inspect_sources():
    """Read only a small sample. Never send, download or log post contents."""
    address = os.getenv("ARCHIVE_CHANNEL", "").strip()
    if not address:
        return
    target = None
    try:
        target = await relay.resolve(address)
        member = await userbot.get_chat_member(target, "me")
        print("[INDEX CHECK] destination role", member.status.name,
              "posting", getattr(member.privileges, "can_post_messages", None), flush=True)
    except Exception as exc:
        print("[INDEX CHECK] destination", type(exc).__name__, flush=True)
    for source in sources:
        try:
            chat = await userbot.get_chat(source)
            counts = dict(posts=0, videos=0, documents=0, photos=0, protected_media=0)
            async for msg in userbot.get_chat_history(source, limit=30):
                counts["posts"] += 1
                if msg.video or msg.document or msg.photo:
                    key = "videos" if msg.video else "documents" if msg.document else "photos"
                    counts[key] += 1
                    if msg.has_protected_content or msg.chat.has_protected_content:
                        counts["protected_media"] += 1
            print("[INDEX CHECK]", str(source)[-4:], "protected", bool(chat.has_protected_content),
                  "same_destination", source == target, counts, flush=True)
        except Exception as exc:
            print("[INDEX CHECK]", str(source)[-4:], type(exc).__name__, flush=True)


async def check_archive():
    """Optional deployment check using one small approved post per channel."""
    if os.getenv("CHECK_ARCHIVE_SAMPLE") != "1" or not os.getenv("MONGO_URI"):
        return
    from api.stream import check_access
    from api.mongo_sync import database
    for channel in os.getenv("STREAM_CHANNEL_IDS", "").split(","):
        channel = channel.strip()
        if not channel.startswith("-100") or not channel[1:].isdigit():
            continue
        try:
            await ensure_peer_cached(int(channel))
            candidate = None
            async for msg in userbot.get_chat_history(int(channel), limit=30):
                if msg.has_protected_content or msg.chat.has_protected_content:
                    continue
                check_access(msg, channel)
                media = msg.video or msg.document or msg.photo
                if not media or not media.file_size or media.file_size > 48*1024*1024:
                    continue
                if msg.video and media.mime_type == "video/mp4":
                    candidate = msg
                    break
                if msg.photo or (msg.document and media.mime_type == "application/pdf"):
                    candidate = msg
            if not candidate:
                print("[ARCHIVE] No eligible sample in recent posts", flush=True)
                continue
            result = await push_to_api(candidate, notify=False)
            if not result.get("mongo"):
                print("[ARCHIVE] Sample index failed", result.get("code"), flush=True)
                continue
            item = int(result["id"])
            print(f"[ARCHIVE] Catalog saved for {result['media_type']} item {item}", flush=True)
            db = await asyncio.to_thread(database)
            for _ in range(60):
                row = await asyncio.to_thread(db.media_items.find_one,
                    {"tg_channel_id":channel,"tg_message_id":candidate.id}, {"archive":1})
                if row and row.get("archive") in ("ready", "blocked", "failed"):
                    break
                await asyncio.sleep(2)
            if not row or row.get("archive") != "ready":
                print("[ARCHIVE] File not ready", flush=True)
                continue
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.get(f"{INTERNAL_API_URL}/api/stream/{item}",
                                            headers={"Range":"bytes=0-1023"})
                if (response.status_code == 206 and response.headers.get("X-Media-Source") == "GridFS"
                        and len(response.content) == min(1024, (candidate.video or candidate.document or candidate.photo).file_size)):
                    print(f"[ARCHIVE] GridFS item {item} verified HTTP 206", flush=True)
                else:
                    print("[ARCHIVE] Range check failed", response.status_code, flush=True)
        except Exception as exc:
            print("[ARCHIVE] Sample check failed", type(exc).__name__, flush=True)


async def poll_jobs():
    while True:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await request(client, "GET", f"{INTERNAL_API_URL}/api/index-jobs/pending", headers={"X-API-Key": API_SECRET_KEY})
                r.raise_for_status()
                jobs = r.json()
            for job in jobs:
                await run_manual_index_job(job)
        except INVALID_SESSION:
            raise
        except Exception as exc:
            print(f"[INDEX POLL] {exc}", flush=True)
        await asyncio.sleep(15)


async def warm_dialogs():
    print("[USERBOT] Warming Telegram dialog cache...", flush=True)
    try:
        count = await cache_dialogs(userbot)
        print(f"[USERBOT] Dialog cache warmed ({count} chats).", flush=True)
    except INVALID_SESSION:
        raise
    except Exception as exc:
        print(f"[USERBOT WARN] Dialog warmup failed: {exc}", flush=True)
    print(f"BETA Userbot running: Auto-Index + Manual Index Poller -> {API_BASE_URL}", flush=True)


async def run_all():
    async with single_session(), userbot:
        await warm_dialogs()
        await poll_manual_jobs()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--backfill":
        lim = int(sys.argv[2]) if len(sys.argv) > 2 else 200
        userbot.run(backfill(lim))
    else:
        print(f"BETA Userbot Auto-Indexer listening on {TARGET_CHANNEL} -> {API_BASE_URL}", flush=True)
        userbot.run(run_all())
