"""Optional MongoDB Mirror Sync — Activates automatically when MONGO_URI is set in .env."""
import os
from datetime import datetime

MONGO_URI = os.getenv("MONGO_URI", "").strip()
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "beta_mbbs").strip()

_client = None


def get_mongo_db():
    global _client
    if not MONGO_URI:
        return None
    if _client is None:
        from pymongo import MongoClient
        _client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    return _client[MONGO_DB_NAME]


def mirror_media_to_mongo(doc: dict) -> bool:
    """Upsert indexed lecture/PDF metadata into MongoDB when MONGO_URI is configured."""
    db = get_mongo_db()
    if db is None:
        return False
    key = {"tg_channel_id": doc.get("tg_channel_id", ""), "tg_message_id": doc.get("tg_message_id")}
    payload = {**doc, "indexed_at": datetime.utcnow().isoformat()}
    db["media_items"].update_one(key, {"$set": payload}, upsert=True)
    return True
