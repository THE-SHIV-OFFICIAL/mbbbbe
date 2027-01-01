import os
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch, AsyncMock

from bot.transfer import ChannelRelay


class DirectArchive(IsolatedAsyncioTestCase):
    @patch.dict(os.environ, ARCHIVE_CHANNEL="-1001234567890", STREAM_CHANNEL_IDS="-1001234567890")
    @patch("bot.transfer.database")
    async def test_only_approved_manual_originals(self, database):
        relay = ChannelRelay(None)
        relay.destination = -1001234567890
        msg = SimpleNamespace(chat=SimpleNamespace(id=relay.destination, has_protected_content=False),
                              id=41, has_protected_content=False, copy=AsyncMock())
        self.assertEqual(await relay.copy(msg), "skipped_destination")
        msg.has_protected_content = True
        self.assertEqual(await relay.copy(msg, allow_existing=True), "skipped_protected")
        msg.has_protected_content = False
        database.assert_not_called()
        lookup = database.return_value.channel_transfers.find_one
        lookup.return_value = None
        self.assertIsNone(await relay.copy(msg, allow_existing=True))
        lookup.return_value = {"state": "copied"}
        self.assertEqual(await relay.copy(msg, allow_existing=True), "skipped_relay")
        msg.chat.id -= 1
        self.assertEqual(await relay.copy(msg, allow_existing=True), "skipped_unapproved")
        msg.copy.assert_not_awaited()
