"""BETA Realtime Activity Logger — Logs user views, downloads, quizzes & uploads with IP to Telegram Logger Group."""
import os
from datetime import datetime
import httpx
from fastapi import Request

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
LOGGER_GROUP_ID = os.getenv("LOGGER_GROUP_ID", "").strip()


def extract_client_ip(request: Request) -> str:
    """Resolve real client IP behind Railway/Vercel/Nginx/Heroku proxies."""
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    real_ip = request.headers.get("x-real-ip", "")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


async def send_telegram_log(action: str, detail: str, ip: str, device_id: str = "", user_name: str = "Student", extra: str = ""):
    """Fire-and-forget formatted alert into the Telegram Logger Group."""
    if not (BOT_TOKEN and LOGGER_GROUP_ID):
        return
    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    extra_line = f"<b>Info:</b> {extra}\n" if extra else ""
    text = (
        f"<b>BETA LOGGER • {action}</b>\n"
        f"<b>User:</b> {user_name} ({device_id or 'web'})\n"
        f"<b>Detail:</b> {detail}\n"
        f"<b>IP:</b> <code>{ip}</code>\n"
        f"{extra_line}"
        f"<b>Time:</b> {ts}"
    )
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            await client.post(url, json={
                "chat_id": LOGGER_GROUP_ID,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            })
    except Exception:
        pass
