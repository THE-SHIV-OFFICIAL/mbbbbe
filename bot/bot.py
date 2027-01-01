import asyncio
import secrets
"""BETA MBBS Telegram Bot — Search, Stats, /upload Notes, /broadcast to App & Owner Controls."""
import httpx
from pyrogram import Client, filters
from pyrogram import utils as _pyro_utils
_pyro_utils.MIN_CHANNEL_ID = -100999999999999

from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message

from bot.config import (
    BOT_TOKEN, API_ID, API_HASH, API_BASE_URL, API_SECRET_KEY,
    OWNER_ID, SUPPORT_CHANNEL_URL, OWNER_URL
)
from bot.transport import request
from bot.config import INTERNAL_API_URL
from bot.parser import parse_metadata

from pathlib import Path
import sys

BOT_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
WELCOME_BANNER = BOT_ASSETS_DIR / "bot_welcome.png"

if not BOT_TOKEN:
    print("[BOT ERROR] BOT_TOKEN is missing in Railway/env variables!", flush=True)
    raise SystemExit(1)

if not API_ID or not API_HASH:
    print(
        "[BOT ERROR] API_ID and API_HASH are required by Pyrogram to run the Telegram bot!\n"
        "Get them from https://my.telegram.org -> API Development Tools,\n"
        "then add API_ID and API_HASH in Railway Variables and redeploy.",
        flush=True,
    )
    raise SystemExit(1)

app = Client(
    "beta_mbbs_bot",
    bot_token=BOT_TOKEN,
    api_id=int(API_ID),
    api_hash=API_HASH,
    in_memory=True,
)


def is_owner(user_id: int) -> bool:
    return OWNER_ID != 0 and user_id == OWNER_ID


@app.on_message(filters.command("start"))
async def cmd_start(_, message: Message):
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀 Open BETA MBBS App", url=API_BASE_URL)],
        [
            InlineKeyboardButton("📢 Support Channel", url=SUPPORT_CHANNEL_URL),
            InlineKeyboardButton("👑 Owner", url=OWNER_URL),
        ],
    ])
    user_first = (message.from_user.first_name if message.from_user else "Boss") or "Boss"
    caption = (
        f"🔥 **HELLO BOSS ({user_first})! Aaj kya-kya kaam karna hai?** ⚡\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🩺 **BETA — MBBS Study Command Center**\n"
        "• 📚 1st–4th Year Lectures & Quality PDF Notes\n"
        "• 🎬 Split-Screen Player + `SHIV` Watermark + Direct Downloads\n"
        "• 🧠 Online MCQ Tests (Easy / Medium / Hard)\n"
        "• 🫀 Practicals Lab & Interactive 3D/4D Anatomy\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "⚡ **Quick Commands:**\n"
        "• `/search <topic>` — Find lectures & notes\n"
        "• `/stats` — Live library statistics\n\n"
        "👑 **Boss / Owner Controls:**\n"
        "• `/upload [year] [subject] [chapter]` — Reply to file to publish\n"
        "• `/broadcast <msg>` — Send live popup inside BETA App\n"
        "• `/manualindex <channel_id> 0` — Full channel index\n"
        "• `/archive` — MongoDB file copy status\n"
        "• `/genkey` — Generate new `SHIV_` API key\n"
        "• `/addchannel` — Register source channel"
    )
    if WELCOME_BANNER.exists():
        await message.reply_photo(
            photo=str(WELCOME_BANNER),
            caption=caption,
            reply_markup=kb,
        )
    else:
        await message.reply_text(
            caption,
            reply_markup=kb,
            disable_web_page_preview=True,
        )


@app.on_message(filters.command("stats"))
async def cmd_stats(_, message: Message):
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get(f"{INTERNAL_API_URL}/api/stats")
        if r.status_code != 200:
            await message.reply_text("Unable to reach BETA API right now.")
            return
        d = r.json()
    await message.reply_text(
        "**BETA Library Statistics**\n"
        f"• Videos: `{d['total_videos']}` | PDFs: `{d['total_pdfs']}` | Photos: `{d['total_photos']}`\n"
        f"• Practicals (3D): `{d['total_practicals']}` | MCQs: `{d.get('total_mcqs', 0)}`\n"
        f"• Registered Students: `{d['total_users']}`\n"
        f"• Year Counts: 1st `{d['by_year'].get('1', 0)}` | 2nd `{d['by_year'].get('2', 0)}` | "
        f"3rd `{d['by_year'].get('3', 0)}` | 4th `{d['by_year'].get('4', 0)}`"
    )


