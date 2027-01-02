"""Allow one BETA userbot per Mongo database, including during rolling deploys."""
import asyncio
import time
from contextlib import asynccontextmanager
from datetime import timedelta

from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from pyrogram.errors import AuthKeyDuplicated, AuthKeyUnregistered, SessionExpired, SessionRevoked

from api.mongo_sync import configured, database, now

INVALID_SESSION = (AuthKeyDuplicated, AuthKeyUnregistered, SessionExpired, SessionRevoked)
SESSION_HELP = "Session invalid. Set a fresh dedicated SESSION_STRING in Railway and redeploy."


def take(table, owner):
    try:
        table.update_one({"_id": "userbot", "expires": {"$lte": now()}},
                         {"$set": {"owner": owner, "expires": now()+timedelta(seconds=90)}},
                         upsert=True)
        return True
    except DuplicateKeyError:
        return False


@asynccontextmanager
async def single_session():
    if not configured():
        yield
        return
    table = (await asyncio.to_thread(database)).worker_locks
    owner = ObjectId()
    guard = {"_id": "userbot", "owner": owner}
    while not await asyncio.to_thread(take, table, owner):
        await asyncio.sleep(5)
    parent = asyncio.current_task()

    lost = False

    async def heartbeat():
        nonlocal lost
        renewed = time.monotonic()
        while True:
            await asyncio.sleep(20)
            try:
                result = await asyncio.to_thread(table.update_one, guard,
                    {"$set": {"expires": now()+timedelta(seconds=90)}})
                if result.matched_count:
                    renewed = time.monotonic()
                    continue
            except Exception as exc:
                print("[LEASE] Renewal failed", type(exc).__name__, getattr(exc, "code", None), flush=True)
                # Retry brief outages while still safely within our 90-second lease.
                if time.monotonic() - renewed < 45:
                    continue
            print("[USERBOT] Lost session lease. Stopping worker.", flush=True)
            lost = True
            parent.cancel()
            return

    task = asyncio.create_task(heartbeat())
    try:
        yield
    except asyncio.CancelledError:
        if lost:
            raise RuntimeError("Telegram lease lost, reacquiring") from None
        raise
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.to_thread(table.delete_one, guard)
