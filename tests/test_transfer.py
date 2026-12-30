import asyncio
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from pymongo import MongoClient

from api import mongo_sync
from bot.session_guard import take
from bot.transfer import ChannelRelay, TransferError


@pytest.mark.skipif(os.getenv("BETA_TEST_MONGO")!="1",reason="Requires test MongoDB")
def test_relay(monkeypatch):
    client = MongoClient("mongodb://127.0.0.1:27037")
    db = client["MBBS_test_"+uuid4().hex]
    monkeypatch.setattr(mongo_sync, "database", lambda: db)
    monkeypatch.setattr("bot.transfer.database", lambda: db)
    monkeypatch.setenv("MONGO_URI","mongodb://127.0.0.1:27037")
    monkeypatch.setenv("ARCHIVE_CHANNEL","https://t.me/+test")
    monkeypatch.setenv("STREAM_CHANNEL_IDS","-1001111111111")
    src = SimpleNamespace(id=-1001111111111, has_protected_content=False)
    dst = SimpleNamespace(id=-1002222222222, has_protected_content=False)
    msg = SimpleNamespace(id=7, chat=src, has_protected_content=False)
    sent = SimpleNamespace(id=18,chat=dst,has_protected_content=False,empty=False,
                           video=None,photo=None,document=SimpleNamespace(file_size=3,mime_type="application/pdf"))
    msg.copy = AsyncMock(return_value=sent)
    async def chunks(*args,**kwargs):
        yield b"pdf"
    tg = SimpleNamespace(get_chat=AsyncMock(return_value=dst),get_messages=AsyncMock(return_value=sent),
                         stream_media=chunks)
    async def run():
        relay = ChannelRelay(tg)
        msg.has_protected_content=True
        assert await relay.copy(msg) == "skipped_protected"
        msg.has_protected_content=False
        assert await relay.copy(sent)=="skipped_unapproved"
        msg.copy.assert_not_called()
        a,b = await asyncio.gather(relay.copy(msg),relay.copy(msg))
        assert a["new"] and not b["new"] and a["post"]==b["post"]==18
        msg.copy.assert_awaited_once_with(chat_id=dst.id,disable_notification=True)
        doc=dict(tg_channel_id=str(src.id),tg_message_id=7,media_type="pdf",
                 relay_channel=str(dst.id),relay_post=18,source="telegram_userbot")
        with pytest.raises(ValueError):
            mongo_sync.save_index(dict(doc,relay_post=19))
        assert mongo_sync.save_index(doc)=="catalog_saved"
        await mongo_sync.copy_one(tg,mongo_sync.claim("telegram_userbot"))
        tg.get_messages.assert_awaited_once_with(dst.id,18)
        assert db.media_items.find_one()["archive"]=="ready"
        assert db.media.files.count_documents({})==1
        msg.id=8
        msg.copy.side_effect=TimeoutError()
        with pytest.raises(TimeoutError):
            await relay.copy(msg)
        with pytest.raises(TransferError):
            await relay.copy(msg)
        assert msg.copy.await_count==2
    try:
        assert take(db.worker_locks,"one")
        assert not take(db.worker_locks,"two")
        asyncio.run(run())
    finally:
        client.drop_database(db.name)
        client.close()