@app.on_message(filters.command("search"))
async def cmd_search(_, message: Message):
    if len(message.command) < 2:
        await message.reply_text("Usage: `/search cardiac cycle`")
        return
    query = " ".join(message.command[1:])
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get(f"{INTERNAL_API_URL}/api/media", params={"q": query, "limit": 8})
        items = r.json() if r.status_code == 200 else []
    if not items:
        await message.reply_text(f"No lectures or notes found for `{query}`.")
        return
    lines = [f"**Results for:** `{query}`\n"]
    for it in items:
        tag = "VIDEO" if it["media_type"] == "video" else ("PDF" if it["media_type"] == "pdf" else "PHOTO")
        lines.append(f"• [{tag}] **{it['title']}**\n  Year {it['year']} • {it['subject']} • {it['chapter']}")
    await message.reply_text("\n".join(lines), disable_web_page_preview=True)


@app.on_message(filters.command("broadcast"))
async def cmd_broadcast(_, message: Message):
    """Owner broadcasts a live notification directly inside the BETA app."""
    if not is_owner(message.from_user.id):
        await message.reply_text("Owner only command.")
        return
    if len(message.command) < 2:
        await message.reply_text("Usage: `/broadcast New 1st Year Anatomy notes & MCQ test added!`")
        return
    msg_text = message.text.split(None, 1)[1].strip()
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(
            f"{INTERNAL_API_URL}/api/broadcast",
            headers={"X-API-Key": API_SECRET_KEY},
            json={"title": "Announcement from BETA Team", "message": msg_text, "notif_type": "broadcast"},
        )
    if r.status_code == 200:
        await message.reply_text("Broadcast sent to all BETA app users!")
    else:
        await message.reply_text(f"Broadcast failed: {r.status_code} {r.text}")


@app.on_message(filters.command("upload"))
async def cmd_upload(_, message: Message):
    """Reply to any PDF/Video/Photo with /upload [year] [subject] [chapter] to push to app + notify users."""
    if not is_owner(message.from_user.id):
        await message.reply_text("Owner only command.")
        return
    target = message.reply_to_message or message
    media_type = None
    filename = ""
    file_id = ""
    duration_sec = 0
    file_size_mb = ""

    if target.video:
        media_type = "video"
        filename = target.video.file_name or "lecture.mp4"
        file_id = target.video.file_id
        duration_sec = target.video.duration or 0
        file_size_mb = f"{(target.video.file_size or 0) / (1024 * 1024):.1f} MB"
    elif target.document:
        mime = (target.document.mime_type or "").lower()
        filename = target.document.file_name or ""
        if mime == "application/pdf" or filename.lower().endswith(".pdf"):
            media_type = "pdf"
        elif mime.startswith(("image/", "video/")):
            media_type = "photo" if mime.startswith("image/") else "video"
        else:
            await message.reply_text("Only PDF, image or video documents are supported.")
            return
        file_id = target.document.file_id
        file_size_mb = f"{(target.document.file_size or 0) / (1024 * 1024):.1f} MB"
    elif target.photo:
        media_type = "photo"
        file_id = target.photo.file_id
        file_size_mb = f"{(target.photo.file_size or 0) / (1024 * 1024):.2f} MB"
    else:
        await message.reply_text("Reply to a **PDF, Video, or Photo** with `/upload [year] [subject] [chapter]`.")
        return

    caption = target.caption or filename
    year, subject, chapter, title = parse_metadata(caption, filename=filename)

    # Optional manual override: /upload 1 Anatomy Thorax
    if len(message.command) >= 2 and message.command[1].isdigit():
        year = max(1, min(4, int(message.command[1])))
    if len(message.command) >= 3:
        subject = message.command[2]
    if len(message.command) >= 4:
        chapter = " ".join(message.command[3:])

    chat_ref = str(target.chat.username) if target.chat.username else str(target.chat.id).replace("-100", "")
    file_url = f"https://t.me/{chat_ref}/{target.id}" if target.chat.username else f"https://t.me/c/{chat_ref}/{target.id}"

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
        "tg_channel_id": str(target.chat.id),
        "tg_message_id": target.id,
        "tg_file_id": file_id,
        "source": "bot_upload",
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(
            f"{INTERNAL_API_URL}/api/index",
            headers={"X-API-Key": API_SECRET_KEY},
            json=payload,
        )
    if not r.is_success:
        await message.reply_text(f"Upload failed · API {r.status_code}")
        return
    result = r.json()
    await message.reply_text(f"{result['status']} · {title}\nYear {year} · {subject} · {chapter}\n"
                             + ("Mongo catalog saved · /archive for file status" if result.get("mongo")
                                else "MongoDB disabled"))


