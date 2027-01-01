"""Relay only approved Telegram media, retaining the original post as the catalog key."""
import asyncio
import os

from pyrogram.errors import FloodWait, RPCError
from pymongo.errors import DuplicateKeyError

from api.mongo_sync import database, now


class TransferError(RuntimeError):
    pass


class ChannelRelay:
    def __init__(self, client):
        self.client = client
        self.destination = None
        self.lock = asyncio.Lock()

    async def resolve(self, address):
        if self.destination is None:
            chat = await self.client.get_chat(int(address) if address.lstrip("-").isdigit() else address)
            if not str(getattr(chat, "id", "")).startswith("-100"):
                raise TransferError("Join the destination and enable posting for the userbot account")
            if chat.has_protected_content:
                raise TransferError("Destination is protected")
            self.destination = chat.id
        return self.destination

    async def copy(self, msg, *, allow_existing=False):
        address = os.getenv("ARCHIVE_CHANNEL", "").strip()
        if not address:
            return None
        source = str(msg.chat.id)
        approved = {v.strip() for v in os.getenv("STREAM_CHANNEL_IDS", "").split(",")}
        if source not in approved:
            return "skipped_unapproved"
        if msg.has_protected_content or msg.chat.has_protected_content:
            return "skipped_protected"
        async with self.lock:
            target = await self.resolve(address)
            if int(source) == target:
                # Only an explicit history scan can publish pre-existing archive posts.
                # Live updates also include our own copies before their receipts commit.
                if not allow_existing:
                    return "skipped_destination"
                db = await asyncio.to_thread(database)
                receipt = await asyncio.to_thread(db.channel_transfers.find_one, {
                    "destination": target, "destination_post": msg.id, "state": "copied"})
                if receipt:
                    return "skipped_relay"
                return None
            db = await asyncio.to_thread(database)
            transfers = db.channel_transfers
            ident = f"{source}:{msg.id}:{target}"
            # A pending record is a reservation only. Never blindly retry an uncertain send.
            try:
                await asyncio.to_thread(transfers.insert_one, {
                    "_id": ident, "state": "pending", "started": now(),
                    "source": source, "post": msg.id, "destination": target})
            except DuplicateKeyError:
                saved = await asyncio.to_thread(transfers.find_one, {"_id": ident})
                if not saved or saved.get("state") != "copied":
                    raise TransferError(f"Check destination before retrying post {msg.id} (pending copy)")
                return {"destination": target, "post": saved["destination_post"], "new": False}
            while True:
                try:
                    sent = await msg.copy(chat_id=target, disable_notification=True)
                    break
                except FloodWait as error:
                    await asyncio.sleep(max(1, error.value))
                except RPCError:
                    await asyncio.to_thread(transfers.delete_one, {"_id": ident, "state": "pending"})
                    raise
            if not sent or not sent.chat or sent.chat.id != target or not sent.id:
                raise TransferError("Telegram did not confirm the copy")
            await asyncio.to_thread(transfers.update_one, {"_id": ident},
                {"$set": {"state": "copied", "destination_post": sent.id, "finished": now()}})
            return {"destination": target, "post": sent.id, "new": True}
