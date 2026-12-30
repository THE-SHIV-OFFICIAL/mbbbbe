"""
Unified Railway Launcher for BETA:
- Always starts FastAPI web/API server on $PORT
- Automatically starts Telegram Bot (`python -m bot.bot`) if BOT_TOKEN is set
- Automatically starts Userbot Auto-Indexer (`python -m bot.userbot`) if SESSION_STRING, API_ID & API_HASH are set
- Set RUN_BOTS_IN_WEB=false if you prefer running separate Railway services for Bot & Userbot.
"""
import os
import subprocess
import sys


def main():
    from dotenv import load_dotenv
    from prepare_assets import restore
    load_dotenv()
    restore()
    procs = []
    run_bots = os.getenv("RUN_BOTS_IN_WEB", "true").lower() == "true"

    if run_bots:
        os.environ.setdefault("INTERNAL_API_URL", "http://127.0.0.1:" + os.getenv("PORT", "8080"))
    if os.getenv("API_SECRET_KEY", "").strip() in ("", "change-this-to-a-long-random-secret"):
        import secrets
        os.environ["API_SECRET_KEY"] = secrets.token_urlsafe(32)

    if run_bots:
        if os.getenv("BOT_TOKEN", "").strip():
            print("[START] BOT_TOKEN detected -> starting Telegram Bot (bot.bot)...")
            procs.append(subprocess.Popen([sys.executable, "-m", "bot.bot"]))
        else:
            print("[START] BOT_TOKEN not set -> skipping Telegram Bot.")

        if (
            os.getenv("SESSION_STRING", "").strip()
            and os.getenv("API_ID", "").strip()
            and os.getenv("API_HASH", "").strip()
        ):
            print("[START] SESSION_STRING detected -> starting Userbot Auto-Indexer (bot.userbot)...")
            procs.append(subprocess.Popen([sys.executable, "-m", "bot.userbot"]))
        else:
            print("[START] SESSION_STRING / API_ID / API_HASH not set -> skipping Userbot.")

    port = os.getenv("PORT", "8080")
    print(f"[START] Starting BETA API & Web App on port {port}...")
    try:
        subprocess.call([
            sys.executable, "-m", "uvicorn",
            "api.main:app", "--host", "0.0.0.0", "--port", port,
        ])
    finally:
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    main()
