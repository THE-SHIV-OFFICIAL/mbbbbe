"""Warm Pyrogram peer access hashes without parsing incomplete top messages."""
from pyrogram import raw, utils


async def cache_dialogs(client, limit=500):
    offset = raw.types.InputPeerEmpty()
    date = ident = count = 0
    seen = set()
    while count < limit:
        page = await client.invoke(raw.functions.messages.GetDialogs(
            offset_date=date, offset_id=ident, offset_peer=offset,
            exclude_pinned=bool(count), limit=min(100, limit-count), hash=0
        ), sleep_threshold=60)
        # invoke() has already stored the users and chats for resolve_peer.
        dialogs = [d for d in page.dialogs if isinstance(d, raw.types.Dialog)]
        if not dialogs:
            break
        count += len(dialogs)
        if not isinstance(page, raw.types.messages.DialogsSlice) or count >= limit:
            break
        messages = {(utils.get_peer_id(m.peer_id), m.id): m for m in page.messages
                    if getattr(m, "peer_id", None) and getattr(m, "date", None)}
        for dialog in reversed(dialogs):
            key = (utils.get_peer_id(dialog.peer), dialog.top_message)
            if key in seen or key not in messages:
                continue
            try:
                offset = await client.resolve_peer(key[0])
            except (ValueError, KeyError):
                continue
            seen.add(key)
            date, ident = messages[key].date, key[1]
            break
        else:
            break
    return count
