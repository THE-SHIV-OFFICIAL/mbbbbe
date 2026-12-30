import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from pyrogram import raw
from bot.peers import cache_dialogs


def test_skip_empty_dialog():
    peer = raw.types.PeerUser(user_id=51)
    def dialog(n):
        return raw.types.Dialog(peer=peer, top_message=n, read_inbox_max_id=0,
            read_outbox_max_id=0, unread_count=0, unread_mentions_count=0,
            unread_reactions_count=0, notify_settings=raw.types.PeerNotifySettings())
    page = raw.types.messages.DialogsSlice(count=3, dialogs=[dialog(5), dialog(6)],
        messages=[SimpleNamespace(peer_id=peer, date=20, id=5), raw.types.MessageEmpty(id=6)],
        users=[], chats=[])
    client = SimpleNamespace(invoke=AsyncMock(side_effect=[page, SimpleNamespace(dialogs=[])]),
                             resolve_peer=AsyncMock(return_value=raw.types.InputPeerSelf()))
    assert asyncio.run(cache_dialogs(client)) == 2
    assert client.invoke.await_args.args[0].offset_id == 5