@app.on_message(filters.command("archive"))
async def cmd_archive(_, message: Message):
    if not message.from_user or not is_owner(message.from_user.id):
        return
    async with httpx.AsyncClient(timeout=15) as client:
        try:
            response = await client.get(f"{INTERNAL_API_URL}/api/archive/status",
                                        headers={"X-API-Key": API_SECRET_KEY})
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError:
            await message.reply_text("Archive status unavailable. Check API and MongoDB.")
            return
    if not data.get("enabled"):
        await message.reply_text("MongoDB disabled. Configure MONGO_URI.")
        return
    counts = data["counts"]
    await message.reply_text("MongoDB · file copies\n" + "\n".join(
        f"{k}: {counts.get(k, 0)}" for k in ("queued","copying","ready","blocked","failed","metadata_only")))


@app.on_message(filters.command("addchannel"))
async def cmd_addchannel(_, message: Message):
    if not is_owner(message.from_user.id):
        await message.reply_text("Owner only command.")
        return
    if len(message.command) < 2:
        await message.reply_text("Usage: `/addchannel -1001234567890 1 Anatomy`")
        return
    channel_id = message.command[1]
    default_year = int(message.command[2]) if len(message.command) > 2 else 1
    default_subject = message.command[3] if len(message.command) > 3 else "Anatomy"
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(
            f"{INTERNAL_API_URL}/api/channels",
            headers={"X-API-Key": API_SECRET_KEY},
            json={"channel_id": channel_id, "default_year": default_year, "default_subject": default_subject},
        )
    await message.reply_text(f"Channel registered: `{r.json()}`")




@app.on_message(filters.command("manualindex"))
async def cmd_manualindex(_, message: Message):
    """Owner triggers full-channel indexing from msg 0 (or custom start_id) to latest."""
    if not is_owner(message.from_user.id):
        await message.reply_text("Owner only command.")
        return
    if len(message.command) < 2:
        await message.reply_text("Usage: `/manualindex -1001234567890 [start_msg_id=0] [end_msg_id=0]`")
        return
    if len(message.command) > 4 or any(not n.isdecimal() for n in message.command[2:]):
        return await message.reply_text("Use numeric start and end message IDs.")
    channel_id = message.command[1]
    start_id = int(message.command[2]) if len(message.command) > 2 and message.command[2].isdigit() else 0
    end_id = int(message.command[3]) if len(message.command) > 3 and message.command[3].isdigit() else 0
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await request(client, "POST", f"{INTERNAL_API_URL}/api/index-jobs",
                headers={"X-API-Key": API_SECRET_KEY},
                json={"channel_id": channel_id, "start_msg_id": start_id, "end_msg_id": end_id})
    except httpx.TransportError:
        return await message.reply_text("Index API unreachable. Check INTERNAL_API_URL and worker logs.")
    if r.status_code == 429:
        return await message.reply_text("Index API busy. Retry after " + r.headers.get("Retry-After","60 seconds") + ".")
    if r.status_code == 200:
        d = r.json()
        await message.reply_text(
            f"**Manual Index Job Queued!**\n"
            f"• Job ID: `{d['job_id']}`\n"
            f"• Channel: `{channel_id}`\n"
            f"• Range: `{start_id}` → `{'latest' if end_id == 0 else end_id}`\n"
            f"Live progress will appear in owner DM and the configured logger when the worker starts."
        )
    else:
        try:
            detail = r.json().get("detail")
        except (ValueError, AttributeError):
            detail = None
        if r.status_code not in (409, 422) or not isinstance(detail, str):
            detail = "Check the index API and worker logs."
        await message.reply_text(f"Index not queued ({r.status_code}) · {detail}", parse_mode=None)




@app.on_message(filters.command(["genkey", "getkey"]))
async def cmd_genkey(_, message: Message):
    """Owner command to generate a new API secret key starting with SHIV_."""
    if not is_owner(message.from_user.id):
        await message.reply_text("Owner only command.")
        return
    new_key = "SHIV_" + secrets.token_hex(16)
    await message.reply_text(
        f"**New BETA API Key Generated:**\n"
        f"`{new_key}`\n\n"
        f"Set this exact value as `API_SECRET_KEY` in Railway for API, Bot & Userbot services."
    )


async def run_bot():
    from pyrogram import idle
    from api.mongo_sync import archive_worker
    await app.start()
    worker = asyncio.create_task(archive_worker(app, "bot_upload"))
    try:
        await idle()
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
        await app.stop()


if __name__ == "__main__":
    print("[BOT] BETA MBBS Bot starting with Pyrogram (in_memory=True)...", flush=True)
    app.run(run_bot())
