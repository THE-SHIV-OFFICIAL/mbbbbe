import os
from dotenv import load_dotenv

load_dotenv()

API_BASE_URL = os.getenv("API_BASE_URL", "https://betastudy.up.railway.app").rstrip("/")
API_SECRET_KEY = os.getenv("API_SECRET_KEY", "change-this-to-a-long-random-secret")

INTERNAL_API_URL = (os.getenv("INTERNAL_API_URL") or API_BASE_URL).rstrip("/")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)

API_ID = int(os.getenv("API_ID", "0") or 0)
API_HASH = os.getenv("API_HASH", "")
SESSION_STRING = os.getenv("SESSION_STRING", "")
SOURCE_CHANNEL_ID = os.getenv("SOURCE_CHANNEL_ID", "")
AUTO_INDEX_ENABLED = os.getenv("AUTO_INDEX_ENABLED", "true").lower() == "true"

SUPPORT_CHANNEL_URL = os.getenv("SUPPORT_CHANNEL_URL", "https://t.me/betabot_hub")
OWNER_URL = os.getenv("OWNER_URL", "https://t.me/sukoon_s")
